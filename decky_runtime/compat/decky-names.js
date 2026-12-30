/* Names plugins look up: Steam's fixed lists of values, class names, and the window to draw in.
 * The numbers are Steam's own, because plugins compare them with what Steam sends. */
/* Words that a plugin takes from Steam's own language table without bringing a spare of its own. */
const frameyDeckySteamWords = [
	["Settings_Bluetooth_Connected", "Connected"],
	["Settings_Bluetooth_NotConnected", "Not connected"],
	["Settings_Bluetooth_Devices", "Devices"],
];
const createFrameyDeckyNames = function ({ missing, page, realm }) {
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
	return {
		GamepadButton,
		QuickAccessTab,
		/* Plugins search Steam's code with a test of their own; here only Framey's lists are there. */
		findModule(test) {
			for (const list of classLists)
				try {
					if (test(list)) return list;
				} catch {} // Written for some other part of Steam, so this is not the one.
			missing("modules.findModule");
			return undefined;
		},
		findSP: () => page()?.defaultView ?? realm,
	};
};
if (typeof module === "object" && module && module.exports)
	module.exports = { createFrameyDeckyNames, frameyDeckySteamWords };
