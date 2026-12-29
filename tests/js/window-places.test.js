"use strict";
// Two screens may carry one title. Each still has a place of its own, and Back finds the page it was left on.
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { boot, settle } = require("./window-fixture");
const many = (count, over = {}) =>
	Array.from({ length: count }, (_, i) => ({ id: "p" + i, name: "Plugin " + i, version: "1.0", enabled: true, ...over }));
const openTools = async (t, over = {}) => {
	const w = boot({
		list: many(40),
		store: [],
		state_get: { order: [], sort: "custom", hidden: [], frozen: {} },
		status: {},
		maint_prefs: {},
		maint_get: { records: {} },
		...over,
	});
	t.after(() => w.close());
	await w.open("#modules");
	w.place = () => /(\d+) of (\d+)/.exec(w.box().querySelector(".fyp-foot").textContent)?.[1] || "1";
	return w;
};
test("More opens on its first page under its own name, and Back returns to the page of the list", async t => {
	/* A plugin in the local folder adds a row to More, which then needs a second page. */
	const w = await openTools(t, { store: [{ id: "extra", name: "Extra", version: "1.0" }] });
	await w.find("Plugin 17");
	assert.equal(w.place(), "4");
	await w.click("More");
	assert.equal(w.place(), "1");
	assert.notEqual(w.title(), "Plugin tools");
	await w.click("Next page");
	await w.click("Back");
	assert.equal(w.title(), "Plugin tools");
	assert.equal(w.place(), "4");
});
test("two plugins with one name, or one named like the list, do not share a place", async t => {
	const list = many(40);
	list[17].name = "Plugin tools";
	const w = await openTools(t, { list });
	await w.click("Plugin tools");
	assert.equal(w.place(), "1");
	await w.click("Back");
	assert.equal(w.place(), "4");
});
test("release notes open on their first page, and Back returns to the version", async t => {
	const w = await openTools(t, {
		ver_list: { versions: [{ tag: "v0.9.0", version: "0.9.0", eligible: true }] },
		notes: { notes: "Everything new. ".repeat(400) },
	});
	/* Texts get a height here, so that the notes need several pages. */
	Object.defineProperty(w.d.defaultView.HTMLElement.prototype, "offsetHeight", {
		configurable: true,
		get() {
			return this.matches(".fyp-text") ? Math.ceil(this.textContent.length / 50) * 30 : this.matches(".fyp-row") ? 84 : 0;
		},
	});
	await w.click("Plugin 1");
	await w.click("Versions");
	await w.click("0.9.0");
	await w.click("Release notes");
	assert.equal(w.place(), "1");
	await w.click("Next page");
	await w.click("Next page");
	assert.equal(w.place(), "3");
	await w.click("Back");
	await w.click("Release notes");
	assert.equal(w.place(), "1", "notes opened anew start at the beginning");
});
test("progress details have a place of their own", async t => {
	const seen = [];
	const w = await openTools(t, { batch_plan: { items: [] }, reload_one: { ok: true }, repair: () => new Promise(() => {}) });
	const real = w.K.setPageNavigation;
	w.K.setPageNavigation = value => (seen.push(value), real(value));
	await w.click("Plugin 1");
	await w.click("More options");
	await w.click("Repair");
	await w.click("Repair");
	for (let i = 0; i < 20; i++)
		w.env.event("_core", "progress", { job: "one", stage: "s" + i, label: "Step " + i, state: "running", index: i, total: 20 });
	Object.defineProperty(w.d.defaultView.HTMLElement.prototype, "offsetHeight", {
		configurable: true,
		get() {
			return this.matches(".fyp-text") ? 60 : this.matches(".fyp-row") ? 84 : 0;
		},
	});
	await w.click("Progress details");
	await w.click("Next page");
	assert.equal(w.place(), "2");
	await w.click("Back");
	await settle();
	await w.click("Progress details");
	assert.equal(w.place(), "1");
});

/* After a plugin is turned on or off, kept or removed, the service builds the whole window anew. */
const again = async (t, before, over, later = 0) => {
	const kept = { ...before.env.window.sessionStorage };
	before.close();
	const w = boot({ ...before.replies, ...over });
	t.after(() => w.close());
	for (const [key, value] of Object.entries(kept)) w.env.window.sessionStorage.setItem(key, value);
	const now = w.env.window.Date.now;
	w.env.window.Date.now = () => now() + later;
	await w.open("#modules");
	w.place = () => /(\d+) of (\d+)/.exec(w.box().querySelector(".fyp-foot").textContent)?.[1] || "1";
	return w;
};
/* A real press also gives the focus, which a scripted click does not. */
const press = async (w, name) => {
	(await w.find(name)).focus();
	await w.click(name);
};
test("turning a plugin off keeps you on its page of the list when the window is built anew", async t => {
	const first = await openTools(t, { disable: { ok: true } });
	await press(first, "Plugin 17 on or off");
	assert.equal(first.sent("disable").length, 1);
	const w = await again(t, first);
	assert.equal(w.place(), "4");
	assert.equal(w.d.activeElement, w.control("Plugin 17 on or off"));
	await w.click("Plugin 18");
	await w.click("Back");
	assert.equal(w.place(), "4");
});
test("a search and an open plugin survive it too, and a removed plugin leads back to the list", async t => {
	const first = await openTools(t, { disable: { ok: true }, uninstall: { ok: true } });
	await first.type("Search your plugins", "Plugin 1");
	await first.click("Plugin 17");
	await first.click("Turned on");
	const second = await again(t, first);
	assert.equal(second.title(), "Plugin 17");
	await second.click("Back");
	assert.ok(second.control("Plugin 17"), "the page of the results you left");
	await second.click("Previous page");
	assert.equal(second.control("Search your plugins").value, "Plugin 1");
	await second.click("Plugin 17");
	await second.click("Remove");
	await second.click("Remove");
	const third = await again(t, second, { list: many(40).filter(m => m.id !== "p17") });
	assert.equal(third.title(), "Plugin tools");
	await third.click("Previous page");
	assert.equal(third.control("Search your plugins").value, "Plugin 1");
});
test("opening the page later starts at the beginning", async t => {
	const first = await openTools(t, { disable: { ok: true } });
	await press(first, "Plugin 17 on or off");
	const w = await again(t, first, {}, 60000);
	assert.equal(w.place(), "1");
});
