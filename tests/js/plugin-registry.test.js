"use strict";
/* What a plugin is given when it registers, and that all of it stops with the plugin. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { makeDom, TOK } = require("./harness");

const boot = t => {
	const env = makeDom({ loadFiles: ["fy-api.js", "fy-ui.js", "fy-pages.js"] });
	t.after(() => env.window.close());
	env.FY = env.window.Framey;
	env.bind = id => env.window.__bindFramey(id, "tok-" + id + "-0000", { name: id });
	return env;
};

test("Framey.onPanel stops with the plugin that asked for it", t => {
	const env = boot(t),
		handle = env.bind("a"),
		seen = [];
	handle.register({ render() {} });
	handle.onPanel(open => seen.push(open));
	const off = handle.onPanel(open => seen.push("removed " + open));
	off();
	env.FY.toggle();
	env.FY.dispose("a", TOK);
	env.FY.toggle();
	assert.deepEqual(seen, [true]);
});

test("Framey.onPanel works before the plugin registers and still stops with it", t => {
	const env = boot(t),
		handle = env.bind("a"),
		seen = [];
	handle.onPanel(open => seen.push(open));
	handle.register({ render() {} });
	env.FY.toggle();
	env.FY.dispose("a", TOK);
	env.FY.toggle();
	assert.deepEqual(seen, [true]);
});

test("Framey.notify from a plugin carries its name and leaves with it", t => {
	const env = boot(t),
		handle = env.bind("a");
	handle.register({ render() {} });
	handle.notify({ title: "Rain soon" });
	assert.match(env.document.body.textContent, /From your plugin: a.*Rain soon/s);
	env.FY.dispose("a", TOK);
	assert.doesNotMatch(env.document.body.textContent, /Rain soon/);
});

test("reopening the panel closes a plugin page before drawing it again", t => {
	const env = boot(t),
		seen = [];
	const api = env.bind("a").register({ render() {} });
	api.pages.register({ id: "live", render: () => void seen.push("render"), onclose: () => void seen.push("close") });
	env.FY.open("a:live");
	env.FY.toggle();
	env.FY.toggle();
	assert.deepEqual(seen, ["render", "close", "render"]);
});
