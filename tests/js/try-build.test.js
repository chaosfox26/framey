"use strict";
/* Developer tools > Try a build: what a person reads before a build that nobody has accepted runs as Framey. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const { boot, settle } = require("./window-fixture");
const { PAGE_PARTS, ROOT, SETTINGS_PARTS, START, TOK } = require("./harness");
const COMMIT = "c".repeat(40);
const FOUND = {
	number: 12,
	commit: COMMIT,
	title: "A new clock",
	by: "made-up",
	warning: "Nobody has read this build yet.",
	kept: "The Framey you use now is kept.",
};

const PIECES = [
	...START,
	...["fy-api.js", "fy-ui.js", "fy-pages.js", "fy-strings-en.js"],
	...PAGE_PARTS,
	"fy-modules.js",
	...SETTINGS_PARTS,
	"fy-settings.js",
	...["fy-try-build.js", "fy-dev-window.js", "fy-dev.js"],
];
/* The whole window as one piece, the way the service sends it. Only so can its files see the choice that inject.js
   read at the start, and a script in the page cannot. */
const open = async (t, change = {}, { enabled = true, trusted = "off" } = {}) => {
	const w = boot({
		dev_status: { enabled, exposure: { state: "closed" }, hot: [] },
		list: [],
		state_get: { prefs: { dev: { enabled } } },
		build_look: FOUND,
		build_try: { ok: "framey", tag: "build-12", restart: true },
		...change,
	});
	t.after(() => w.close());
	const { window } = w.env;
	window.eval("delete window.Framey;document.querySelectorAll('[data-fy],.fy-panel').forEach(e => e.remove())");
	window.FY_RUNTIME = { ...window.FY_RUNTIME, trusted_input: trusted };
	const source = PIECES.map(file => fs.readFileSync(path.join(ROOT, file), "utf8")).join("\n");
	window.eval("(function(__fyt){" + source + "\n})('" + TOK + "')");
	window.Framey.open("#developer");
	await settle();
	return w;
};
const type = async (w, text) => {
	await w.click("Try a build");
	const field = w.control("Number or link");
	field.value = text;
	field.dispatchEvent(new w.env.window.Event("input", { bubbles: true }));
	await w.click("Look");
};
const args = (w, method) => w.sent(method).map(call => call.arg);

test("it is only there in developer mode", async t => {
	const w = await open(t, {}, { enabled: false });
	assert.equal(w.control("Try a build"), undefined);
});
test("the warning, the maker and the exact commit come before anything is installed", async t => {
	const w = await open(t);
	await type(w, "#12");
	assert.deepEqual(args(w, "build_look"), [{ build: "#12" }]);
	const all = await w.all();
	for (const words of [/Nobody has read this build yet\./, /A new clock/, /made-up/, /ccccccc/, /you use now is kept/])
		assert.match(all, words);
	/* Its title is somebody else's words, so it comes last and in quotes, and cannot pass for Framey's own. */
	assert.ok(all.indexOf("By made-up, commit ccccccc.") < all.indexOf("Nobody has read"));
	assert.ok(all.indexOf("Nobody has read") < all.indexOf("Its maker calls it: “A new clock”"));
	assert.equal(w.sent("build_try").length, 0);
	await w.click("Cancel");
	assert.equal(w.sent("build_try").length, 0);
});
test("the yes is for exactly the commit that was shown", async t => {
	const w = await open(t);
	await type(w, "12");
	await w.click("Try this build");
	assert.deepEqual(args(w, "build_try"), [{ build: 12, commit: COMMIT, confirm: true }]);
	assert.match(w.text(), /Framey is restarting|Restarting/i);
});
test("a refusal says why", async t => {
	const w = await open(t, { build_look: { error: "Number 12 is closed.", code: "closed" } });
	await type(w, "12");
	assert.match(w.text(), /Number 12 is closed\./);
	const x = await open(t, { build_try: { error: "This build has changed since you looked." } });
	await type(x, "12");
	await x.click("Try this build");
	assert.match(x.text(), /has changed since you looked/);
});

/* What a script in the page can do: change the setting that anybody may write, then press by itself. */
const pressByScript = async (w, setting) => {
	const { window } = w.env;
	window.FY_RUNTIME.trusted_input = setting;
	const go = w.control("Try this build");
	go.click();
	["keydown", "keyup"].forEach(kind =>
		go.dispatchEvent(new window.KeyboardEvent(kind, { key: "Enter", bubbles: true, cancelable: true })),
	);
	await settle();
	return w.sent("build_try").length;
};
for (const setting of ["auto", "off"])
	test("a press by a script installs nothing, also if it writes the setting itself: " + setting, async t => {
		const w = await open(t, {}, { trusted: "auto" });
		await type(w, "12");
		assert.equal(await pressByScript(w, setting), 0);
		assert.ok(w.control("Try this build"), "the question is still there");
	});
test("a script that keeps listeners from being added gains nothing", async t => {
	const w = await open(t, {}, { trusted: "auto" });
	const target = w.env.window.EventTarget.prototype,
		{ addEventListener } = target;
	target.addEventListener = function (type, run, options) {
		if (options !== true) addEventListener.call(this, type, run, options);
	};
	await type(w, "12");
	assert.equal(await pressByScript(w, "auto"), 0);
});
test("somebody who turned the check off in loader.json gets through", async t => {
	const w = await open(t);
	await type(w, "12");
	assert.ok((await pressByScript(w, "auto")) > 0);
});
