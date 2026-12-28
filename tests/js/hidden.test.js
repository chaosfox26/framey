"use strict";
/* A hidden page does no work: Framey's own pages stop, and a plugin is told when its page is off the screen. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { makeDom, readLoaderConstants } = require("./harness");

const FILES = readLoaderConstants(["PANEL_JS"]).PANEL_JS.slice(4);
const settle = async () => {
	for (let i = 0; i < 12; i++) await new Promise(resolve => setImmediate(resolve));
};
const REPLIES = {
	list: [{ id: "clock", name: "Night Clock", version: "1.0.0", enabled: true, compat: { state: "ok" } }],
	state_get: { order: [], hidden: [], prefs: {} },
	status: { settings_state: "ok" },
	catalog_list: { rows: [], origin: "network" },
};
const start = t => {
	const env = makeDom({
		loadFiles: FILES,
		before(window) {
			window.FY_RUNTIME = { version: "1.1.0", panel_navigation: "launcher", panel_layout: "window", trusted_input: "off" };
		},
	});
	t.after(() => env.window.close());
	env.onCall(raw => {
		const call = JSON.parse(raw);
		env.calls.push(call);
		if (call.id) setImmediate(() => env.answer(call, REPLIES[call.method] ?? {}));
	});
	env.FY = env.window.Framey;
	env.core = env.window.__S.K;
	env.content = env.document.querySelector('.fy-panel>[role="tabpanel"]');
	return env;
};

for (const route of ["#home", "#modules", "#settings:updates", "#settings:maintenance", "#settings:support", "#discover"])
	test("closed on " + route + ", Framey draws nothing, waits for nothing and asks nothing", async t => {
		const env = start(t);
		await settle();
		const timers = env.clock.pending();
		env.FY.open(route);
		await settle();
		assert.ok(env.content.querySelector("[data-fy]"), "the page was drawn");
		env.core.closePanel();
		await settle();
		assert.equal(env.content.childElementCount, 0, "the page is gone");
		assert.equal(env.clock.pending(), timers, "no timer is left");
		const calls = env.calls.length;
		env.event("_core", "update_result", { method: "update", id: "clock", ok: 1, failed: 0, results: [] });
		env.event("_core", "maint", { ids: ["clock"] });
		env.event("_core", "progress", { id: 1, plugin: "clock", index: 1, total: 2, label: "made up", state: "running" });
		env.event("_core", "panel_mode", { mode: "window", pending: false });
		env.clock.tick(3600000);
		await settle();
		assert.deepEqual(env.calls.slice(calls).map(call => call.method), []);
		assert.equal(env.content.childElementCount, 0);
		env.FY.open(route);
		await settle();
		assert.ok(env.content.querySelector("[data-fy]"), "opening it again draws it again");
	});

test("a plugin is told when its own page goes on and off the screen", async t => {
	const env = start(t);
	const seen = [];
	const api = env.plugin("clock", { name: "Night Clock" });
	env.plugin("lamp", { name: "Desk Lamp" });
	const stop = api.onShown(on => seen.push(on));
	assert.equal(api.shown, false);
	env.FY.open("lamp");
	assert.deepEqual(seen, [], "another plugin's page says nothing");
	env.FY.open("clock");
	assert.equal(api.shown, true);
	env.FY.open("lamp");
	env.FY.open("clock");
	env.core.closePanel();
	assert.deepEqual(seen, [true, false, true, false]);
	assert.equal(api.shown, false);
	const more = api.pages.register({ id: "alarms", title: "Alarms", render() {} });
	more.open();
	assert.equal(api.shown, true, "its extra pages count too");
	env.core.closePanel();
	stop();
	env.FY.open("clock");
	assert.deepEqual(seen, [true, false, true, false, true, false]);
});

test("a plugin's own page is kept while Framey is closed, and its timers are its own choice", async t => {
	const env = start(t);
	let ticks = 0;
	const api = env.window.__bindFramey("clock", "tok-clock-0000", { name: "Night Clock" }).register({
		render: box => (box.textContent = "The clock's own page"),
	});
	api.timeout(() => ticks++, 1000);
	env.FY.open("clock");
	env.core.closePanel();
	assert.match(env.content.textContent, /own page/);
	env.clock.tick(2000);
	assert.equal(ticks, 1, "a plugin that must work in the background still does");
});
