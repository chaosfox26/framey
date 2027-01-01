"use strict";
/* What stands on a plugin's options page, and in which order: two or three rows, then buttons with a word each. */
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
const FIRST = ["Update", "Put it back clean"];
/* One from a file cannot be fetched again. */
const BY_FILE = { nosource: "it came from a file" };

for (const [what, clock, buttons] of [
	["nothing special", {}, []],
	["devices at home", AT_HOME, ["Devices at home"]],
	["messages in Steam", { messages: true }, ["Messages in Steam"]],
	["both", { ...AT_HOME, messages: true }, ["Devices at home", "Messages in Steam"]],
])
	test(`a plugin with ${what} has everything with its word, and Remove last`, async t => {
		const env = await optionsOf(t, clock);
		assert.deepEqual(said(env, ".fyh-row .fyh-name"), FIRST);
		const halves = ["Restart", "Versions", "Pin to the top", "Rename", "How did it go?", ...buttons, "Remove"];
		assert.deepEqual(said(env, ".fyh-half"), halves);
		assert.ok(halves.indexOf("Remove") > 4, "far from Put it back clean");
		assert.equal(env.box().querySelectorAll(".fyh-foot").length, 0);
		assert.equal(env.box().querySelectorAll(".fyh-go,.fyh-stop").length, 0, "no filled button");
		const plain = [...env.box().querySelectorAll('.fyh-half:not([role="switch"])')];
		assert.ok(plain.every(e => e.querySelector("svg")), "each has its picture");
		assert.equal(new Set(plain.map(e => e.querySelector("path").getAttribute("d"))).size, plain.length);
	});

test("More tools is one press away, also while an older version is kept", async t => {
	const env = await optionsOf(t, { held: true });
	assert.deepEqual(said(env, ".fyh-row .fyh-name"), FIRST);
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
	assert.equal(env.box().querySelectorAll(".fyh-top .fyh-b").length, 3, "Back, More tools and Close");
});

test("a plugin from a file, and one that a list updates", async t => {
	const env = await optionsOf(t, BY_FILE);
	assert.deepEqual(said(env, ".fyh-row .fyh-name"), ["Update", "Restart", "Versions"]);
	assert.deepEqual(said(env, ".fyh-half"), ["Pin to the top", "Rename", "How did it go?", "Remove"]);
});

/* As it was before there was a page of versions: rollback asks the helper about the part that lies in the system. */
for (const [what, more] of [
	["Fan Control", { id: "fan", name: "Fan Control" }],
	["a link", { id: "mine", name: "My Lamp" }],
])
	test(`${what} goes back the old way, and offers nothing that would do half of it`, async t => {
		const mine = { ...plugin(more.id, more.name, { held: true, own_way: true, version: "2.0.0" }) };
		const env = await open(t, {
			list: [mine],
			rollback: { ok: true },
			state_get: { order: [], hidden: [], frozen: { [more.id]: { at: 1 } }, prefs },
		});
		await env.press(new RegExp("^" + more.name));
		assert.equal(env.find("Go back"), undefined);
		assert.equal(env.find("Let it update"), undefined);
		assert.doesNotMatch(env.said(), /stays at version/);
		await env.press("More for " + more.name);
		assert.deepEqual(said(env, ".fyh-row .fyh-name"), ["Update", "Restart", "Go back a version"]);
		assert.deepEqual(said(env, ".fyh-half"), ["Pin to the top", "Rename", "How did it go?", "Remove"]);
		assert.ok(env.find("More tools"));
		await env.press(/^Go back a version/);
		assert.match(env.said(), /This puts back the version you had before the last update/);
		assert.equal(env.sent("rollback").length, 0);
		await env.press("Go back");
		assert.deepEqual(env.sent("rollback").map(c => c.arg), [more.id]);
		assert.equal(env.sent("versions_back").length + env.sent("versions_list").length, 0);
		assert.match(env.said(), /The older version is back/);
	});

test("without a copy from before, such a plugin has More tools in that place", async t => {
	const env = await optionsOf(t, { own_way: true });
	assert.deepEqual(said(env, ".fyh-row .fyh-name"), ["Update", "Restart", "More tools"]);
	const opened = [];
	env.window.Framey.open = where => opened.push(where);
	await env.press(/^More tools/);
	assert.deepEqual(opened, ["#modules"]);
});
