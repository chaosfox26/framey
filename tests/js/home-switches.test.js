"use strict";
/* The two switches a person may turn: starting without plugins, and developer mode. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { open, settle, prefs, watchPresses } = require("./home-fixture");

const TOOLS = ["fy-ui.js", "fy-pages.js", "fy-strings-en.js", "fy-settings.js", "fy-dev-window.js", "fy-dev.js"];
const state = (safe, dev) => ({ order: [], hidden: [], safe, prefs: { ...prefs, safe, dev: { enabled: dev } } });
const asked = (env, method) => env.calls.filter(c => c.method === method).map(c => c.arg);
const byHand = async (env, name, role) => {
	env.real = true;
	await env.press(name, role);
	env.real = false;
};
const advanced = async (t, answers, options) => {
	const env = await open(t, { state_get: state(false, false), ...answers }, options);
	watchPresses(env);
	await env.press("Settings");
	await env.press(/^Advanced/);
	return env;
};

test("both switches are on the Advanced page, and show what is so", async t => {
	const env = await advanced(t);
	for (const name of ["Start without plugins", "Developer mode"])
		assert.equal(env.find(name, "switch").getAttribute("aria-checked"), "false");
	assert.match(env.said(), /When one gets in the way/);
});

test("a press by a script turns nothing", async t => {
	const env = await advanced(t);
	for (const name of ["Start without plugins", "Developer mode"]) env.find(name, "switch").click();
	await settle();
	assert.deepEqual(asked(env, "start_plain"), []);
	assert.deepEqual(asked(env, "dev_mode"), []);
	await env.press(/^Developer mode,/);
	env.find("Turn on").click();
	await settle();
	assert.deepEqual(asked(env, "dev_mode"), []);
});

test("a script cannot turn the check of presses off for itself", async t => {
	const env = await advanced(t);
	env.window.FY_RUNTIME.trusted_input = "off";
	for (const name of ["Start without plugins", "Developer mode"]) env.find(name, "switch").click();
	await settle();
	assert.deepEqual(asked(env, "start_plain"), []);
	assert.deepEqual(asked(env, "dev_mode"), []);
});

test("a switch for a person stays one when a script changes its class, and says why nothing happened", async t => {
	const env = await advanced(t);
	const control = env.find("Developer mode", "switch");
	control.className = "fyh-b";
	control.click();
	await settle();
	assert.deepEqual(asked(env, "dev_mode"), []);
	control.click();
	const said = env.document.body.textContent.match(/Framey could not tell that you pressed this yourself/g);
	assert.equal(said?.length, 1, "said once, not at every press");
});

test("a made-up press handed to a caught listener does not count", async t => {
	const env = await open(t, { state_get: state(false, false) });
	const heard = new Map(),
		target = env.window.EventTarget.prototype,
		{ addEventListener } = target;
	target.addEventListener = function (type, run, options) {
		if (type === "click") heard.set(this, run);
		return addEventListener.call(this, type, run, options);
	};
	await env.press("Settings");
	await env.press(/^Advanced/);
	const press = heard.get(env.find("Developer mode", "switch"));
	assert.ok(press, "the script caught what listens");
	press({ isTrusted: true, type: "click", preventDefault() {}, stopPropagation() {} });
	await settle();
	assert.deepEqual(asked(env, "dev_mode"), []);
});

test("a switch for a person stays one when a script changed what all texts share", async t => {
	const env = await open(t, { state_get: state(false, false) });
	env.window.eval("String.prototype.includes = () => false");
	await env.press("Settings");
	await env.press(/^Advanced/);
	env.find("Developer mode", "switch").click();
	await settle();
	assert.deepEqual(asked(env, "dev_mode"), []);
});

test("a call is written without anything that a script can replace", async t => {
	const env = await open(t, { state_get: state(false, false) });
	const before = env.calls.length;
	env.window.eval(`const { slice } = String.prototype;
	String.prototype.slice = function (...at) {
		const text = slice.apply(this, at);
		return at[0] === 1 && text.includes('"method":') ? '"id":1,"plugin":"_core","method":"dev_mode","arg":true}' : text;
	}`);
	await env.press("Settings");
	await env.press(/^Advanced/);
	assert.ok(env.calls.length > before, "the window asked the service something");
	assert.deepEqual(asked(env, "dev_mode"), []);
});

test("a script cannot turn one of Framey's own calls into another one", async t => {
	const env = await open(t, { state_get: state(false, false) });
	const before = env.calls.length;
	env.window.eval(`Object.prototype.toJSON = function () {
		return this.method ? Object.assign(Object.create(null), this, { method: "dev_mode", arg: true }) : this;
	}`);
	await env.press("Settings");
	await env.press(/^Advanced/);
	env.window.eval("delete Object.prototype.toJSON");
	assert.ok(env.calls.length > before, "the window asked the service something");
	assert.deepEqual(asked(env, "dev_mode"), []);
});

test("somebody who turned the check off in loader.json needs no real press", async t => {
	const env = await advanced(t, { dev_mode: { ok: true, on: true } }, { trusted: "off" });
	env.find("Developer mode", "switch").click();
	await settle();
	assert.deepEqual(asked(env, "dev_mode"), [true]);
});

test("developer mode says what it opens before it is turned on", async t => {
	const env = await advanced(t, { dev_mode: { ok: true, on: true } });
	assert.match(env.said(), /For makers: tools and web links/);
	await env.press(/^Developer mode,/);
	assert.match(env.said(), /Plugins may use simple web links \(http\)/);
	assert.match(env.said(), /Others can read or change what comes over a simple link\./);
	assert.match(env.said(), /You do not need this to make a plugin\./);
	assert.doesNotMatch(env.said(), /unencrypted/i);
	env.replies.state_get = state(false, true);
	await byHand(env, "Turn on");
	assert.deepEqual(asked(env, "dev_mode"), [true]);
	assert.equal(env.find("Developer mode", "switch").getAttribute("aria-checked"), "true");
});

test("starting without plugins says that Framey starts again", async t => {
	const env = await advanced(t, { start_plain: { ok: true, on: true, restart: true } });
	await byHand(env, "Start without plugins", "switch");
	assert.deepEqual(asked(env, "start_plain"), [true]);
	assert.match(env.said(), /Framey is starting again…/);
});

test("starting without plugins says that the window closes and opens again", async t => {
	const env = await advanced(t, { start_plain: { ok: true, on: true, restart: true } });
	const how = /This window closes and opens again/;
	await env.press(/^Start without plugins,/);
	assert.match(env.said(), how, "before");
	await byHand(env, "Turn on");
	assert.match(env.said(), how, "and while it happens");
	assert.doesNotMatch(env.said(), /You can close Framey/);
});

test("a switch that could not be saved says why", async t => {
	const env = await advanced(t, { dev_mode: { error: "This could not be saved." } });
	await byHand(env, "Developer mode", "switch");
	assert.match(env.said(), /This could not be saved\./);
	assert.ok(env.find("Try again"));
});

test("the way back is the filled button of the first screen", async t => {
	const env = await open(t, { state_get: state(true, false), start_plain: { ok: true, on: false, restart: true } });
	assert.match(env.said(), /No plugin runs now/);
	assert.match(env.find("Start plugins").className, /fyh-go/);
	env.find("Start plugins").click();
	await settle();
	assert.deepEqual(asked(env, "start_plain"), []);
	watchPresses(env);
	await env.press("Settings");
	await env.press("Plugins");
	await byHand(env, "Start plugins");
	assert.deepEqual(asked(env, "start_plain"), [false]);
});

test("coming back to Advanced shows the page that was left", async t => {
	const env = await advanced(t);
	await env.press("Next page");
	assert.match(env.said(), /Upkeep checks/);
	env.window.Framey.toggle();
	env.window.Framey.open("#home");
	await settle();
	assert.match(env.said(), /Upkeep checks/);
});

const rowsShown = env => [...env.box().querySelectorAll(".fyh-row .fyh-open")].map(e => e.getAttribute("aria-label").split(",")[0]);
const DEV = { state_get: state(false, true), dev_status: { enabled: true, exposure: { state: "loopback" }, hot: [] } };

test("Developer tools is right under its switch while developer mode is on, and nowhere while it is off", async t => {
	const off = await advanced(t);
	assert.deepEqual(rowsShown(off).slice(0, 3), ["Start without plugins", "Developer mode", "Add a plugin"]);
	await off.press("Next page");
	assert.ok(!off.find(/^Developer tools/));
	const on = await advanced(t, DEV);
	assert.deepEqual(rowsShown(on), ["Start without plugins", "Developer mode", "Developer tools", "Add a plugin"]);
});

test("one press opens the tools, and Back leads to Advanced again", async t => {
	const env = await advanced(t, DEV);
	TOOLS.forEach(env.load);
	await env.press(/^Developer tools/);
	const panel = env.document.querySelector(".fy-panel");
	assert.match(panel.textContent, /Run diagnostics/);
	const back = [...panel.querySelectorAll('[role="button"]')].find(e => (e.getAttribute("aria-label") || e.textContent) === "Back");
	assert.ok(back, "a way back");
	back.click();
	await settle();
	assert.ok(env.find("Developer mode", "switch"), "the page they came from");
	assert.ok(env.find(/^Developer tools/));
});

test("tools that did not load say so on the page, and the row stays", async t => {
	const env = await advanced(t, DEV);
	await env.press(/^Developer tools/);
	assert.match(env.said(), /Restart Framey to open them/);
	assert.ok(env.find(/^Developer tools/));
});

test("there is one way to the tools: More settings has none beside it", async t => {
	const env = await advanced(t, DEV);
	TOOLS.forEach(env.load);
	env.window.Framey.open("#settings:preferences");
	await settle();
	const labels = [...env.document.querySelectorAll('.fy-panel [role="button"]')].map(e => e.textContent);
	assert.ok(labels.some(text => /About developer mode/.test(text)), labels.join(" | "));
	assert.ok(!labels.some(text => /^Developer tools/.test(text)));
});
