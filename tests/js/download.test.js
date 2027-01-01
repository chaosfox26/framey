"use strict";
// Framey's window: api.download, the question before a really large file (fy-download.js) and the line for what loads (fy-work.js).
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const root = path.join(__dirname, "../..");
const { JSDOM } = require(
	process.env.FRAMEY_JSDOM ? require.resolve("jsdom", { paths: [process.env.FRAMEY_JSDOM] }) : "jsdom",
);
const FILES = ["inside_steam/runs.js", "fy-work.js", "inside_steam/pieces.js", "fy-download.js"].map(name => fs.readFileSync(path.join(root, name), "utf8"));

function window_() {
	const core = {
		told: [],
		word: (key, gaps) => key + (gaps ? " " + JSON.stringify(gaps) : ""),
		shown: [],
		reply: { ok: true },
		notes: {
			notify(_plugin, _id, note) {
				core.shown.push(note);
				return { dismiss: () => note.onclose("dismiss") };
			},
		},
		call: async (method, what) => (core.told.push([method, what]), core.reply),
	};
	const { document } = new JSDOM("<body></body>").window;
	new Function("document", `const core=this,__fyt="",__FY={_k:()=>core};\n${FILES.join("\n")}`).call(core, document);
	return Object.assign(core, { document });
}

function service(...answers) {
	const asked = [];
	const ask = async what => {
		asked.push(what);
		const answer = what.do === "end" ? { ok: true } : answers.shift();
		if (answer instanceof Error) throw answer;
		return answer;
	};
	return { asked, ask };
}
const at = (turn, state, bytes, total, more) => ({ job: "j", turn, state, bytes, total, ...more });

test("a download says how far it is and then where the file lies", async () => {
	const { asked, ask } = service(
		at(0, "waiting", 0, null),
		at(1, "running", 50, 200),
		at(2, "done", 200, 200, { root: "data", path: "a.webm" }),
	);
	const heard = [];
	const made = window_().downloads.of(ask).download("https://a.test/a", { to: "a.webm", onprogress: said => heard.push(said) });
	assert.deepEqual(await made.whole, { root: "data", path: "a.webm", bytes: 200 });
	assert.deepEqual(
		heard.map(it => [it.state, it.part]),
		[
			["waiting", null],
			["running", 0.25],
			["done", 1],
		],
	);
	assert.deepEqual(asked[1], { do: "watch", job: "j", turn: 0 });
});

test("a mistake in the plugin's own function does not stop it, and a failure keeps its code", async t => {
	t.mock.method(console, "error", () => {});
	const { ask } = service(at(0, "running", 0, null), Object.assign(new Error("full"), { code: "no_space" }));
	const made = window_()
		.downloads.of(ask)
		.download("https://a.test/a", {
			to: "a",
			onprogress() {
				throw new Error("mine");
			},
		});
	await assert.rejects(made.whole, { code: "no_space" });
});

test("stop, and stop for now", async () => {
	for (const keep of [false, true]) {
		const { asked, ask } = service(at(0, "running", 0, null), Object.assign(new Error("stopped"), { code: "cancelled" }));
		const made = window_().downloads.of(ask).download("https://a.test/a", { to: "a" });
		await Promise.all([assert.rejects(made.whole, { code: "cancelled" }), made.stop(keep)]);
		assert.deepEqual(asked.at(-1), { do: "end", job: "j", keep });
	}
});

test("the question says how large it is and what stays free, and only a press on Download is a yes", () => {
	const core = window_();
	for (const press of [true, false]) {
		core.downloads.question({ ticket: "t", plugin: "Film Night", bytes: 5.24e9, free: 90e9 });
		const note = core.shown.pop();
		assert.match(note.title, /Film Night/);
		assert.match(note.body, /5.2 GB/);
		assert.match(note.body, /84.8 GB/);
		assert.equal(note.duration, 0);
		assert.deepEqual(note.actions.map(it => it.id), ["yes"]);
		if (press) note.onaction("yes");
		note.onclose();
		assert.deepEqual(core.told.pop(), ["download_answer", { ticket: "t", yes: press }]);
	}
	core.downloads.question({ ticket: "t", plugin: "Film Night", bytes: null, free: 90e9 });
	assert.match(core.shown.pop().body, /of_unknown_size.*90 GB/);
});

test("a question that is over goes away without an answer, and a late yes is said to be late", async () => {
	const core = window_(),
		ask = ticket => core.downloads.question({ ticket, plugin: "Film Night", bytes: 5e9, free: 90e9 });
	ask("t");
	core.downloads.over("t");
	core.downloads.over("unknown");
	assert.deepEqual(core.told, []);
	core.reply = { error: "This question is out of date", code: "gone" };
	ask("u");
	core.shown.at(-1).onaction("yes");
	core.shown.at(-1).onclose();
	await new Promise(setImmediate);
	assert.deepEqual(core.told, [["download_answer", { ticket: "u", yes: true }]]);
	assert.equal(core.shown.at(-1).title, "dl.too_late");
});

test("without the part for messages nobody is asked, and that is a no", async () => {
	const core = window_();
	delete core.notes;
	core.downloads.question({ ticket: "t", plugin: "Film Night", bytes: 5e9, free: 90e9 });
	assert.deepEqual(core.told, [["download_answer", { ticket: "t", yes: false }]]);
});

/* A page of the plugin `id`, as fy-notes.js makes the place on it. */
const placeFor = (core, id) => {
	const place = core.document.createElement("div");
	place.dataset.loads = id;
	place.act = (label, run) => {
		const button = core.document.createElement("button");
		button.textContent = label;
		button.addEventListener("click", run);
		return button;
	};
	core.document.body.append(place);
	return place;
};
const film = more => ({ job: "a", plugin: "film", name: "film.webm", state: "running", bytes: 1.2e9, total: 1.9e9, ...more });

test("the line on a plugin's page follows what loads, keeps its button and goes away", () => {
	const core = window_(),
		mine = placeFor(core, "film"),
		other = placeFor(core, "music");
	core.work.now([film()]);
	assert.match(mine.textContent, /dl\.loading .*film\.webm.*1\.2.*1\.9 GB.*dl\.stop/);
	assert.equal(other.childNodes.length, 0);
	const stop = mine.querySelector("button");
	stop.click();
	assert.deepEqual(core.told.pop(), ["download_stop", { job: "a" }]);
	assert.equal(stop.getAttribute("aria-disabled"), "true");
	core.work.now([film({ job: "b", name: "two", bytes: 3e6, total: 12.4e6 }), film({ job: "c", state: "waiting" })]);
	assert.match(mine.textContent, /two.*3.*12 MB.*dl\.and_more \{"n":1\}/);
	assert.equal(mine.querySelector("button"), stop, "the same button, so the focus stays");
	assert.equal(stop.hasAttribute("aria-disabled"), false);
	stop.click();
	assert.deepEqual(core.told.pop(), ["download_stop", { job: "b" }]);
	for (const [state, bytes, said] of [
		["waiting", 5e6, /dl\.waits.*dl\.so_far.*5 MB/],
		["waiting", 0, /dl\.comes_next/],
		["asking", 0, /dl\.asks/],
	]) {
		core.work.now([film({ state, bytes, total: null })]);
		assert.match(mine.textContent, said);
	}
	core.work.now([film({ name: "a-holiday-film-with-a-long-name-2026-part-one.webm" })]);
	assert.match(mine.textContent, /a-holiday-film…rt-one\.webm/, "a long name does not push the size away");
	core.work.now([]);
	assert.equal(mine.childNodes.length, 0);
	core.work.now([film()]);
	const later = placeFor(core, "film");
	core.work.fill(later);
	assert.match(later.textContent, /film\.webm/, "a page that is drawn meanwhile says it at once");
});
