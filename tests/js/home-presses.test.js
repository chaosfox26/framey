"use strict";
/* The second half of a double press must not delete a plugin from Framey's first screens. A real browser checks where
   the red button opens (tests/browser/home.spec.mjs); this checks how long it takes no press by pointer. The same holds
   for the yes to a plugin that works inside Steam. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { open, plugin, settle, watchPresses } = require("./home-fixture");

/* Presses `e` by pointer at once, a millisecond too early, and in time; says how often it was heard after each. A busy
   computer may need longer until the last one has reached the service, so that one is waited for. Call still() first. */
const clock = async (env, e, heard) => {
	let now = env.window.performance.now();
	env.window.performance.now = () => now;
	const counts = [];
	for (const later of [0, 499, 1]) {
		now += later;
		e.dispatchEvent(new env.window.MouseEvent("click", { bubbles: true, cancelable: true, detail: 1 }));
		await settle();
		for (let i = 0; later === 1 && !heard() && i < 50; i++) await settle();
		counts.push(heard());
	}
	return counts;
};
/* The clock stands still, at a whole number: with fractions, 499 and 1 can come out as a little less than 500. */
const still = env => {
	const at = Math.ceil(env.window.performance.now());
	env.window.performance.now = () => at;
};
test("a red button takes no press by pointer in its first half second", async t => {
	const env = await open(t, { uninstall: { ok: true } });
	env.load("fy-page-kit.js");
	still(env);
	await env.press(/^Desk Lamp/);
	await env.press("More for Desk Lamp");
	await env.press(/^Remove/);
	const red = env.find("Remove");
	assert.ok(red.classList.contains("fyh-stop"), env.said());
	assert.deepEqual(await clock(env, red, () => env.sent("uninstall").length), [0, 0, 1]);
});

test("so does More tools, which opens where the dots were", async t => {
	const env = await open(t, { list: [plugin("lamp", "Desk Lamp", { held: true })] });
	env.load("fy-page-kit.js");
	still(env);
	await env.press(/^Desk Lamp/);
	await env.press("More for Desk Lamp");
	let opened = 0;
	env.window.Framey.open = () => opened++;
	assert.deepEqual(await clock(env, env.find("More tools"), () => opened), [0, 0, 1]);
});

test("so does the yes to a plugin that works inside Steam", async t => {
	const ask = { title: "Desk Lamp", yes: "Yes, turn it on", no: "Not now", answer: "your games", out: [] };
	const env = await open(t, {
		list: [plugin("lamp", "Desk Lamp", { enabled: false })],
		enable: arg => (arg && arg.yes ? { ok: true } : { error: "x", ask }),
	});
	watchPresses(env);
	env.real = true;
	env.load("fy-page-kit.js");
	still(env);
	await env.press("Desk Lamp", "switch");
	const said = () => env.calls.filter(x => x.method === "enable" && x.arg.yes).length;
	assert.deepEqual(await clock(env, env.find(ask.yes), said), [0, 0, 1]);
});
