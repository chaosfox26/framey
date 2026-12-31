"use strict";
/* The Decky Store starts with what fits this headset: what works first, then whatever waits for Framey, each with its
   reason. Only what the Frame cannot do, and what Framey cannot bring in at all, is left out, counted, and one press away. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { ROOT } = require("./harness");
const { boot, entry, run } = require("./catalog-window-fixture.cjs");

const known = fs.readFileSync(path.join(ROOT, "decky_runtime/frontend/known.js"), "utf8");
const hashOf = name => known.match(new RegExp("^([0-9a-f]{12}) \\S+ " + name + "(?: \\||$)", "m"))[1].padEnd(64, "0");
const tests = [];
const t = (name, check) => tests.push([name, check]);

const plugin = (id, name, hash, more = {}) =>
	entry(id, {
		name,
		format: "decky",
		read_only: true,
		hash,
		versions: [{ name: "1", identity: "v-" + id, hash }],
		...more,
	});
const GOOD = plugin("good", "Volume Mixer", hashOf("Volume Mixer")),
	LATER = plugin("later", "Wine Cellar", hashOf("Wine Cellar")),
	WAITS = plugin("waits", "Steamback", hashOf("Steamback")),
	RIGHTS = plugin("rights", "SSH Switch", hashOf("SSH Switch")),
	TRIED = plugin("tried", "Simple Timer", hashOf("Simple Timer")),
	NEVER = plugin("never", "Fantastic", hashOf("Fantastic")),
	NEW = plugin("new", "Night Lamp", "a".repeat(64));
const show = async (rows, { extra = {}, all, runtime = true, layout, assess, listed = row => row } = {}) => {
	const c = boot(
		true,
		{
			catalog_list: arg => {
				const found = rows.filter(each => !arg.query || each.name.toLowerCase().includes(arg.query.toLowerCase()));
				const page = found.slice(arg.offset, arg.offset + arg.limit).map(listed);
				return { rows: page, total: found.length, offset: arg.offset, origin: arg.refresh ? "downloaded" : "cache", ...extra };
			},
			catalog_details: arg => ({ entry: rows.find(each => each.id === arg.id), origin: "downloaded" }),
			catalog_assess: arg => {
				const { id, hash, versions } = rows.find(each => each.id === arg.id);
				return { id, format: "decky", read_only: true, version: versions[0].name, hash, assessment: assess };
			},
		},
		{},
		undefined,
		layout,
	);
	c.w.FRAMEY_DECKY_HELD = {};
	c.w.FY_RUNTIME.decky_compat = { profile: 1, import: runtime };
	if (all) c.w.sessionStorage.fyDeckyShows = "all";
	await c.open();
	return c;
};
const names = c => [...c.box.querySelectorAll("[data-catalog-result]")].map(e => e.getAttribute("aria-label").slice(9));

t("what will hardly work is left out at first, and one press shows it", async () => {
	const c = await show([LATER, GOOD, NEVER, NEW]);
	assert.deepEqual(names(c), ["Volume Mixer", "Night Lamp"]);
	assert.match(c.text(), /2 hidden/);
	assert.match(c.text(), /Not checked/, "a plugin nobody has read says so, and stays");
	assert.doesNotMatch(c.text(), /works here/i);
	assert.equal(c.filled(), 0, "nothing on the list asks to be pressed");
	await c.click("Show 2 hidden plugins");
	assert.deepEqual(names(c), ["Volume Mixer", "Night Lamp", "Wine Cellar", "Fantastic"]);
	assert.doesNotMatch(c.text(), /hidden/);
});

t("no merely similar plugin takes the place of the one that was typed and is hidden", async () => {
	const similar = await show([NEVER, GOOD], { extra: { found: [1, 0, 1] } });
	assert.deepEqual(names(similar), []);
	assert.match(similar.text(), /1 hidden|1 plugin is hidden/);
	assert.doesNotMatch(similar.text(), /Did you mean/);
	const both = await show([NEVER, GOOD], { extra: { found: [2, 0, 0] } });
	assert.deepEqual(names(both), ["Volume Mixer"], "another exact one stays");
	const none = await show([NEVER, GOOD], { extra: { found: [0, 0, 2] } });
	assert.deepEqual(names(none), ["Volume Mixer"], "nothing exact was hidden, so the similar one may stand there");
});

t("what waits for Framey is on the list with its reason, and what works stands first", async () => {
	const c = await show([RIGHTS, TRIED, WAITS, NEW, GOOD]);
	assert.deepEqual(names(c), ["SSH Switch", "Volume Mixer", "Simple Timer", "Night Lamp"]);
	assert.doesNotMatch(c.text(), /hidden/);
	assert.match(c.find("Details: SSH Switch").textContent, /Should work/, "its switch gives it what it needs");
	await c.click("Details: SSH Switch");
	assert.match(c.text(), /It has a switch for administrator rights, off at first/);
	assert.ok(c.has("Install"));
	await c.click("Back");
	await c.click("Next page");
	assert.deepEqual(names(c), ["Steamback"]);
});

t("a search keeps what fits exactly in front, whatever works better", async () => {
	const found = { extra: { found: [1, 1, 1] }, all: true };
	assert.deepEqual(names(await show([NEVER, LATER, GOOD], found)), ["Fantastic", "Wine Cellar", "Volume Mixer"]);
	const only = { extra: { found: [0, 0, 3] }, all: true };
	assert.deepEqual(names(await show([NEVER, LATER, GOOD], only)), ["Volume Mixer", "Wine Cellar", "Fantastic"]);
});

t("another order the person chose is left as it is", async () => {
	const c = await show([WAITS, GOOD]);
	await c.click("Filters");
	await c.click("Sort");
	assert.match(c.text(), /What works first, then by name/);
	await c.click("Recently updated");
	await c.click("Back");
	assert.deepEqual(names(c), ["Steamback", "Volume Mixer"]);
});

t("exactly these are left out of Decky's list at first", () => {
	const ask = new Function("FRAMEY_DECKY_HELD", known + "\nreturn frameyDeckyExpected;")({ muradeck: "Example" });
	const all = [...known.matchAll(/^([0-9a-f]{12}) (\S+) ([^|\n]+?)(?: \|.*)?$/gm)];
	const cannot = needs => /^[a-z][14]?$/.test(needs) || /^\d*[18]\d*D?$/.test(needs);
	for (const [, hash, needs, name] of all) assert.equal(ask(hash, name).out === true, cannot(needs), name);
	assert.equal(all.length, 121);
	assert.equal(ask("f".repeat(12), "MuraDeck").out, true, "held back by name, in every version");
	assert.ok(!ask(hashOf("CSS Loader"), "CSS Loader").out, "it waits for a question that Framey learns to ask");
});
t("no plugin on the list names a program for PC chips as something Framey will solve", () => {
	const ask = new Function("FRAMEY_DECKY_HELD", known + "\nreturn frameyDeckyExpected;")({});
	const both = [];
	for (const [, hash, needs, name] of known.matchAll(/^([0-9a-f]{12}) (\S+) ([^|\n]+?)(?: \|.*)?$/gm)) {
		const { out, reasons } = ask(hash, name),
			chips = reasons.findIndex(reason => /\bPC\b/.test(reason));
		if (chips < 0) continue;
		assert.equal(out, true, name + " is left out at first");
		assert.equal(chips, 0, name + " says it before anything that Framey may learn");
		if (/^\d*4\d*$/.test(needs)) both.push(name);
	}
	assert.ok(both.length > 1, "some need administrator rights as well");
});

t("a program for PC chips that a check found is still known after Refresh", async () => {
	const c = await show([NEW], {
		assess: { not_executed: true, verified_sha256: true, has_frontend: true, architecture: "x86_64", root_required: false, flags: [] },
		listed: ({ versions, ...row }) => row,
	});
	assert.match(c.find("Details: Night Lamp").textContent, /Not checked/);
	await c.click("Details: Night Lamp");
	await c.look();
	await c.click("Back");
	assert.match(c.find("Details: Night Lamp").textContent, /Unlikely/);
	await c.click("Catalog details");
	await c.click("Refresh");
	assert.match(c.find("Details: Night Lamp").textContent, /Unlikely/);
	assert.doesNotMatch(c.find("Details: Night Lamp").textContent, /Not checked/);
});

t("the way back is under Filters, and the choice is kept while Framey's window loads again", async () => {
	const c = await show([LATER, GOOD], { all: true });
	assert.deepEqual(names(c), ["Volume Mixer", "Wine Cellar"]);
	await c.click("Filters");
	assert.match(c.text(), /ShowAll plugins/);
	await c.click("Show");
	assert.match(c.text(), /Leaves out what cannot work/);
	await c.click("What fits this headset");
	await c.click("Back");
	assert.deepEqual(names(c), ["Volume Mixer"]);
	await c.rebuild();
	assert.deepEqual(names(c), ["Volume Mixer"]);
	await c.click("Show 1 hidden plugin");
	await c.rebuild();
	assert.deepEqual(names(c), ["Volume Mixer", "Wine Cellar"]);
});

t("one that is on the headset is never hidden", async () => {
	const c = await show([{ ...LATER, installed: true, catalog_managed: true, installed_version: "1" }]);
	assert.deepEqual(names(c), ["Wine Cellar"]);
	assert.doesNotMatch(c.text(), /hidden/);
});

t("a search that finds only hidden ones says so and offers them", async () => {
	const c = await show([LATER, GOOD]);
	await c.search("wine");
	assert.match(c.text(), /1 plugin matches, but Framey does not expect it to work here\./);
	assert.doesNotMatch(c.text(), /Nothing matches/);
	assert.ok(!c.has("Reset filters"), "one way on beside Search is enough; this one is under Filters");
	await c.click("Show 1 hidden plugin");
	assert.deepEqual(names(c), ["Wine Cellar"]);
	await c.search("no such thing");
	assert.match(c.text(), /Nothing matches/);
});

t("the whole list is read, so every page is full and the count is right", async () => {
	const rows = Array.from({ length: 230 }, (_, i) =>
		plugin("p" + i, "Plugin " + String(i).padStart(3, "0"), i % 2 ? LATER.hash : i.toString(16).padStart(64, "0")),
	);
	const c = await show(rows);
	assert.deepEqual(names(c), ["Plugin 000", "Plugin 002", "Plugin 004", "Plugin 006"]);
	assert.match(c.text(), /115 hidden/);
	assert.match(c.text(), /1 of 29/);
	assert.deepEqual(
		c.sent("catalog_list").map(call => [call.arg.offset, call.arg.limit]),
		[[0, 100], [100, 100], [200, 100]],
	);
	for (let page = 1; page < 29; page++) await c.click("Next page");
	assert.deepEqual(names(c), ["Plugin 224", "Plugin 226", "Plugin 228"]);
	assert.equal(c.sent("catalog_list").length, 3, "turning the page asks for nothing");
});

t("only the first of several answers asks the server again", async () => {
	const rows = Array.from({ length: 130 }, (_, i) => plugin("p" + i, "Plugin " + i, i.toString(16).padStart(64, "0")));
	const c = await show(rows);
	await c.click("Catalog details");
	await c.click("Refresh");
	assert.deepEqual(c.sent("catalog_list").slice(-2).map(call => call.arg.refresh), [true, false]);
});

t("where nothing can be imported, nothing is hidden, and the old panel has no such filter", async () => {
	assert.deepEqual(names(await show([LATER, GOOD], { runtime: false })), ["Wine Cellar", "Volume Mixer"]);
	const old = await show([LATER, GOOD], { layout: "compact" });
	assert.ok(old.has("Details: Wine Cellar"));
	assert.doesNotMatch(old.text(), /hidden/);
});

run(tests);
