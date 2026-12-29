"use strict";
/* Where the person turns off the messages a plugin shows in Steam while Framey is closed. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { plugin, prefs, open } = require("./home-fixture");
const { boot } = require("./window-fixture");

const toChoices = async env => {
	await env.press(/^Night Clock/);
	await env.press("More for Night Clock");
};
const plain = value => JSON.parse(JSON.stringify(value));

test("a plugin that never sent one keeps its four choices", async t => {
	const env = await open(t);
	await toChoices(env);
	assert.equal(env.find(/^Messages in Steam/), undefined);
	assert.equal(env.find(/messages in Steam/, "switch"), undefined);
});

test("once it has sent one, its messages can be turned off and on again", async t => {
	const state = quiet => ({ order: ["clock"], hidden: [], quiet, prefs });
	const env = await open(t, {
		list: [plugin("clock", "Night Clock", { messages: true })],
		mod_quiet: arg => state(arg.quiet ? [arg.id] : []),
	});
	await toChoices(env);
	const shown = () => env.find("Night Clock, messages in Steam", "switch").getAttribute("aria-checked");
	assert.equal(shown(), "true");
	await env.press("Night Clock, messages in Steam", "switch");
	assert.deepEqual(plain(env.sent("mod_quiet").at(-1).arg), { id: "clock", quiet: true });
	assert.equal(shown(), "false");
	assert.match(env.said(), /Off for this plugin/);
	await env.press(/^Messages in Steam/);
	assert.deepEqual(plain(env.sent("mod_quiet").at(-1).arg), { id: "clock", quiet: false });
	assert.equal(shown(), "true");
});

test("one that is off can still be turned on after a restart, and a failure says so", async t => {
	const env = await open(t, {
		state_get: { order: ["clock"], hidden: [], quiet: ["clock"], prefs },
		mod_quiet: { error: "could not save state: the made-up disk is full" },
	});
	await toChoices(env);
	await env.press("Night Clock, messages in Steam", "switch");
	assert.match(env.said(), /disk is full/);
});

test("Plugin tools always have the switch", async () => {
	const c = boot({
		list: [plugin("clock", "Night Clock")],
		store: [],
		state_get: { order: ["clock"], sort: "custom", hidden: [], frozen: {}, quiet: ["clock"] },
		status: {},
		maint_prefs: {},
		maint_get: { records: {} },
		mod_quiet: { order: ["clock"], sort: "custom", hidden: [], frozen: {}, quiet: [] },
	});
	await c.open("#modules");
	await c.click("Night Clock");
	await c.click("More options");
	const control = await c.find("Messages in Steam, Night Clock");
	assert.equal(control.getAttribute("aria-checked"), "false");
	await c.click("Messages in Steam, Night Clock");
	assert.deepEqual(plain(c.sent("mod_quiet")[0].arg), { id: "clock", quiet: false });
	assert.equal((await c.find("Messages in Steam, Night Clock")).getAttribute("aria-checked"), "true");
	c.close();
});
