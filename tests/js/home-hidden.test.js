"use strict";
/* A plugin that was hidden from the launcher stays hidden when it is removed and installed again. Without a word
   about it, the install looks as if it had failed. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { settle, plugin, prefs, open, installRain } = require("./home-fixture");

const HIDDEN = /It is hidden from the launcher, as you chose/;
const rebuilt = env => ({ memory: { ...env.window.localStorage }, session: { ...env.window.sessionStorage } });
const answers = (hidden, more = {}) => {
	const state = { order: ["clock", "rain"], hidden: [...hidden], prefs };
	return {
		list: [plugin("clock", "Night Clock"), plugin("rain", "Rain Window")],
		state_get: () => ({ ...state }),
		mod_hide: ({ id, hidden: on }) => {
			state.hidden = on ? [...state.hidden, id] : state.hidden.filter(x => x !== id);
			return { ok: true };
		},
		...more,
	};
};

test("after installing a hidden plugin again, one press shows it in the launcher", async t => {
	const now = answers(["rain"]);
	const env = await installRain(t, { ok: "rain" }, now);
	assert.match(env.said(), /Ready to use/);
	assert.match(env.said(), HIDDEN);
	/* An install makes the service load the window again. It says the same then. */
	const next = await open(t, now, rebuilt(env));
	assert.match(next.said(), /Ready to use/);
	assert.match(next.said(), HIDDEN);
	await next.press("Show it");
	assert.deepEqual(next.sent("mod_hide")[0].arg, { id: "rain", hidden: false });
	assert.match(next.said(), /It is no longer hidden/);
	assert.doesNotMatch(next.said(), HIDDEN);
	assert.equal(next.find("Show it"), undefined);
});

test("it is said as well when the window is loaded again before the plugin list has answered", async t => {
	for (const [hidden, words] of [
		[["rain"], HIDDEN],
		[[], /Rain Window is ready/],
	]) {
		const now = answers(hidden);
		const env = await installRain(t, { ok: "rain" }, { ...now, list: null });
		const next = await open(t, now, rebuilt(env));
		assert.match(next.said(), words);
		assert.equal(Boolean(next.find(/^Night Clock/)), !hidden.length, "the list, only when nothing has to be said");
	}
});

test("it is said as well when Framey was closed during the install", async t => {
	const env = await installRain(t, null, answers(["rain"]));
	const later = await open(t, answers(["rain"]), { memory: { fyHome: env.window.localStorage.getItem("fyHome") } });
	assert.match(later.said(), /Ready to use/);
	assert.match(later.said(), HIDDEN);
	assert.ok(later.find("Show it"));
});

test("a plugin that is not hidden leads to the list, as before", async t => {
	const env = await installRain(t, { ok: "rain" }, answers(["clock"]));
	assert.match(env.said(), /Rain Window is ready/);
	assert.ok(env.find(/^Night Clock/), "the list is there");
	await env.press(/^Rain Window/);
	assert.doesNotMatch(env.said(), HIDDEN);
	assert.equal(env.find("Show it"), undefined);
});

test("nothing is said where showing the plugin would not help", async t => {
	for (const more of [
		{ enabled: false },
		{ fail: { msg: "It broke" } },
		{ has_page: false },
		{ pending: true },
		{ decky_runtime_available: false },
	]) {
		const env = await open(t, answers(["rain"], { list: [plugin("rain", "Rain Window", more)] }));
		await env.press(/^Rain Window/);
		assert.doesNotMatch(env.said(), HIDDEN, JSON.stringify(more));
		assert.equal(env.find("Show it"), undefined);
	}
});

test("when it cannot be shown, that is said and the button stays", async t => {
	const env = await installRain(t, { ok: "rain" }, answers(["rain"], { mod_hide: { error: "Disk is full" } }));
	await env.press("Show it");
	await settle();
	assert.match(env.said(), /Disk is full/);
	assert.ok(env.find("Show it"));
});
