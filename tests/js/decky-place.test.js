"use strict";
// The place in Framey's window for a plugin that runs inside Steam: it asks, shows why, and never runs the plugin.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { JSDOM } = require(path.join(process.env.FRAMEY_JSDOM || "", "node_modules/jsdom"));
const { createFrameyDeckyPlace } = require("../../decky_runtime/compat/decky-place.js");
const { createFrameyDeckyProvider } = require("../../decky_runtime/client.js");

const page = answer => {
	const { window } = new JSDOM("<main></main>");
	window.crypto.getRandomValues ??= bytes => bytes.fill(7);
	const container = window.document.querySelector("main"),
		asked = [],
		ears = { event: null, visible: null };
	const api = {
		id: "example",
		visible: true,
		events: { on: (name, fn) => ((ears.event = [name, fn]), () => (ears.event = null)) },
		onVisible: fn => ((ears.visible = fn), () => (ears.visible = null)),
	};
	const context = {
		api,
		rooms: true,
		alive: () => true,
		current: () => true,
		lost() {},
		request: async (method, arg) => (asked.push([method, arg.place]), answer()),
		cleanupRequest: (method, arg) => asked.push([method, arg.place]),
	};
	return { container, asked, ears, api, context, spot: () => container.querySelector("[data-framey-place]") };
};

test("it marks a place, says why nothing is there, and asks again when Framey has news", async () => {
	const says = [{ room: true, why: "It is starting." }, { room: true, why: "" }, { room: true, why: "It froze." }];
	const e = page(() => says.shift());
	const place = createFrameyDeckyPlace(e.context, e.container);
	assert.equal(await place.open(), true);
	const mark = e.spot().getAttribute("data-framey-place");
	assert.match(mark, /^[0-9a-f]{16}$/);
	assert.equal(e.container.textContent, "It is starting.");
	assert.equal(e.ears.event[0], "decky_room");
	await e.ears.event[1]();
	assert.equal(e.container.textContent, "");
	e.ears.visible(false);
	assert.deepEqual(e.asked.pop(), ["decky_room", ""]);
	e.ears.visible(true);
	await new Promise(setImmediate);
	assert.equal(e.container.textContent, "It froze.");
	place.dispose();
	place.dispose();
	assert.deepEqual(e.asked.slice(-2), [
		["decky_room", mark],
		["decky_room", ""],
	]);
	assert.deepEqual([e.container.childNodes.length, e.ears.event, e.ears.visible], [0, null, null]);
});

test("a panel that comes after the page has gone is taken away again", async () => {
	let answer;
	const e = page(() => new Promise(resolve => (answer = resolve)));
	const place = createFrameyDeckyPlace(e.context, e.container);
	const opening = place.open();
	place.dispose();
	answer({ room: true, why: "" });
	await opening;
	assert.deepEqual(e.asked.at(-1), ["decky_room", ""]);
	assert.equal(e.ears.event, null);
});

test("the window runs the plugin itself only when it has no room", async t => {
	let loads = 0;
	globalThis.FRAMEY_DECKY_ROOMS = true;
	globalThis.createFrameyDeckyPlace = createFrameyDeckyPlace;
	globalThis.createFrameyDeckyNotice = ({}) => ({ open: at => at, onStatus() {}, onBackend() {} });
	for (const name of ["ViewRuntime", "DeckyNavigation", "DeckyMenus", "DeckySidebar"])
		globalThis["createFramey" + name] = () => {};
	globalThis.createFrameyDeckyHost = () => ({ load: async () => loads++, status() {}, dispose() {}, icon: () => "" });
	t.after(() => Object.keys(globalThis).forEach(key => /^createFramey|^FRAMEY_/.test(key) && delete globalThis[key]));
	const descriptor = { v: 1, apiVersion: 2, name: "Example", source: "", format: "esm" };
	const mount = async (answer, change = {}) => {
		const e = page(answer);
		loads = 0;
		const handle = await createFrameyDeckyProvider()
			.attach({ ...e.context, ...change })
			.mount(e.container, descriptor);
		return { ...e, handle };
	};
	const inside = await mount(() => ({ room: true, why: "" }));
	assert.equal(loads, 0);
	assert.equal(inside.handle.status().panel, "in-steam");
	inside.handle.dispose();
	assert.deepEqual(inside.asked.at(-1), ["decky_room", ""]);
	const lost = await mount(() => Promise.reject(new Error("no answer")));
	assert.equal(loads, 0, "it may be running in Steam");
	assert.match(lost.container.textContent, /could not ask Steam/);
	const outside = await mount(() => ({ room: false }));
	assert.equal(loads, 1);
	assert.equal(outside.spot(), null);
	/* It was on its way, and then it had no room after all. */
	const says = [{ room: true, why: "It is starting." }, { room: false }, { room: false }];
	const late = await mount(() => says.shift());
	assert.deepEqual([loads, late.container.textContent], [0, "It is starting."]);
	await late.ears.event[1]();
	await new Promise(setImmediate);
	assert.deepEqual([loads, late.spot(), late.ears.event], [1, null, null]);
	const closed = [{ room: true, why: "" }, { room: false }];
	const gone = await mount(() => closed.shift());
	const hears = gone.ears.event[1];
	gone.handle.dispose();
	await hears();
	await new Promise(setImmediate);
	assert.equal(loads, 0, "its page has closed meanwhile");
	const older = await mount(() => assert.fail("not asked"), { rooms: undefined, request: async () => ({}) });
	assert.equal(loads, 1);
	assert.equal(older.spot(), null);
});
