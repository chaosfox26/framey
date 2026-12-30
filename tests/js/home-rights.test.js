"use strict";
/* Administrator rights in the window, with made-up answers: nothing here can give or take any. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { open, plugin, prefs, watchPresses } = require("./home-fixture");

const ID = "net-sample";
const item = more => ({
	id: ID,
	name: "Net sample",
	version: "2.0.0",
	identity: "f".repeat(64),
	eligible: true,
	administrator: "network",
	installed_right: "",
	kind: "plugin",
	compat: { state: "ok" },
	...more,
});
const store = more => ({ catalog_list: { rows: [item(more)], total: 1 }, catalog_install: { ok: ID } });
const asked = (env, method) => env.calls.filter(c => c.method === method).map(c => c.arg);
const look = async (t, answers) => {
	const env = await open(t, answers);
	watchPresses(env);
	env.real = true;
	return env;
};
const WARNING = /it can change the headset's whole network/;

test("the Store shows one warning, and Install anyway is the whole yes", async t => {
	const env = await look(t, store());
	await env.press("Store");
	await env.press(/^Net sample/);
	assert.match(env.said(), WARNING);
	assert.doesNotMatch(env.said(), /anything you can do/, "one warning, not two");
	env.real = false;
	await env.press("Install anyway");
	assert.equal(asked(env, "catalog_install").length, 0, "a script pressed it");
	env.real = true;
	await env.press("Install anyway");
	const [sent] = asked(env, "catalog_install");
	assert.deepEqual([sent.administrator, sent.name, sent.confirm], ["network", "Net sample", true]);
});

test("an update asks only when it needs more than the plugin has", async t => {
	for (const [has, button] of [
		["network", "Update"],
		["", "Install anyway"],
	]) {
		const env = await look(t, store({ installed: true, update_available: true, installed_right: has }));
		await env.press("Store");
		await env.press(/^Net sample/);
		assert.equal(WARNING.test(env.said()), !has);
		await env.press(button);
		assert.equal(asked(env, "catalog_install")[0].administrator, "network");
	}
});

test("what waits for the Framey App is said in the list, with what to do and a way out", async t => {
	const env = await look(t, { status: { administrator_waits: { name: "Net sample", wrong: "", now: false } } });
	await env.press("Plugins");
	assert.match(env.said(), /Net sample waits for the Framey App/);
	await env.press("What to do");
	assert.match(env.said(), /Open the newest Framey App.*goes on by itself/);
	await env.press("Do not install it");
	assert.equal(asked(env, "admin_cancel").length, 1);
	const ended = await look(t, {
		status: { administrator_waits: { name: "Net sample", wrong: "Made up.", now: false } },
	});
	await ended.press("Plugins");
	assert.match(ended.said(), /Net sample was not installed/);
	await ended.press("What to do");
	assert.match(ended.said(), /Made up\./);
});

test("where only an update brings the right back, the card leads to the update", async t => {
	const row = plugin(ID, "Net sample", { has_page: false, has_backend: true, administrator: { right: "network", has: false } });
	const news = { n: 1, plugins: [ID], store: [ID], decky: {} };
	const known = await look(t, { list: [row], update_news: news, ...store({ installed: true, update_available: true }) });
	await known.press("Plugins");
	await known.press(/^Net sample/);
	assert.match(known.said(), /Only an update brings them back/);
	assert.ok(!known.find("Give rights"));
	await known.press("Update");
	assert.match(known.said(), WARNING, "the Store's page asks once");
	const old = await look(t, { list: [row], admin_give: { error: "Made up.", code: "administrator_other_version" } });
	await old.press("Plugins");
	await old.press(/^Net sample/);
	await old.press("Give rights");
	await old.press("Give rights anyway");
	assert.match(old.said(), /Only an update brings them back/);
	assert.ok(old.find("Update") && !old.find("Give rights anyway"));
});

test("rights go with one press, and come back after the same warning", async t => {
	const mine = has => ({
		list: [plugin(ID, "Net sample", { has_page: false, has_backend: true, administrator: { right: "network", has } })],
		admin_take_back: { ok: ID },
		admin_give: { ok: ID },
	});
	const env = await look(t, mine(true));
	await env.press("Plugins");
	await env.press(/^Net sample/);
	await env.press("Take back rights");
	assert.deepEqual(asked(env, "admin_take_back"), [{ id: ID }]);
	const without = await look(t, mine(false));
	await without.press("Plugins");
	await without.press(/^Net sample/);
	assert.match(without.said(), /does not run without its administrator rights/);
	await without.press("Give rights");
	assert.match(without.said(), WARNING);
	assert.equal(asked(without, "admin_give").length, 0);
	await without.press("Give rights anyway");
	assert.equal(asked(without, "admin_give")[0].administrator, "network");
});

test("what waits is called what it is: an update and rights are no install", async t => {
	const waits = (kind, wrong = "") => ({
		status: { administrator_waits: { name: "Net sample", wrong, now: false, kind } },
	});
	for (const [kind, stop, stopped, ended] of [
		["install", "Do not install it", /will not be installed/, /was not installed/],
		["update", "Do not update it", /stays as it is/, /was not updated/],
		["give", "Do not give them", /stays without them/, /did not get its rights/],
	]) {
		const env = await look(t, waits(kind));
		await env.press("Plugins");
		await env.press("What to do");
		assert.doesNotMatch(env.said(), /pressed Install/);
		await env.press(stop);
		assert.match(env.said(), stopped);
		const late = await look(t, waits(kind, "Made up."));
		await late.press("Plugins");
		assert.match(late.said(), ended);
	}
});

test("a plugin with rights and code of its own in Steam's windows offers both", async t => {
	const own = { right: "network", has: true };
	const env = await look(t, {
		list: [
			plugin(ID, "Net sample", { administrator: own, scripts: { state: "yes", text: "It may run its own code." } }),
		],
		admin_take_back: { ok: ID },
		decky_scripts: { ok: true },
	});
	await env.press("Plugins");
	for (const [button, method] of [
		["Take back rights", "admin_take_back"],
		["Take back its code", "decky_scripts"],
	]) {
		await env.press(/^Net sample/);
		await env.press("What it may do");
		assert.match(env.said(), /own code/);
		assert.match(env.said(), /administrator rights/);
		await env.press(button);
		assert.equal(asked(env, method).length, 1);
		await env.press("Back");
	}
});

test("a hidden plugin offers what can be taken back too", async t => {
	const rights = { administrator: { right: "network", has: true } },
		scripts = { scripts: { state: "yes", text: "It may run its own code." } };
	for (const [has, buttons] of [
		[rights, ["Take back rights"]],
		[scripts, ["Take back its code"]],
		[{ ...rights, ...scripts }, ["Take back rights", "Take back its code"]],
	]) {
		const env = await look(t, {
			list: [plugin(ID, "Net sample", has)],
			state_get: { order: [ID], hidden: [ID], prefs },
		});
		await env.press("Plugins");
		await env.press(/^Net sample/);
		await env.press("What it may do");
		for (const button of ["Take back rights", "Take back its code"])
			assert.equal(!!env.find(button), buttons.includes(button), button);
	}
});

test("a plugin without rights shows none of this", async t => {
	const env = await look(t, { list: [plugin("plain", "Plain")] });
	await env.press("Plugins");
	assert.equal(env.find("What to do"), undefined);
	assert.doesNotMatch(env.said(), /rights/);
});
