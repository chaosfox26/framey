"use strict";
/* The Plugins page names a setting for an unusual setup that cannot be used, and Framey goes on. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { open } = require("./home-fixture");

const LOST = { key: "folder", text: "Your plugins folder is a link to /made-up/disk, which is not there now." };
const LEVEL = { key: "log_level", text: "log_level in loader.json must be debug, info, warning or error." };
const status = setup => ({ settings_state: "ok", setup });

test("a usual setup says nothing", async t => {
	const env = await open(t, { status: status([]) });
	assert.equal(env.find("What is wrong"), undefined);
	assert.ok(env.find("Check for updates"));
});
test("a wrong setting is named, with the whole text one press away", async t => {
	const env = await open(t, { status: status([LEVEL]) });
	assert.match(env.said(), /A setting in loader\.json is wrong/);
	await env.press("What is wrong");
	assert.match(env.said(), /must be debug, info, warning or error/);
	await env.press("Back");
	assert.match(env.said(), /Night Clock/);
});
test("a lost plugins folder is not called an empty one", async t => {
	const env = await open(t, { list: [], status: status([LOST]) });
	assert.match(env.said(), /Framey cannot use your plugins folder/);
	assert.doesNotMatch(env.said(), /No plugins yet/);
	await env.press("What is wrong");
	assert.match(env.said(), /made-up\/disk/);
});
test("plugins inside Framey's own folder are named before an update could take them away", async t => {
	const inside = { key: "inside", text: "Your plugins are in Framey's own folder, behind a link." };
	const env = await open(t, { status: status([inside]) });
	assert.match(env.said(), /Your plugins need another place/);
	await env.press("What is wrong");
	assert.match(env.said(), /behind a link/);
});
test("a damaged settings file comes first", async t => {
	const env = await open(t, { status: { settings_state: "corrupt", setup: [LEVEL] } });
	assert.ok(env.find("Fix it"));
	assert.equal(env.find("What is wrong"), undefined);
});
