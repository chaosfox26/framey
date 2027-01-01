/* Names plugins look up: Steam's fixed lists of values, class names, and the window to draw in.
 * The numbers are Steam's own, because plugins compare them with what Steam sends. */
/* Words that a plugin takes from Steam's own language table without bringing a spare of its own. */
const frameyDeckySteamWords = [
	["Settings_Bluetooth_Connected", "Connected"],
	["Settings_Bluetooth_NotConnected", "Not connected"],
	["Settings_Bluetooth_Devices", "Devices"],
];
/* frameyDeckyLater(object, readers): what is read only when a plugin asks for it. The getters are the same for every
 * room and know none of them. The browser's engine remembers the form of an object that is built often, its getters
 * included, and a getter of one room kept that whole room in memory after it was closed. */
const frameyDeckyLater = (() => {
	const all = new WeakMap(),
		forms = new Map();
	const form = name => {
		if (!forms.has(name)) {
			const made = {
				enumerable: true,
				configurable: true,
				get() {
					return all.get(this)?.[name]();
				},
			};
			Object.freeze(made.get); // One plugin could leave something on it for another.
			forms.set(name, made);
		}
		return forms.get(name);
	};
	return (object, readers) => {
		all.set(object, readers);
		for (const name of Object.keys(readers)) Object.defineProperty(object, name, form(name));
	};
})();
/* The searches that plugins know from Decky, in a room. They see Framey's own lists and the plugin's shelf
 * (part-views.js), never Steam. */
const createFrameyDeckySearch = function ({ shelf, missing, realm, mine }) {
	/* A mistake in the plugin's test means that it was written for some other part of Steam. */
	const says = (test, ...shown) => {
		try {
			return test(...shown);
		} catch {
			return undefined;
		}
	};
	const { parse } = realm.JSON; // Before the plugin can put something else there.
	const own = mine.map(list => parse(JSON.stringify(list)));
	/* A plugin may look for ever new things. The report needs only the first. */
	const MOST = 50,
		noted = new Set();
	const note = name => {
		if (noted.size < MOST) noted.add(name);
		if (noted.has(name)) missing(name);
	};
	/* Framey's own first: it draws the pages of plugins. Of Steam's, exactly one may fit. With two, nobody knows which
	 * one was meant, and a wrong name is worse than none. */
	function look(hits, lost) {
		for (const lists of [own, [...shelf.styles(), ...shelf.parts()]]) {
			const found = lists.flatMap(hits); // Framey's own array, so no method of the plugin's is called.
			if (found.length === 1) {
				const missed = shelf.instead(found[0]);
				if (missed) note(missed);
				return found[0];
			}
			if (found.length) break;
		}
		note(lost());
		return undefined;
	}
	const wanted = test => () => shelf.wanted(test);
	const text = (list, name) => typeof name === "string" && Object.hasOwn(list, name) && typeof list[name] === "string";
	const names = (list, test) => Object.keys(list).filter(name => says(test, list[name], name));
	const whole = test => look(list => (says(test, list) ? [list] : []), wanted(test));
	const one = test => look(list => names(list, test).map(name => list[name]), wanted(test));
	const ready = new Map();
	let all = null;
	/* One of the lists that Decky has ready. What is not in it is noted, and undefined as in Decky. */
	function named(name) {
		if (!ready.has(name))
			ready.set(
				name,
				new Proxy(shelf.ready(name) ?? parse("{}"), {
					get(list, key) {
						if (typeof key === "string" && key !== "toJSON" && !(key in list)) note(shelf.lacks(name, key));
						return list[key];
					},
				}),
			);
		return ready.get(name);
	}
	const search = {
		findModule: whole,
		findClassModule: whole,
		findModuleChild: test =>
			look(list => {
				const child = says(test, list);
				return child ? [child] : [];
			}, wanted(test)),
		findModuleExport: one,
		findVar: one, // Decky's newer name: it also saw what Steam's files keep to themselves.
		findModuleByExport: test => look(list => (names(list, test).length ? [list] : []), wanted(test)),
		/* Decky gives the part a false React for this. Here it goes without, which is enough for what the shelf has. */
		fakeRenderComponent(part) {
			try {
				return part({});
			} catch {
				note("DFL.fakeRenderComponent");
				return undefined;
			}
		},
		/* With it a plugin changes Steam's own drawing by itself. It hears that there is none, and goes on without. */
		getReactRoot() {
			note("DFL.getReactRoot");
			return null;
		},
		applyHookStubs() {},
		removeHookStubs() {},
		findClassByName: name =>
			look(
				list => (text(list, name) ? [list[name]] : []),
				() => shelf.lacks("", name),
			),
		/* Steam's lists had numbers once. Now they have none, so the number tells nothing. */
		findClass(_number, name) {
			note(shelf.lacks("", name));
			return undefined;
		},
	};
	/* Read only when the plugin asks. Not as getters of this object: frameyDeckyLater says why. */
	const later = {
		classMap() {
			if (!all) {
				all = parse("[]"); // The plugin's own array: it may do with it what it likes.
				shelf.styles().forEach((list, n) => (all[n] = list));
			}
			return all;
		},
		appDetailsHeaderClasses: () => named("appDetailsHeaderClasses"),
		gamepadTabbedPageClasses: () => named("gamepadTabbedPageClasses"),
		gamepadContextMenuClasses: () => named("gamepadContextMenuClasses"),
	};
	return dfl => frameyDeckyLater(Object.assign(dfl, search), later);
};
const createFrameyDeckyNames = function ({ missing, page, realm, shelf }) {
	/* A list of values as Steam has it: names to numbers, and numbers back to names. */
	const values = (name, list) => {
		const both = Object.assign(Object.create(null), list);
		for (const [key, value] of Object.entries(list)) both[value] = key;
		return new Proxy(Object.freeze(both), {
			get(target, key) {
				if (key in target || typeof key !== "string" || !/^[A-Z]/.test(key)) return target[key];
				// Answering undefined would make a plugin's button silently do nothing.
				missing("DFL." + name + "." + key);
				throw new Error("Framey compatibility: unsupported DFL." + name + "." + key);
			},
		});
	};
	const GamepadButton = values("GamepadButton", {
		INVALID: 0,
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
		LSTICK_CLICK: 15,
		RSTICK_CLICK: 16,
		LSTICK_TOUCH: 17,
		RSTICK_TOUCH: 18,
		LPAD_TOUCH: 19,
		LPAD_CLICK: 20,
		RPAD_TOUCH: 21,
		RPAD_CLICK: 22,
		REAR_LEFT_UPPER: 23,
		REAR_LEFT_LOWER: 24,
		REAR_RIGHT_UPPER: 25,
		REAR_RIGHT_LOWER: 26,
		STEAM_GUIDE: 27,
		STEAM_QUICK_MENU: 28,
	});
	const QuickAccessTab = values("QuickAccessTab", {
		Notifications: 0,
		RemotePlayTogetherControls: 1,
		VoiceChat: 2,
		Friends: 3,
		Settings: 4,
		Perf: 5,
		Help: 6,
		Soundtrack: 7,
		VRBatteries: 8,
		Decky: 999,
	});
	// The class names decky-tabs.js draws with, under the names Steam gives them.
	const classLists = [Object.freeze({ TabTitle: "fy-decky-tab-title", TabCount: "fy-decky-tab-count" })];
	/* Plugins search Steam's code with a test of their own; in Framey's window only Framey's lists are there. */
	const inWindow = {
		findModule(test) {
			for (const list of classLists)
				try {
					if (test(list)) return list;
				} catch {} // Written for some other part of Steam, so this is not the one.
			missing("modules.findModule");
			return undefined;
		},
	};
	return {
		GamepadButton,
		QuickAccessTab,
		findSP: () => page()?.defaultView ?? realm,
		/* Puts what plugins search with onto DFL. */
		addSearch: shelf
			? createFrameyDeckySearch({ shelf, missing, realm, mine: classLists })
			: dfl => void Object.assign(dfl, inWindow),
	};
};
if (typeof module === "object" && module && module.exports)
	module.exports = { createFrameyDeckyNames, createFrameyDeckySearch, frameyDeckySteamWords };
