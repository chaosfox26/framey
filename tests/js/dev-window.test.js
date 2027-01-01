"use strict";
// Developer tools in the real Framey window, using only controls a person can see.
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { byPerson } = require("./harness");
const { boot, FILES, settle } = require("./window-fixture");
const TARGET = "http://127.0.0.1:8080/devtools/inspector.html?ws=127.0.0.1:8080/page/1";
const open = async (t, change = {}, files = [...FILES, "fy-dev-window.js", "fy-dev.js"], runtime = {}) => {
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
	const w = boot(replies, files, [], runtime);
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
	for (const name of ["Run diagnostics", "Reload while you code", "Inspect from a computer", "Report to Framey"])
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
	await w.click("Inspect from a computer");
	await w.click("With SSH instead");
	assert.equal(w.sent("devtools_info").length, 1);
	await w.click("main: Steam");
	assert.deepEqual(w.copied, [TARGET]);
	await w.click("Back");
	assert.ok(w.control("With SSH instead"), "Back leads to where it was pressed");
});
const OPEN = { on: true, address: "192.168.1.23:7070", key: "abcd-efgh", left: 3600, pages: 0, seen: false, wrong: false };
const looking = async (t, start) => {
	let now = start;
	const w = await open(t, { inspect_look: () => now, inspect_set: ({ on }) => (now = on ? OPEN : { on: false }) });
	await w.click("Inspect from a computer");
	const news = async change => {
		now = { ...now, ...change };
		w.K.event("_core", "inspector", {});
		await settle();
	};
	return { ...w, news };
};
test("from a computer: off at first, the warning is beside the switch, and one press shows the address", async t => {
	const w = await looking(t, { on: false });
	assert.equal(w.control("Let a computer in").getAttribute("aria-checked") ?? "false", "false");
	assert.match(w.text(), /can see and control Steam/);
	assert.doesNotMatch(w.text(), /type:/);
	assert.equal(w.sent("inspect_set").length, 0);
	await w.click("Let a computer in");
	assert.deepEqual(w.sent("inspect_set")[0].arg, { on: true });
	assert.match(w.text(), /On until \d/);
	assert.match(w.text(), /192\.168\.1\.23:7070\/abcd-efgh/);
	assert.match(w.text(), /controls Steam\. Turn it off/);
	await w.click("Let a computer in");
	assert.deepEqual(w.sent("inspect_set")[1].arg, { on: false });
	assert.doesNotMatch(w.text(), /abcd/);
});
test("the page says who is there when the service says that something changed, and asks by itself never", async t => {
	const w = await looking(t, OPEN);
	assert.match(w.text(), /No computer is connected/);
	await w.news({ wrong: true });
	assert.match(w.text(), /typed it wrong/);
	await w.news({ wrong: false, seen: true });
	assert.match(w.text(), /opened the address/);
	await w.news({ pages: 1 });
	assert.match(w.text(), /1 page is open/);
	await w.news({ pages: 2 });
	assert.match(w.text(), /2 pages are open/);
	await w.news({ on: false });
	assert.doesNotMatch(w.text(), /abcd/);
	const asked = w.sent("inspect_look").length;
	await w.click("Back");
	await w.news({ on: true });
	assert.equal(w.sent("inspect_look").length, asked, "nobody asks once the page is left");
	assert.ok(w.control("Run diagnostics"));
});
test("why it could not be turned on is said, and the way with SSH stays", async t => {
	const w = await open(t, { inspect_look: { on: false }, inspect_set: { on: false, error: "This headset is in no home network now." } });
	await w.click("Inspect from a computer");
	await w.click("Let a computer in");
	assert.match(w.text(), /no home network/);
	assert.ok(w.control("With SSH instead"));
	const old = await open(t, { inspect_look: { error: "fy_inspector unavailable" } });
	await old.click("Inspect from a computer");
	assert.match(old.text(), /unavailable/);
	assert.ok(old.control("With SSH instead"));
});
test("no script can let a computer in", async t => {
	const w = await open(t, { inspect_look: { on: false }, inspect_set: OPEN }, undefined, { trusted_input: "auto" });
	await w.click("Inspect from a computer");
	await w.click("Let a computer in");
	assert.equal(w.sent("inspect_set").length, 0);
	w.env.window.addEventListener("click", byPerson, { capture: true, once: true });
	w.control("Let a computer in").click();
	await settle();
	assert.deepEqual(w.sent("inspect_set")[0].arg, { on: true });
});
test("the first page says that it is on", async t => {
	const w = await open(t, { dev_status: { enabled: true, hot: [], inspector: true } });
	assert.ok(w.control("Inspect from a computer, On. Press to see the address"));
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
		inside_set: change => (change.valve ? { ...now, error: "Steam has no such setting now." } : (now = { ...now, ...change })),
	});
	assert.equal(w.sent("inside_look").length, 0);
	await w.click("Inside Steam");
	assert.equal(w.control("React in the console").getAttribute("aria-checked"), "false");
	await w.click("React in the console");
	assert.deepEqual(w.sent("inside_set")[0].arg, { react: true });
	assert.equal(w.control("React in the console").getAttribute("aria-checked"), "true");
	assert.match(await w.all(), /FrameyReact\.of/);
	await w.click("Valve's own menus");
	assert.match(w.toasts() + w.text(), /no such setting/);
});
test("Inside Steam says who it is for, what else the menus need, and when it ends", async t => {
	const w = await open(t, { inside_look: { valve: false, react: false } });
	await w.click("Inside Steam");
	const words = await w.all();
	assert.match(words, /For makers/);
	assert.doesNotMatch(words, /leave both off/);
	assert.match(words, /Inspect from a computer/);
	assert.match(words, /Steam's own developer mode/);
	assert.match(words, /when Framey or Steam starts again/);
});
test("no script can turn on anything inside Steam, not even with the first press", async t => {
	const off = { valve: false, react: false };
	const w = await open(t, { inside_look: off, inside_set: { ...off, react: true } }, undefined, { trusted_input: "auto" });
	await w.click("Inside Steam");
	for (const name of ["Valve's own menus", "React in the console"]) {
		const control = await w.find(name);
		control.click();
		control.parentElement.firstElementChild.click();
		await settle();
		assert.equal(w.control(name).getAttribute("aria-checked"), "false");
	}
	assert.equal(w.sent("inside_set").length, 0);
	assert.match(w.toasts(), /pressed this yourself/);
	const line = (await w.find("React in the console")).parentElement.firstElementChild;
	w.env.window.addEventListener("click", byPerson, { capture: true, once: true });
	line.click();
	await settle();
	assert.deepEqual(w.sent("inside_set")[0].arg, { react: true });
});
test("React's own tools show only when the service offers them, and say first what happens to Steam", async t => {
	const off = { valve: false, react: false };
	const none = await open(t, { inside_look: off });
	await none.click("Inside Steam");
	assert.doesNotMatch(await none.all(), /own tools/);
	let now = { ...off, tools: false };
	const w = await open(t, { inside_look: () => now, inside_set: change => (now = { ...now, ...change }) });
	await w.click("Inside Steam");
	await w.click("React's own tools");
	assert.equal(w.sent("inside_set").length, 0, "nothing happens before the second press");
	const words = await w.all();
	for (const part of [/Node\.js/, /npx react-devtools/, /ssh -R 8097:127\.0\.0\.1:8097/, /Close your game/, /close and open again/, /all its rights/])
		assert.match(words, part);
	await new Promise(done => setTimeout(done, 700)); /* A choice with an effect takes no press in its first moment. */
	await w.click("Load Steam's page again");
	assert.deepEqual(w.sent("inside_set")[0].arg, { tools: true });
	await w.click("React's own tools");
	assert.deepEqual(w.sent("inside_set")[1].arg, { tools: false });
});
test("no script can load Steam's page again", async t => {
	const off = { valve: false, react: false, tools: false };
	const w = await open(t, { inside_look: off, inside_set: off }, undefined, { trusted_input: "auto" });
	const byPersonOnce = async name => {
		const e = await w.find(name);
		w.env.window.addEventListener("click", byPerson, { capture: true, once: true });
		e.click();
		await settle();
	};
	await w.click("Inside Steam");
	await byPersonOnce("React's own tools");
	await new Promise(done => setTimeout(done, 700));
	await w.click("Load Steam's page again");
	assert.equal(w.sent("inside_set").length, 0);
	assert.match(w.toasts(), /pressed this yourself/);
	await byPersonOnce("Load Steam's page again");
	assert.deepEqual(w.sent("inside_set")[0].arg, { tools: true });
});
test("a page of Steam that does not answer hides only its own switch", async t => {
	const w = await open(t, { inside_look: { react: true, error: "Steam's page is not connected now." } });
	await w.click("Inside Steam");
	assert.equal(w.control("React in the console").getAttribute("aria-checked"), "true");
	assert.equal(w.control("Valve's own menus"), undefined);
	assert.match(w.text(), /not connected/);
});
