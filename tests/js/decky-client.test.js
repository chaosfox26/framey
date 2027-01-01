"use strict";
// What a person reads above an imported plugin's page, with a stand-in for the page itself.
const { test } = require("node:test");
globalThis.FRAMEY_DECKY_ROOMS = false; // Put before it by runtime.py.
const assert = require("node:assert/strict");
const path = require("node:path");
const { JSDOM } = require(path.join(process.env.FRAMEY_JSDOM || "", "node_modules/jsdom"));
const { createFrameyDeckyProvider } = require("../../decky_runtime/client.js");
const { createFrameyDeckyNotice } = require("../../decky_runtime/compat/decky-notice.js");

test("above a plugin that works stands nothing; it says when it starts, was refused, or something is missing", async t => {
	let shown;
	for (const name of [
		"ViewRuntime",
		"DeckyNavigation",
		"DeckyMenus",
		"DeckySidebar",
		"DeckyModules",
		"DeckyAssets",
		"DeckyHost",
	])
		globalThis["createFramey" + name] = () => {};
	globalThis.createFrameyDeckyNotice = createFrameyDeckyNotice;
	globalThis.createFrameyDeckyHost = (api, options) => {
		shown = options;
		return { load: async () => options.onStatus({ panel: "mounted", unsupported: [] }), status() {}, dispose() {} };
	};
	t.after(() => Object.keys(globalThis).forEach(key => key.startsWith("createFramey") && delete globalThis[key]));
	const container = new JSDOM("<main></main>").window.document.querySelector("main");
	const { mount } = createFrameyDeckyProvider().attach({
		api: { id: "example" },
		alive: () => true,
		current: () => true,
		request: async () => ({}),
		cleanupRequest() {},
		lost() {},
	});
	const descriptor = { v: 1, apiVersion: 2, name: "Example", source: "", format: "esm" };
	await mount(container, descriptor);
	const line = () => container.firstChild.textContent;
	const empty = () => line() === "" && container.firstChild.style.display === "none";
	assert.ok(empty());
	shown.onBackend("starting", "");
	assert.equal(container.firstChild.style.display, "");
	assert.equal(line(), "This plugin is starting. That can take a few seconds.");
	shown.onStatus({ panel: "mounted", unsupported: ["layout.overflow"] });
	assert.match(line(), /is starting/);
	shown.onBackend("failed", "There is no room to start this plugin yet.");
	assert.equal(line(), "There is no room to start this plugin yet.");
	shown.onBackend("ready", "");
	assert.equal(line(), "Scroll to see everything.");
	shown.onStatus({ panel: "mounted", unsupported: ["layout.overflow", "modules.findModule"] });
	assert.equal(line(), "Part of this plugin may not work in Framey. Scroll to see everything.");
	shown.onStatus({ panel: "mounted", unsupported: [] });
	assert.ok(empty());
	const news = "This plugin's older files were moved to their new place.";
	let read = 0;
	shown.onBackend("starting");
	shown.onNews(news, () => read++);
	assert.equal(read, 0, "other words stand there");
	shown.onBackend("ready");
	assert.equal(line(), news);
	assert.equal(read, 1, "a person can read it now");
	shown.onStatus({ panel: "mounted", unsupported: ["layout.overflow"] });
	assert.equal(line(), "Scroll to see everything. " + news);
	const old = shown;
	await mount(container, descriptor);
	old.onBackend("starting", "");
	old.onNews(news, () => read++);
	assert.equal(read, 1, "its page has gone");
	assert.ok(empty());
});

/* The part of the runtime that asks for a picture of the icon, with stand-ins for the service and the page. */
const opened = async (t, answer, icon) => {
	const asked = [];
	for (const name of ["ViewRuntime", "DeckyNavigation", "DeckyMenus", "DeckySidebar"])
		globalThis["createFramey" + name] = () => {};
	globalThis.createFrameyDeckyNotice = createFrameyDeckyNotice;
	let drawn = 0;
	globalThis.createFrameyDeckyHost = () => ({
		load: async () => {},
		status() {},
		dispose() {},
		icon: async () => {
			drawn++;
			return icon();
		},
	});
	t.after(() => Object.keys(globalThis).forEach(key => key.startsWith("createFramey") && delete globalThis[key]));
	let alive = true;
	const client = createFrameyDeckyProvider().attach({
		api: { id: "example" },
		alive: () => alive,
		current: () => true,
		request: async (method, arg) => {
			asked.push([method, arg]);
			return answer(arg);
		},
		cleanupRequest() {},
		lost() {},
	});
	const container = new JSDOM("<main></main>").window.document.querySelector("main");
	await client.mount(container, { v: 1, apiVersion: 2, name: "Example", source: "", format: "esm" });
	const settle = () => new Promise(done => setImmediate(done));
	return { asked, drawn: () => drawn, settle, end: () => (alive = false) };
};

test("the icon is drawn once, when Framey has none yet", async t => {
	const e = await opened(t, () => ({ wanted: true }), () => "data:made-up");
	await e.settle();
	assert.deepEqual(e.asked, [
		["decky_icon", {}],
		["decky_icon", { picture: "data:made-up" }],
	]);
	const again = await opened(t, () => ({ wanted: false }), () => "data:made-up");
	await again.settle();
	assert.deepEqual(again.asked, [["decky_icon", {}]]);
	assert.equal(again.drawn(), 0);
});

test("without a picture, without an answer, or with the page gone, nothing is sent and nothing breaks", async t => {
	const none = await opened(t, () => ({ wanted: true }), () => "");
	await none.settle();
	assert.equal(none.asked.length, 1);
	const older = await opened(t, () => Promise.reject(new Error("An older Framey")), () => "data:made-up");
	await older.settle();
	assert.equal(older.drawn(), 0);
	const gone = await opened(t, () => ({ wanted: true }), () => {
		gone.end();
		return "data:made-up";
	});
	await gone.settle();
	assert.equal(gone.asked.length, 1);
});

test("a page that breaks after it opened says so, and Framey hears once why", async t => {
	let shown;
	const heard = [];
	for (const name of ["ViewRuntime", "DeckyNavigation", "DeckyMenus", "DeckySidebar"])
		globalThis["createFramey" + name] = () => {};
	globalThis.createFrameyDeckyNotice = createFrameyDeckyNotice;
	globalThis.createFrameyDeckyHost = (api, options) => {
		shown = options;
		return { load: async () => options.onStatus({ panel: "mounted", unsupported: [] }), status() {}, dispose() {} };
	};
	t.after(() => Object.keys(globalThis).forEach(key => key.startsWith("createFramey") && delete globalThis[key]));
	const container = new JSDOM("<main></main>").window.document.querySelector("main");
	const open = extra =>
		createFrameyDeckyProvider()
			.attach({
				api: { id: "example" },
				alive: () => true,
				current: () => true,
				request: async () => ({}),
				cleanupRequest() {},
				lost() {},
				...extra,
			})
			.mount(container, { v: 1, apiVersion: 2, name: "Example", source: "", format: "esm" });
	const line = () => container.firstChild.textContent;
	await open({ broke: why => heard.push(why) });
	assert.deepEqual(heard, []);
	shown.onBackend("starting", ""); // It breaks while its Python part starts, and nobody takes these words back.
	const broken = {
		panel: "failed",
		unsupported: [],
		failure: "made-up mistake",
		errors: ["an earlier one", "made-up mistake", "goodbye failed"],
	};
	shown.onStatus(broken);
	shown.onStatus(broken);
	assert.equal(line(), "This page stopped working. Leave it and open it again.");
	assert.deepEqual(heard, ["made-up mistake"]);
	await open({}); // A Framey from before has no ear for it.
	shown.onStatus(broken);
	assert.match(line(), /stopped working/);
	await open({ broke: why => heard.push(why), opened: () => heard.push("opened") });
	shown.onStatus({ panel: "mounted", unsupported: [], errors: [] });
	shown.onStatus({ panel: "disposed", unsupported: [], errors: ["an earlier one"] });
	assert.deepEqual(heard, ["made-up mistake", "opened"], "once, and leaving is no break");
});
