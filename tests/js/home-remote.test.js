"use strict";
/* Remote access in the window. The answers are made up: nothing here can turn it on. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { open, settle, later, watchPresses } = require("./home-fixture");

const now = (state, more) => ({ state, news: "", can: true, ...more });
const asked = (env, method) => env.calls.filter(c => c.method === method).map(c => c.arg);
const look = async (t, answers, options) => {
	const env = await open(t, answers, options);
	watchPresses(env);
	await env.press("Settings");
	await env.press(/^Advanced/);
	return env;
};
const said = env => env.document.body.textContent;

test("each state is said on the list and on its page, and only off can be changed", async t => {
	for (const [state, short, long] of [
		["on", "On", /can sign in.*Enable Developer Mode/],
		["now", "On", /until it restarts/],
		["later", "On again after a restart", /comes back when you restart/],
		["off", "Off", /No computer can sign in this way \(SSH\)/],
		["turning", "Turning on", /SteamOS is turning it on/],
		["unknown", "Not known", /cannot tell/],
		["constructor", "Not known", /cannot tell/],
	]) {
		const env = await look(t, { remote_state: now(state) });
		await env.press("Remote access, " + short);
		assert.match(env.said(), long);
		assert.equal(!!env.find("Turn on"), state === "off", state);
	}
});

test("it has a picture of its own, so that nobody takes it for Add a plugin", async t => {
	const env = await look(t, {});
	const picture = name => env.find(name).querySelector("svg path").getAttribute("d");
	assert.notEqual(picture(/^Remote access/), picture(/^Add a plugin/));
	assert.ok(!picture(/^Remote access/).startsWith("M8 3h8v5h5"), "the plugin's picture stands in for a name nobody knows");
});

test("a service that fails leaves the rest of the page as it is", async t => {
	const env = await look(t, { remote_state: { error: "fy_remote unavailable" } });
	assert.ok(env.find("Developer mode", "switch"));
	await env.press("Remote access, Not known");
	assert.match(env.said(), /cannot tell/);
	const without = await look(t, {}, { without: ["fy-home-remote.js"] });
	assert.ok(without.find("Developer mode", "switch"));
	assert.ok(!without.find(/^Remote access/));
});

test("only a person's yes to the question turns it on", async t => {
	const env = await look(t, { remote_state: now("off"), remote_on: now("on") });
	await env.press(/^Remote access/);
	await env.press("Turn on");
	assert.match(env.said(), /Turn on remote access\?.*also after a restart/);
	await env.press("Turn on");
	assert.deepEqual(asked(env, "remote_on"), [], "a press by a script");
	env.real = true;
	await env.press("Turn on");
	assert.deepEqual(asked(env, "remote_on"), [{ confirm: true }]);
	assert.match(env.said(), /can sign in to this headset/);
});

test("a system without a way for Framey says so and offers nothing", async t => {
	const env = await look(t, { remote_state: now("off", { can: false }) });
	await env.press(/^Remote access/);
	assert.ok(!env.find("Turn on"));
	assert.match(env.said(), /no way for Framey/);
});

test("a failure is said, and it can be tried again", async t => {
	const why = "SteamOS did not turn remote access on. Nothing was changed. Try again after a restart.";
	const env = await look(t, { remote_state: now("off"), remote_on: { error: why, code: "not_on" } });
	env.real = true;
	await env.press(/^Remote access/);
	await env.press("Turn on");
	await env.press("Turn on");
	assert.ok(env.said().includes(why), env.said());
});

test("a slow start says so, and the person can look again without starting it twice", async t => {
	const env = await look(t, { remote_state: now("off"), remote_on: now("turning") });
	env.real = true;
	await env.press(/^Remote access/);
	await env.press("Turn on");
	await env.press("Turn on");
	assert.match(env.said(), /takes longer than usual/);
	assert.doesNotMatch(env.said(), /To turn it off/);
	env.replies.remote_state = now("on");
	await env.press("Look again");
	assert.match(env.said(), /can sign in to this headset/);
	assert.equal(asked(env, "remote_on").length, 1);
});

test("turned off in Steam meanwhile: the page says so when the person comes back, and asks nothing in between", async t => {
	for (const comes of [
		env => env.window.dispatchEvent(new env.window.Event("focus")),
		env => env.document.dispatchEvent(new env.window.Event("visibilitychange")),
	]) {
		const env = await look(t, { remote_state: now("on") });
		await env.press(/^Remote access/);
		env.replies.remote_state = now("off");
		const before = asked(env, "remote_state").length;
		later(env, 600000);
		await settle();
		assert.equal(asked(env, "remote_state").length, before, "nothing asks at rest");
		comes(env);
		await settle();
		assert.match(env.said(), /No computer can sign in/);
		await env.press("Back");
		const after = asked(env, "remote_state").length;
		comes(env);
		await settle();
		assert.equal(asked(env, "remote_state").length, after, "only the page on show looks");
	}
});

test("turned on by something else meanwhile: Turn on asks nothing any more", async t => {
	const env = await look(t, { remote_state: now("off") });
	await env.press(/^Remote access/);
	env.replies.remote_state = now("on");
	await env.press("Turn on");
	assert.doesNotMatch(env.said(), /Turn on remote access\?/);
	assert.match(env.said(), /can sign in to this headset/);
});

test("a late answer does not draw over the page that the person went to", async t => {
	let answer;
	const env = await look(t, { remote_state: now("on") });
	env.replies.remote_state = () => new Promise(done => (answer = done));
	await env.press(/^Remote access/);
	await env.press("Store");
	const there = env.said();
	answer(now("on"));
	await settle();
	assert.equal(env.said(), there);
	assert.doesNotMatch(env.said(), /can sign in to this headset/);
});

const NEWS = "Remote access was turned on";
const dismiss = env => [...env.document.querySelectorAll("body *")].findLast(e => e.textContent === "Dismiss").click();
const times = env => said(env).split(NEWS).length - 1;

test("the news stays until the person dismisses it, and only that counts as read", async t => {
	const env = await open(t, { remote_state: now("on", { news: "other" }) }, { person: true });
	assert.match(said(env), /Remote access was turned on.*Not by Framey/);
	later(env, 60000);
	await settle();
	assert.equal(times(env), 1);
	await env.press("Store");
	env.window.Framey.closePanel?.();
	env.window.Framey.open("#home");
	await settle();
	assert.equal(times(env), 1, "said once, also when the window is opened again");
	assert.deepEqual(asked(env, "remote_seen"), []);
	env.real = true;
	dismiss(env);
	await settle();
	assert.equal(asked(env, "remote_seen").length, 1);
	assert.equal(times(env), 0);
});

test("a script's press on Dismiss does not count as read, so the news comes back", async t => {
	const env = await open(t, { remote_state: now("on", { news: "other" }) }, { person: true });
	dismiss(env);
	await settle();
	assert.equal(times(env), 0);
	assert.deepEqual(asked(env, "remote_seen"), []);
	env.window.Framey.open("#home");
	await settle();
	assert.equal(times(env), 1);
});

test("Steam's Developer Mode is named, and no news is no message", async t => {
	const steam = await open(t, { remote_state: now("on", { news: "steam" }) });
	assert.match(said(steam), /By Developer Mode in Steam/);
	for (const answer of [now("on"), { error: "no" }, now("on", { news: true }), now("on", { news: "constructor" })])
		assert.equal(times(await open(t, { remote_state: answer })), 0);
});
