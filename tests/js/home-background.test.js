"use strict";
/* A plugin that goes on while Framey's window is closed says so, on its card and on its own screen. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { open, plugin } = require("./home-fixture");

const SAYS = "Keeps running in the background";
const WAITS = "Its helper waits for room";
const list = [
	plugin("clock", "Night Clock", { background: true, version: "1.2.0", has_page: false }),
	plugin("shelf", "File Shelf", { late: "Made-up reason, so it starts when you first use it.", has_page: false }),
	plugin("wait", "Slow Start", { late: "Made-up reason.", background: true, page: "coming", has_page: false }),
	plugin("lamp", "Desk Lamp", { version: "1.2.0", has_page: false }),
	plugin("radio", "Old Radio", { background: true, enabled: false }),
	plugin("chess", "Tiny Chess", { background: true, fail: { msg: "made up" } }),
];
const full = [
	list[0],
	list[1],
	plugin("full", "Third Helper", { late: `${WAITS}. It starts by itself. Night Clock and File Shelf use the room.`, background: true, has_page: false }),
	plugin("alone", "Fourth Helper", { late: `${WAITS}.`, has_page: false }),
];

test("the card says it only while it is true", async t => {
	/* A page of the list holds four. */
	const env = await open(t, { list: list.filter(x => !x.late) });
	assert.match(env.find(/^Night Clock/).textContent, new RegExp(SAYS));
	for (const name of [/^Desk Lamp/, /^Old Radio/, /^Tiny Chess/]) assert.ok(!env.find(name).textContent.includes(SAYS));
});

test("its own screen says it too, with the version and the way to end it", async t => {
	const env = await open(t, { list });
	await env.press(/^Night Clock/);
	assert.ok(env.said().includes(SAYS), env.said());
	assert.ok(env.said().includes("Version 1.2.0"));
	assert.ok(env.said().includes("Turn it off to end all of it."));
	assert.ok(!env.said().includes("works in the background"), "one sentence about it is enough");
	await env.press("Back");
	await env.press(/^Desk Lamp/);
	assert.ok(!env.said().includes(SAYS));
});

test("a helper that does not start by itself says why, on the plugin's own screen", async t => {
	const env = await open(t, { list });
	await env.press(/^File Shelf/);
	assert.ok(env.said().includes("Made-up reason, so it starts when you first use it."), env.said());
	await env.press("Back");
	await env.press(/^Desk Lamp/);
	assert.ok(!env.said().includes("first use it"));
	await env.press("Back");
	await env.press(/^Slow Start/);
	assert.ok(!env.said().includes("Made-up") && !env.said().includes(SAYS), "nothing of it while it is starting");
});

test("a helper that waits for room says so on the card, and on its own screen who uses it", async t => {
	const env = await open(t, { list: full });
	assert.match(env.find(/^Third Helper/).textContent, new RegExp(WAITS));
	assert.ok(!env.find(/^Third Helper/).textContent.includes(SAYS), "its helper does not run, so not this");
	assert.ok(!env.find(/^File Shelf/).textContent.includes(WAITS));
	for (const [name, more] of [
		[/^Third Helper/, "It starts by itself. Night Clock and File Shelf use the room."],
		[/^Fourth Helper/, ""],
	]) {
		await env.press(name);
		assert.equal(env.said().split(WAITS).length, 2, "once: " + env.said());
		assert.ok(env.said().includes(more));
		await env.press("Back");
	}
});
