"use strict";
/* Update notices in the window: the question that comes once, and the news about what was found. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { installRain, kept, open, plugin, prefs, settle } = require("./home-fixture");
const { makeDom, TOK } = require("./harness");

const LANDING = { memory: { fyHome: JSON.stringify({ tab: "plugins", added: "clock", at: Date.now() }) } };
const NONE = { n: 0, loader: false, plugins: [], store: [] };
const sent = (env, method) => env.calls.filter(x => x.method === method).map(x => x.arg);

test("after a plugin was added the question comes, and Yes turns on the daily look and its news", async t => {
	const env = await open(t, { update_ask: { ask: true }, prefs_set: { prefs: { ...prefs, autocheck: true } } }, LANDING);
	assert.match(env.said(), /Night Clock is ready/);
	assert.match(env.said(), /never installs/);
	await env.press("Yes, look");
	assert.deepEqual(sent(env, "prefs_set"), [{ autocheck: true, notify_loader: true, notify_plugins: true }]);
	assert.match(env.said(), /Ready to use/);
	assert.ok(env.find("Open") || env.find("Start"));
});

test("Not now changes nothing and leads to the plugin", async t => {
	const env = await open(t, { update_ask: { ask: true } }, LANDING);
	await env.press("Not now");
	assert.deepEqual(sent(env, "prefs_set"), []);
	assert.match(env.said(), /Ready to use/);
});

/* The service answers an install first, and loads the window again right after that. */
test("an install in an open window brings the question, and it outlives the new window", async t => {
	const rain = plugin("rain", "Rain Window");
	const answers = { update_ask: { ask: true } };
	const env = await installRain(t, { ok: "rain" }, answers);
	assert.match(env.said(), /Look for updates\?/);
	const next = await open(t, { ...answers, list: [rain] }, { memory: kept(env) });
	assert.match(next.said(), /Look for updates\?/);
	assert.deepEqual(sent(next, "update_ask"), [undefined]);
	await next.press("Not now");
	assert.deepEqual(sent(next, "update_ask"), [undefined, { answered: true }]);
	assert.match(next.said(), /Ready to use/);
	const after = await open(t, { ...answers, list: [rain], update_ask: { ask: false } }, { memory: kept(next) });
	assert.doesNotMatch(after.said(), /Look for updates/);
});

test("it is not asked again, and never while nothing was added", async t => {
	const env = await open(t, { update_ask: { ask: false } }, LANDING);
	assert.match(env.said(), /Ready to use/);
	const other = await open(t, { update_ask: { ask: true } });
	assert.equal(sent(other, "update_ask").length, 0);
});

test("a plugin that did not go in brings no question", async t => {
	const env = await open(t, { list: [], update_ask: { ask: true }, catalog_job: { job: null } }, LANDING);
	assert.equal(sent(env, "update_ask").length, 0);
});

test("without this part, or without its service, the plugin is shown as before", async t => {
	const env = await open(t, {}, { ...LANDING, without: ["fy-news.js"] });
	assert.match(env.said(), /Ready to use/);
	const old = await open(t, { update_ask: { error: "unknown method" } }, LANDING);
	assert.match(old.said(), /Ready to use/);
});

test("an answer that was not kept says so and still leads on", async t => {
	const env = await open(t, { update_ask: { ask: true }, prefs_set: { error: "The disk is full" } }, LANDING);
	await env.press("Yes, look");
	assert.match(env.said(), /disk is full/);
});

test("the plugin list shows what the daily look found, without another look", async t => {
	const list = [plugin("clock", "Night Clock", { has_page: false })];
	const env = await open(t, { list, update_news: { ...NONE, n: 1, plugins: ["clock"] } });
	assert.match(env.said(), /Update ready/);
	assert.ok(env.find("Update 1"));
	assert.equal(sent(env, "check").length, 0);
});

test("an update that waits in the Store leads there", async t => {
	const row = { id: "clock", name: "Night Clock", version: "2.0.0", installed: true, update_available: true, eligible: true, compat: { state: "ok" } };
	const news = { ...NONE, n: 1, plugins: ["clock"], store: ["clock"] };
	const env = await open(t, { update_news: news, catalog_list: { rows: [row], origin: "network" } });
	await env.press("Update 1");
	assert.equal(sent(env, "batch_plan").length, 0);
	assert.match(env.said(), /Version 2\.0\.0/);
	assert.ok(env.find("Update"));
});

test("an update of a Decky plugin leads to its page in the Decky Store", async t => {
	const list = [plugin("decky-31", "Example", { has_page: false })];
	const news = { ...NONE, n: 1, plugins: ["decky-31"], decky: { "decky-31": "decky_testing" } };
	const env = await open(t, { list, update_news: news });
	const opened = [];
	env.window.Framey._k(TOK).openInDeckyStore = (id, source) => opened.push([id, source]);
	await env.press("Update 1");
	assert.deepEqual(opened, [["decky-31", "decky_testing"]]);
	assert.equal(sent(env, "batch_plan").length, 0);
	assert.equal(sent(env, "update").length, 0);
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
		loadFiles: ["fy-api.js", "fy-news.js", "fy-pages.js"],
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
