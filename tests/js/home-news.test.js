"use strict";
/* The daily look for updates in the window: its switch, and the news about what was found. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { installRain, kept, open, plugin, prefs, settle } = require("./home-fixture");
const { makeDom, TOK } = require("./harness");

const LANDING = { memory: { fyHome: JSON.stringify({ tab: "plugins", added: "clock", at: Date.now() }) } };
const NONE = { n: 0, loader: false, plugins: [], store: [] };
const sent = (env, method) => env.calls.filter(x => x.method === method).map(x => x.arg);

test("after a plugin was added it is ready at once, without a question about updates", async t => {
	const env = await open(t, {}, LANDING);
	assert.match(env.said(), /Ready to use/);
	assert.ok(env.find("Open") || env.find("Start"));
	const have = [];
	const install = () => have.push(plugin("rain", "Rain Window")) && { ok: "rain" };
	const rain = await installRain(t, install, { list: () => have });
	assert.match(rain.said(), /Rain Window is ready/);
	const next = await open(t, { list: have }, { memory: kept(rain) });
	assert.match(next.said(), /Rain Window/);
	for (const one of [env, rain, next]) {
		assert.doesNotMatch(one.said(), /Look for updates\?/);
		assert.deepEqual(sent(one, "prefs_set"), []);
	}
});

test("beside the switch stands whom Framey asks, and the switch turns it off", async t => {
	const now = { autocheck: true, notify_loader: true, notify_plugins: true };
	const env = await open(t, { state_get: () => ({ order: [], hidden: [], prefs: { ...now } }), prefs_set: arg => ({ prefs: Object.assign(now, arg) }) });
	await env.press("Settings");
	await env.press(/^Updates, /);
	assert.match(env.said(), /Asks GitHub\. No data about you/);
	await env.press("Check every day", "switch");
	assert.deepEqual(sent(env, "prefs_set"), [{ autocheck: false }]);
	assert.match(env.said(), /Needs the daily check/);
});

test("the plugin list shows what the daily look found, without another look", async t => {
	const list = [plugin("clock", "Night Clock", { has_page: false })];
	const env = await open(t, { list, update_news: { ...NONE, n: 1, plugins: ["clock"] } });
	assert.match(env.said(), /Update ready/);
	assert.ok(env.find("Update 1"));
	assert.equal(sent(env, "check").length, 0);
});

test("Settings shows how many are ready", async t => {
	const state_get = { order: [], hidden: [], prefs: { autocheck: true, notify_loader: true, notify_plugins: true } };
	const env = await open(t, { state_get, update_news: { ...NONE, n: 2, loader: true, plugins: ["clock"] } });
	await env.press("Settings");
	assert.match(env.said(), /2 updates ready/);
	await env.press(/^Updates, /);
	assert.match(env.said(), /One is ready/);
	assert.match(env.said(), /1 ready, under Plugins/);
	const quiet = await open(t, { update_news: NONE });
	await quiet.press("Settings");
	assert.doesNotMatch(quiet.said(), /updates? ready/);
});

test("Framey's tile above the bar has a dot while something is ready", async t => {
	const env = makeDom({
		loadFiles: ["fy-api.js", "fy-strings-en.js", "fy-news.js", "fy-pages.js"],
		before(window) {
			window.FY_RUNTIME = { panel_layout: "compact", panel_navigation: "launcher", trusted_input: "off" };
			window.matchMedia = () => ({ matches: false });
		},
	});
	t.after(() => env.window.close());
	env.window.Framey.pages.home = { render() {} };
	env.window.Framey._k(TOK).openLauncher();
	const asked = env.sent("update_news");
	assert.equal(asked.length, 1);
	const tile = () => env.document.querySelector('[data-fy-launch="#home"]');
	assert.equal(tile().querySelector(".fy-news-dot"), null);
	env.answer(asked[0], { ...NONE, n: 2 });
	await settle();
	assert.ok(tile().querySelector(".fy-news-dot"));
	assert.equal(tile().getAttribute("aria-label"), "Framey, 2 updates");
});

test("Framey's message about plugins opens the plugin list of this window", async t => {
	const env = await open(t, {});
	await env.press("Settings");
	env.window.Framey.notify({ title: "Plugin updates available (1)", actions: [{ id: "open:modules", label: "Open Plugins" }] });
	await settle();
	[...env.document.querySelectorAll("button")].find(e => e.textContent === "Open Plugins").click();
	await settle();
	assert.equal(env.find("Plugins").getAttribute("aria-selected"), "true");
});
