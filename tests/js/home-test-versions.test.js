"use strict";
/* Settings > Updates > Test versions: the person chooses between finished and test versions of Framey. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { open, settle, prefs, watchPresses } = require("./home-fixture");

const NAME = "Test versions";
const state = on => ({ order: [], hidden: [], prefs: { ...prefs, test_versions: on } });
const saved = env => env.calls.filter(c => c.method === "prefs_set").map(c => c.arg);
const byHand = async (env, name, role) => {
	env.real = true;
	await env.press(name, role);
	env.real = false;
};
const page = async (t, on, answers) => {
	const env = await open(t, { state_get: state(on), prefs_set: change => ({ ...state(on), prefs: { ...state(on).prefs, ...change } }), ...answers });
	watchPresses(env);
	await env.press("Settings");
	await env.press(/^Updates/);
	await env.press("Next page");
	return env;
};
const shown = env => env.find(NAME, "switch").getAttribute("aria-checked");

test("the switch says what a test version is, and is off at first", async t => {
	const env = await page(t, false);
	assert.equal(shown(env), "false");
	assert.match(env.said(), /has new things early, but it is tried less and can go wrong\./);
	await env.press("Back");
	assert.ok(env.find("Check every day", "switch"));
});

test("a person turns it on and off, and hears what to do next", async t => {
	const env = await page(t, false);
	await byHand(env, NAME, "switch");
	assert.deepEqual(saved(env), [{ test_versions: true }]);
	assert.equal(shown(env), "true");
	assert.match(env.said(), /Now check for updates/);
	await byHand(env, /^Test versions,/);
	assert.deepEqual(saved(env)[1], { test_versions: false });
	assert.equal(shown(env), "false");
});

test("a press by a script changes nothing", async t => {
	const env = await page(t, false);
	env.find(NAME, "switch").click();
	env.find(/^Test versions,/).click();
	await settle();
	assert.deepEqual(saved(env), []);
});

test("test versions of plugins have a switch of their own", async t => {
	const env = await page(t, false);
	assert.equal(env.find("Plugin test versions", "switch").getAttribute("aria-checked"), "false");
	await byHand(env, "Plugin test versions", "switch");
	assert.deepEqual(saved(env), [{ test_plugins: true }]);
	assert.equal(shown(env), "false", "Framey itself is another matter");
	assert.match(env.said(), /Look for updates under Plugins/);
	env.find("Plugin test versions", "switch").click();
	await settle();
	assert.equal(saved(env).length, 1, "a script changes nothing");
});

test("a choice that was not saved says so", async t => {
	const env = await page(t, false, { prefs_set: { error: "This could not be saved." } });
	await byHand(env, NAME, "switch");
	assert.match(env.said(), /This could not be saved\./);
	assert.equal(shown(env), "false");
});

test("checking from this page stays on it", async t => {
	const loader = { state: "update", latest: "v1.2.0-rc.1", downgrade: false };
	const env = await page(t, true, { loader_check: { loader } });
	await env.press("Check for updates");
	assert.equal(shown(env), "true");
	assert.match(env.said(), /Framey v1\.2\.0-rc\.1 is ready/);
	assert.doesNotMatch(env.said(), /The old one is kept/, "a line that would be cut off is said shorter");
});

test("a finished version that is older than this one is not offered as an update", async t => {
	const older = { state: "update", latest: "v1.0.1", downgrade: true };
	const env = await page(t, false, { loader_check: { loader: older } });
	await env.press("Check for updates");
	assert.match(env.said(), /Framey v1\.0\.1 is older than yours/);
	assert.ok(!env.find("Update") && !env.find("Update Framey"), "going back is no update");
	const back = env.find("Use the older one") || env.find("Use older");
	assert.ok(back, "the way back to the finished version stays: " + env.said());
	assert.doesNotMatch(back.className, /fyh-go/, "and does not ask to be pressed");
	await env.press("Back");
	assert.ok(!env.find("Update") && !env.find("Update Framey"));
});

test("going back to an older Framey never calls itself an update", async t => {
	const older = { state: "update", latest: "v1.0.1", downgrade: true, candidate: { tag: "v1.0.1", commit: "abc" } };
	const env = await page(t, false, {
		loader_check: { loader: older },
		loader: { kept: true },
		loader_update: null,
	});
	await env.press("Check for updates");
	await env.press(env.find("Use the older one") ? "Use the older one" : "Use older");
	assert.match(env.said(), /Changing/);
	assert.doesNotMatch(env.said(), /Updating/);
	env.answer(env.sent("loader_update").at(-1), { ok: true });
	await settle();
	assert.match(env.said(), /Installed\. Framey opens again soon/);
	assert.doesNotMatch(env.said(), /Updated/);
});

test("the way to Test versions is still there after a long message", async t => {
	const env = await page(t, true, {
		loader_check: { loader: { state: "error", msg: "No release was found on GitHub." } },
	});
	await env.press("Back");
	await env.press("Check for updates");
	assert.match(env.said(), /No release was found on GitHub/);
	assert.ok(env.find("Check again"));
	await env.press("Next page");
	assert.ok(env.find(NAME, "switch"));
});

test("what a maker wrote in the file is not called off", async t => {
	const prefs = { channel: "prerelease", dev: { enabled: true } };
	const env = await page(t, false, { state_get: { prefs } });
	assert.match(env.said(), /On already, set in a file of yours/);
	assert.doesNotMatch(env.said(), /Finished versions only/);
});

test("a build that is only tried is named", async t => {
	const env = await page(t, false, { loader: { commit: "ccccccc", kept: true, trying: 12 } });
	assert.match(env.said(), /You are trying build 12/);
});
