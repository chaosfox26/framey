"use strict";
// The line on a plugin's page for what goes on there, and "Working" in the list: fy-work.js. For downloads: download.test.js.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const root = path.join(__dirname, "../..");
const { JSDOM } = require(
	process.env.FRAMEY_JSDOM ? require.resolve("jsdom", { paths: [process.env.FRAMEY_JSDOM] }) : "jsdom",
);
const SOURCE = ["inside_steam/runs.js", "fy-work.js"].map(name => fs.readFileSync(path.join(root, name), "utf8")).join("\n");
const ENGLISH = fs.readFileSync(path.join(root, "fy-words-home.js"), "utf8");
const word = (key, gaps = {}) => {
	const found = new RegExp('"' + key.replace(".", "\\.") + '":\\s*"([^"]*)"').exec(ENGLISH);
	assert.ok(found, key);
	return found[1].replace(/\{(\w+)\}/g, (_, gap) => gaps[gap]);
};

function window_() {
	const core = { told: [], word, call: async (method, what) => core.told.push([method, what]) };
	const { document } = new JSDOM("<body></body>").window;
	const load = () => new Function("document", `const core=this,__fyt="",__FY={_k:()=>core};\n${SOURCE}`).call(core, document);
	load();
	const place = id => {
		const e = document.createElement("div");
		e.dataset.loads = id;
		e.act = (label, run) => {
			const button = document.createElement("button");
			button.textContent = label;
			button.addEventListener("click", run);
			return button;
		};
		document.body.append(e);
		return e;
	};
	const row = (id, under) => {
		const e = document.createElement("div");
		e.dataset.works = id;
		e.innerHTML = `<button aria-label="Night Clock, by Ada, ${under}"><span class="fyh-sub">${under}</span></button>`;
		document.body.append(e);
		return e;
	};
	return { core, load, place, row };
}
const job = more => ({ job: "a", plugin: "clock", kind: "work", state: "running", part: null, text: "", ...more });
const film = { job: "f", plugin: "clock", name: "film.webm", state: "running", bytes: 1.2e9, total: 1.9e9 };
const says = place => place.querySelector("span").textContent;

test("the line says how far it is, in the maker's words or in Framey's", () => {
	const { core, place } = window_(),
		mine = place("clock"),
		other = place("music");
	for (const [more, words] of [
		[{}, "Working"],
		[{ part: 0.404 }, "Working, 40%"],
		[{ text: "Converting film.webm" }, "Converting film.webm"],
		[{ part: 0.4, text: "Converting film.webm" }, "Converting film.webm, 40%"],
		[{ state: "waiting" }, "Waiting for its turn"],
		[{ part: 0.4, state: "stopping" }, "Stopping…"],
		[{ part: 1, text: "x".repeat(200) }, "x".repeat(47) + "…, 100%"],
	]) {
		core.work.now([job(more)]);
		assert.equal(says(mine), words);
	}
	assert.equal(other.childNodes.length, 0);
	core.work.now([]);
	assert.equal(mine.childNodes.length, 0);
});

test("one line for both kinds, and Stop ends what it speaks of", () => {
	const { core, place } = window_(),
		mine = place("clock");
	core.work.now([film, job()]);
	assert.match(says(mine), /^Downloading film\.webm, .* And 1 more\.$/, "a function that says nothing comes second");
	const stop = mine.querySelector("button");
	stop.click();
	assert.deepEqual(core.told.pop(), ["download_stop", { job: "f" }]);
	core.work.now([film, job({ text: "Sorting" })]);
	assert.match(says(mine), /^Downloading/, "it does not jump from one to the other");
	core.work.now([job({ text: "Sorting" }), job({ job: "b" })]);
	assert.equal(says(mine), "Sorting. And 1 more.");
	assert.equal(mine.querySelector("button"), stop, "the same button, so the focus stays");
	assert.equal(stop.hasAttribute("aria-disabled"), false);
	stop.click();
	assert.deepEqual(core.told.pop(), ["work_stop", { job: "a" }]);
	core.work.now([job({ state: "stopping" })]);
	assert.equal(stop.getAttribute("aria-disabled"), "true", "once is enough");
	core.work.now([job({ job: "c", state: "stopping" }), job({ job: "d" })]);
	assert.equal(says(mine), "Working. And 1 more.", "what runs comes before what ends");
});

test("in the list Working stands there meanwhile, and what stood there comes back", () => {
	const { core, row } = window_(),
		mine = row("clock", "Version 1.2"),
		other = row("music", "On");
	const both = e => [e.textContent, e.firstChild.getAttribute("aria-label")];
	core.work.now([job()]);
	assert.deepEqual(both(mine), ["Working", "Night Clock, by Ada, Working"]);
	assert.deepEqual(both(other), ["On", "Night Clock, by Ada, On"]);
	const drawn = row("clock", "Version 1.2");
	core.work.row(drawn);
	assert.equal(drawn.textContent, "Working", "a list that is drawn meanwhile says it at once");
	core.work.now([job({ part: 0.5 })]);
	core.work.now([]);
	for (const e of [mine, drawn]) assert.deepEqual(both(e), ["Version 1.2", "Night Clock, by Ada, Version 1.2"]);
});

test("a file that comes a second time changes nothing", () => {
	const { core, load } = window_(),
		first = core.work;
	load();
	assert.equal(core.work, first);
});
