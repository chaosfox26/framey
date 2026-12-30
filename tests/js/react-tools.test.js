"use strict";
/* fy-react-tools.js around a made-up tool of React's: Framey holds the only connection, and can end it. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const { ROOT, makeDom } = require("./harness");

const HEAD = fs
	.readFileSync(path.join(ROOT, "fy-react-tools.js"), "utf8")
	.trim()
	.replace(/;$/, "")
	.replace("@PAGE_ORIGIN@", "https://steamloopback.host");
/* The shape in which React's own program sends its tool: it names itself on the page, and the last lines start it. */
const TOOL = `
self["ReactDevToolsBackend"] = { initialize: () => started.push("hook"), connectToDevTools: options => started.push(options) };
;ReactDevToolsBackend.initialize();
ReactDevToolsBackend.connectToDevTools({ port: 8097, host: "somewhere.example.test", useHttps: false });`;

const page = (t, tool = TOOL) => {
	const env = makeDom();
	t.after(() => env.window.close());
	const w = env.window;
	w.eval(`var started = [], sockets = [];
		window.WebSocket = class { constructor(address) { this.address = address; this.readyState = 0; sockets.push(this); } close() { this.readyState = 3; } }`);
	env.load = () => w.eval(`(${HEAD})(function () {${tool}\n})`);
	return env;
};

test("the tool starts, over a connection to the headset itself and nowhere else", t => {
	const { window: w, load } = page(t);
	load();
	assert.equal(w.started[0], "hook");
	assert.deepEqual(
		[...w.sockets].map(x => x.address),
		["ws://127.0.0.1:8097"],
	);
	assert.equal(w.started[1].websocket, w.sockets[0], "the tool uses this one and opens none of its own");
	assert.equal(w.started[1].port, 8097);
	assert.equal(w.FrameyReactTools.on(), true);
	assert.equal("ReactDevToolsBackend" in w, false, "nothing of the tool's own name stays on Steam's page");
});
test("ending it closes the connection for good", t => {
	const { window: w, load } = page(t);
	load();
	assert.equal(w.FrameyReactTools.end(), false);
	assert.equal(w.sockets[0].readyState, 3);
	assert.equal(w.FrameyReactTools.on(), false);
	assert.equal(w.sockets.length, 1);
});
test("a tool that fails does not keep Steam's page from loading", t => {
	const { window: w, load } = page(t, "throw new Error('made up');");
	const said = [];
	w.console.error = (...words) => said.push(words.join(" "));
	assert.doesNotThrow(load);
	assert.equal(w.FrameyReactTools.on(), false);
	assert.match(said.join(), /made up/);
});
test("only Steam's own page gets it: no other address, and not twice", t => {
	const { window: w, load } = page(t);
	load();
	load();
	assert.equal(w.sockets.length, 1);
	const other = page(t);
	const code = `(${HEAD.replace("https://steamloopback.host", "https://elsewhere.example.test")})(function () {${TOOL}\n})`;
	other.window.eval(code);
	assert.equal(other.window.sockets.length, 0);
	assert.equal(other.window.FrameyReactTools, undefined);
});
test("a frame inside Steam's page does not get it", t => {
	const { window: w } = page(t);
	const frame = w.document.body.appendChild(w.document.createElement("iframe")).contentWindow;
	assert.notEqual(frame.top, frame);
	const load = own => own.eval(`(${HEAD.replace("https://steamloopback.host", own.location.origin)})(() => { window.ran = true })`);
	load(frame);
	assert.equal(frame.ran, undefined);
	load(w);
	assert.equal(w.ran, true, "the same code runs in the page itself");
});
