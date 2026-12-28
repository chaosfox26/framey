"use strict";
/* Every control on Framey's own pages does what it says. Each screen lists all its controls and what each must do.
   A control that is missing from the list, or listed but gone, fails the test. Older plugin pages, the launcher, the bar
   icon and the shared controls for plugins have tests of their own. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const { settle, plugin, prefs, open } = require("./home-fixture");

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
const page = env => env.plugin("clock", { name: "Night Clock" });
const manage = ["Plugins", "Night Clock"],
	options = [...manage, "More for Night Clock"];
/* The three dots in the header above a plugin's own page. */
const MORE = env => env.document.querySelector('.fy-panel-header [aria-label="More for Night Clock"]').click();
const BACK = { Back: shows(/Plugins.*Store.*Settings/), Close: closes };
const TO_OPTIONS = { Back: shows(/Restart/), Close: closes };
const all = { autocheck: true, notify_loader: true, notify_plugins: true };
const state = more => ({ state_get: { order: [], hidden: [], prefs: { ...prefs, ...more } } });
const newer = { loader: { state: "update", latest: "9.0.0", candidate: { tag: "v9.0.0", commit: "abc" } } };
const job = { job: 7, id: "rain", label: "Downloading", index: 2, total: 5, state: "running", can_cancel: true };

/* name, answers, the presses that lead there, and every control with what it must do. */
const SCREENS = [
	[
		"the plugin list",
		{ list: five },
		["Plugins"],
		{
			...TABS,
			"Night Clock": opens("clock"),
			"Night Clock (switch)": sends("disable", "clock", /Turned off/),
			"Desk Lamp": shows(/Turn on/),
			"Desk Lamp (switch)": sends("enable", "lamp", /Turned on/),
			"Wrist Map": shows(/Start/),
			"Wrist Map (switch)": sends("disable", "map", /Turned off/),
			"Battery Notes": shows(/Start/),
			"Battery Notes (switch)": sends("disable", "notes", /Turned off/),
			"Check for updates": sends("check", undefined, /All up to date/),
			"Next page": shows(/Tide Table/, /2 of 2/),
		},
		page,
	],
	[
		"the second page of the list",
		{ list: five },
		["Plugins", "Next page"],
		{
			...TABS,
			"Tide Table": shows(/Start/),
			"Tide Table (switch)": sends("disable", "tide", /Turned off/),
			"Check for updates": sends("check", undefined, /All up to date/),
			"Previous page": shows(/Night Clock/, /1 of 2/),
		},
	],
	[
		"updates are ready",
		{
			...one(),
			check: { checked: { clock: { state: "update" } } },
			batch_plan: { items: [{ id: "clock", eligible: true }] },
			batch_apply: { results: [{ id: "clock", state: "ok" }] },
		},
		["Plugins", "Check for updates"],
		{
			...TABS,
			"Night Clock": shows(/Start/),
			"Night Clock (switch)": sends("disable", "clock", /Turned off/),
			"Update 1": sends("batch_apply", { ids: ["clock"] }, /1 plugin updated/),
		},
	],
	["no plugins", { list: [] }, ["Plugins"], { ...TABS, "Open Store": shows(/Rain Window/) }],
	[
		"the settings file is damaged",
		{ list: [], status: { settings_state: "corrupt" } },
		["Plugins"],
		{ ...TABS, "Open Store": shows(/Rain Window/) },
	],
	[
		"the settings file is damaged, with a plugin",
		{ ...one(), status: { settings_state: "corrupt" } },
		["Plugins"],
		{
			...TABS,
			"Night Clock": shows(/Start/),
			"Night Clock (switch)": sends("disable", "clock"),
			"Fix it": sends("settings_repair", undefined, /./),
		},
	],
	[
		"the list did not load",
		{ list: { error: "Made-up fault" } },
		["Plugins"],
		{ ...TABS, "Try again": sends("list", undefined, /Made-up fault/), Report: reports("home_load_failed") },
	],
	["a plugin that works", one(), ["Plugins", "Night Clock", MORE], { ...BACK, "More for Night Clock": shows(/Restart/), Open: opens("clock") }, page],
	[
		"a plugin that is off",
		one({ enabled: false }),
		manage,
		{ ...BACK, "More for Night Clock": shows(/Restart/), "Turn on": sends("enable", "clock", /Turned on/) },
	],
	[
		"an update that needs finishing",
		one({ pending: true }),
		manage,
		{
			...BACK,
			"More for Night Clock": shows(/Restart/),
			"Finish update": sends("retry", "clock", /The update is still waiting/),
		},
	],
	[
		"a Decky plugin while they are off",
		one({ decky_runtime_available: false }),
		manage,
		{ ...BACK, "More for Night Clock": shows(/Restart/), "Decky settings": shows(/Use Decky plugins/) },
	],
	[
		"a plugin that needs a newer Framey",
		{ ...one(NEWER), loader_check: { loader: { state: "current" } } },
		manage,
		{
			...BACK,
			"More for Night Clock": shows(/Restart/),
			"Update Framey": sends("loader_check", undefined, /You have the latest version/),
			"Turn off": sends("disable", "clock", /Turned off/),
		},
	],
	[
		"a plugin that will not work",
		one(WRONG),
		manage,
		{
			...BACK,
			"More for Night Clock": shows(/Restart/),
			"Turn off": sends("disable", "clock", /Turned off/),
			Remove: shows(/Remove this plugin\?/),
		},
	],
	[
		"a plugin that will not work and is off",
		one({ ...WRONG, enabled: false }),
		manage,
		{ ...BACK, "More for Night Clock": shows(/Restart/), Remove: shows(/Remove this plugin\?/) },
	],
	[
		"a plugin paused by safe mode",
		{ ...one(), state_get: { order: [], hidden: [], prefs, safe: true } },
		manage,
		{ ...BACK, "More for Night Clock": shows(/Restart/), "Safe mode settings": opens("#settings:preferences") },
	],
	[
		"a plugin that stopped",
		one(FAILED),
		manage,
		{
			...BACK,
			"More for Night Clock": shows(/Restart/),
			"Try again": sends("reload_one", "clock", /Restarted/),
			Report: reports("plugin_failed"),
		},
	],
	[
		"a plugin that needs starting",
		one(),
		manage,
		{ ...BACK, "More for Night Clock": shows(/Restart/), Start: sends("reload_one", "clock", /Started/) },
	],
	[
		"a plugin without a page",
		one({ has_page: false }),
		manage,
		{ ...BACK, "More for Night Clock": shows(/Restart/), "Turn off": sends("disable", "clock", /Turned off/) },
	],
	[
		"more about a plugin",
		one(),
		options,
		{
			Back: shows(/Start/),
			Close: closes,
			Update: sends("update", "clock", /Updated/),
			Restart: sends("reload_one", "clock", /Restarted/),
			"More tools": opens("#modules"),
			Remove: shows(/Remove this plugin\?/),
		},
	],
	[
		"more about a plugin that keeps an older version",
		one({ held: true }),
		options,
		{
			Back: shows(/Start/),
			Close: closes,
			Update: sends("update", "clock", /Updated/),
			Restart: sends("reload_one", "clock", /Restarted/),
			"Go back a version": shows(/Go back a version\?/),
			Remove: shows(/Remove this plugin\?/),
		},
	],
	[
		"going back a version",
		one({ held: true }),
		[...options, "Go back a version"],
		{
			...TO_OPTIONS,
			Cancel: shows(/Restart/),
			"Go back": sends("rollback", "clock", /The older version is back/),
		},
	],
	[
		"something was left behind by an uninstall",
		{ ...one(), uninstall: { ok: true, warning: "clock was removed, but its settings could not be" } },
		[...options, "Remove", "Remove"],
		{
			...BACK,
			Back: shows(/Night Clock/),
			Done: shows(/Night Clock/),
			Report: reports("plugin_remove_failed"),
		},
	],
	[
		"removing a plugin",
		one(),
		[...options, "Remove"],
		{
			...TO_OPTIONS,
			"Keep it": shows(/Restart/),
			"Delete its settings too (switch)": shows(/They cannot be brought back/),
			Remove: sends("uninstall", { id: "clock", purge: false }, /Night Clock was removed/),
		},
	],
	[
		"removing a plugin and its settings",
		one(),
		[...options, "Remove", "Delete its settings too (switch)"],
		{
			...TO_OPTIONS,
			"Keep it": shows(/Restart/),
			"Delete its settings too (switch)": shows(/Kept, in case you add it again/),
			Remove: sends("uninstall", { id: "clock", purge: true }, /Night Clock was removed/),
		},
	],
	["while a plugin updates", { ...one(), update: null }, [...options, "Update"], { Back: shows(/Start/), Close: closes }],
	[
		"a long failure",
		{ ...one(), update: { error: LONG } },
		[...options, "Update"],
		{
			Back: shows(/Start/),
			Close: closes,
			"Try again": sends("update", "clock", /That did not work/),
			"Read all": shows(/1 of 2/),
			Report: reports("plugin_update_failed"),
		},
	],
	[
		"reading a long failure",
		{ ...one(), update: { error: LONG } },
		[...options, "Update", "Read all"],
		{ Back: shows(/That did not work/), Close: closes, "Next page": shows(/2 of 2/) },
	],
	[
		"the Store",
		{},
		["Store"],
		{ ...TABS, "Rain Window": shows(/Version 2\.0\.0/), Search: env => assert.ok(env.box().querySelector("input")) },
	],
	[
		"a saved Store list",
		shop({}, { stale: true }),
		["Store"],
		{
			...TABS,
			"Rain Window": shows(/Version 2\.0\.0/),
			Search: env => assert.ok(env.box().querySelector("input")),
			Refresh: env => assert.equal(env.sent("catalog_list").at(-1).arg.refresh, true),
		},
	],
	[
		"searching the Store",
		{},
		["Store", "Search"],
		{ "More filters": opens("#discover"), Back: shows(/Rain Window/, /Settings/), Close: closes, "Rain Window": shows(/Version 2\.0\.0/) },
	],
	[
		"a plugin in the Store",
		shop({ description: story }),
		["Store", "Rain Window"],
		{
			...BACK,
			Install: shows(/Plugins can do anything you can do/),
			"Read more": shows(/It rains outside/, /1 of 2/),
		},
	],
	[
		"a plugin from a saved list",
		shop({}, { stale: true }),
		["Store", "Rain Window"],
		{ "All details": opens("#discover"), ...BACK, "Refresh first": env => assert.equal(env.sent("catalog_list").at(-1).arg.refresh, true) },
	],
	[
		"a Store plugin that needs a newer Framey",
		{ ...shop({ eligible: false, ...NEWER }), loader_check: { loader: { state: "current" } } },
		["Store", "Rain Window"],
		{ "All details": opens("#discover"), ...BACK, "Update Framey": sends("loader_check", undefined, /You have the latest version/) },
	],
	[
		"a Store plugin that is installed",
		{ list: [plugin("rain", "Rain Window")], ...shop({ eligible: false, installed: true }) },
		["Store", "Rain Window"],
		{ "All details": opens("#discover"), ...BACK, Manage: shows(/Start/) },
	],
	[
		"a Store plugin with an update",
		shop({ installed: true, update_available: true }),
		["Store", "Rain Window"],
		{ "All details": opens("#discover"), ...BACK, Update: shows(/Plugins can do anything you can do/) },
	],
	[
		"all that a Store plugin says about itself",
		shop({ description: story }),
		["Store", "Rain Window", "Read more"],
		{
			Back: shows(/Version 2\.0\.0/),
			Close: closes,
			"Next page": shows(/2 of 2/),
			"All details": opens("#discover"),
		},
	],
	[
		"before an install",
		{ catalog_install: { ok: "rain" } },
		["Store", "Rain Window", "Install"],
		{
			Back: shows(/Version 2\.0\.0/),
			Close: closes,
			Cancel: shows(/Version 2\.0\.0/),
			Install: sends(
				"catalog_install",
				{ source: "stable", id: "rain", identity: "made-up", confirm: true },
				/Rain Window is ready/,
			),
		},
	],
	[
		"during an install",
		{ catalog_install: null, catalog_job: { job }, catalog_cancel: { ok: true, job: 7 } },
		["Store", "Rain Window", "Install", "Install"],
		{ ...BACK, Cancel: sends("catalog_cancel", { job: 7 }, /Cancelling/) },
	],
	[
		"Settings",
		{ loader_check: newer },
		["Settings"],
		{
			...TABS,
			Updates: shows(/Check every day/),
			"Updates (switch)": sends("prefs_set", all, /Tells you when one is ready/),
			"Decky plugins": shows(/Use Decky plugins/),
			"Decky plugins (switch)": sends("decky_runtime_enable", { enabled: true }, /Decky pluginsOn/),
			Advanced: shows(/Plugin tools/),
			Help: shows(/Framey writes the report for you/),
			"Check for updates": sends("loader_check", undefined, /Framey 9\.0\.0 is ready/),
		},
	],
	[
		"a new Framey is ready",
		{ loader_check: newer, loader_update: { ok: true } },
		["Settings", "Check for updates"],
		{
			...TABS,
			Updates: shows(/Check every day/),
			"Updates (switch)": sends("prefs_set", all),
			"Decky plugins": shows(/Use Decky plugins/),
			"Decky plugins (switch)": sends("decky_runtime_enable", { enabled: true }),
			Advanced: shows(/Plugin tools/),
			Help: shows(/Framey writes the report for you/),
			"Update Framey": sends(
				"loader_update",
				{ confirm: false, candidate: { tag: "v9.0.0", commit: "abc" } },
				/Updated\. Framey is restarting\./,
			),
		},
	],
	[
		"an update that asks first",
		{ loader_check: newer, loader_update: { confirm: "This one is older. Go on?" } },
		["Settings", "Check for updates", "Update Framey"],
		{
			...BACK,
			Cancel: shows(/Framey 9\.0\.0 is ready/),
			Continue: sends("loader_update", { confirm: true, candidate: { tag: "v9.0.0", commit: "abc" } }),
		},
	],
	[
		"update choices",
		{ ...state(all), loader: { kept: true }, loader_check: { loader: { state: "current" } } },
		["Settings", "Updates"],
		{
			...BACK,
			"Check every day": sends("prefs_set", { autocheck: false }, /Needs the daily check/),
			"Check every day (switch)": sends("prefs_set", { autocheck: false }, /Needs the daily check/),
			"Framey updates": sends("prefs_set", { notify_loader: false }),
			"Framey updates (switch)": sends("prefs_set", { notify_loader: false }),
			"Plugin updates": sends("prefs_set", { notify_plugins: false }),
			"Plugin updates (switch)": sends("prefs_set", { notify_plugins: false }),
			"Versions and notes": opens("#settings:updates"),
			"Check for updates": sends("loader_check", undefined, /You have the latest version/),
		},
	],
	[
		"update choices without the daily check",
		{},
		["Settings", "Updates"],
		{
			...BACK,
			"Check every day": sends("prefs_set", { autocheck: true }, /Tell me when one is ready/),
			"Check every day (switch)": sends("prefs_set", { autocheck: true }, /Tell me when one is ready/),
			"Framey updates": refuses("prefs_set", /Turn on the daily check first/),
			"Framey updates (switch)": refuses("prefs_set", /Needs the daily check/),
			"Plugin updates": refuses("prefs_set", /Turn on the daily check first/),
			"Plugin updates (switch)": refuses("prefs_set", /Needs the daily check/),
			"Versions and notes": opens("#settings:updates"),
			"Check for updates": sends("loader_check"),
		},
	],
	[
		"an update while the older Framey is still kept",
		{ loader: { kept: true }, loader_check: newer, loader_done: { ok: true }, loader_update: { ok: true } },
		["Settings", "Check for updates", "Update Framey"],
		{
			...BACK,
			Cancel: shows(/Framey 9\.0\.0 is ready/),
			Update: env => {
				sends("loader_done")(env);
				sends("loader_update", { confirm: false, candidate: { tag: "v9.0.0", commit: "abc" } })(env);
			},
		},
	],
	[
		"settings that could not be read",
		{ state_get: { error: "Made-up fault" } },
		["Settings", "Updates"],
		{ ...BACK, "Try again": sends("state_get", undefined, /Could not read your settings/) },
	],
	[
		"Decky plugins, off",
		{},
		["Settings", "Decky plugins"],
		{
			...BACK,
			"Use Decky plugins": sends("decky_runtime_enable", { enabled: true }, /Use Decky pluginsOn/),
			"Use Decky plugins (switch)": sends("decky_runtime_enable", { enabled: true }, /Use Decky pluginsOn/),
			"Decky support package": opens("#settings:decky"),
		},
	],
	[
		"Decky plugins, on",
		{ decky_runtime_status: { enabled: true } },
		["Settings", "Decky plugins"],
		{
			...BACK,
			"Use Decky plugins": sends("decky_runtime_enable", { enabled: false }, /Use Decky pluginsOff/),
			"Use Decky plugins (switch)": sends("decky_runtime_enable", { enabled: false }, /Use Decky pluginsOff/),
			"Decky support package": opens("#settings:decky"),
			"Decky Store": opens("#decky-store"),
		},
	],
	[
		"Advanced",
		{},
		["Settings", "Advanced"],
		{
			...BACK,
			"Plugin tools": opens("#modules"),
			Memory: opens("#settings:worker"),
			"Upkeep checks": opens("#settings:maintenance"),
			"More settings": opens("#settings:preferences"),
		},
	],
	[
		"Help",
		{},
		["Settings", "Help"],
		{ ...BACK, "Report a problem": reports("settings_support"), Status: opens("#settings:support") },
	],
];

const nameOf = e => e.getAttribute("aria-label").split(",")[0] + (e.getAttribute("role") === "switch" ? " (switch)" : "");
const shown = env => [...env.box().querySelectorAll('[role="button"],[role="switch"]')].filter(e => !e.hidden);
const pressIt = async (env, name) => {
	if (typeof name === "function") {
		name(env);
		return settle();
	}
	const control = shown(env).find(e => nameOf(e) === name);
	assert.ok(control, "there is " + name + " in: " + shown(env).map(nameOf).join(", "));
	control.click();
	await settle();
};
const start = async (t, answers, before) => {
	const env = await open(t, { ...shop(), check: { checked: {} }, ...answers });
	Object.assign(env, { reports: [], opened: [] });
	env.usual = { ...env.replies };
	const really = env.window.Framey.open;
	env.window.Framey.open = route => {
		env.opened.push(route);
		return really(route);
	};
	env.window.__S.K.report = context => env.reports.push(context);
	if (before) before(env);
	return env;
};
/* The same window for every control of a screen, opened anew with nothing remembered. */
const reach = async (env, answers, way) => {
	const now = { ...prefs, ...((answers.state_get || {}).prefs || {}) };
	Object.assign(env.replies, env.usual, {
		prefs_set: arg => ({ prefs: Object.assign(now, JSON.parse(JSON.stringify(arg))) }),
		decky_runtime_enable: arg => ({ enabled: arg.enabled }),
	});
	env.window.localStorage.clear();
	env.window.sessionStorage.clear();
	env.window.__S.K.closePanel();
	env.window.Framey.open("#home");
	await settle();
	for (const name of way) await pressIt(env, name);
	env.before = {};
	env.calls.forEach(call => (env.before[call.method] = (env.before[call.method] || 0) + 1));
	Object.assign(env, { reports: [], opened: [] });
};

for (const [name, answers, way, controls, before] of SCREENS)
	test("every control works: " + name, async t => {
		const env = await start(t, answers, before);
		await reach(env, answers, way);
		assert.deepEqual(shown(env).map(nameOf).sort(), Object.keys(controls).sort(), "the screen has these controls");
		assert.ok(shown(env).filter(e => /fyh-(go|stop)/.test(e.className)).length < 2, "at most one filled button");
		for (const [label, check] of Object.entries(controls)) {
			await t.test(label, async () => {
				await reach(env, answers, way);
				await pressIt(env, label);
				await check(env);
			});
		}
	});

test("no button of these pages is missing from the list above", () => {
	const known = new Set(SCREENS.flatMap(screen => Object.keys(screen[3])));
	const root = path.join(__dirname, "../..");
	for (const file of ["fy-home.js", "fy-home-kit.js", "fy-home-plugins.js", "fy-home-store.js", "fy-home-settings.js"]) {
		const source = fs.readFileSync(path.join(root, file), "utf8");
		for (const [, label] of source.matchAll(/\bact\(\s*"([^"]+)"(?! \+)/g)) assert.ok(known.has(label), file + ": " + label);
		for (const [, label] of source.matchAll(/\btoggle\(\s*"([^"]+)"/g))
			assert.ok(known.has(label + " (switch)"), file + ": the switch " + label);
	}
});
