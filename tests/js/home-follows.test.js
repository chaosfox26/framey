"use strict";
/* Somebody else turns a plugin on or off while a screen about plugins is open: the card in Steam, or its search. The
   service then sends the news "switched": tests/test_fy_window_follows.py. */
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { open, plugin, settle } = require("./home-fixture");

const start = async t => {
	const page = "loaded",
		all = [plugin("clock", "Night Clock", { page }), plugin("lamp", "Desk Lamp", { page, background: true })];
	const env = await open(t, { list: () => all.map(x => ({ ...x })) });
	env.plugin("clock", { name: "Night Clock" });
	env.plugin("lamp", { name: "Desk Lamp" });
	await settle();
	env.all = all;
	env.asked = () => env.calls.filter(c => c.method === "list").length;
	env.on = name => env.find(name, "switch").getAttribute("aria-checked");
	env.news = async () => {
		env.event("_core", "switched", {});
		await settle();
	};
	/* As the search does it. */
	env.turn = async (id, enabled) => {
		all.find(x => x.id === id).enabled = enabled;
		await env.news();
	};
	return env;
};

test("the open list shows at once that a plugin was turned off, and that it is on again", async t => {
	const env = await start(t);
	assert.equal(env.on("Desk Lamp"), "true");
	assert.match(env.said(), /Keeps running in the background/);
	await env.turn("lamp", false);
	assert.equal(env.on("Desk Lamp"), "false");
	assert.doesNotMatch(env.said(), /Keeps running in the background/);
	assert.equal(env.on("Night Clock"), "true");
	await env.turn("lamp", true);
	assert.equal(env.on("Desk Lamp"), "true");
	assert.match(env.said(), /Keeps running in the background/);
});

test("nothing is drawn again when nothing is new, and nobody asks by themselves", async t => {
	const env = await start(t);
	const row = env.find("Desk Lamp", "switch"),
		before = env.asked();
	await env.news();
	assert.equal(env.find("Desk Lamp", "switch"), row, "the same switch is still under the pointer");
	assert.equal(env.asked(), before + 1);
	env.clock.tick(60000);
	await settle();
	assert.equal(env.asked(), before + 1);
});

test("the plugin's own screen follows too, and does not go on saying what was done before", async t => {
	const env = await start(t);
	env.window.__S.K.homePlugin = "lamp";
	env.window.Framey.open("#home");
	await settle();
	await env.press("Back");
	assert.ok(env.find("Open"), env.said());
	await env.turn("lamp", false);
	env.replies.enable = () => ((env.all[1].enabled = true), { ok: true });
	await env.press("Turn on");
	assert.match(env.said(), /Turned on/);
	await env.turn("lamp", false);
	assert.ok(env.find("Turn on"), env.said());
	assert.doesNotMatch(env.said(), /Turned on/);
});

test("a plugin that was removed meanwhile leaves its own screen for the list", async t => {
	const env = await start(t);
	env.window.__S.K.homePlugin = "lamp";
	env.window.Framey.open("#home");
	await settle();
	await env.press("Back");
	env.all.splice(1, 1);
	await env.news();
	assert.match(env.said(), /no longer installed/);
	assert.ok(env.find("Night Clock", "switch"));
	assert.equal(env.find("Desk Lamp", "switch"), undefined);
});

test("news that comes while the list is being fetched, or behind another screen, is not lost", async t => {
	let answer = null;
	const env = await start(t);
	const { status } = env.replies;
	env.replies.status = () => new Promise(resolve => (answer = () => resolve(status)));
	env.window.Framey.open("#home");
	await settle();
	await env.turn("lamp", false);
	env.replies.status = status;
	answer();
	await settle();
	assert.equal(env.on("Desk Lamp"), "false");
	/* The dots of the lamp, and back to its card. */
	env.window.__S.K.homePlugin = "lamp";
	env.window.Framey.open("#home");
	await settle();
	await env.turn("lamp", true);
	await env.press("Back");
	await settle();
	assert.ok(env.find("Open"), env.said());
});

test("the focus of a controller stays on the plugin whose line now says something else", async t => {
	const env = await start(t);
	const line = () =>
		[...env.window.document.querySelectorAll(".fyh-open")].find(e => /^Desk Lamp/.test(e.getAttribute("aria-label")));
	line().focus();
	const before = line().getAttribute("aria-label");
	await env.turn("lamp", false);
	assert.notEqual(line().getAttribute("aria-label"), before);
	assert.equal(env.window.document.activeElement, line(), "a press now opens the same plugin as before");
});

test("whoever is on the page of one that is turned off comes to the list, not to another plugin's page", async t => {
	const env = await start(t),
		{ Framey, __S } = env.window;
	Framey.open("lamp");
	await settle();
	assert.equal(__S.K.tab(), "lamp");
	env.all[1].enabled = false;
	__S.K.dispose("lamp");
	const surface = fs.readFileSync(path.join(__dirname, "../../fy_surface.py"), "utf8");
	env.window.eval(/open_now == pid:.*\n.*"(window\.Framey&&.*)"\)/.exec(surface)[1]);
	await settle();
	assert.equal(__S.K.tab(), "#home");
	assert.equal(env.on("Desk Lamp"), "false");
});

test("a closed window asks for nothing, and shows what is so when it opens", async t => {
	const env = await start(t);
	env.window.Framey.toggle();
	await settle();
	const before = env.asked();
	await env.turn("lamp", false);
	assert.equal(env.asked(), before);
	env.window.Framey.open("#home");
	await settle();
	assert.equal(env.on("Desk Lamp"), "false");
});

test("a list that cannot be fetched leaves the screen as it is", async t => {
	const env = await start(t);
	env.replies.list = { error: "made up" };
	await env.news();
	assert.equal(env.on("Desk Lamp"), "true");
});
