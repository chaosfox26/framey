"use strict";
/* What controls-screens.js needs for its list of screens: what a press must lead to, and the made-up answers of the service. */
const assert = require("node:assert/strict");
const { plugin, prefs } = require("./home-fixture");

const same = (a, b, why) => assert.deepEqual(JSON.parse(JSON.stringify(a ?? null)), b ?? null, why);
/* What a press must lead to. */
const sends = (method, arg, words) => env => {
	const calls = env.sent(method).slice(env.before[method] || 0);
	assert.equal(calls.length, 1, "sends " + method + " once");
	if (arg !== undefined) same(calls[0].arg, arg);
	if (words) assert.match(env.said(), words);
};
const shows =
	(...words) =>
	env =>
		words.forEach(x => assert.match(env.said(), x));
const opens = route => env => same(env.opened, [route]);
const reports = code => env => assert.equal(env.reports.at(-1).code, code);
const closes = env => assert.equal(env.window.document.querySelector(".fy-panel").style.display, "none");
const refuses = (method, words) => env => {
	assert.equal(env.sent(method).length, env.before[method] || 0);
	assert.match(env.said(), words);
};

/* Only a person's own press counts, and here a script presses. home-dev.spec.mjs presses them for real. */
const byHand = method => env => assert.equal(env.sent(method).length, env.before[method] || 0);
const MAKERS = "Add-on dev? Check here";
const TABS = {
	Plugins: sends("list", undefined, /Off|No plugins yet|Made-up fault|Version|starting|Update/),
	Store: sends("catalog_list", undefined, /Rain Window/),
	Settings: shows(/Decky plugins/, /Advanced/),
	Close: closes,
};
const five = ["clock", "lamp", "map", "notes", "tide"].map((id, i) =>
	plugin(id, ["Night Clock", "Desk Lamp", "Wrist Map", "Battery Notes", "Tide Table"][i], { enabled: id !== "lamp" }),
);
const FAILED = { fail: { msg: "Made-up fault", what: "backend" } };
const NEWER = { compat: { state: "incompatible", reasons: ["needs Framey 9.0.0"] } };
const WRONG = { compat: { state: "incompatible", reasons: ["built for x86_64"] } };
const one = (more = {}) => ({ list: [plugin("clock", "Night Clock", more)] });
const LONG = "The made-up service could not do this, and it has a great deal to say about why that was. ".repeat(6);
const story = "It rains outside the window. ".repeat(20);
const rain = (more = {}) => ({
	id: "rain",
	name: "Rain Window",
	version: "2.0.0",
	eligible: true,
	identity: "made-up",
	compat: { state: "ok" },
	...more,
});
const shop = (more, extra) => ({ catalog_list: { rows: [rain(more)], origin: "network", ...extra } });
const INSTALLS = sends(
	"catalog_install",
	{ source: "stable", id: "rain", identity: "made-up", confirm: true },
	/Rain Window is ready/,
);
const page = env => env.plugin("clock", { name: "Night Clock" });
const manage = ["Plugins", "Night Clock"],
	options = [...manage, "More for Night Clock"];
/* The three dots in the header above a plugin's own page. */
const MORE = env => env.document.querySelector('.fy-panel-header [aria-label="More for Night Clock"]').click();
/* What a plugin does just now, as the service says it (fy_progress.py). */
const goesOn = (env, ...all) => {
	env.loadAsOne("inside_steam/runs.js", "fy-work.js");
	env.window.__S.K.work.now(all);
};
const BACK = { Back: shows(/Plugins.*Store.*Settings/), Close: closes };
const TO_OPTIONS = { Back: shows(/Restart/), Close: closes };
const all = { autocheck: true, notify_loader: true, notify_plugins: true };
const state = more => ({ state_get: { order: [], hidden: [], prefs: { ...prefs, ...more } } });
const newer = { loader: { state: "update", latest: "9.0.0", candidate: { tag: "v9.0.0", commit: "abc" } } };
const job = { job: 7, id: "rain", label: "Downloading", index: 2, total: 5, state: "running", can_cancel: true };

const inside = more => ({
	link_look: {
		...rain(),
		format: "framey",
		page: true,
		maker: "example-maker",
		platform: ["linux-aarch64"],
		identity: "b".repeat(64),
		...more,
	},
	file_install: { ok: "rain" },
});
/* A link typed in, on the way to the look inside. */
const type = env => {
	env.document.querySelector(".fy-panel input").value = "https://example.com/rain.zip";
};
const toLink = ["Store", "File or link", "From a link"],
	toInside = [...toLink, type, "Look inside"];
const LINK_PAGE = { Back: shows(/The link to a plugin's ZIP/), Close: closes };
const ANOTHER = { "Another link": env => assert.equal(env.document.querySelector(".fy-panel input").value, "") };

/* A plugin that asks for a device at home, and may use this one. */
const AT_HOME = {
	...one({ home: { lamp: { label: "your lamp" } } }),
	home_list: { devices: [{ key: "lamp", name: "Desk light", address: "192.168.1.40", label: "your lamp" }] },
	home_forget: { ok: true },
};
const DEVICES = sends("home_list", { id: "clock" }, /Night Clock may use:.*Desk light/);

module.exports = {
	same,
	sends,
	shows,
	opens,
	reports,
	closes,
	refuses,
	byHand,
	MAKERS,
	TABS,
	five,
	FAILED,
	NEWER,
	WRONG,
	one,
	LONG,
	story,
	rain,
	shop,
	INSTALLS,
	page,
	manage,
	MORE,
	goesOn,
	BACK,
	TO_OPTIONS,
	all,
	state,
	newer,
	job,
	inside,
	toLink,
	LINK_PAGE,
	ANOTHER,
	AT_HOME,
	DEVICES,
	options,
	toInside,
};
