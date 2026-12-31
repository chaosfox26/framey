"use strict";
/* Pinning a plugin: from its own menu in the window, and beside Hide in Plugin tools. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { open, kept, plugin, prefs } = require("./home-fixture");
const { boot, settle } = require("./window-fixture");

const many = Array.from({ length: 6 }, (_, i) => plugin("made" + i, "Made up " + i));
const ids = many.map(x => x.id);
const plain = value => JSON.parse(JSON.stringify(value));
/* As the service answers: the pinned ones first. */
const state = (pinned = [], more = {}) => ({
	order: [...pinned, ...ids.filter(id => !pinned.includes(id))],
	pinned,
	hidden: [],
	prefs,
	...more,
});
/* A window whose service keeps the pins, opened at the menu of one plugin. */
const menuOf = async (t, id, answers = {}, pinned = [], more = {}) => {
	let now = state(pinned, more);
	const env = await open(
		t,
		{
			list: many,
			state_get: () => now,
			mod_order: ({ id: pid, pinned: on }) => {
				const rest = now.pinned.filter(x => x !== pid);
				return (now = state(on ? [...rest, pid] : rest, more));
			},
			...answers,
		},
		{ memory: { fyHome: JSON.stringify({ tab: "plugins", plugin: id, at: Date.now() }) } },
	);
	await env.press(/^More for/);
	return env;
};
const names = env => [...env.box().querySelectorAll(".fyh-row .fyh-name")].map(e => e.textContent);
const marks = env => env.box().querySelectorAll("[data-pinned]").length;

test("one press in a plugin's menu pins it, and the list shows it first", async t => {
	const env = await menuOf(t, "made5");
	await env.press("Pin to the top");
	assert.deepEqual(plain(env.sent("mod_order")[0].arg), { id: "made5", pinned: true });
	assert.deepEqual(names(env), ["Made up 5", "Made up 0", "Made up 1", "Made up 2"]);
	assert.match(env.said(), /Pinned\. It comes first now/);
	assert.ok(env.find(/^Made up 5, .*Pinned$/), "it is also said to somebody who hears the page");
	assert.equal(marks(env), 1);
	assert.equal(env.box().querySelectorAll(".fyh-go").length, 0, "no filled button for it");
});

test("the same place takes the pin away again, and the list opens where the plugin is now", async t => {
	const env = await menuOf(t, "made5", {}, ["made5"]);
	assert.ok(!env.find("Pin to the top"));
	await env.press("Unpin");
	assert.deepEqual(plain(env.sent("mod_order")[0].arg), { id: "made5", pinned: false });
	assert.deepEqual(names(env), ["Made up 4", "Made up 5"]);
	assert.match(env.said(), /No longer pinned/);
	assert.equal(marks(env), 0);
});

test("a plugin that sends messages has the pin with its words too", async t => {
	const list = [plugin("made0", "Made up 0", { messages: true }), ...many.slice(1)];
	const env = await menuOf(t, "made0", { list });
	assert.equal(env.find("Pin to the top").textContent, "Pin to the top");
	assert.ok(env.find("Pin to the top").querySelector("svg"));
	await env.press("Pin to the top");
	assert.equal(env.sent("mod_order").length, 1);
});

test("a hidden plugin stays hidden, and that is said", async t => {
	const env = await menuOf(t, "made3", {}, [], { hidden: ["made3"] });
	await env.press("Pin to the top");
	assert.match(env.said(), /Pinned\. It stays hidden from the launcher/);
	assert.equal(env.sent("mod_hide").length, 0);
});

test("a pin that could not be kept says why", async t => {
	const env = await menuOf(t, "made5", { mod_order: { error: "could not save state: the made-up disk is full" } });
	await env.press("Pin to the top");
	assert.match(env.said(), /disk is full/);
	assert.doesNotMatch(env.said(), /It comes first now/);
});

test("without a pin the list is the same as with a service that knows none", async t => {
	const today = await open(t, { list: many, state_get: state() });
	const { pinned, ...older } = state();
	const before = await open(t, { list: many, state_get: older }, { memory: kept(today) });
	assert.deepEqual(pinned, []);
	assert.equal(today.box().innerHTML, before.box().innerHTML);
	assert.equal(marks(today), 0);
	assert.doesNotMatch(today.box().innerHTML, /[Pp]in/);
});

/* Plugin tools. */
const tools = async (over = {}, name = "Made up 2") => {
	let now = { ...state(), sort: "custom", frozen: {}, quiet: [] };
	const set = change => (now = { ...now, ...change });
	set(over);
	const c = boot({
		list: many,
		store: [],
		state_get: () => now,
		status: {},
		maint_prefs: {},
		maint_get: { records: {} },
		mod_order: ({ id, pinned }) => {
			if (pinned === undefined) return now; // Moving: where the ends are is what counts here.
			const rest = now.pinned.filter(x => x !== id);
			return set(state(pinned ? [...rest, id] : rest));
		},
	});
	await c.open("#modules");
	if (name) {
		await c.click(name);
		await c.click("More options");
	}
	return c;
};

test("Plugin tools has the pin beside Hide", async () => {
	const c = await tools();
	await c.click("Pin to the top");
	assert.deepEqual(plain(c.sent("mod_order")[0].arg), { id: "made2", pinned: true });
	assert.match(c.text(), /Place 1 of 6/);
	await c.click("Unpin");
	assert.deepEqual(plain(c.sent("mod_order")[1].arg), { id: "made2", pinned: false });
	assert.match(c.text(), /Place 3 of 6/);
	c.close();
});

test("Plugin tools says which ones are pinned", async () => {
	const c = await tools(state(["made4"]), "");
	const row = [...c.box().querySelectorAll(".fyp-row")][0];
	assert.match(row.textContent, /Made up 4.*Pinned/);
	assert.equal(c.text().match(/Pinned/g).length, 1);
	c.close();
});

test("moving ends where the pinned ones end, and says so", async () => {
	const two = state(["made4", "made5"]);
	const at = async (name, over) => {
		const c = await tools({ ...two, ...over }, name);
		const words = c.text();
		const ends = [];
		for (const way of ["Move up", "Move down"])
			if (c.control(way)) {
				c.control(way).click();
				await settle();
				ends.push(c.sent("mod_order").length);
			}
		c.close();
		return { words, ends };
	};
	let found = await at("Made up 5");
	assert.match(found.words, /Last of the pinned ones/);
	assert.deepEqual(found.ends, [1, 1], "up moves it, down does not");
	found = await at("Made up 0");
	assert.match(found.words, /Pinned ones come first/);
	assert.deepEqual(found.ends, [0, 1]);
	found = await at("Made up 5", { sort: "name" });
	assert.deepEqual(found.ends, [1, 1], "pinned ones have their own order also in a list by name");
	found = await at("Made up 0", { sort: "name" });
	assert.deepEqual(found.ends, []);
	const alone = await tools(state(["made4"]), "Made up 4");
	assert.ok(!alone.control("Move up"), "a single pinned one has nowhere to go");
	alone.close();
});
