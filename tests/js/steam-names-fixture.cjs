"use strict";
// A made-up Steam and one plugin's room, as two windows of their own, with Framey's search code running in Steam's.
// Every object of this Steam is known to `steams`, and every text in it holds MARK, so a leak of either is seen.
const vm = require("node:vm"),
	fs = require("node:fs"),
	path = require("node:path");
const read = name => fs.readFileSync(path.resolve(__dirname, "../..", name), "utf8");
const TABLE = JSON.parse(read("inside_steam/layout-table.json"));
const MARK = "made-up-login";

const LISTS = [
	{ TabCount: "steam_count", TabTitle: "steam_title", GamepadTabbedPage: "steam_tabs", Floating: "steam_floating" },
	{ TopCapsule: "steam_capsule", FullscreenEnterStart: "steam_enter steam_wide", Title: "steam_header_title" },
	{ Featured: "steam_featured", LabelHeight: "24px", CarouselGameLabelWrapper: "steam_label" },
	{ LibraryItemBox: "steam_box", Draggable: "steam_drag", Landscape: "steam_wide_box", AppPortraitBanner: "steam_banner" },
	{ BasicContextMenuModal: "steam_menu", Positive: "steam_good", Title: "steam_menu_title" },
];

/* Everything that belongs to a window from the start: its Object, Array and so on, and their prototypes. */
const born = window => {
	const all = new Set();
	const add = it => {
		if (it === null || (typeof it !== "object" && typeof it !== "function") || all.has(it)) return;
		all.add(it);
		add(Object.getPrototypeOf(it));
		for (const key of Reflect.ownKeys(it)) {
			const { value, get, set } = Object.getOwnPropertyDescriptor(it, key);
			for (const one of [value, get, set]) add(one);
		}
	};
	add(vm.runInContext("globalThis", window));
	return all;
};

/* Steam's page, as far as searches could ever lead to it. `steam.said` hears what Steam was asked to do, `steam.fire`
 * lets something happen in it, and `steam.ears()` counts who still listens. */
const STEAM = `
	var said = [], clock = 0, performance = { now: () => clock }, location = { origin: "https://made.up" };
	var document = { querySelectorAll: () => [{ localName: "script", src: "https://made.up/library.js" }] };
	const ears = { sleep: new Set(), wake: new Set(), page: new Set(), value: new Set() };
	const hears = kind => fn => { ears[kind].add(fn); return { unregister() { ears[kind].delete(fn); } }; };
	class Store {
		constructor() { this.m_strAccountName = "${MARK}"; }
		get TabCount() { return "${MARK}"; }
		get TabTitle() { return "${MARK}"; }
		GetToken() { return "${MARK}"; }
	}
	var loginStore = new Store();
	const way = {
		owner: loginStore,
		location: { pathname: "/library/home", state: { account: loginStore }, key: "${MARK}" },
		listen(fn) { ears.page.add(fn); return () => ears.page.delete(fn); },
		push(to) { said.push("push " + to); },
	};
	const mainWindow = { BrowserWindow: { owner: loginStore }, m_history: way };
	const sounds = {
		owner: loginStore,
		PlayNavSound(number, now) { said.push("sound " + number + (this === sounds ? "" : " alone")); return loginStore; },
		AudioPlaybackManager: {
			owner: loginStore,
			PlayAudioURL(address) { said.push("play " + address); if (address.includes("broken")) throw new Error("${MARK}"); return { owner: loginStore }; },
		},
	};
	var SteamUIStore = { login: loginStore, GamepadUIAudio: sounds, WindowStore: { VRGamepadUIMainWindowInstance: mainWindow } };
	var SteamClient = {
		System: { RequestSuspend() { said.push("SLEEP"); } },
		User: {
			store: loginStore, GetToken: () => "${MARK}",
			RegisterForPrepareForSystemSuspendProgress: hears("sleep"), RegisterForResumeSuspendedGamesProgress: hears("wake"),
			StartSuspend() { said.push("SLEEP"); },
		},
	};
	var SuspendResumeStore = { InitiateSleep() { said.push("SLEEP"); }, BlockSuspendAction() { said.push("AWAKE"); } };
	/* In the form of the one that Steam has. It tells whoever listens about itself, and through that about all of Steam. */
	var value = 1, asked = null;
	function reaction(look, tell, options) {
		const about = { owner: loginStore, observing_: [loginStore], dispose() { ears.value.delete(run); } };
		asked = options;
		let old = look(about);
		const run = () => {
			const was = old, now = look(about);
			if ((options?.equals ?? Object.is)(was, now, about)) return;
			old = now;
			tell(now, was, about);
		};
		ears.value.add(run);
		if (options?.fireImmediately) tell(old, undefined, about);
		const stop = () => ears.value.delete(run);
		stop.about = about; // requiresObservable
		return stop;
	}
	var files = { r: reaction, x: loginStore };
	var set = now => { value = now; fire("value"); };
	var fire = (kind, what = { state: 2, owner: loginStore }) => [...ears[kind]].map(fn => fn(what));
	var turn = pathname => { way.location = { pathname, state: { account: loginStore } }; fire("page", way.location); };
	var count = () => ears.sleep.size + ears.wake.size + ears.page.size + ears.value.size;
	var mainWindowAnew = pathname => {
		const anew = { ...way, location: { pathname }, listen(fn) { ears.page.add(fn); return () => ears.page.delete(fn); } };
		turn = to => { anew.location = { pathname: to }; fire("page", anew.location); };
		SteamUIStore.WindowStore = { VRGamepadUIMainWindowInstance: { BrowserWindow: {}, m_history: anew } };
	};
	var mainWindowOf = there => { SteamUIStore.WindowStore = there ? { VRGamepadUIMainWindowInstance: mainWindow } : {}; };
`;

/* `change`: code that runs in Steam before Framey looks at it, for a newer or a slower Steam. */
function open({ lists = LISTS, table = TABLE, change = "" } = {}) {
	const steam = vm.createContext({}),
		room = vm.createContext({}),
		later = [];
	vm.runInContext(STEAM, steam);
	vm.runInContext(change, steam);
	const steams = born(steam),
		missed = [],
		refused = [],
		failures = [];
	/* Framey's own code runs in Steam's window, so all of that window is in its reach. */
	/* Strict, as page_code.py puts it into Steam: otherwise a plugin's function could ask who called it. */
	const files = ["inside_steam/find-parts.js", "inside_steam/layout.js", "inside_steam/steam-data.js", "decky_runtime/steam/part-views.js", "decky_runtime/compat/decky-names.js"];
	const make = vm.runInContext(
		`(() => { "use strict"; ${files.map(read).join("\n")}\nreturn { createFrameyLayout, createFrameySteamData, createFrameyPartViews, createFrameyDeckyNames }; })()`,
		steam,
	);
	const window = vm.runInContext("globalThis", steam),
		roomWindow = vm.runInContext("globalThis", room);
	const wait = (fn, ms) => {
		const one = { fn, ms };
		later.push(one);
		return () => later.splice(later.indexOf(one), later.includes(one) ? 1 : 0);
	};
	const layout = make.createFrameyLayout({ window, table, wait, importFile: async () => steam.files });
	/* As the room's guards do it: an error of the plugin stays with the plugin. Other functions they leave as they are. */
	const lend = (fn, _kind, pass) => {
		if (!(fn instanceof roomWindow.Function)) return fn;
		return (...what) => {
			try {
				return fn(...(pass ? what.map(pass.in) : what));
			} catch (error) {
				failures.push(error.message);
			}
		};
	};
	const data = make.createFrameySteamData({ window, room: roomWindow, lend, note: (kind, name) => refused.push(kind + " " + name) });
	room.SteamClient = data.names.SteamClient();
	Object.defineProperty(room, "appStore", { get: data.names.appStore, configurable: true });
	Object.defineProperty(room, "value", { get: () => steam.value }); // A number that Steam changes.
	const shelf = make.createFrameyPartViews({
		room: roomWindow,
		table,
		lists: JSON.stringify(lists),
		layout,
		lend,
		blank: vm.runInContext("() => function () {}", room), // As the first script of a room makes it.
		refused: name => refused.push(name),
	});
	const { addSearch, ...own } = make.createFrameyDeckyNames({
		missing: name => missed.push(name),
		page: () => null,
		realm: roomWindow,
		shelf,
	});
	/* `code` as the plugin would write it, with everything it can look things up with in DFL. */
	addSearch((room.DFL = { ...own }));
	return {
		steam,
		room,
		steams,
		missed,
		refused,
		failures,
		shelf,
		layout,
		run: code => vm.runInContext(code, room),
		/* As the host does it before the first room opens. */
		async ready() {
			await layout.find("reaction");
			return this;
		},
		/* The end of the room, in the order that room.js has for it. */
		end() {
			data.release();
			shelf.release();
		},
		async waited() {
			for (const one of later.splice(0)) one.fn();
			for (let n = 0; n < 5; n++) await null;
		},
	};
}

/* Follows every property, every getter and every prototype from there, and names the way to the first thing of
 * Steam's. "" when there is none. */
function leak(start, steams) {
	const seen = new Set(),
		waiting = [[start, "it"]];
	while (waiting.length) {
		const [it, way] = waiting.pop();
		if (typeof it === "string" && it.includes(MARK)) return way + " holds a text of Steam's";
		if (it === null || (typeof it !== "object" && typeof it !== "function") || seen.has(it)) continue;
		if (steams.has(it)) return way + " is Steam's";
		seen.add(it);
		waiting.push([Object.getPrototypeOf(it), way + ".__proto__"]);
		for (const key of Reflect.ownKeys(it)) {
			const here = way + "." + String(key),
				{ value, get, set } = Object.getOwnPropertyDescriptor(it, key) || {};
			waiting.push([value, here], [get, here + " (get)"], [set, here + " (set)"]);
			if (get)
				try {
					waiting.push([it[key], here]);
				} catch {}
		}
	}
	return "";
}
module.exports = { open, leak, LISTS, TABLE, MARK };
