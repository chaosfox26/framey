"use strict";
/* The owner's rule "no friction": every press that a newcomer would not miss is gone. The count is in the notes. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { open, plugin, settle } = require("./home-fixture");

/* From a plugin's own page, by the dots at its top. */
const byDots = async (t, answers) => {
	const env = await open(t, answers);
	env.plugin("clock", { name: "Night Clock" });
	env.window.Framey.open("clock");
	await settle();
	env.document.querySelector('.fy-panel-header [aria-label="More for Night Clock"]').click();
	await settle();
	return env;
};

test("the dots on a plugin's page open its list at once", async t => {
	const env = await byDots(t, { list: [plugin("clock", "Night Clock", { held: true }), plugin("lamp", "Desk Lamp")] });
	for (const name of [/^Update/, /^Restart/, /^Go back a version/, /^Remove/]) assert.ok(env.find(name), env.said());
	await env.press("Back");
	assert.ok(env.find("Open"), "Back leads to the page about the plugin: " + env.said());
	assert.ok(env.find("More for Night Clock"));
});

test("Restart is one press after the dots, and says how it went", async t => {
	const env = await byDots(t, { reload_one: { ok: true } });
	await env.press(/^Restart/);
	assert.equal(env.sent("reload_one").length, 1);
	assert.match(env.said(), /Restarted/);
});

test("a plugin that went meanwhile is not offered for removal", async t => {
	const env = await byDots(t, { list: [plugin("lamp", "Desk Lamp")] });
	assert.match(env.said(), /no longer installed/);
	assert.ok(!env.find(/^Remove/));
});

const LAMP_TWO = {
	id: "lamp2",
	name: "Desk Lamp Two",
	version: "2.0.0",
	eligible: true,
	identity: "a".repeat(64),
	compat: { state: "ok" },
	maker: "made-up",
};
const inStore = async (t, more, answers = {}) => {
	const env = await open(t, {
		catalog_list: { rows: [{ ...LAMP_TWO, ...more }], origin: "network" },
		catalog_install: { ok: LAMP_TWO.id },
		...answers,
	});
	await env.press("Store");
	await env.press(/^Desk Lamp Two/);
	return env;
};

test("the card says what a plugin may do and whose it is, above one Install", async t => {
	const env = await inStore(t);
	assert.match(env.said(), /By made-up/);
	assert.match(env.said(), /It can do anything you can do on this headset\./);
	assert.match(env.said(), /Should work|Not checked/, "the rest of the card is still there");
	await env.press("Install");
	const sent = env.sent("catalog_install");
	assert.equal(sent.length, 1, "one press is enough");
	assert.deepEqual({ ...sent[0].arg }, { source: "stable", id: LAMP_TWO.id, identity: LAMP_TWO.identity, confirm: true });
});

test("an update is one press too, and does not ask again for a trust that was given", async t => {
	const env = await inStore(t, { installed: true, update_available: true });
	assert.doesNotMatch(env.said(), /anything you can do/);
	await env.press("Update");
	assert.equal(env.sent("catalog_install").length, 1);
});

test("a plugin that cannot be installed says nothing about trust", async t => {
	const env = await inStore(t, { eligible: false, reason: "Made-up: not here." });
	assert.doesNotMatch(env.said(), /anything you can do/);
	assert.ok(!env.find("Install"));
});

test("the second half of a double press on the list does not install", async t => {
	const env = await inStore(t);
	env.load("fy-page-kit.js");
	env.window.performance.now = (now => () => now)(env.window.performance.now());
	await env.press("Back");
	await env.press(/^Desk Lamp Two/);
	const press = () =>
		env.find("Install").dispatchEvent(new env.window.MouseEvent("click", { bubbles: true, cancelable: true, detail: 2 }));
	press();
	await settle();
	assert.equal(env.sent("catalog_install").length, 0);
});
