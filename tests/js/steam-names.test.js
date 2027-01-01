"use strict";
// What Decky plugins look for in a room, and what they hear. The searches are made-up twins of the ways in which the
// 121 plugins of the store search (read on 28 December 2026). What is not there answers undefined and is noted once.
const { test } = require("node:test"),
	assert = require("node:assert/strict");
const { open, LISTS, TABLE } = require("./steam-names-fixture.cjs");

/* Many plugins bring this helper, so the word stands in no text that Framey could read. */
const HELPER = `const seek = property => DFL.findModuleChild(m => {
	if (typeof m !== "object") return undefined;
	for (let prop in m) { try { if (m[prop][property]) return m[prop]; } catch { return undefined; } }
});`;

test("lists of style names that Steam still has are found in all the ways plugins use", () => {
	const { run, missed } = open();
	assert.equal(run(`DFL.findModule(m => typeof m === "object" && m?.LibraryItemBox && m?.Draggable && m?.Landscape).Draggable`), "steam_drag");
	assert.equal(run(`DFL.findClassModule(m => typeof m === "object" && m?.Featured && m?.LabelHeight && m?.CarouselGameLabelWrapper).LabelHeight`), "24px");
	assert.equal(run(`DFL.findClassModule(m => !!m["AppPortraitBanner"]).AppPortraitBanner`), "steam_banner");
	assert.equal(run(`DFL.findModuleChild(m => { for (const p in m) if (p === "TopCapsule") return m[p]; })`), "steam_capsule");
	assert.equal(run(`DFL.findModuleExport((value, name) => name === "CarouselGameLabelWrapper")`), "steam_label");
	assert.equal(run(`DFL.findVar((value, name) => name === "CarouselGameLabelWrapper")`), "steam_label");
	assert.equal(run(`DFL.findModuleByExport(value => value === "steam_drag").Landscape`), "steam_wide_box");
	assert.equal(run(`DFL.findClassByName("Floating")`), "steam_floating");
	assert.equal(run(`DFL.classMap.length`), LISTS.length);
	assert.equal(open().run(`DFL.findClassByName("constructor")`), undefined);
	assert.equal(run(`DFL.appDetailsHeaderClasses.FullscreenEnterStart`), "steam_enter steam_wide");
	assert.equal(run(`DFL.gamepadContextMenuClasses.Positive`), "steam_good");
	assert.equal(run(`DFL.gamepadTabbedPageClasses.TabCount`), "steam_count");
	assert.deepEqual(missed, []);
});

test("the count beside a tab gets Framey's own look, because Framey draws the pages of plugins", () => {
	const { run, missed } = open();
	assert.equal(run(`DFL.findModule(m => typeof m === "object" && m.TabCount && m.TabTitle).TabCount`), "fy-decky-tab-count");
	assert.deepEqual(missed, []);
});

const GONE = {
	"the pictures of games [Either rgSources or app must be specified]": [
		`DFL.findVar(v => typeof v === "function" && v.toString().includes("Either rgSources or app must be specified"))`,
	],
	"a way to draw on top of games [AddMinimumCompositionStateRequest]": [
		`DFL.findModuleChild(m => { for (let p in m) if (typeof m[p] === "function" && m[p].toString().includes("AddMinimumCompositionStateRequest")) return m[p]; })`,
	],
	"Steam's sounds [ToastMisc]": [`seek("ToastMisc")`],
	"Steam's sounds [GamepadUIAudio]": [`DFL.findModuleExport(e => e.GamepadUIAudio)`],
	"a way to put the headset to sleep [InitiateSleep]": [`seek("InitiateSleep")`],
	"news of when the headset sleeps or wakes [RegisterForNotifyResumeFromSuspend]": [
		`(it => DFL.findModuleExport(e => it(e)))(e => typeof e?.RegisterForNotifyResumeFromSuspend === "function")`,
	],
	"news of the page that Steam shows [m_history]": [
		`DFL.findModuleExport(e => e?.m_history !== undefined)`,
		`DFL.findModuleChild(m => { for (const p in m) if (m[p]?.m_history) return m[p].m_history; })`,
	],
	"news of the page that Steam shows [.params:]": [
		`DFL.findModuleExport(e => typeof e === "function" && e.toString().length < 200 && /\\.params:\\{\\}/.test(e.toString()))`,
	],
	"news of changes in Steam's values [fireImmediately]": [
		`DFL.findModuleExport(e => e.toString?.().includes("fireImmediately") && e.toString?.().includes("requiresObservable"))`,
	],
	"Steam's performance settings [SetPerfOverlayLevel]": [`DFL.findModuleExport(e => e.prototype?.SetPerfOverlayLevel)`],
	"Steam's list of sound devices [getActiveDeviceId]": [
		`DFL.findModuleExport(e => typeof e?.getDevices === "function" && typeof e?.getActiveDeviceId === "function")`,
	],
	"Steam's own requests to its servers [ReactQueryClient]": [`DFL.findModuleChild(x => x?.ReactQueryClient)`],
	"the look of a game's page [AppDetailsOverviewPanel]": [`DFL.findModule(m => typeof m === "object" && m?.Header && m?.AppDetailsOverviewPanel)`],
	"the look of Steam's loading sign [SpinnerLoaderContainer]": [`DFL.findClassModule(m => !!m["SpinnerLoaderContainer"])`],
	"a part of Steam that Framey does not know [Selected]": [`DFL.findClass("62645", "Selected")`],
	"a part of Steam that Framey does not know [somethingNew]": [`DFL.findModule(m => m.somethingNew)`],
	"a part of Steam that Framey does not know": [`DFL.findModule(() => false)`, `DFL.findModule(undefined)`],
	"the look of a game's page [WarpDrive]": [`DFL.appDetailsHeaderClasses.WarpDrive`],
};
for (const [words, searches] of Object.entries(GONE))
	test("not there, and said in plain words: " + words, () => {
		for (const search of searches) {
			const { run, missed } = open({ table: { ...TABLE, sounds: undefined, parts: {} } });
			assert.equal(run(HELPER + search), undefined, search);
			assert.deepEqual(missed, ["Steam: " + words], search);
		}
	});

test("when two of Steam's lists fit, the plugin hears not there, never one of the two", () => {
	const { run, missed } = open();
	assert.equal(run(`DFL.findModule(m => m.Title)`), undefined);
	assert.equal(run(`DFL.findModuleExport((value, name) => name === "Title")`), undefined);
	assert.equal(run(`DFL.findModuleChild(m => m.Title)`), undefined);
	assert.equal(run(`DFL.findClassByName("Title")`), undefined);
	assert.equal(missed.length, 4);
	const twice = open({ lists: [...LISTS, { TopCapsule: "steam_other" }] });
	assert.equal(twice.run(`DFL.appDetailsHeaderClasses.TopCapsule`), undefined);
	assert.deepEqual(twice.missed, ["Steam: the look of a game's page [TopCapsule]"]);
});

test("a newer Steam without lists, or with a list under other names, breaks nothing", () => {
	for (const lists of [[], [{ TopCapsule2: "steam_new" }]]) {
		const { run, missed } = open({ lists });
		assert.equal(run(`DFL.findClassModule(m => m.TopCapsule)`), undefined);
		assert.equal(run(`DFL.appDetailsHeaderClasses.TopCapsule`), undefined);
		assert.equal(run(`DFL.findModule(m => m.TabCount && m.TabTitle).TabTitle`), "fy-decky-tab-title");
		assert.equal(missed.length, 2);
	}
	const bare = open({ table: { ...TABLE, words: undefined, styles: undefined } });
	assert.equal(bare.run(`DFL.findModule(m => m.somethingNew)`), undefined);
	assert.deepEqual(bare.missed, ["Steam: a part of Steam that Framey does not know [somethingNew]"]);
});

test("a plugin that spoils its own window's JSON still gets the lists", () => {
	const { run } = open();
	assert.equal(run(`JSON.parse = () => { throw new Error("mine"); }; DFL.findClassModule(m => m.TopCapsule).TopCapsule`), "steam_capsule");
});

test("a name that is no text is not there, and is no error", () => {
	const { run, missed } = open();
	for (const name of ["Object.create(null)", "undefined", "Symbol('x')", "{ toString() { throw new Error('mine'); } }"]) {
		assert.equal(run(`DFL.findClass("1", ${name})`), undefined, name);
		assert.equal(run(`DFL.findClassByName(${name})`), undefined, name);
	}
	assert.ok(missed.every(it => it === "Steam: a part of Steam that Framey does not know"));
});

test("a plugin that looks for ever new things fills only so much of the report", () => {
	const { run, missed } = open();
	run(`for (let n = 0; n < 500; n++) { DFL.findModule(m => m["word" + n]); DFL.appDetailsHeaderClasses["word" + n]; }`);
	assert.ok(new Set(missed).size <= 50, String(new Set(missed).size));
	run(`DFL.findModule(m => m["word" + 1])`);
	assert.equal(missed.at(-1), "Steam: a part of Steam that Framey does not know [word1]", "a known one still counts");
});

test("without any list everything answers not there", () => {
	const { run } = open({ lists: null });
	assert.equal(run(`DFL.findModule(m => m.x)`), undefined);
	assert.equal(run(`DFL.appDetailsHeaderClasses.TopCapsule`), undefined);
});

test("writing a ready list into a log is not a search for something", () => {
	const { run, missed } = open();
	assert.ok(run(`JSON.stringify(DFL.appDetailsHeaderClasses)`).includes("TopCapsule"));
	assert.deepEqual(missed, []);
});

test("no getter on DFL belongs to a room, so the browser cannot keep a closed room through one", t => {
	const { createFrameyDeckyControls } = require("../../decky_runtime/compat/decky-controls.js"),
		{ createFrameyDeckyNames } = require("../../decky_runtime/compat/decky-names.js"),
		{ createFrameyRoomApi } = require("../../inside_steam/room-api.js");
	const lists = [{ TopCapsule: "one" }, { TopCapsule: "two" }];
	const [one, two] = lists.map(list =>
		createFrameyDeckyControls({
			React: { createElement() {}, forwardRef: it => it },
			options: {},
			navigation: {},
			provider: (_name, dfl) => dfl,
			parts: createFrameyDeckyNames({ realm: globalThis, shelf: { styles: () => [list], ready: () => list, lacks() {} } }),
		}),
	);
	const getters = it => Object.entries(Object.getOwnPropertyDescriptors(it)).filter(([, { get }]) => get);
	assert.deepEqual(getters(one).map(([name]) => name).sort(), [
		"appDetailsHeaderClasses",
		"classMap",
		"gamepadContextMenuClasses",
		"gamepadTabbedPageClasses",
	]);
	for (const [name, { get }] of getters(one)) {
		assert.equal(get, Object.getOwnPropertyDescriptor(two, name).get, name + " is the same for every room");
		assert.ok(Object.isFrozen(get), name + " carries nothing from one plugin to another");
		assert.equal(get.call({}), undefined);
	}
	assert.deepEqual([one, two].map(dfl => dfl.appDetailsHeaderClasses.TopCapsule), ["one", "two"]);
	assert.deepEqual([one, two].map(dfl => dfl.classMap[0]), lists);

	/* In Steam's page this file stands before the room's. */
	globalThis.createFrameyHeadset = require("../../fy-headset.js").createFrameyHeadset;
	globalThis.createFrameySteamNews = require("../../fy-steam-news.js").createFrameySteamNews;
	t.after(() => delete globalThis.createFrameyHeadset);
	t.after(() => delete globalThis.createFrameySteamNews);
	const { api, show } = createFrameyRoomApi({ world: globalThis });
	assert.deepEqual(getters(api), []);
	const heard = [];
	api.onVisible(on => heard.push([on, api.visible]));
	for (const on of [true, true, false]) show(on);
	assert.deepEqual(heard, [
		[true, true],
		[false, false],
	]);
});
