"use strict";
/* What stands on a plugin's options page, and in which order: three rows, then buttons with a word each. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { open, plugin, prefs } = require("./home-fixture");

const AT_HOME = { home: { lamp: { label: "your lamp" } } };
const optionsOf = async (t, clock = {}, answers = {}) => {
	const env = await open(t, { list: [plugin("clock", "Night Clock", clock)], ...answers });
	await env.press(/^Night Clock/);
	await env.press("More for Night Clock");
	return env;
};
const said = (env, where) => [...env.box().querySelectorAll(where)].map(e => e.textContent);
const FIRST = ["Update", "Restart", "More tools"];

for (const [what, clock, buttons] of [
	["nothing special", {}, []],
	["devices at home", AT_HOME, ["Devices at home"]],
	["messages in Steam", { messages: true }, ["Messages in Steam"]],
	["both", { ...AT_HOME, messages: true }, ["Devices at home", "Messages in Steam"]],
])
	test(`a plugin with ${what} has everything with its word, and Remove last`, async t => {
		const env = await optionsOf(t, clock);
		assert.deepEqual(said(env, ".fyh-row .fyh-name"), FIRST);
		assert.deepEqual(said(env, ".fyh-half"), ["Pin to the top", "Rename", "How did it go?", ...buttons, "Remove"]);
		assert.equal(env.box().querySelectorAll(".fyh-foot").length, 0);
		assert.equal(env.box().querySelectorAll(".fyh-go,.fyh-stop").length, 0, "no filled button");
		const plain = [...env.box().querySelectorAll('.fyh-half:not([role="switch"])')];
		assert.ok(plain.every(e => e.querySelector("svg")), "each has its picture");
		assert.equal(new Set(plain.map(e => e.querySelector("path").getAttribute("d"))).size, plain.length);
	});

test("while an older version is kept, More tools is still one press away", async t => {
	const env = await optionsOf(t, { held: true });
	assert.deepEqual(said(env, ".fyh-row .fyh-name"), ["Update", "Restart", "Go back a version"]);
	const opened = [];
	env.window.Framey.open = where => opened.push(where);
	await env.press("More tools");
	assert.deepEqual(opened, ["#modules"]);
});

test("the switch for messages shows what is on, and keeps the focus where it was", async t => {
	const state = quiet => ({ order: ["clock"], hidden: [], quiet, prefs });
	const env = await optionsOf(
		t,
		{ messages: true },
		{ mod_quiet: arg => state(arg.quiet ? [arg.id] : []), state_get: state([]) },
	);
	const control = () => env.find("Messages in Steam", "switch");
	assert.equal(control().getAttribute("aria-checked"), "true");
	control().focus();
	await env.press("Messages in Steam", "switch");
	assert.equal(control().getAttribute("aria-checked"), "false");
	assert.equal(env.document.activeElement, control());
});

test("the name at the top is only a name", async t => {
	const env = await optionsOf(t);
	assert.equal(env.box().querySelector(".fyh-title").textContent, "Night Clock");
	assert.equal(env.box().querySelectorAll(".fyh-top .fyh-b").length, 2, "Back and Close");
});
