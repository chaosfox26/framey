"use strict";
/* What a plugin's card says after Restart, Start, Turn on and an update, while its page is still on its way.
   The service says for each plugin whether its page is "loaded", "coming" or was "never" loaded, and sends the news
   "page" when a page has run or failed: tests/test_fy_page_state.py. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { kept, open, plugin, settle } = require("./home-fixture");

const LAMP = "Desk Lamp";
const PLUGIN_TOOLS = ["fy-strings-en.js", "fy-page-kit.js", "fy-page-results.js", "fy-versions.js", "fy-upstream.js", "fy-plugin-actions.js", "fy-modules.js"];
/* A window with one plugin. `now` is what the service says about it, and can be changed at any time. */
const start = async (t, { page = "loaded", there = true, answers = {}, ...more } = {}) => {
	const now = plugin("lamp", LAMP, { page });
	const env = await open(
		t,
		{ list: () => [{ ...now }], reload_one: () => ((now.page = "coming"), env.gone(), { ok: true }), ...answers },
		more,
	);
	env.now = now;
	env.gone = () => env.window.__S.K.dispose("lamp");
	/* The page has run: with a page of its own, or without. */
	env.ran = async ({ fail = null, registers = true } = {}) => {
		if (registers) env.plugin("lamp", { name: LAMP });
		Object.assign(now, { page: "loaded", fail });
		env.event("_core", "page", { id: "lamp", fail });
		await settle();
	};
	env.main = () => env.box().querySelector(".fyh-go")?.textContent;
	if (there) env.plugin("lamp", { name: LAMP });
	return env;
};
const toCard = async env => {
	env.window.__S.K.homePlugin = "lamp";
	env.window.Framey.open("#home");
	await settle();
	/* The dots lead to its list, and Back from there to its card. */
	if (env.find(/^Restart/)) await env.press("Back");
	if (!env.find("More for " + LAMP)) await env.press(new RegExp("^" + LAMP));
};
const restart = async env => {
	await toCard(env);
	await env.press("More for " + LAMP);
	await env.press(/^Restart/);
};

test("after Restart the card waits for the page, and then offers to open it", async t => {
	const env = await start(t);
	await restart(env);
	assert.match(env.said(), /Starting…/);
	assert.doesNotMatch(env.said(), /Needs starting|Not started yet|Restarted/, "nothing is said that is not true yet");
	assert.equal(env.find("Start"), undefined);
	await env.ran();
	assert.match(env.said(), /Restarted/);
	assert.match(env.said(), /Version 1\.0\.0/);
	assert.match(env.said(), /Running on this headset/);
	assert.equal(env.main(), "Open");
});

test("a page that comes while the card is still being fetched is not missed", async t => {
	const env = await start(t);
	let answer;
	await toCard(env);
	await env.press("More for " + LAMP);
	env.replies.status = () => new Promise(resolve => (answer = () => resolve({ settings_state: "ok" })));
	await env.press(/^Restart/);
	await env.ran();
	answer();
	await settle();
	assert.match(env.said(), /Restarted/);
	assert.equal(env.main(), "Open");
});

test("a page that breaks says so on the card", async t => {
	const env = await start(t);
	await restart(env);
	await env.ran({ registers: false, fail: { what: "load", msg: "made-up fault" } });
	assert.match(env.said(), /Stopped working/);
	assert.match(env.said(), /It stopped right away/);
	assert.doesNotMatch(env.said(), /Restarted/);
	assert.equal(env.main(), "Try again");
});

test("Start ends on Open, or says that there is no page, once that is known", async t => {
	for (const registers of [true, false]) {
		const env = await start(t, { page: "never", there: false });
		await toCard(env);
		assert.equal(env.main(), "Start");
		await env.press("Start");
		assert.match(env.said(), /Starting…/);
		assert.doesNotMatch(env.said(), /no page to open/);
		await env.ran({ registers });
		if (registers) assert.equal(env.main(), "Open");
		else assert.match(env.said(), /Started\. It has no page to open\./);
		assert.equal(/no page to open/.test(env.said()), !registers);
		assert.equal(env.find("Start"), undefined);
		await env.press("Back");
		assert.doesNotMatch(env.said(), /Needs starting|Starting…/);
	}
});

test("a page that registers later than its script ran still brings Open", async t => {
	const env = await start(t);
	await restart(env);
	await env.ran({ registers: false });
	assert.notEqual(env.main(), "Open");
	env.plugin("lamp", { name: LAMP });
	await settle();
	assert.equal(env.main(), "Open");
	assert.match(env.said(), /Restarted/);
});

test("the list says Starting, and then the version", async t => {
	const env = await start(t, { page: "coming", there: false });
	assert.match(env.said(), /Desk LampStarting…/);
	await env.ran();
	assert.match(env.said(), /Desk LampVersion 1\.0\.0/);
});

test("the news changes nothing on another screen, and coming back shows what is true", async t => {
	const env = await start(t);
	await restart(env);
	await env.press("More for " + LAMP);
	const before = env.said();
	await env.ran();
	assert.equal(env.said(), before);
	await env.press("Back");
	assert.equal(env.main(), "Open");
	assert.doesNotMatch(env.said(), /Starting…/);
});

test("while the service works on something else, the news does not give its buttons back", async t => {
	const env = await start(t);
	await restart(env);
	env.replies.disable = null;
	await env.press("Turn off");
	await env.ran();
	assert.equal(env.box().getAttribute("aria-busy"), "true");
	assert.match(env.said(), /Starting…/);
});

test("the next window says the same: a plugin that ran without a page is not offered Start", async t => {
	const env = await start(t, { page: "never", there: false });
	await toCard(env);
	await env.press("Start");
	const next = await start(t, { there: false, memory: kept(env), session: { fyHomeNews: env.window.sessionStorage.getItem("fyHomeNews") } });
	assert.match(next.said(), /Started\. It has no page to open\./);
	assert.equal(next.find("Start"), undefined);
});

test("an update ends on what is true too", async t => {
	const env = await start(t, { answers: { update: () => ((env.now.page = "coming"), { ok: "lamp" }) } });
	await toCard(env);
	await env.press("More for " + LAMP);
	await env.press(/^Update/);
	assert.match(env.said(), /Starting…/);
	env.gone();
	await env.ran();
	assert.match(env.said(), /Updated/);
	assert.equal(env.main(), "Open");
});

/* A plugin made for 1.0 brings the whole window anew. That window used to open on the old page "Last update result". */
test("this window told the result itself, so the next one comes back to the card", async t => {
	const env = await start(t, { more: PLUGIN_TOOLS });
	const told = () =>
		env.event("_core", "update_result", { id: "lamp", ok: 1, failed: 0, results: [{ id: "lamp", state: "ok" }] });
	const stored = () => env.window.sessionStorage.getItem("fyRes");
	await toCard(env);
	told();
	assert.equal(stored(), null);
	/* The reason of a failure fills a screen of its own, and that screen does not come back with the next window. */
	const failed = { id: "sun", name: "Sun Dial", state: "failed", error: "made-up: the download stopped" };
	env.event("_core", "update_result", { ok: 1, failed: 1, results: [{ id: "lamp", state: "ok" }, failed] });
	assert.match(stored(), /Sun Dial.*the download stopped/);
	env.window.sessionStorage.removeItem("fyRes");
	env.window.Framey.toggle();
	told();
	assert.ok(stored(), "with the window closed the result is still kept for later");
});
