"use strict";
// The Framey window hides the bar with Previous and Next, so a page that lost its window look must not count on it:
// everything has to be on the page itself, which then scrolls, and the page has to say that a part is missing.
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { boot, FILES } = require("./window-fixture");
const REPLIES = {
	list: Array.from({ length: 10 }, (_, i) => ({ id: "p" + i, name: "Plugin " + i, version: "1.0", enabled: true })),
	store: [],
	state_get: { order: [], sort: "custom", hidden: [], frozen: {}, prefs: { channel: "stable" } },
	status: {},
	loader: { commit: "1234567", kept: true },
	autocheck_status: { enabled: false, last: 0 },
	maint_prefs: { "maint.window_days": 30 },
	maint_get: { records: {} },
	decky_runtime_status: { installed: true, enabled: true, version: "1.4.0", generation: 1, phase: "enabled", error: null },
	panel_status: { mode: "window", available: true, active: true, problems: [{ message: "Steam moved a menu" }] },
	check: { checked: {} },
};
const PAGES = {
	"#modules": ["Check for updates", "Update all", ...REPLIES.list.map(m => m.name)],
	"#settings:updates": ["Check for updates", "History", "Go back a version", "Keep this version"],
	"#settings:preferences": ["Check automatically", "Tell me about plugin updates"],
	"#settings:decky": ["Use Decky plugins"],
	"#settings:support": ["Report to Framey", "Reload plugins"],
};
const onPage = c => [...c.box().querySelectorAll('[role="button"],[role="switch"],[role="slider"],input')];
const names = c => onPage(c).map(e => e.getAttribute("aria-label") || e.textContent);
for (const [missing, routes] of [
	["fy-window-kit.js", Object.keys(PAGES)],
	["fy-settings-window.js", Object.keys(PAGES).filter(route => route !== "#modules")],
])
	for (const route of routes)
		test("without " + missing + " everything on " + route + " can still be reached, and the page says so", async t => {
			const c = boot(REPLIES, FILES, [missing]);
			t.after(() => c.close());
			await c.open(route);
			for (const name of PAGES[route])
				assert.ok(
					names(c).includes(name) || c.box().textContent.includes(name),
					name + " is not among: " + names(c).join(" | "),
				);
			assert.match(c.text(), /part of this page did not load/i);
			assert.notEqual(c.box().style.overflow, "hidden", "the page scrolls");
		});
test("the status page opens and comes back without the window look", async t => {
	const c = boot(REPLIES, FILES, ["fy-window-kit.js"]);
	t.after(() => c.close());
	await c.open("#settings:support");
	const press = async name => {
		const e = onPage(c).find(x => x.textContent === name);
		assert.ok(e, name + " is not among: " + names(c).join(" | "));
		e.click();
		await new Promise(done => setTimeout(done, 20));
	};
	await press("Panel status");
	assert.match(c.text(), /Steam moved a menu/);
	assert.ok(names(c).includes("Retry"));
	assert.notEqual(c.box().style.overflow, "hidden");
	await press("Back");
	assert.ok(names(c).includes("Reload plugins"));
});
