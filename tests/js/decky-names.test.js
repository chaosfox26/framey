"use strict";
// Fixed values, class names and the window that plugins ask @decky/ui for.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { withBoth, openPlugin, panel } = require("./decky-renderers.cjs");

// Every value the store survey of 28 December 2026 saw a plugin read, with Steam's number.
const SEEN = {
	OK: 1,
	CANCEL: 2,
	SECONDARY: 3,
	OPTIONS: 4,
	BUMPER_LEFT: 5,
	BUMPER_RIGHT: 6,
	TRIGGER_LEFT: 7,
	TRIGGER_RIGHT: 8,
	DIR_UP: 9,
	DIR_DOWN: 10,
	DIR_LEFT: 11,
	DIR_RIGHT: 12,
	SELECT: 13,
	START: 14,
	REAR_LEFT_UPPER: 23,
	REAR_LEFT_LOWER: 24,
	REAR_RIGHT_UPPER: 25,
	REAR_RIGHT_LOWER: 26,
};

withBoth(test, "every controller button the store's plugins name has Steam's number", async (t, create) => {
	const e = await openPlugin(t, create, panel(`null`));
	for (const [name, number] of Object.entries(SEEN)) {
		assert.equal(e.realm.DFL.GamepadButton[name], number, name);
		assert.equal(e.realm.DFL.GamepadButton[number], name);
	}
	assert.equal(e.realm.DFL.QuickAccessTab.Decky, 999);
	assert.deepEqual(e.host.status().unsupported, []);
});

withBoth(test, "a value that is not on the list fails with its name", async (t, create) => {
	const e = await openPlugin(t, create, panel(`null`));
	assert.throws(() => e.realm.DFL.GamepadButton.WARP, /DFL\.GamepadButton\.WARP/);
	assert.throws(() => e.realm.DFL.QuickAccessTab.Holo, /DFL\.QuickAccessTab\.Holo/);
	assert.deepEqual(e.host.status().unsupported, ["DFL.GamepadButton.WARP", "DFL.QuickAccessTab.Holo"]);
	assert.equal(e.realm.DFL.GamepadButton[99], undefined);
	assert.equal(typeof JSON.stringify(e.realm.DFL.GamepadButton), "string");
});

withBoth(test, "findModule answers from Framey's own lists only", async (t, create) => {
	const e = await openPlugin(t, create, panel(`null`)),
		{ findModule } = e.realm.DFL;
	const found = findModule(m => typeof m === "object" && m.TabCount && m.TabTitle);
	assert.equal(typeof found.TabCount, "string");
	assert.deepEqual(e.host.status().unsupported, []);
	assert.equal(
		findModule(m => m.SomethingElse),
		undefined,
	);
	assert.equal(
		findModule(m => m.deep.inside),
		undefined,
		"A test written for another part of Steam",
	);
	assert.deepEqual(e.host.status().unsupported, ["modules.findModule"]);
});

withBoth(test, "a pop-up opens in the window findSP names", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(`h("button",{onClick:()=>DFL.showModal(h(DFL.ModalRoot,null,"in the pop-up"),DFL.findSP())},"Open")`),
	);
	assert.equal(e.realm.DFL.findSP(), e.realm);
	e.click(e.find("main button"));
	assert.match(e.find("dialog").textContent, /in the pop-up/);
	assert.equal(e.host.status().dialogCount, 1);
});

withBoth(test, "Steam's own words are looked up without a fault, and fall back to plain English", async (t, create) => {
	const word = `(key,fallback)=>LocalizationManager.m_mapTokens.get(key)??LocalizationManager.m_mapFallbackTokens.get(key)??fallback??key`;
	const e = await openPlugin(
		t,
		create,
		panel(`h("p",null,word("Settings_Bluetooth_Connected"),"|",word("Unknown_Name","mine"),"|",word("Unknown_Name"))`, `const word=${word}`),
	);
	assert.equal(e.text(), "Connected|mine|Unknown_Name");
	assert.deepEqual(e.host.status().unsupported, []);
});

withBoth(test, "looking whether React came as a module is no missing part", async (t, create) => {
	const e = await openPlugin(t, create, panel(`String(window.SP_REACT.__esModule)`));
	assert.equal(e.text(), "undefined");
	assert.deepEqual(e.host.status().unsupported, []);
});

withBoth(test, "a page list whose pages name their address shows its pages", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`h(DFL.SidebarNavigation,{title:"Info",showTitle:true,pages:[{title:"One",content:"first",route:"/a/one"},{title:"Two",content:"second",route:"/a/two"}]})`,
		),
	);
	e.click(e.all("[role=tab]")[1]);
	assert.match(e.text(), /second/);
	assert.deepEqual(e.host.status().unsupported, []);
	assert.equal(e.host.status().panel, "mounted");
});
