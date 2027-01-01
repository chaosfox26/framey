"use strict";
/* Every control on Framey's own pages does what it says. Each screen lists all its controls and what each must do.
   A control that is missing from the list, or listed but gone, fails the test. Older plugin pages, the launcher, the bar
   icon and the shared controls for plugins have tests of their own. Over 500 controls are pressed, each in a window opened
   anew, so controls.test.js and controls-more.test.js share the screens.
   Front door: run(part, of) takes every so-many-th screen; the first part also looks at the list itself. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const { settle, plugin, prefs, open } = require("./home-fixture");
const {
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
} = require("./controls-fixture");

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
			"Update 1": sends("batch_apply", { ids: ["clock"], keep: true }, /1 plugin updated/),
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
		"a setting written by hand is wrong",
		{ ...one(), status: { settings_state: "ok", setup: [{ key: "log_level", text: "A made-up reason" }] } },
		["Plugins"],
		{
			...TABS,
			"Night Clock": shows(/Start/),
			"Night Clock (switch)": sends("disable", "clock"),
			"What is wrong": shows(/Unusual settings/, /A made-up reason/),
		},
	],
	[
		"the list did not load",
		{ list: { error: "Made-up fault" } },
		["Plugins"],
		{ ...TABS, "Try again": sends("list", undefined, /Made-up fault/), Report: reports("home_load_failed") },
	],
	["a plugin that works", one(), ["Plugins", "Night Clock", MORE, "Back"], { ...BACK, "More for Night Clock": shows(/Restart/), Open: opens("clock") }, page],
	[
		"a plugin that is hidden from the launcher",
		{ ...one(), state_get: { order: [], hidden: ["clock"], prefs } },
		["Plugins", "Night Clock", MORE, "Back"],
		{
			...BACK,
			"More for Night Clock": shows(/Restart/),
			Open: opens("clock"),
			"Show it": sends("mod_hide", { id: "clock", hidden: false }),
		},
		page,
	],
	[
		"a plugin that downloads a file",
		one(),
		["Plugins", "Night Clock", MORE, "Back"],
		{
			...BACK,
			"More for Night Clock": shows(/Restart/),
			Open: opens("clock"),
			Stop: sends("download_stop", { job: "a" }),
		},
		env => {
			page(env);
			const film = { job: "a", plugin: "clock", name: "film.webm", state: "running", bytes: 1.2e9, total: 1.9e9 };
			goesOn(env, film);
		},
	],
	[
		"a plugin whose Python works on something",
		one(),
		["Plugins", "Night Clock", MORE, "Back"],
		{
			...BACK,
			"More for Night Clock": shows(/Restart/),
			Open: opens("clock"),
			Stop: sends("work_stop", { job: "b" }),
		},
		env => {
			page(env);
			goesOn(env, { job: "b", plugin: "clock", kind: "work", state: "running", part: 0.4, text: "Converting film.webm" });
		},
	],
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
		"no plugin runs, because the person started Framey so",
		{ ...one(), state_get: { order: [], hidden: [], prefs, safe: true } },
		["Plugins"],
		{
			"Night Clock": shows(/Safe mode settings/),
			"Night Clock (switch)": sends("disable", "clock"),
			"Start plugins": byHand("start_plain"),
			...TABS,
		},
	],
	[
		"a plugin that stopped",
		one(FAILED),
		manage,
		{
			...BACK,
			"More for Night Clock": shows(/Restart/),
			"Put it back clean": sends("versions_list", { page: true }),
			"Try again": sends("reload_one", "clock", /It stopped right away/),
			Report: reports("plugin_failed"),
			"Show the log": sends("log_list", { page: true }),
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
		"a plugin that works in the background",
		one({ has_page: false, works: { on: true, mb: 9 } }),
		manage,
		{
			...BACK,
			"More for Night Clock": shows(/Restart/),
			"Works in the background (switch)": sends("mod_background", { id: "clock", on: false }),
			"Turn off": sends("disable", "clock", /Turned off/),
		},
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
			"Rename Night Clock": sends("mod_name", { page: true }),
			"More tools": opens("#modules"),
			"Put it back clean": sends("versions_list", { page: true }),
			"Versions": sends("versions_list", { page: true }),
			"Pin to the top": sends("mod_order", { id: "clock", pinned: true }, /Pinned/),
			"How did it go?": sends("report_draft", { tried: "clock" }),
			Remove: shows(/Remove this plugin\?/),
		},
	],
	[
		"more about a plugin that has shown messages in Steam",
		{ ...one({ messages: true }), mod_quiet: { order: [], hidden: [], prefs, quiet: ["clock"] } },
		options,
		{
			Back: shows(/Start/),
			Close: closes,
			Update: sends("update", "clock", /Updated/),
			Restart: sends("reload_one", "clock", /Restarted/),
			"Rename Night Clock": sends("mod_name", { page: true }),
			"More tools": opens("#modules"),
			"Put it back clean": sends("versions_list", { page: true }),
			"Versions": sends("versions_list", { page: true }),
			"Messages in Steam (switch)": sends("mod_quiet", { id: "clock", quiet: true }),
			"Pin to the top": sends("mod_order", { id: "clock", pinned: true }, /Pinned/),
			"How did it go?": sends("report_draft", { tried: "clock" }),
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
			"Rename Night Clock": sends("mod_name", { page: true }),
			"More tools": opens("#modules"),
			"Put it back clean": sends("versions_list", { page: true }),
			"Versions": sends("versions_list", { page: true }),
			"Pin to the top": sends("mod_order", { id: "clock", pinned: true }, /Pinned/),
			"How did it go?": sends("report_draft", { tried: "clock" }),
			Remove: shows(/Remove this plugin\?/),
		},
	],
	[
		"more about a plugin with a part of the system",
		one({ held: true, own_way: true }),
		options,
		{
			Back: shows(/Start/),
			Close: closes,
			Update: sends("update", "clock", /Updated/),
			Restart: sends("reload_one", "clock", /Restarted/),
			"Rename Night Clock": sends("mod_name", { page: true }),
			"More tools": opens("#modules"),
			"Go back a version": shows(/Go back a version\?/),
			"Pin to the top": sends("mod_order", { id: "clock", pinned: true }, /Pinned/),
			"How did it go?": sends("report_draft", { tried: "clock" }),
			Remove: shows(/Remove this plugin\?/),
		},
	],
	[
		"going back a version with a part of the system",
		one({ held: true, own_way: true }),
		[...options, "Go back a version"],
		{
			...TO_OPTIONS,
			Cancel: shows(/Restart/),
			"Go back": sends("rollback", "clock", /The older version is back/),
		},
	],
	[
		"a plugin with the version from before its last update",
		{ ...one({ kept: { version: "0.9.0", older: true, worked: true } }), versions_back: { ok: "clock", version: "0.9.0" } },
		manage,
		{
			...BACK,
			"More for Night Clock": shows(/Restart/),
			Start: sends("reload_one", "clock", /Started/),
			"Go back": sends("versions_back", { id: "clock" }, /Version 0\.9\.0 is back/),
		},
	],
	[
		"a plugin that stays at its version",
		{ ...one(), state_get: { order: [], hidden: [], prefs, frozen: { clock: { at: 1, version: "1.0.0" } } }, mod_freeze: {} },
		manage,
		{
			...BACK,
			"More for Night Clock": shows(/Restart/),
			Start: sends("reload_one", "clock", /Started/),
			"Let it update": sends("mod_freeze", { id: "clock", frozen: false }, /It takes updates again/),
		},
	],
	[
		"a plugin that uses a device at home",
		AT_HOME,
		manage,
		{
			...BACK,
			"More for Night Clock": shows(/Restart/),
			Start: sends("reload_one", "clock", /Started/),
			"Devices at home": DEVICES,
		},
	],
	[
		"more about a plugin that uses a device at home",
		AT_HOME,
		options,
		{
			Back: shows(/Start/),
			Close: closes,
			Update: sends("update", "clock", /Updated/),
			Restart: sends("reload_one", "clock", /Restarted/),
			"Rename Night Clock": sends("mod_name", { page: true }),
			"More tools": opens("#modules"),
			"Put it back clean": sends("versions_list", { page: true }),
			"Versions": sends("versions_list", { page: true }),
			"Devices at home": DEVICES,
			"Pin to the top": sends("mod_order", { id: "clock", pinned: true }, /Pinned/),
			"How did it go?": sends("report_draft", { tried: "clock" }),
			Remove: shows(/Remove this plugin\?/),
		},
	],
	[
		"the devices at home that a plugin may use",
		AT_HOME,
		[...options, "Devices at home"],
		{ ...TO_OPTIONS, "Remove Desk light": sends("home_forget", { id: "clock", key: "lamp" }, /Removed/) },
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
		{
			...TABS,
			"File or link": shows(/From a link/, /A web address from its maker/),
			"Rain Window": shows(/Version 2\.0\.0/),
			Search: env => assert.ok(env.box().querySelector("input")),
		},
	],
	[
		"a saved Store list",
		shop({}, { stale: true }),
		["Store"],
		{
			...TABS,
			"File or link": shows(/From a link/, /A web address from its maker/),
			"Rain Window": shows(/Version 2\.0\.0/),
			Search: env => assert.ok(env.box().querySelector("input")),
			Refresh: env => assert.equal(env.sent("catalog_list").at(-1).arg.refresh, true),
		},
	],
	["adding a plugin that is not in the Store", {}, toLink.slice(0, 2), { ...BACK, "From a link": shows(/project page on GitHub/) }],
	[
		"a link to a plugin",
		inside(),
		toLink,
		{
			"Look inside": refuses("link_look", /Type or paste the link first/),
			Cancel: shows(/A web address from its maker/),
			Back: shows(/A web address from its maker/),
			Close: closes,
		},
	],
	[
		"what is inside a plugin from a link",
		inside(),
		toInside,
		{
			...LINK_PAGE,
			Cancel: shows(/The link to a plugin's ZIP/),
			Install: sends(
				"file_install",
				{ link: "https://example.com/rain.zip", identity: "b".repeat(64), confirm: true },
				/Rain Window is ready/,
			),
		},
	],
	[
		"another plugin with the same id",
		inside({ installed: "1.0.0", replaces: "Night Clock" }),
		toInside,
		{ ...LINK_PAGE, Cancel: shows(/The link to a plugin's ZIP/), Replace: sends("file_install", undefined, /Rain Window is ready/) },
	],
	[
		"a Decky plugin from a link",
		inside({ format: "decky" }),
		toInside,
		{
			...LINK_PAGE,
			Cancel: shows(/The link to a plugin's ZIP/),
			Install: sends(
				"file_install",
				{ link: "https://example.com/rain.zip", identity: "b".repeat(64), confirm: true, programs: [] },
				/Rain Window is ready/,
			),
		},
	],
	[
		"a Decky plugin that needs a program from elsewhere",
		inside({ format: "decky", programs: { needs: [{ sha256: "a".repeat(64) }], words: ["It needs a made-up program."] } }),
		toInside,
		{ ...LINK_PAGE, Cancel: shows(/The link to a plugin's ZIP/), Next: shows(/It needs a made-up program/) },
	],
	[
		"the programs that a Decky plugin needs",
		inside({ format: "decky", programs: { needs: [{ sha256: "a".repeat(64) }], words: ["It needs a made-up program."] } }),
		[...toInside, "Next"],
		{
			Back: shows(/Nobody has checked that/),
			Close: closes,
			"Fetch it too": sends("file_install", {
				link: "https://example.com/rain.zip",
				identity: "b".repeat(64),
				confirm: true,
				programs: ["a".repeat(64)],
			}),
		},
	],
	[
		"a Decky plugin that brings programs for a PC",
		inside({ format: "decky", programs: { needs: [], words: ["One of its made-up programs stays off."] } }),
		toInside,
		{ ...LINK_PAGE, Install: sends("file_install"), "Read more": shows(/One of its made-up programs stays off/) },
	],
	[
		"a Decky plugin from a link while Decky support is off",
		inside({ format: "decky", eligible: false, code: "decky_off", starts: false, reason: "Decky support is off." }),
		toInside,
		{ ...LINK_PAGE, ...ANOTHER, "Turn on": sends("decky_runtime_enable", { enabled: true }) },
	],
	[
		"the source of a Decky plugin from a link",
		inside({ format: "decky", eligible: false, code: "not_built", reason: "This is only the source." }),
		toInside,
		{ ...LINK_PAGE, ...ANOTHER },
	],
	[
		"a release with several files",
		{ link_look: { format: "choice", files: [1, 2, 3, 4].map(n => ({ name: "lamp-" + n + ".zip", link: "https://example.com/" + n + ".zip" })) } },
		toInside,
		{
			...LINK_PAGE,
			"lamp-1.zip": sends("link_look", { link: "https://example.com/1.zip" }),
			"lamp-2.zip": sends("link_look", { link: "https://example.com/2.zip" }),
			"lamp-3.zip": sends("link_look", { link: "https://example.com/3.zip" }),
			"Next page": shows(/lamp-4\.zip/),
		},
	],
	[
		"a plugin from a link that needs a newer Framey",
		{ ...inside({ eligible: false, code: "incompatible", ...NEWER }), loader_check: { loader: { state: "current" } } },
		toInside,
		{
			...LINK_PAGE,
			Cancel: shows(/The link to a plugin's ZIP/),
			"Update Framey": sends("loader_check", undefined, /You have the latest version/),
		},
	],
	[
		"a plugin from a link that Framey does not replace",
		{ list: [plugin("rain", "Rain Window")], ...inside({ eligible: false, code: "linked", reason: "It is linked.", installed: "1.0.0" }) },
		toInside,
		{ ...LINK_PAGE, Cancel: shows(/The link to a plugin's ZIP/), Manage: shows(/Start/) },
	],
	[
		"searching the Store",
		{},
		["Store", "Search"],
		{ "More filters": opens("#discover"), Back: shows(/Rain Window/, /Settings/), Close: closes, "Rain Window": shows(/Version 2\.0\.0/) },
	],
	[
		"a plugin in the Store",
		{ ...shop({ description: story }), catalog_install: { ok: "rain" } },
		["Store", "Rain Window"],
		{
			...BACK, Versions: sends("versions_list", { page: true }),
			Install: INSTALLS,
			"Read more": shows(/It rains outside/, /1 of 2/),
		},
	],
	[
		"a plugin from a saved list, while the newest one cannot be read: a refresh would not help, so it can be installed",
		{ ...shop({}, { stale: true, hold: null }), catalog_install: { ok: "rain" } },
		["Store", "Rain Window"],
		{ "All details": opens("#discover"), ...BACK, Versions: sends("versions_list", { page: true }), Install: INSTALLS },
	],
	[
		"a plugin from a saved list that is too old: a refresh can help, so it comes before installing",
		shop({}, { stale: true, hold: { reason: "old", message: "Made-up: too old." } }),
		["Store", "Rain Window"],
		{ "All details": opens("#discover"), ...BACK, Versions: sends("versions_list", { page: true }), "Refresh first": env => assert.equal(env.sent("catalog_list").at(-1).arg.refresh, true) },
	],
	[
		"a Store plugin that needs a newer Framey",
		{ ...shop({ eligible: false, ...NEWER }), loader_check: { loader: { state: "current" } } },
		["Store", "Rain Window"],
		{ "All details": opens("#discover"), ...BACK, Versions: sends("versions_list", { page: true }), "Update Framey": sends("loader_check", undefined, /You have the latest version/) },
	],
	[
		"a Store plugin that is installed",
		{ list: [plugin("rain", "Rain Window")], ...shop({ eligible: false, installed: true }) },
		["Store", "Rain Window"],
		{ "All details": opens("#discover"), ...BACK, Versions: sends("versions_list", { page: true }), Manage: shows(/Start/), Remove: shows(/Remove this plugin\?/) },
	],
	[
		"removing a plugin from its page in the Store",
		{ list: [plugin("rain", "Rain Window")], ...shop({ eligible: false, installed: true }) },
		["Store", "Rain Window", "Remove"],
		{
			Back: shows(/Manage/),
			Close: closes,
			"Keep it": shows(/Manage/),
			"Delete its settings too (switch)": shows(/They cannot be brought back/),
			Remove: sends("uninstall", { id: "rain", purge: false }, /Rain Window was removed/),
		},
	],
	[
		"a Store plugin with an update",
		{ list: [plugin("rain", "Rain Window")], ...shop({ installed: true, update_available: true }), catalog_install: { ok: "rain" } },
		["Store", "Rain Window"],
		{ "All details": opens("#discover"), ...BACK, Versions: sends("versions_list", { page: true }), Update: INSTALLS, Remove: shows(/Remove this plugin\?/) },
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
		"during an install",
		{ catalog_install: null, catalog_job: { job }, catalog_cancel: { ok: true, job: 7 } },
		["Store", "Rain Window", "Install"],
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
			Advanced: shows(/Developer mode/),
			Language: sends("language_list", { page: true }, /Language/),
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
			Advanced: shows(/Developer mode/),
			Language: sends("language_list", { page: true }, /Language/),
			Help: shows(/Framey writes the report for you/),
			"Update Framey": sends(
				"loader_update",
				{ confirm: false, candidate: { tag: "v9.0.0", commit: "abc" } },
				/Installed\. Framey opens again soon/,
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
			"Next page": shows(/Test versions/, /tried less and can go wrong/),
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
			"Next page": shows(/Test versions/, /tried less and can go wrong/),
			"Versions and notes": opens("#settings:updates"),
			"Check for updates": sends("loader_check"),
		},
	],
	[
		"update choices, the second page",
		{ loader_check: { loader: { state: "current" } } },
		["Settings", "Updates", "Next page"],
		{
			Back: shows(/Check every day/, /Versions and notes/),
			Close: closes,
			"Test versions": byHand("prefs_set"),
			"Test versions (switch)": byHand("prefs_set"),
			"Plugin test versions": byHand("prefs_set"),
			"Plugin test versions (switch)": byHand("prefs_set"),
			"Check for updates": sends("loader_check", undefined, /You have the latest version/),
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
			"Start without plugins": shows(/Start without plugins/),
			"Start without plugins (switch)": byHand("start_plain"),
			"Developer mode": shows(/Developer mode/),
			"Developer mode (switch)": byHand("dev_mode"),
			"Add a plugin": shows(/From a link/),
			"Remote access": sends("remote_state", undefined, /can sign in to this headset/),
			"Next page": shows(/Plugin tools/, /Memory/, /Upkeep checks/, /More settings/),
		},
	],
	[
		"Advanced, the second page",
		{},
		["Settings", "Advanced", "Next page"],
		{
			...BACK,
			"Plugin tools": opens("#modules"),
			Memory: opens("#settings:worker"),
			"Upkeep checks": opens("#settings:maintenance"),
			"More settings": opens("#settings:preferences"),
			"Previous page": shows(/Remote access/),
		},
	],
	[
		"adding a plugin from Settings",
		{},
		["Settings", "Advanced", "Add a plugin"],
		{ Back: shows(/Remote access/, /Developer mode/), Close: closes, "From a link": shows(/The link to a plugin's ZIP/) },
	],
	[
		"a plugin that asks before it works inside Steam",
		{
			...one({ enabled: false, question: "It works inside Steam, so Framey asks first." }),
			enable: { error: "Asks first", ask: { title: "Night Clock", trust: "", may: "What it may do.", more: "", out: [], yes: "Yes", no: "Not now", answer: "a" } },
		},
		manage,
		{ ...BACK, "More for Night Clock": shows(/Restart/), "See the question": sends("enable", "clock", /What it may do/) },
	],
	[
		"a hidden plugin with a yes that can be taken back",
		{
			...one({ scripts: { state: "yes", text: "Its own code runs in Steam's windows." } }),
			state_get: { order: [], hidden: ["clock"], prefs },
		},
		manage,
		{ ...BACK, Start: sends("reload_one", "clock"), "More for Night Clock": shows(/Restart/), "Show it": sends("mod_hide", { id: "clock", hidden: false }, /no longer hidden/), "Take it back": sends("decky_scripts", { id: "clock", answer: false }) },
	],
	[
		"remote access, off",
		{ remote_state: { state: "off", can: true } },
		["Settings", "Advanced", "Remote access"],
		{ Back: shows(/Developer mode/), Close: closes, "Turn on": shows(/Turn on remote access\?/) },
	],
	[
		"the question before remote access is turned on",
		{ remote_state: { state: "off", can: true } },
		["Settings", "Advanced", "Remote access", "Turn on"],
		{
			Back: shows(/No computer can sign in/),
			Close: closes,
			"Turn on": byHand("remote_on"),
			"Leave it off": shows(/No computer can sign in/),
		},
	],
	[
		"Help",
		{},
		["Settings", "Help"],
		{
			...BACK,
			"Report a problem": reports("settings_support"),
			Status: opens("#settings:support"),
			Logs: sends("log_list", { page: true }),
		},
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

const pressAll = ([name, answers, way, controls, before]) =>
	test("every control works: " + name, async t => {
		const env = await start(t, answers, before);
		await reach(env, answers, way);
		const names = shown(env).map(nameOf);
		/* The line for makers stands under many screens. What it does is tested once, below, and in home-dev.test.js. */
		assert.ok(names.filter(x => x === MAKERS).length < 2, "the line for makers is there at most once");
		assert.deepEqual(names.filter(x => x !== MAKERS).sort(), Object.keys(controls).sort(), "the screen has these controls");
		assert.ok(shown(env).filter(e => /fyh-(go|stop)/.test(e.className)).length < 2, "at most one filled button");
		for (const [label, check] of Object.entries(controls)) {
			await t.test(label, async () => {
				await reach(env, answers, way);
				await pressIt(env, label);
				await check(env);
			});
		}
	});

const theList = () => {
	test("both halves of the screens are run", () => {
		for (const [at, file] of ["controls.test.js", "controls-more.test.js"].entries())
			assert.ok(fs.readFileSync(path.join(__dirname, file), "utf8").includes(`require("./controls-screens").run(${at}, 2);`), file);
	});

	test("the line for makers opens their page", async t => {
		const env = await start(t, {});
		await reach(env, {}, [MAKERS]);
		assert.match(env.said(), /Make your own/);
	});

	test("no button of these pages is missing from the list above", () => {
		/* The file picker is not in this window. home-file.test.js presses what follows it.
		   home-update.test.js presses the button for an older version. */
		const known = new Set([...SCREENS.flatMap(screen => Object.keys(screen[3])), "Another file", "Use the older one"]);
		const root = path.join(__dirname, "../..");
		const lists = ["fy-strings-en.js", "fy-words-home.js"].map(file => fs.readFileSync(path.join(root, file), "utf8")).join("");
		const english = Object.fromEntries([...lists.matchAll(/^\t\t("[a-z]+\.\w+"):\s+(".*"),$/gm)].map(m => [m[1], m[2]]));
		assert.ok(Object.keys(english).length > 500);
		for (const file of ["fy-home.js", "fy-home-kit.js", "fy-home-plugins.js", "fy-home-store.js", "fy-home-settings.js", "fy-home-file.js", "fy-home-remote.js", "fy-news.js"]) {
			/* A label is asked for by its key in the one list, so it is looked up there. */
			const source = fs.readFileSync(path.join(root, file), "utf8").replace(/\bT\(("[a-z]+\.\w+")\)/g, (call, key) => english[key] || call);
			for (const [, label] of source.matchAll(/\bact\(\s*"([^"]+)"(?! \+)/g)) assert.ok(known.has(label.split(",")[0]), file + ": " + label);
			for (const [, label] of source.matchAll(/\btoggle\(\s*"([^"]+)"/g))
				assert.ok(known.has(label + " (switch)"), file + ": the switch " + label);
		}
	});
};

exports.run = (part, of) => {
	SCREENS.filter((_, at) => at % of === part).forEach(pressAll);
	if (part === 0) theList();
};
