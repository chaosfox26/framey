"use strict";
/* The second half of a double press must not delete a plugin from Framey's first screens. A real browser checks where
   the red button opens (tests/browser/home.spec.mjs); this checks how long it takes no press by pointer. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { open, settle } = require("./home-fixture");

test("a red button takes no press by pointer in its first half second", async t => {
	const env = await open(t, { uninstall: { ok: true } });
	env.load("fy-page-kit.js");
	let now = 1000;
	env.window.performance.now = () => now;
	const point = async e => {
		e.dispatchEvent(new env.window.MouseEvent("click", { bubbles: true, cancelable: true, detail: 1 }));
		await settle();
	};
	await env.press(/^Desk Lamp/);
	await env.press("More for Desk Lamp");
	await env.press(/^Remove/);
	const red = env.find("Remove");
	assert.ok(red.classList.contains("fyh-stop"), env.said());
	await point(red);
	now += 499;
	await point(red);
	assert.equal(env.sent("uninstall").length, 0);
	now += 1;
	await point(red);
	assert.equal(env.sent("uninstall").length, 1);
});
