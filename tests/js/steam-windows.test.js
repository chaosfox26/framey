"use strict";
// Whether a person has just pressed something in one of Steam's windows.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createFrameySteamWindows } = require("../../inside_steam/steam-windows.js");
globalThis.createFrameyHeadset = require("../../fy-headset.js").createFrameyHeadset; // In Steam all are one script.
globalThis.createFrameySteamNews = require("../../fy-steam-news.js").createFrameySteamNews;
const { createFrameyRoomApi } = require("../../inside_steam/room-api.js");

const win = isActive => ({ document: { head: {}, title: "SP" }, navigator: { userActivation: { isActive } } });

test("a press is what the browser says of Steam's own windows, or the controller's button at this moment", () => {
	const steam = win(true),
		main = win(false),
		menu = win(false);
	steam.g_PopupManager = { GetPopups: () => [{ window: menu }] };
	const { pressed } = createFrameySteamWindows({ window: steam, layout: { mainWindow: () => main } });
	assert.equal(pressed(), false, "Framey's own calls count as a press in Steam's hidden page");
	menu.navigator.userActivation.isActive = true;
	assert.equal(pressed(), true);
	menu.navigator.userActivation.isActive = false;
	for (const [type, is] of Object.entries({ click: true, vgp_onok: true, keydown: true, mousemove: false, message: false })) {
		steam.event = { type };
		assert.equal(pressed(), is, type);
	}
	steam.event = undefined;
	delete main.navigator;
	assert.equal(pressed(), false);
});

test("a plugin's question says that it comes from inside Steam and whether somebody pressed", () => {
	const sent = [];
	let is = true;
	const { api } = createFrameyRoomApi({
		id: "art",
		key: "k",
		world: globalThis,
		send: text => sent.push(JSON.parse(text)),
		pressed: () => is,
	});
	api.files.choose({ folder: true, inside: false, pressed: "made up" });
	is = false;
	const now = performance.now();
	try {
		performance.now = () => now + 6000;
		api.files.choose({ pressed: true });
		is = true;
		api.call("where", []);
		is = false;
		api.files.choose({});
	} finally {
		delete performance.now;
	}
	assert.deepEqual(
		sent.filter(x => x.core).map(x => [x.core, x.a]),
		[
			["files_choose", { folder: true, inside: true, pressed: true }],
			["files_choose", { inside: true, pressed: false }],
			["files_choose", { inside: true, pressed: true }],
		],
	);
});

/* A plugin's room on a clock that is moved by hand. `handling`: the press that Steam's page has in hand. */
function opened(t) {
	const e = { handling: undefined, sent: [], now: 1000 };
	const { isPress } = createFrameySteamWindows({ window: {}, layout: {} });
	t.mock.method(performance, "now", () => e.now);
	const world = Object.assign(Object.create(globalThis), { event: undefined });
	const line = createFrameyRoomApi({
		id: "art",
		key: "k",
		world,
		send: text => e.sent.push(JSON.parse(text)),
		pressed: () => true, // Somebody presses something in Steam all the time.
		handling: () => e.handling,
		isPress,
	});
	e.api = line.api;
	const during = (at, event, work) => {
		at.now(event);
		try {
			return work();
		} finally {
			at.now(undefined);
		}
	};
	const steams = { now: it => (e.handling = it) },
		own = { now: it => (world.event = it) };
	const live = more => ({ type: "click", eventPhase: 2, ...more });
	/* The plugin's handler is called in Steam's page, which tells the room (room-guards.js), or in its own window. */
	e.press = (work = () => {}, more) => during(steams, live(more), () => (e.api._pressed(), work()));
	e.steamsOwn = (work, more) => during(steams, live(more), work);
	e.pressInRoom = (work, more) => during(own, live(more), work);
	e.go = () => e.api._toPlace({ place: "library" });
	e.places = () => e.sent.filter(it => it.core === "steam_open").length;
	e.answer = out => line.hear(JSON.stringify({ n: e.sent.at(-1).n, out }));
	e.close = line.close;
	e.hear = said => line.hear(JSON.stringify(said));
	return e;
}
test("a press on one of its messages is told to the plugin, and opens one place", async t => {
	const e = opened(t);
	const pressed = [];
	e.api.steam.notify({ title: "Tea", picture: "done.png", onPress: () => pressed.push("own") }).catch(() => {});
	e.api.notify({ title: "Decky", picture: Promise.resolve("data:x"), onclose() {}, onPress: () => pressed.push("decky") });
	await new Promise(setImmediate);
	const [own, decky] = e.sent.map(it => it.a);
	assert.deepEqual({ ...own, told: "" }, { title: "Tea", picture: "done.png", told: "" });
	assert.deepEqual({ ...decky, told: "" }, { title: "Decky", picture: "data:x", told: "" });
	e.hear({ event: "steam:press", payload: "somethingelse" });
	assert.equal(e.sent.length, 2);
	await notPressed(e.go());
	e.hear({ event: "steam:press", payload: own.told });
	assert.deepEqual([e.sent.at(-1).core, e.sent.at(-1).a], ["steam_notify", { heard: own.told }]);
	e.go().catch(() => {});
	await notPressed(e.go());
	assert.equal(e.places(), 1);
	e.hear({ event: "steam:press", payload: decky.told });
	assert.deepEqual(pressed, ["own", "decky"]);
});

const notPressed = promise => assert.rejects(promise, { code: "not_pressed" });

test("a place opens by its name and with nothing else, and a refusal keeps its words", async t => {
	const e = opened(t);
	const pending = e.press(() => e.api.steam.open("settings", { page: "storage", address: "steam://run/42" }));
	assert.deepEqual([e.sent[0].core, e.sent[0].a], ["steam_open", { place: "settings", page: "storage" }]);
	e.answer({ opened: true });
	assert.deepEqual(await pending, { opened: true });
	e.now += 1000;
	const refused = e.press(() => e.api._toPlace({ address: "steam://run/42" }));
	e.answer({ error: "Framey does not open this", code: "bad_place" });
	await assert.rejects(refused, { code: "bad_place", message: "Framey does not open this" });
});

test("a press somewhere in Steam opens nothing for a plugin that only waited for one", async t => {
	const e = opened(t);
	await notPressed(e.go());
	e.steamsOwn(() => e.api.call("tick", []).catch(() => {}));
	await notPressed(e.go());
	assert.equal(e.places(), 0);
});

test("one press opens one place, also when the plugin comes back for more", async t => {
	const e = opened(t);
	e.press();
	e.go();
	await notPressed(e.go());
	/* The same press goes on: Steam's button, then its click, and the parts around the button hear of it too. */
	for (const type of ["vgp_onok", "click", "mouseup"]) e.press(() => {}, { type });
	await notPressed(e.go());
	e.now += 1000;
	await notPressed(e.go());
	e.press();
	e.go();
	assert.equal(e.places(), 2, "the next press opens the next place");
});

test("a place may come later than its press, for as long as in Framey's window", async t => {
	const e = opened(t);
	e.press();
	e.now += 4900;
	e.go();
	assert.equal(e.places(), 1);
	e.now += 1000;
	e.press();
	e.now += 5000;
	await notPressed(e.go());
	/* Quick presses on a button that opens nothing do not use up the time of the last one. */
	for (let i = 0; i < 40; i++) {
		e.now += 200;
		e.press();
	}
	e.go();
	assert.equal(e.places(), 2);
});

test("a press that the plugin hears by itself counts too, at once and when it asks its helper first", async t => {
	const e = opened(t);
	e.pressInRoom(e.go);
	e.now += 1000;
	e.pressInRoom(() => e.api.call("which", []).catch(() => {}));
	e.now += 800;
	e.go();
	assert.equal(e.places(), 2);
});

test("an event that is over, or that is no press, opens nothing", async t => {
	const e = opened(t);
	/* A plugin that writes `event = …` without a name of its own leaves the event there for ever. */
	for (const more of [{ eventPhase: 0 }, { type: "mousemove" }, { type: "focus" }]) {
		e.press(() => {}, more);
		await notPressed(e.go());
		await notPressed(e.pressInRoom(e.go, more));
	}
	assert.equal(e.places(), 0);
});

test("a game that is not in the library leaves the press for its store page, once", async t => {
	const e = opened(t);
	const chain = e
		.press(() => e.api.steam.open("game", { appId: 9 }))
		.catch(error => (assert.equal(error.code, "not_in_library"), e.api.steam.open("store", { appId: 9 })));
	e.answer({ error: "That game is not in this Steam library", code: "not_in_library" });
	await new Promise(done => setImmediate(done));
	assert.equal(e.places(), 2);
	e.answer({ opened: true });
	assert.deepEqual(await chain, { opened: true });
	await notPressed(e.go());
});

test("a place that Framey refused has opened nothing, so the next press right after it counts", async t => {
	for (const code of ["bad_place", "invalid_arguments", "place_gone"]) {
		const e = opened(t);
		const refused = e.press(() => e.api.steam.open("nowhere"));
		e.answer({ error: "No", code });
		await assert.rejects(refused, { code });
		const next = e.press(e.go);
		e.answer({ opened: true });
		assert.deepEqual(await next, { opened: true });
	}
});

test("a room that is closed takes no press any more", t => {
	const e = opened(t);
	e.close();
	e.press();
	assert.equal(e.places(), 0);
});
