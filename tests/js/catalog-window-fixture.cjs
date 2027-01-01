"use strict";
// Opens a Store in the Framey window with made-up replies, for the catalog-window and catalog-reach tests.
const assert = require("assert");
const { byPerson, makeDom } = require("./harness");
const optionalStore = require("./optional-store-fixture.cjs");
const settle = async () => {
	for (let i = 0; i < 12; i++) await new Promise(resolve => setImmediate(resolve));
};
const description = "A complete description\r\n".repeat(80) + "Final line";
const entry = (id, extra = {}) => ({
	id,
	name: "Module " + id,
	identity: id,
	version: "1",
	description,
	eligible: true,
	platform_declared: true,
	compatibility: { status: "compatible", basis: "declared_requirements", reason: "Declared requirements match." },
	source: { repository: "https://example.com/" + id, commit: "a".repeat(40) },
	permissions: ["filesystem", "network"],
	...extra,
});
const FILES = [
	"fy-api.js",
	"fy-ui.js",
	"fy-pictures.js",
	"fy-pages.js",
	"fy-strings-en.js",
	"fy-words-home.js",
	"fy-modules.js",
	"fy-catalog.js",
];
/* saved: what an earlier window left in localStorage, for a window that is opened later. */
const boot = (decky = false, replies = {}, saved = {}, trusted = "off", layout = "window") => {
	const calls = [],
		reports = [];
	const env = makeDom({
		before(w) {
			Object.entries(saved).forEach(([key, value]) => w.localStorage.setItem(key, value));
			w.FY_RUNTIME = { panel_navigation: "launcher", panel_layout: layout, trusted_input: trusted };
			w.fyCall = encoded => {
				const c = JSON.parse(encoded);
				calls.push(c);
				if (!c.id) return;
				const chosen = entry(
					c.arg.id || "first",
					decky
						? {
								format: "decky",
								read_only: true,
								versions: [{ name: "1", identity: "version-one", hash: "b".repeat(64) }],
							}
						: {},
				);
				let r = {};
				if (c.method === "decky_runtime_status") r = optionalStore.status;
				if (c.method === "catalog_sources") r = { source: { id: "stable" } };
				if (c.method === "catalog_list") r = { rows: [chosen], total: c.arg.query ? 1 : 75, origin: "downloaded" };
				if (c.method === "catalog_details") r = { entry: chosen, origin: "downloaded" };
				if (c.method === "catalog_install") r = { ok: c.arg.id };
				if (c.method === "catalog_assess")
					r = {
						id: c.arg.id,
						format: "decky",
						read_only: true,
						version: "1",
						hash: "b".repeat(64),
						assessment: { not_executed: true, verified_sha256: true, architecture: "x86_64", reasons: [description] },
					};
				if (replies[c.method]) r = replies[c.method](c.arg);
				Promise.resolve(r).then(result => w.Framey._reply(c.gen, c.id, result));
			};
		},
		loadFiles: FILES,
	});
	if (decky) optionalStore.install(env);
	const w = env.window,
		box = env.document.createElement("div");
	env.document.body.append(box);
	const K = w.__S.K;
	let navCalls = 0;
	const set = K.setPageNavigation;
	K.setPageNavigation = o => {
		navCalls++;
		return set(o);
	};
	K.report = r => {
		reports.push(r);
		return replies.report ? replies.report(r) : Promise.resolve();
	};
	/* The old panel shows a page in several steps; its driver looks through all of them. */
	const steps = layout !== "window" && require("./catalog-fixture-driver.test")(env, () => box);
	const find = label =>
		steps
			? steps.label(label)
			: [...box.querySelectorAll("[aria-label]")].find(n => n.getAttribute("aria-label") === label);
	const press = async key => {
		w.document.activeElement.dispatchEvent(new w.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }));
		await settle();
	};
	const type = value => {
		const field = box.querySelector("input");
		field.value = value;
		field.dispatchEvent(new w.Event("input", { bubbles: true }));
	};
	const click = async label => {
		assert.ok(find(label), "Missing " + label);
		find(label).click();
		await settle();
	};
	/* As a person's own hand does it. click() is a press by a script. */
	const byHand = async label => {
		w.addEventListener("click", byPerson, { capture: true, once: true });
		await click(label);
	};
	return {
		w,
		box,
		calls,
		sent: method => calls.filter(call => call.method === method),
		last: method => calls.filter(call => call.method === method).at(-1).arg,
		reports,
		press,
		type,
		has: label => !!find(label),
		text: () => box.textContent,
		filled: () => box.querySelectorAll(".fys-go").length,
		async search(query) {
			await click("Search");
			type(query);
			await click("Search");
		},
		find,
		click,
		byHand,
		/* What is seldom needed stands under "All details". */
		async look() {
			await click("All details");
			await click("See what it needs");
		},
		async offers(label) {
			await click("All details");
			const there = !!find(label);
			await click("Back");
			return there;
		},
		saved: () => ({ ...w.localStorage }),
		/* Everything a person can read, messages over the page included. */
		all: () => w.document.body.textContent,
		clock: env.clock,
		/* What the service does right after a plugin was added: it wipes the window and loads it again. */
		async rebuild() {
			w.document.querySelectorAll("[data-fy]").forEach(e => e.remove());
			delete w.Framey;
			box.replaceChildren();
			box.onkeydown = null;
			env.load("inject.js");
			FILES.forEach(env.load);
			if (decky) optionalStore.install(env);
			await this.open();
		},
		get navCalls() {
			return navCalls;
		},
		async open() {
			w.Framey._panel(true);
			w.Framey.pages[decky ? "decky_store" : "store"].render(box);
			await settle();
		},
	};
};
const rowsFrom = (arg, total, name = n => "Entry " + n) => ({
	rows: Array.from({ length: Math.min(50, total - arg.offset) }, (_, n) =>
		entry(String(arg.offset + n), { name: name(arg.offset + n) }),
	),
	total,
	origin: "downloaded",
});
const wait = () => {
	let answer;
	const reply = new Promise(resolve => {
		answer = resolve;
	});
	return { reply, answer: async value => (answer(value), settle()) };
};
const run = async tests => {
	let failed = 0;
	for (const [name, check] of tests) {
		try {
			await check();
			console.log("ok   " + name);
		} catch (error) {
			failed++;
			console.log("FAIL " + name + "\n" + (error.stack || error));
		}
	}
	console.log(tests.length - failed + " passed, " + failed + " failed, " + tests.length + " total");
	process.exit(failed ? 1 : 0);
};
module.exports = { boot, description, entry, rowsFrom, run, settle, wait };
