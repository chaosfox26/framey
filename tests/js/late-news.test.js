"use strict";
/* How something ended is never lost: not after Back, not while Framey is closed, not when the window is loaded again. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { TOK } = require("./harness");
const { settle, plugin, open, later } = require("./home-fixture");

const WHY = "The made-up disk is full";
const LAMP = plugin("lamp", "Desk Lamp", { enabled: false });
const CLOCK = plugin("clock", "Night Clock", { held: true });
const rebuilt = env => ({ memory: { ...env.window.localStorage }, session: { ...env.window.sessionStorage } });
const all = env => env.document.body.textContent;
const times = (env, words) => all(env).split(words).length - 1;
const show = async env => {
	env.window.Framey.open("#home");
	await settle();
};

/* What is pressed, the call it makes, how that call ends, and what must be told. */
const ENDS = [
	["an uninstall that failed", ["More for Night Clock", /^Remove/, "Remove"], "uninstall", { error: WHY }, "Night Clock was not removed"],
	["settings that stayed behind", ["More for Night Clock", /^Remove/, "Remove"], "uninstall", { ok: true, warning: WHY }, "Night Clock is gone, but something was left behind"],
	["settings that could not be deleted", ["More for Night Clock", /^Remove/, "Remove"], "uninstall", { ok: true, purge_failed: ["a"] }, "Night Clock is gone, but some of its settings could not be deleted"],
	["a start that failed", ["Start"], "reload_one", { error: WHY }, "Night Clock did not start"],
	["a restart that failed", ["More for Night Clock", /^Restart/], "reload_one", { error: WHY }, "Night Clock did not restart"],
	["going back a version that failed", ["More for Night Clock", /^Go back a version/, "Go back"], "rollback", { error: WHY }, "Night Clock did not go back a version"],
];
const begin = async (t, steps, method) => {
	const env = await open(t, { list: [CLOCK, LAMP], [method]: null });
	await env.press(/^Night Clock/);
	for (const step of steps) await env.press(step);
	assert.equal(env.sent(method).length, 1);
	return env;
};
for (const [what, steps, method, answer, words] of ENDS) {
	test(what + " is told after Back", async t => {
		const env = await begin(t, steps, method);
		await env.press("Back");
		env.answer(env.sent(method)[0], answer);
		await settle();
		assert.equal(times(env, words), 1);
		if (answer.error || answer.warning) assert.ok(all(env).includes(WHY));
	});
	test(what + " is told when Framey is opened again", async t => {
		const env = await begin(t, steps, method);
		await env.press("Close");
		env.answer(env.sent(method)[0], answer);
		await settle();
		env.clock.tick(60000);
		assert.equal(times(env, words), 0, "nobody would see it now");
		await show(env);
		assert.equal(times(env, words), 1);
	});
}

test("the strip of tiles is not the place for news: the full window tells it, also much later", async t => {
	const env = await begin(t, ENDS[0][1], "uninstall");
	await env.press("Close");
	env.answer(env.sent("uninstall")[0], { error: WHY });
	await settle();
	env.window.Framey.open("#launcher");
	await settle();
	assert.equal(times(env, ENDS[0][4]), 0, "it would cover the tiles");
	later(env, 10000);
	const fresh = await open(t, {}, rebuilt(env));
	assert.equal(times(fresh, ENDS[0][4]), 1);
	await show(env);
	assert.equal(times(env, ENDS[0][4]), 1, "also when the same window grows from the strip");
});

test("a switch that failed is told after leaving the list", async t => {
	const env = await open(t, { disable: null });
	await env.press("Night Clock", "switch");
	await env.press("Settings");
	env.answer(env.sent("disable")[0], { error: WHY });
	await settle();
	assert.match(all(env), /Night Clock was not turned off: The made-up disk is full/);
});

test("turning on Decky plugins that failed while Framey was closed is told", async t => {
	const env = await open(t, { decky_runtime_enable: null });
	await env.press("Settings");
	await env.press("Decky plugins", "switch");
	await env.press("Close");
	env.answer(env.sent("decky_runtime_enable")[0], { enabled: false, error: { message: "Download failed" } });
	await settle();
	env.clock.tick(60000);
	await show(env);
	assert.match(all(env), /Decky plugins did not turn on/);
	assert.match(all(env), /Download failed/);
});

test("a Framey update that failed is told after Back", async t => {
	const env = await open(t, {
		loader_check: { loader: { state: "update", latest: "1.2.0", candidate: { tag: "v1.2.0", commit: "abc" } } },
		loader_update: null,
	});
	await env.press("Settings");
	await env.press("Check for updates");
	await env.press("Update Framey");
	await env.press("Back");
	env.answer(env.sent("loader_update")[0], { error: WHY });
	await settle();
	assert.match(all(env), /Framey was not updated: The made-up disk is full/);
});

test("news that was on screen when the service loaded the window again is shown again, but not for ever", async t => {
	const env = await begin(t, ENDS[1][1], "uninstall");
	await env.press("Back");
	env.answer(env.sent("uninstall")[0], ENDS[1][3]);
	await settle();
	const next = await open(t, {}, rebuilt(env));
	assert.equal(times(next, ENDS[1][4]), 1);
	const memory = { ...next.window.localStorage };
	memory.fyHomeLate = memory.fyHomeLate.replace(/"at":(\d+)/g, (_, at) => '"at":' + (at - 9000));
	const later = await open(t, {}, { memory });
	assert.equal(times(later, ENDS[1][4]), 0);
});

test("a window that ends while the service still works makes up no failure", async t => {
	const env = await begin(t, ENDS[0][1], "uninstall");
	await env.press("Back");
	env.window.Framey.dispose(undefined, TOK);
	await settle();
	assert.equal(env.window.localStorage.getItem("fyHomeLate"), null);
});

test("nothing is kept once it was seen, and storage that is spoiled or full does not hide the news", async t => {
	const env = await begin(t, ENDS[0][1], "uninstall");
	await env.press("Close");
	env.answer(env.sent("uninstall")[0], { error: WHY });
	await settle();
	assert.ok(env.window.localStorage.getItem("fyHomeLate").includes(WHY));
	await show(env);
	later(env, 9000);
	assert.equal(env.window.localStorage.getItem("fyHomeLate"), null);
	const spoiled = await open(t, { list: [CLOCK, LAMP], reload_one: null }, { memory: { fyHomeLate: "{broken" } });
	await spoiled.press(/^Night Clock/);
	await spoiled.press("Start");
	await spoiled.press("Back");
	spoiled.answer(spoiled.sent("reload_one")[0], { error: WHY });
	await settle();
	assert.match(all(spoiled), /Night Clock did not start/);
});
