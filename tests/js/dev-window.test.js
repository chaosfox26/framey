"use strict";
// Developer tools in the real Framey window, using only controls a person can see.
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { boot, FILES, settle } = require("./window-fixture");
const TARGET = "http://127.0.0.1:8080/devtools/inspector.html?ws=127.0.0.1:8080/page/1";
const open = async (t, change = {}, files = [...FILES, "fy-dev-window.js", "fy-dev.js"]) => {
	const hot = [];
	const replies = {
		dev_status: () => ({ enabled: true, exposure: { state: "loopback", addresses: ["127.0.0.1:8080"] }, hot }),
		list: Array.from({ length: 12 }, (_, i) => ({ id: "p" + i, name: "Plugin " + i })),
		diag: { log: "A line of the log. ".repeat(200) + "LAST LINE" },
		devtools_info: { available: true, targets: [{ name: "main", title: "Steam", url: "https://example.test/", inspector: TARGET }] },
		dev_set: ({ id, hot: on }) => {
			hot.splice(0, hot.length, ...(on ? [{ id, mode: "watch", remaining_s: 3600 }] : []));
			return { ok: true };
		},
		state_get: { prefs: { dev: { enabled: true } } },
		...change,
	};
	const w = boot(replies, files);
	t.after(() => w.close());
	w.copied = [];
	Object.defineProperty(w.env.window.navigator, "clipboard", {
		configurable: true,
		value: { writeText: text => Promise.resolve(w.copied.push(text)) },
	});
	await w.open("#developer");
	return w;
};

test("every tool is on the first page, whatever the number of plugins", async t => {
	const w = await open(t);
	for (const name of ["Run diagnostics", "Reload while you code", "Steam debug addresses", "Report to Framey"])
		assert.ok(w.control(name), name);
	assert.match(w.text(), /reachable from this device only/);
	assert.ok(w.filled().length <= 1);
});
test("diagnostics can be read to the end in a few pages, and Copy copies all of it", async t => {
	const w = await open(t);
	await w.click("Run diagnostics");
	assert.match(await w.all(), /LAST LINE/);
	await w.click("Copy");
	assert.ok(w.copied[0].endsWith("}"));
	assert.equal(JSON.parse(w.copied[0]).loader.log.slice(-9), "LAST LINE");
	assert.match(w.text(), /Copied/);
	await w.click("Back");
	assert.ok(w.control("Run diagnostics"));
});
test("a failed diagnostics run says so and offers a report", async t => {
	const w = await open(t, { diag: { error: "the log is unreadable" } });
	await w.click("Run diagnostics");
	assert.match(w.text(), /Diagnostics failed: the log is unreadable/);
	assert.ok(w.control("Report to Framey"));
});
test("reload while you code: a switch for each plugin, on the page it was pressed", async t => {
	const w = await open(t);
	await w.click("Reload while you code");
	const at = await w.find("Plugin 9");
	at.click();
	await settle();
	assert.deepEqual(w.sent("dev_set")[0].arg, { id: "p9", hot: true });
	assert.equal(w.control("Plugin 9").getAttribute("aria-checked"), "true");
	assert.match(w.text(), /60 min left/);
	(await w.find("Plugin 9")).click();
	await settle();
	assert.deepEqual(w.sent("dev_set")[1].arg, { id: "p9", hot: false });
});
test("a refused switch goes back and says why", async t => {
	const w = await open(t, { dev_set: { error: "the folder is gone" } });
	await w.click("Reload while you code");
	await w.click("Plugin 1");
	assert.equal(w.control("Plugin 1").getAttribute("aria-checked"), "false");
	assert.match(w.toasts() + w.text(), /the folder is gone/);
});
test("debug addresses are looked up only when asked, and copied exactly", async t => {
	const w = await open(t);
	assert.equal(w.sent("devtools_info").length, 0);
	await w.click("Steam debug addresses");
	assert.equal(w.sent("devtools_info").length, 1);
	await w.click("main: Steam");
	assert.deepEqual(w.copied, [TARGET]);
});
test("a debug port open to other devices is a clear warning", async t => {
	const w = await open(t, { dev_status: { enabled: true, hot: [], exposure: { state: "exposed", addresses: ["192.0.2.1:8080"] } } });
	assert.match(w.text(), /open to other devices/);
	await w.click("Debug port is open to other devices");
	assert.match(await w.all(), /192\.0\.2\.1:8080/);
	assert.match(w.text(), /Steam owns it/);
});
test("developer mode off, or a failed status, is said in words", async t => {
	const off = await open(t, { dev_status: { enabled: false, hot: [] } });
	assert.match(off.text(), /Developer mode is off/);
	const bad = await open(t, { dev_status: { error: "no link" } });
	assert.match(bad.text(), /no link/);
	assert.ok(bad.control("Run diagnostics"));
});
test("without the window look the tools still open", async t => {
	const w = await open(t, {}, [...FILES, "fy-dev.js"]);
	assert.ok(w.control("Refresh status"));
});
test("a slow answer never repaints a page the person has left", async t => {
	let answer;
	const w = await open(t, { diag: () => new Promise(done => (answer = done)) });
	await w.click("Run diagnostics");
	await w.open("#modules");
	const before = w.text();
	answer({ ok: 1 });
	await settle();
	assert.equal(w.text(), before);
});
test("Inside Steam shows what is on, and a refusal says why", async t => {
	let now = { valve: false, react: false };
	const w = await open(t, {
		inside_look: () => now,
		inside_set: change => (change.valve ? { error: "Steam has no such setting now." } : (now = { ...now, ...change })),
	});
	assert.equal(w.sent("inside_look").length, 0);
	await w.click("Inside Steam");
	assert.equal(w.control("React in the console").getAttribute("aria-checked"), "false");
	await w.click("React in the console");
	assert.deepEqual(w.sent("inside_set")[0].arg, { react: true });
	assert.equal(w.control("React in the console").getAttribute("aria-checked"), "true");
	assert.match(await w.all(), /FrameyReact\.of/);
	(await w.find("Valve's own menus")).click();
	await settle();
	assert.match(w.toasts() + w.text(), /no such setting/);
});
