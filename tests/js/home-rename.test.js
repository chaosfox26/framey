"use strict";
/* A name of the person's own for a plugin, in the window: giving it, taking it back, and where the maker's stays. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { open, plugin, prefs, settle, watchPresses } = require("./home-fixture");

const read = file => readFileSync(join(__dirname, "../..", file), "utf8");
const FAMILY = JSON.parse(read("fy_frontend.py").match(/\nFAMILY = (".*")\n/)[1]);
const CLOCK = { name: "Night Clock", version: "1.0.0" };
const NAMED = { name: "Bedroom", own_name: "Bedroom", maker_name: "Night Clock", maker: "example-maker" };
const lamp = plugin("lamp", "Desk Lamp");
const plain = value => JSON.parse(JSON.stringify(value));
const BOTH = "Night Clock (Bedroom)";
const state = (names, trusted = {}) => ({ order: ["clock", "lamp"], hidden: [], names, trusted, prefs });
const named = (more = {}) => ({
	list: [plugin("clock", "", { ...NAMED, ...more }), lamp],
	state_get: state({ clock: "Bedroom" }, { clock: BOTH }),
});

/* As the service: the page's file comes when it is asked for, and a kept name is in the next list. */
const start = async (t, answers = {}) => {
	const env = await open(t, { list: [plugin("clock", "Night Clock"), lamp], state_get: state({}), ...answers });
	watchPresses(env);
	env.replies.mod_name = arg => {
		if (arg.page) {
			const core = env.window.__S.K;
			env.window.eval("(" + FAMILY.replace("%s", () => read("fy-home-rename.js")) + ")").call(core);
			return { ok: true };
		}
		Object.assign(env.replies, arg.name ? named({ name: arg.name, own_name: arg.name }) : {});
		if (!arg.name) Object.assign(env.replies, { list: [plugin("clock", "Night Clock"), lamp], state_get: state({}) });
		return state(arg.name ? { clock: arg.name } : {});
	};
	return env;
};
const toField = async (env, name = "Night Clock") => {
	await env.press(new RegExp("^" + name));
	await env.press("More for " + name);
	await env.press("Rename " + name);
	return env.box().querySelector(".fyh-field");
};
const names = env => env.sent("mod_name").map(c => plain(c.arg));

test("a plugin gets a name, which its card and the list then show", async t => {
	const env = await start(t);
	const field = await toField(env);
	assert.equal(field.value, "Night Clock");
	assert.deepEqual([field.selectionStart, field.selectionEnd], [0, field.value.length], "typing replaces it");
	assert.equal(env.document.activeElement, field);
	assert.equal(field.autocomplete, "off");
	assert.equal(env.find("Maker's name"), undefined, "there is nothing to go back to");
	const faults = [];
	env.window.addEventListener("error", ev => faults.push(ev.message));
	const key = name => new env.window.KeyboardEvent("keydown", { key: name, bubbles: true, cancelable: true });
	assert.equal(field.dispatchEvent(key("B")), true, "a letter reaches the field");
	/* The page comes later than Framey's other files, so it has less to reach for. */
	field.dispatchEvent(key("Enter"));
	assert.deepEqual(faults, []);
	assert.deepEqual(names(env), [{ page: true }], "only a real press of Enter saves");
	field.value = "  Bedroom ";
	await env.press("Save");
	assert.deepEqual(names(env), [{ page: true }, { id: "clock", name: "Bedroom" }]);
	assert.match(env.said(), /Bedroom.*Renamed/);
	await env.press("Back");
	assert.ok(env.find(/^Bedroom/));
	assert.equal(env.find(/^Night Clock/), undefined);
});

test("the options say what it really is, and one press brings that name back", async t => {
	const env = await start(t, named());
	await env.press(/^Bedroom/);
	await env.press("More for Bedroom");
	assert.equal(env.box().querySelector(".fyh-named").textContent, "BedroomNight Clock, by example-maker");
	await env.press("Rename Bedroom");
	assert.match(env.said(), /Its maker calls it Night Clock\./);
	await env.press("Maker's name");
	assert.deepEqual(names(env).at(-1), { id: "clock", name: "" });
	assert.match(env.said(), /Night Clock.*It has its maker's name again/);
});

test("the field has the name without the maker's beside it, and saving it unchanged asks nobody", async t => {
	const env = await start(t, named({ name: "Bedroom (Night Clock)" }));
	await env.press(/^Bedroom/);
	await env.press(/^More for/);
	await env.press(/^Rename/);
	assert.equal(env.box().querySelector(".fyh-field").value, "Bedroom");
	await env.press("Save");
	assert.deepEqual(names(env), [{ page: true }]);
	assert.ok(env.find(/^Restart/), "the options are back");
});

test("a name that is not kept says so, and what was typed stays", async t => {
	const env = await start(t);
	const field = await toField(env);
	env.replies.mod_name = { error: "Disk is full" };
	field.value = "Bedroom";
	await env.press("Save");
	assert.match(env.said(), /Disk is full/);
	assert.equal(env.box().querySelector(".fyh-field").value, "Bedroom");
});

test("somebody who renames nothing sees the same as before, and no page is fetched", async t => {
	const env = await start(t);
	await env.press(/^Night Clock/);
	assert.match(env.said(), /Night Clock/);
	await env.press("More for Night Clock");
	assert.doesNotMatch(env.said(), /by example-maker|·/);
	assert.deepEqual(names(env), []);
	assert.equal(env.window.__S.K.homeRename, undefined);
});

test("its page and its messages have the own name, and the plugin itself knows nothing of it", async t => {
	const env = await start(t, named());
	const core = env.window.__S.K;
	let api, meta;
	core.bind("clock", "clock-token", { ...CLOCK }).register({
		render: (box, given) => void (api = given),
		init: () => {},
	});
	const page = env.window.Framey.plugins.find(p => p.id === "clock");
	meta = page.meta;
	core.call("state_get");
	await settle();
	assert.equal(core.shell.label(page), "Bedroom");
	assert.equal(page.name, "Night Clock");
	assert.equal(meta.name, "Night Clock");
	env.window.Framey.open("clock");
	await settle();
	if (api) {
		api.notify({ title: "Tea is ready" });
		assert.match(env.document.body.textContent, /From your plugin: Bedroom/);
	}
	assert.ok(api, "the page ran");
});

const OFF = { right: "backend", does: {}, on: false, has: false, waits: "", wrong: "", own: false };

test("beside the switch for administrator rights its maker's name stands first", async t => {
	const env = await start(t, named({ administrator: OFF, has_page: false }));
	await env.press(/^Bedroom/);
	assert.equal(env.box().querySelector(".fyh-head .fyh-name").textContent, "Night Clock (Bedroom)");
	const strip = env.window.__S.K.rightsStrip;
	env.replies.admin_state = OFF;
	env.window.__S.K.bind("clock", "clock-token", { ...CLOCK }).register({ render() {} });
	const { box, stop } = strip("clock");
	env.document.body.append(box);
	await settle();
	assert.match(box.textContent, /Night Clock \(Bedroom\)/);
	stop();
});

test("another plugin that calls itself what the person calls this one is named with its id beside the rights switch", async t => {
	const other = plugin("other", "Bedroom", { administrator: OFF, has_page: false });
	const env = await start(t, {
		list: [plugin("clock", "", { ...NAMED, name: BOTH }), other],
		state_get: state({ clock: BOTH }, { clock: BOTH, other: "Bedroom (other)" }),
	});
	await env.press(/^Bedroom/);
	assert.equal(env.box().querySelector(".fyh-head .fyh-name").textContent, "Bedroom (other)");
});

/* A flag and a family are one sign on the screen, and several in the text. */
for (const [name, sign] of [
	["🌙 Night", "🌙"],
	["🇯🇵 Map", "🇯🇵"],
	["👩‍👩‍👧 Home", "👩‍👩‍👧"],
	["é clock", "É"],
])
	test(`the tile of "${name}" has its whole first sign`, async t => {
		const env = await start(t, named({ name, own_name: name }));
		assert.equal(env.box().querySelector(".fyh-tile").textContent, sign);
	});

test("a name that is too long is said in red, as a mistake", async t => {
	const env = await start(t);
	const field = await toField(env);
	env.replies.mod_name = { error: "A name has at most 40 letters." };
	field.value = "Bedroom";
	await env.press("Save");
	const note = env.box().querySelector(".fyh-foot .fyh-said");
	assert.match(note.textContent, /at most 40 letters/);
	assert.ok(note.classList.contains("fyh-bad"));
});

test("a report has the maker's name and never the own one", async t => {
	const env = await start(t, named({ fail: { msg: "It broke" } }));
	const told = [];
	env.window.__S.K.report = context => told.push(plain(context));
	await env.press(/^Bedroom/);
	await env.press("Report");
	assert.equal(told[0].plugin.name, "Night Clock");
	Object.assign(env.replies, named(), {
		update_news: { plugins: ["clock"] },
		batch_apply: { results: [{ id: "clock", name: "Bedroom", state: "failed", error: "No answer" }] },
	});
	await env.press("Back");
	await env.press("Update 1");
	assert.match(env.said(), /Bedroom: No answer/);
	await env.press("Report");
	assert.equal(told[1].error, "Night Clock: No answer");
	assert.doesNotMatch(JSON.stringify(told), /Bedroom/);
});
