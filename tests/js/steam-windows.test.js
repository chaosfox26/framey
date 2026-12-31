"use strict";
// Whether a person has just pressed something in one of Steam's windows.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createFrameySteamWindows } = require("../../inside_steam/steam-windows.js");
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
