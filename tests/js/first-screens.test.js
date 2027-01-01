"use strict";
/* The words of the first screens: what every page uses, the three tabs, what is known about a plugin, and the question
   about updates. They stand in one list, so another language reaches all of them. */
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { open, plugin, settle } = require("./home-fixture");

const core = env => env.window.__S.K;
const read = file => readFileSync(join(__dirname, "../..", file), "utf8");
const LIST = () => read("fy-strings-en.js") + read("fy-words-home.js");
const FILES = ["fy-home-kit.js", "fy-home.js", "fy-fit.js", "fy-news.js", "fy-home-plugins.js", "fy-home-back.js", "fy-home-settings.js", "fy-home-store.js", "fy-store-data.js", "fy-home-file.js", "fy-home-own.js", "fy-home-devices.js", "fy-home-dev.js", "fy-home-logs.js", "fy-home-rename.js", "fy-home-verdict.js", "fy-picker.js"];
const ok = { state: "ok" };
const no = (...reasons) => ({ state: "incompatible", reasons });
const RUNS = "No problems reported",
	NOBODY = "Nobody has recorded a test in VR",
	CHIP = "Made for this headset's chip",
	SILENT = "Doesn't say if it fits this headset",
	WORKS = "Works with your version of Framey",
	UNSAID = "Doesn't say which Framey it needs";
/* A plugin, whether it is installed, and all that is said about it: the label, the short form and the lines. */
const FITS = [
	[{ compat: ok, platform: "linux", api: 1, enabled: true }, true, "Running on this headset", "Running", CHIP, WORKS, RUNS],
	[{ compat: ok, platform: "linux", api: 1 }, false, "Should work on this headset", "Should work", CHIP, WORKS, NOBODY],
	[{}, false, "Not checked on Frame", "Not checked", SILENT, UNSAID, NOBODY],
	[{ compat: { ...ok, badge: "name" } }, false, "Cannot run", "Won't work", "Has the same name as a part of Framey", UNSAID, NOBODY],
	[{ compat: no("built for x86") }, false, "Won't work on this headset", "Won't work", "Made for a different kind of device", UNSAID, NOBODY],
	[{ compat: no("needs Framey 2.0") }, false, "Needs a newer Framey", "Needs a newer Framey", SILENT, "Made for Framey 2.0 or newer", NOBODY],
	[{ compat: no("needs API generation 9") }, false, "Needs a newer Framey", "Needs a newer Framey", SILENT, "Uses parts this Framey does not have", NOBODY],
	[{ compat: no("supports Framey up to 0.9") }, false, "Made for an older Framey", "Made for an older Framey", SILENT, "Made for Framey 0.9 or older", NOBODY],
	[{ compat: no() }, false, "Won't work on this headset", "Won't work", "Its compatibility details are broken", UNSAID, NOBODY],
	[{ decky_runtime_available: false }, true, "Not working right now", "Won't work", SILENT, UNSAID, "Needs Decky plugins turned on"],
	[{ fail: { what: "x" } }, true, "Not checked on Frame", "Not checked", SILENT, UNSAID, "It stopped, so nobody knows yet"],
	[{ paused: true }, true, "Not checked on Frame", "Not checked", SILENT, UNSAID, "Paused while safe mode is on"],
	[{ waiting: true }, true, "Not checked on Frame", "Not checked", SILENT, UNSAID, "Not started yet"],
	[{ compat: no("built for x86"), enabled: true }, true, "Won't work on this headset", "Won't work", "Made for a different kind of device", UNSAID, "Turned on, but it may not do anything"],
];
const REASONS = [
	["Release not found on GitHub", "Could not check. No release was found."],
	["needs signed privileged setup", "The Framey app for your computer adds this one."],
	["use the protected update action", "The Framey app for your computer updates this one."],
	["network error: refused", "Framey has no internet. Check your connection."],
	["timed out after 20 s", "The answer took too long. Try again."],
	["Could not save: [Errno 28] No space left on device", "Could not save: the disk is full"],
	["[Errno 13] Permission denied", "Permission denied"],
];
/* The real tools for one window, with a place of their own. */
const tools = env => {
	const box = env.document.body.appendChild(env.document.createElement("div"));
	return Object.assign(core(env).homeKit.make(box, () => null), { box });
};
const labels = box => [...box.querySelectorAll("[aria-label]")].map(e => e.getAttribute("aria-label"));

test("what is known about a plugin, in English", async t => {
	const env = await open(t);
	FITS.forEach(([item, installed, label, short, ...lines]) => {
		const fit = core(env).fit(item, installed);
		assert.deepEqual([fit.label, fit.short, ...fit.lines.map(line => line[1])], [label, short, ...lines]);
	});
	REASONS.forEach(([technical, said]) => assert.equal(core(env).plain(technical), said));
	const bare = await open(t, {}, { without: ["fy-fit.js"] });
	const fit = core(bare).homeKit.fit({}, true);
	assert.deepEqual([fit.label, fit.short], ["Framey could not check this plugin", "Not checked"]);
});

test("what every page uses, in English", async t => {
	const env = await open(t),
		kit = core(env).homeKit,
		ui = tools(env);
	assert.equal(kit.UNCHANGED, "That did not change. Try again.");
	assert.equal(kit.failure({ error: "" }), "That did not work.");
	ui.show([ui.top(() => {}, "Title"), ui.pager(1, 3, () => {})]);
	assert.deepEqual(labels(ui.box), ["Back", "Close", "Previous page", "Next page"]);
	assert.match(ui.box.textContent, /2 of 3/);
	ui.show([ui.row({ name: "Lamp", maker: "Ada", sub: "Light" }, 0, () => {})]);
	assert.deepEqual(labels(ui.box), ["Lamp, By Ada, Light"]);
	assert.match(ui.box.textContent, /By Ada/);
	ui.reader("Title", "", () => {});
	assert.match(ui.box.textContent, /Nothing to show\./);
	ui.working("Title", { name: "Lamp" }, 0, "Adding", () => {});
	assert.match(ui.box.textContent, /You can close Framey\. This will carry on\./);
	ui.problem("Title", "word ".repeat(80), () => {}, () => {});
	assert.match(ui.box.textContent, /That did not work\./);
	assert.deepEqual(labels(ui.box), ["Back", "Close", "Try again", "Read all", "Report"]);
	ui.tell("Lamp was not added", "The disk is full");
	assert.match(env.document.body.textContent, /Lamp was not added: The disk is full/);
});

test("the three tabs, and one that is missing, in English", async t => {
	const env = await open(t, { list: null }, { without: ["fy-home-store.js"] });
	assert.deepEqual(labels(env.box()), ["Plugins", "Store", "Settings", "Close", "Add-on dev? Check here"]);
	assert.match(env.said(), /Loading…/);
	await env.press("Store");
	assert.match(env.said(), /This page did not load\. Update or reinstall Framey\./);
	assert.ok(env.find("Try again") && env.find("Report"));
});

test("the dot on the tile says how many updates there are, in English", async t => {
	const env = await open(t, { update_news: { n: 2 } }),
		tile = env.document.createElement("button");
	core(env).newsDot(tile, true);
	assert.equal(tile.getAttribute("aria-label"), "Framey");
	await settle();
	assert.equal(tile.getAttribute("aria-label"), "Framey, 2 updates");
	env.replies.update_news = { n: 1 };
	core(env).newsDot(tile, true);
	await settle();
	assert.equal(tile.getAttribute("aria-label"), "Framey, 1 update");
});

/* A made-up language: every text of the one list in brackets, as tools/words.py makes it for the browser. */
const marked = env => {
	const { K } = env.window.__S,
		words = {};
	for (const [, key, text] of LIST().matchAll(/^\t\t"([a-z]+\.\w+)":\s+"(.*)",$/gm)) words[key] = "[" + text + "]";
	K.str("de", words);
	env.window.Framey.i18n.setLang("de");
};
const whole = said => assert.match(said, /^\[.*\]$/);

test("another language reaches every word of the first screens", async t => {
	const env = await open(t, { update_news: { n: 2 } });
	marked(env);
	FITS.forEach(([item, installed]) => {
		const fit = core(env).fit(item, installed);
		[fit.label, fit.short, ...fit.lines.map(line => line[1])].forEach(whole);
	});
	REASONS.slice(0, 5).forEach(([technical]) => whole(core(env).plain(technical)));
	const ui = tools(env);
	const all = () => [...labels(ui.box), ...[...ui.box.querySelectorAll(".fyh-text,.fyh-maker,.fyh-pages>span")].map(e => e.textContent)];
	ui.show([ui.top(() => {}, ""), ui.pager(1, 3, () => {})]);
	all().forEach(whole);
	ui.problem("", "[why]".repeat(60), () => {}, () => {});
	all().forEach(whole);
	assert.equal(all().length, 6);
	ui.working("", { name: "Lamp" }, 0, "[line]", () => {});
	all().forEach(whole);
	await env.press("Store");
	const tabs = [...env.box().querySelectorAll(".fyh-tab")].map(e => e.getAttribute("aria-label"));
	assert.deepEqual(tabs, ["[Plugins]", "[Store]", "[Settings]"]);
});

test("if the list itself did not load, the window can still be used, and Framey updated", async t => {
	const env = await open(t, {}, { without: ["fy-strings-en.js", "fy-words-home.js", "fy-home-store.js"] });
	assert.deepEqual(labels(env.box()).slice(0, 4), ["Plugins", "Store", "Settings", "Close"]);
	await env.press("Store");
	assert.match(env.said(), /This page did not load/);
	assert.ok(env.find("Try again") && env.find("Report"));
	assert.equal(core(env).fit({}, false).short, "Not checked");
	/* What stands in the gaps is the news itself, so it is said too. */
	tools(env).tell("Lamp was not added", "The disk is full");
	assert.match(env.document.body.textContent, /Lamp was not added, The disk is full/);
	assert.equal(core(env).word("h.by", { maker: "Ada" }), "By: Ada");
	/* A plugin that asks for a text it does not have still gets the key back, as the guide says. */
	assert.equal(env.window.Framey.i18n.t("core", "h.try_again"), "h.try_again");
});

/* The pages whose texts all have a beginning of their own in the list. */
const OWN = "[hfn]|h[pstiovd]|pk";
test("every text of these pages is in the one list, and none is left over", () => {
	const key = '"((?:' + OWN + ')\\.[a-z0-9_]+)"';
	const used = new Set(FILES.flatMap(file => [...read(file).matchAll(new RegExp(key, "g"))].map(m => m[1])));
	const known = [...LIST().matchAll(new RegExp("^\\t\\t" + key + ":", "gm"))].map(m =>
		m[1].replace(/_(one|other)$/, ""),
	);
	assert.deepEqual([...used].sort(), [...new Set(known)].sort());
});
