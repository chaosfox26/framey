"use strict";
/* The card of a plugin that Framey turned off because Steam's page broke, and of one the Store says is not ready. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { open, plugin } = require("./home-fixture");

const WHY = "Steam's page broke soon after it started. Framey turned it off, and all others go on.";

test("it says what happened, and one press tries it again", async t => {
	const env = await open(t, { list: [plugin("clock", "Night Clock", { enabled: false, broke: WHY })] });
	await env.press(/^Night Clock/);
	assert.ok(env.said().includes(WHY), env.said());
	assert.equal(env.find("Turn on"), undefined, "one button, not two");
	await env.press("Try again");
	assert.deepEqual(env.sent("enable").map(call => call.arg), ["clock"]);
	assert.ok(!env.said().includes(WHY), "on again, nothing is said about it");
});

test("a plugin that the person turned off has its ordinary button", async t => {
	const env = await open(t, { list: [plugin("clock", "Night Clock", { enabled: false, broke: "" })] });
	await env.press(/^Night Clock/);
	assert.ok(env.find("Turn on"));
	assert.equal(env.find("Try again"), undefined);
});

for (const [judged, said] of [
	["later", "Not ready for Framey yet"],
	["tried", "Opened in our test room"],
])
	test("the card says what the Store says: " + said, async t => {
		const env = await open(t, { list: [plugin("clock", "Night Clock", { enabled: false, platform: ["linux"], judged })] });
		await env.press(/^Night Clock/);
		assert.ok(env.said().includes(said), env.said());
		assert.doesNotMatch(env.said(), /Should work/);
	});
