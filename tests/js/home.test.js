"use strict";
/* How the Framey window behaves: it answers every press at once, keeps its place, and says things plainly. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const { PAGES, settle, plugin, prefs, open, kept, installRain } = require("./home-fixture");

test("a switch answers the moment it is pressed, but shows only what is really on", async t => {
	const env = await open(t, { disable: null });
	env.find("Night Clock", "switch").click();
	const pressed = env.find("Night Clock", "switch");
	assert.equal(pressed.getAttribute("aria-checked"), "true", "it is still on until the service has turned it off");
	assert.equal(pressed.dataset.busy, "true");
	assert.equal(env.box().getAttribute("aria-busy"), "true");
	pressed.click();
	assert.equal(env.sent("disable").length, 1, "a second press while it waits for its turn does nothing");
	assert.equal(env.sent("enable").length, 0);
	env.answer(env.sent("disable")[0], { error: "Busy: another check or update is running" });
	await settle();
	assert.equal(env.find("Night Clock", "switch").getAttribute("aria-checked"), "true");
	assert.match(env.said(), /Busy: another check or update is running/);
	assert.equal(env.box().hasAttribute("aria-busy"), false);
});

test("a switch that did not change anything says so instead of showing what was asked", async t => {
	const env = await open(t, { disable: { ok: true }, enable: { ok: true }, prefs_set: { prefs } });
	await env.press("Night Clock", "switch");
	assert.equal(isOn(env, "Night Clock"), true);
	assert.match(env.said(), /That did not change\. Try again\./);
	assert.doesNotMatch(env.said(), /Turned off/);
	await env.press(/^Desk Lamp/);
	await env.press("Turn on");
	assert.match(env.said(), /That did not change\. Try again\./);
	assert.doesNotMatch(env.said(), /Turned on/);
	await env.press("Back");
	await env.press("Settings");
	await env.press("Updates", "switch");
	assert.equal(isOn(env, "Updates"), false);
	assert.match(env.said(), /That did not change\. Try again\./);
});

test("the list stays on screen while a switch is being saved", async t => {
	const env = await open(t);
	env.replies.list = null;
	await env.press("Night Clock", "switch");
	assert.doesNotMatch(env.said(), /Loading/);
	assert.ok(env.find(/^Night Clock/));
	env.answer(env.sent("list").at(-1), [plugin("clock", "Night Clock", { enabled: false })]);
	await settle();
	assert.match(env.said(), /Turned off/);
});

test("a control keeps the focus when its screen is drawn again", async t => {
	const env = await open(t);
	env.find("Night Clock", "switch").focus();
	await env.press("Night Clock", "switch");
	assert.equal(env.document.activeElement, env.find("Night Clock", "switch"));
});

test("a button that is working shows it, whichever button it is", async t => {
	const env = await open(t, { check: null });
	env.find("Check for updates").click();
	assert.equal(env.find("Check for updates").dataset.busy, "true");
	assert.match(env.said(), /Checking/);
});

/* The service's settings, kept the way the real one keeps them. */
const keeps = (first = {}) => {
	const now = { ...prefs, ...first };
	return {
		now,
		state_get: () => ({ order: ["clock", "lamp"], hidden: [], prefs: { ...now } }),
		prefs_set: arg => ({ prefs: { ...Object.assign(now, JSON.parse(JSON.stringify(arg))) } }),
	};
};
const isOn = (env, name) => env.find(name, "switch").getAttribute("aria-checked") === "true";

test("the Updates switch is the daily check, and Settings says what that means", async t => {
	const mine = keeps();
	const env = await open(t, mine);
	await env.press("Settings");
	assert.equal(isOn(env, "Updates"), false);
	assert.match(env.said(), /Only when you check/);
	await env.press("Updates", "switch");
	assert.deepEqual(mine.now, { autocheck: true, notify_loader: true, notify_plugins: true });
	assert.equal(isOn(env, "Updates"), true);
	assert.match(env.said(), /Tells you when one is ready/);
	await env.press("Updates", "switch");
	assert.equal(mine.now.autocheck, false, "off means Framey no longer goes online by itself");
	assert.match(env.said(), /Only when you check/);
});

test("the Updates switch keeps the separate choices", async t => {
	const mine = keeps({ autocheck: true, notify_plugins: true });
	const env = await open(t, mine);
	await env.press("Settings");
	await env.press("Updates", "switch");
	await env.press("Updates", "switch");
	assert.deepEqual(mine.now, { autocheck: true, notify_loader: false, notify_plugins: true });
	const quiet = await open(t, keeps({ autocheck: true }));
	await quiet.press("Settings");
	assert.equal(isOn(quiet, "Updates"), true);
	assert.match(quiet.said(), /Checks daily, won't tell you/);
});

test("without the daily check the two message switches say what they need", async t => {
	const mine = keeps({ notify_loader: true });
	const env = await open(t, mine);
	await env.press("Settings");
	assert.match(env.said(), /Only when you check/);
	await env.press(/^Updates/);
	assert.equal(env.said().match(/Needs the daily check/g).length, 2);
	await env.press("Framey updates", "switch");
	assert.equal(mine.now.notify_loader, true, "nothing changes");
	await env.press(/^Framey updates/);
	assert.equal(mine.now.notify_loader, true);
	assert.match(env.said(), /Turn on the daily check first/);
	await env.press("Check every day", "switch");
	assert.doesNotMatch(env.said(), /Needs the daily check/);
	await env.press("Plugin updates", "switch");
	assert.deepEqual(mine.now, { autocheck: true, notify_loader: true, notify_plugins: true });
});

test("settings that could not be read are not shown as off", async t => {
	const env = await open(t, { state_get: { error: "Framey core did not reply in 15 s" } });
	await env.press("Settings");
	assert.match(env.said(), /Could not read your settings/);
	assert.equal(env.find("Updates", "switch"), undefined);
	await env.press(/^Updates/);
	assert.match(env.said(), /Could not read your settings/);
	assert.equal(env.box().querySelectorAll('[role="switch"]').length, 0);
	env.replies.state_get = keeps({ autocheck: true }).state_get;
	await env.press("Try again");
	assert.equal(isOn(env, "Check every day"), true);
});

test("Framey can be checked and updated without leaving Settings", async t => {
	const env = await open(t, {
		loader_check: { loader: { state: "update", latest: "1.2.0", candidate: { tag: "v1.2.0", commit: "b".repeat(40) } } },
		loader_update: null,
	});
	await env.press("Settings");
	assert.match(env.said(), /Framey 1\.1\.0/);
	await env.press("Check for updates");
	assert.match(env.said(), /Framey 1\.2\.0 is ready/);
	await env.press("Update Framey");
	assert.deepEqual(JSON.parse(JSON.stringify(env.sent("loader_update")[0].arg)), {
		confirm: false,
		candidate: { tag: "v1.2.0", commit: "b".repeat(40) },
	});
});

test("no newer version is calm news, but a check that failed says so", async t => {
	const env = await open(t, { loader_check: { loader: { state: "error", code: "no_release", msg: "made-up words" } } });
	await env.press("Settings");
	await env.press("Check for updates");
	const note = () => env.box().querySelector(".fyh-said");
	assert.equal(note().textContent, "No newer version yet");
	assert.ok(note().classList.contains("fyh-soft"));
	/* This answer also comes when the project is private or renamed, so Framey does not know. */
	for (const msg of [
		"not found on GitHub (no release yet, private, or renamed)",
		"GitHub could not find this. The project may be private, renamed or removed, or have no release yet.",
	]) {
		env.replies.loader_check = { loader: { state: "error", msg } };
		await env.press("Check for updates");
		assert.equal(note().textContent, "Could not check. No release was found.");
		assert.ok(note().classList.contains("fyh-bad"));
	}
});

test("a check that failed for a longer reason gets a screen where all of it can be read, and can be tried again", async t => {
	const env = await open(t, { loader_check: { loader: { state: "error", msg: "network error: made-up" } } });
	await env.press("Settings");
	await env.press("Check for updates");
	assert.match(env.said(), /Framey has no internet\. Check your connection\./);
	assert.equal(env.find("Check for updates"), undefined, "not squeezed in beside that button");
	env.replies.loader_check = { loader: { state: "current" } };
	await env.press("Try again");
	assert.match(env.said(), /You have the latest version/);
	assert.ok(env.find("Updates", "switch"), "back on the page where it was asked");
});

const no = (...reasons) => ({ state: "incompatible", reasons });
const NEWER = no("needs Framey 9.0.0 or newer; you have 1.1.0"),
	OLDER = no("supports Framey up to 0.9.0; you have 1.1.0"),
	CHIP = no("built for linux-x86_64; this headset is linux-aarch64");
const mains = env => [...env.box().querySelectorAll(".fyh-foot .fyh-act")].map(e => e.textContent);

test("a plugin that only needs a newer Framey is not blamed on the headset", async t => {
	const rows = [
		{ id: "future", name: "Future Lamp", eligible: false, compat: NEWER },
		{ id: "past", name: "Past Lamp", eligible: false, compat: OLDER },
		{ id: "both", name: "Both Lamp", eligible: false, compat: no(...NEWER.reasons, ...CHIP.reasons) },
	];
	const env = await open(t, { catalog_list: { rows, origin: "network" }, loader_check: null });
	await env.press("Store");
	await env.press(/^Both Lamp/);
	assert.match(env.said(), /Won't work on this headset/);
	assert.equal(env.find("Update Framey"), undefined);
	await env.press("Back");
	await env.press(/^Past Lamp/);
	assert.match(env.said(), /Made for an older Framey/);
	assert.doesNotMatch(env.said(), /Won't work on this headset/);
	await env.press("Back");
	await env.press(/^Future Lamp/);
	assert.match(env.said(), /Needs a newer Framey/);
	assert.match(env.said(), /9\.0\.0 or newer/);
	assert.doesNotMatch(env.said(), /Won't work on this headset/);
	await env.press("Update Framey");
	assert.match(env.said(), /Check every day/);
	assert.equal(env.sent("loader_check").length, 1, "it looks at once");
});

test("a plugin that will not work can be turned off or removed from its own page", async t => {
	const env = await open(t, { list: [plugin("deck", "Deck Only", { compat: CHIP })] });
	await env.press(/^Deck Only/);
	assert.match(env.said(), /Won't work on this headset/);
	assert.deepEqual(mains(env), ["Turn off", "Remove"]);
	assert.equal(env.box().querySelectorAll(".fyh-go").length, 1);
	await env.press("Remove");
	assert.match(env.said(), /Remove this plugin\?/);
	await env.press("Keep it");
	env.replies.list = [plugin("deck", "Deck Only", { compat: CHIP, enabled: false })];
	await env.press("Turn off");
	assert.equal(env.sent("disable")[0].arg, "deck");
	assert.match(env.said(), /Turned off/);
	assert.deepEqual(mains(env), ["Remove"]);
	const future = await open(t, { list: [plugin("lamp", "Future Lamp", { compat: NEWER })] });
	await future.press(/^Future Lamp/);
	assert.deepEqual(mains(future), ["Update Framey", "Turn off"]);
});

test("a paused plugin leads to safe mode, and one without a page says that it works", async t => {
	const state = { order: [], hidden: [], prefs, safe: true };
	const env = await open(t, { list: [plugin("clock", "Night Clock")], state_get: state });
	await env.press(/^Night Clock/);
	assert.match(env.said(), /Paused while safe mode is on/);
	const opened = [];
	env.window.__S.K.windowPages = [
		{ id: "#settings:preferences", name: "Preferences", render: () => opened.push("preferences") },
	];
	await env.press("Safe mode settings").catch(() => {});
	assert.deepEqual(opened, ["preferences"]);
	const quiet = await open(t, { list: [plugin("quiet", "Quiet Helper", { has_page: false })] });
	await quiet.press(/^Quiet Helper/);
	assert.match(quiet.said(), /This plugin works in the background\./);
	assert.deepEqual(mains(quiet), ["Turn off"]);
	const nothing = { has_page: false, has_backend: false };
	const addOn = await open(t, { list: [plugin("addon", "Reader", nothing)] });
	await addOn.press(/^Reader/);
	assert.match(addOn.said(), /has no page and runs nothing by itself\. Another plugin can use it\./);
	const msg = 'This plugin has the same name as a part of Framey, "core", so it cannot run. Its files are kept.';
	const taken = { compat: { state: "incompatible", badge: "name", msg, reasons: [msg] } };
	const named = await open(t, { list: [plugin("core", "Apple", taken)] });
	await named.press(/^Apple/);
	assert.ok(named.said().includes(msg), named.said());
	assert.doesNotMatch(named.said(), /broken/);
	assert.deepEqual(mains(named), ["Turn off", "Remove"]);
});

test("a working plugin is only said to be running, and a stopped one says so once", async t => {
	const env = await open(t);
	env.plugin("clock", { name: "Night Clock" });
	await env.press("Store");
	await env.press("Plugins");
	env.window.Framey._k("core-token-for-tests").homePlugin = "clock";
	env.window.Framey.open("#home");
	await settle();
	await env.press("Back");
	assert.match(env.said(), /Running on this headset/);
	assert.doesNotMatch(env.said(), /Working on this headset/);
	assert.match(env.said(), /No problems reported/);
	const stopped = await open(t, { list: [plugin("timer", "Pocket Timer", { fail: { msg: "TypeError: made-up fault" } })] });
	await stopped.press(/^Pocket Timer/);
	assert.equal(stopped.said().match(/stopped working|not working/gi).length, 1);
	assert.match(stopped.said(), /Put it back clean/);
	assert.doesNotMatch(stopped.said(), /TypeError/);
	assert.deepEqual(mains(stopped), ["Try again", "Report", "Show the log"]);
});

test("the Decky card says what people need to know first", async t => {
	const env = await open(t);
	await env.press("Settings");
	await env.press(/^Decky plugins/);
	for (const line of [
		"Some work here, some don't",
		"Most were made for the Steam Deck",
		"Read a plugin's page before you add it",
		"Plugins built for PC chips won't run",
	])
		assert.ok(env.said().includes(line), line);
});

test("Decky plugins can be turned on from the Settings list", async t => {
	const env = await open(t, { decky_runtime_enable: arg => ({ enabled: arg.enabled }) });
	await env.press("Settings");
	await env.press("Decky plugins", "switch");
	assert.equal(env.find("Decky plugins", "switch").getAttribute("aria-checked"), "true");
	assert.deepEqual(JSON.parse(JSON.stringify(env.sent("decky_runtime_enable")[0].arg)), { enabled: true });
});

test("leaving while Decky plugins turn on keeps the result", async t => {
	const env = await open(t, { decky_runtime_enable: null });
	const told = [];
	env.window.__S.K.optionalRuntime = { invalidate: reply => told.push(reply.enabled) };
	await env.press("Settings");
	await env.press("Decky plugins", "switch");
	await env.press("Plugins");
	await env.press("Settings");
	assert.match(env.said(), /Turning on/);
	assert.equal(env.find("Decky plugins", "switch"), undefined, "it cannot be pressed twice");
	await env.press(/^Decky plugins/);
	assert.equal(env.find("Decky Store"), undefined, "it is not on yet");
	await env.press("Back");
	env.answer(env.sent("decky_runtime_enable")[0], { enabled: true });
	await settle();
	assert.equal(isOn(env, "Decky plugins"), true);
	assert.deepEqual(told, [true]);
	env.answer((env.find("Decky plugins", "switch").click(), env.sent("decky_runtime_enable")[1]), { error: "Made-up fault" });
	await settle();
	assert.equal(isOn(env, "Decky plugins"), true);
	assert.equal(env.document.body.textContent.match(/Made-up fault/g).length, 1, "said once, on the screen itself");
});

test("a Decky failure is told even when the person has moved on", async t => {
	const env = await open(t, { decky_runtime_enable: null });
	await env.press("Settings");
	await env.press("Decky plugins", "switch");
	await env.press("Plugins");
	env.answer(env.sent("decky_runtime_enable")[0], { enabled: false, error: { message: "The download stopped" } });
	await settle();
	assert.match(env.document.body.textContent, /Decky plugins did not turn on: The download stopped/);
	await env.press("Settings");
	assert.equal(isOn(env, "Decky plugins"), false);
});

const many = Array.from({ length: 6 }, (_, i) => plugin("made" + i, "Made up " + i));

test("opening Framey again returns to where the person was", async t => {
	const first = await open(t, { list: many });
	await first.press("Next page");
	assert.ok(first.find(/^Made up 5/));
	const second = await open(t, { list: many }, { memory: kept(first) });
	assert.ok(second.find(/^Made up 5/));
	await second.press("Settings");
	await second.press(/^Advanced/);
	const third = await open(t, { list: many }, { memory: kept(second) });
	assert.ok(third.find(/^Remote access/));
	await third.press("Back");
	assert.ok(third.find("Settings"));
});

/* After a plugin is turned on or off the service loads the whole window again, in the same page. */
const rebuilt = env => ({ memory: { ...env.window.localStorage }, session: { ...env.window.sessionStorage } });

test("an update is only called finished when the protected step is really done", async t => {
	const waiting = plugin("clock", "Night Clock", { pending: true });
	const env = await open(t, { list: [waiting], retry: { error: "Partial update: the made-up helper did not answer" } });
	await env.press(/^Night Clock/);
	await env.press("Finish update");
	assert.equal(env.sent("finish").length, 0, "finish throws the older copy away; it does not do the waiting step");
	assert.doesNotMatch(env.said(), /Update finished/);
	assert.match(env.said(), /Partial update/);
	env.replies.retry = { ok: "clock" };
	await env.press("Finish update");
	assert.doesNotMatch(env.said(), /Update finished/, "the list still says it waits");
	assert.match(env.said(), /The update is still waiting/);
	env.replies.retry = () => ((env.replies.list = [plugin("clock", "Night Clock")]), { ok: "clock" });
	await env.press("Finish update");
	assert.match(env.said(), /Update finished/);
});

test("the message about a new Framey leads to a button that updates it", async t => {
	const newer = { loader: { state: "update", latest: "9.0.0", candidate: { tag: "v9.0.0", commit: "abc" } } };
	const env = await open(t, { loader_check: newer });
	env.event("_core", "notice", { title: "Framey update available", actions: [{ id: "open:settings", label: "Open Settings" }] });
	[...env.document.querySelectorAll("button")].find(x => x.textContent === "Open Settings").click();
	await settle();
	assert.ok(env.find("Update"), env.said());
	assert.match(env.said(), /Framey 9\.0\.0 is ready/);
	assert.match(env.said(), /Check every day/);
});

test("an update leaves the older Framey that is kept to the service, and says that going back stays possible", async t => {
	const newer = { loader: { state: "update", latest: "9.0.0", candidate: { tag: "v9.0.0", commit: "abc" } } };
	const env = await open(t, { loader: { kept: true }, loader_check: newer, loader_update: { error: "Made-up fault" } });
	await env.press("Settings");
	await env.press(/^Updates/);
	assert.match(env.said(), /go back a version/, "the row names the way back");
	assert.doesNotMatch(env.said(), /Finish the last update/, "nothing has to be finished");
	await env.press("Back");
	await env.press("Check for updates");
	assert.match(env.said(), /The old one is kept/);
	await env.press("Update Framey");
	assert.equal(env.sent("loader_update").length, 1);
	assert.match(env.said(), /Made-up fault/);
	assert.equal(env.sent("loader_done").length, 0, "the page never deletes the older copy itself");
});

test("the message and the updates found survive the window being loaded again", async t => {
	const update = { check: { checked: { clock: { state: "update" } } } };
	const env = await open(t, update);
	await env.press("Check for updates");
	assert.ok(env.find("Update 1"));
	await env.press("Desk Lamp", "switch");
	assert.match(env.said(), /Turned on/);
	const after = await open(t, update, rebuilt(env));
	assert.match(after.said(), /Turned on/);
	assert.ok(after.find("Update 1"));
	const later = await open(t, update, rebuilt(after));
	assert.doesNotMatch(later.said(), /Turned on/, "said once");
	await env.press(/^Night Clock/);
	await env.press("Start");
	const page = await open(t, update, rebuilt(env));
	assert.match(page.said(), /Started/);
	assert.ok(page.find("Back"), "still on that plugin");
});

test("the place is forgotten after half an hour, and nothing but the place is kept", async t => {
	const env = await open(t, { list: many });
	await env.press("Settings");
	const place = JSON.parse(kept(env).fyHome);
	assert.deepEqual(Object.keys(place).sort(), ["at", "tab"]);
	place.at -= 31 * 60000;
	const later = await open(t, { list: many }, { memory: { fyHome: JSON.stringify(place) } });
	assert.ok(later.find(/^Made up 0/));
	const spoiled = await open(t, { list: many }, { memory: { fyHome: "{broken" } });
	assert.ok(spoiled.find(/^Made up 0/));
});

for (const [file, tab] of [
	["fy-home-plugins.js", "Plugins"],
	["fy-home-store.js", "Store"],
	["fy-home-settings.js", "Settings"],
])
	test("without " + file + " the other tabs work and " + tab + " says what is wrong", async t => {
		const env = await open(t, {}, { without: [file] });
		await env.press(tab);
		assert.match(env.said(), /This page did not load/);
		for (const other of ["Plugins", "Store", "Settings"].filter(name => name !== tab)) {
			await env.press(other);
			assert.doesNotMatch(env.said(), /did not load/);
		}
	});

test("the pages work without fy-fit.js, and make no promise about a plugin", async t => {
	const rows = [{ id: "rain", name: "Rain Window", version: "1.0.0", eligible: true, compat: { state: "ok" } }];
	const env = await open(t, { catalog_list: { rows, origin: "network" } }, { without: ["fy-fit.js"] });
	await env.press(/^Night Clock/);
	assert.match(env.said(), /Framey could not check this plugin/);
	assert.ok(env.find("Start"));
	await env.press("Back");
	await env.press("Store");
	await env.press(/^Rain Window/);
	assert.doesNotMatch(env.said(), /Should work|Working|Running/);
	assert.ok(env.find("Install"));
});

test("the service loads every page file that these tests use", () => {
	const loaded = fs.readFileSync(path.join(__dirname, "../../fy_frontend.py"), "utf8");
	for (const file of PAGES) assert.ok(loaded.includes('"' + file + '"'), file);
});

test("the pages of a plugin work without fy-home-back.js", async t => {
	const list = [plugin("clock", "Night Clock", { kept: { version: "0.9.0", older: true }, fail: { msg: "made-up fault" } })];
	const env = await open(t, { list }, { without: ["fy-home-back.js"] });
	await env.press(/^Night Clock/);
	assert.match(env.said(), /Try again, or send a report/);
	await env.press("More for Night Clock");
	assert.ok(env.find(/^Update/));
	assert.ok(env.find("Remove"));
});

test("a remembered plugin does not trap the window when the Plugins page is broken", async t => {
	const memory = { fyHome: JSON.stringify({ tab: "plugins", plugin: "clock", at: Date.now() }) };
	const env = await open(t, {}, { without: ["fy-home-plugins.js"], memory });
	assert.match(env.said(), /This page did not load/);
});

test("a plugin is called ready only when it is really there", async t => {
	/* Opened again while it is still being installed. */
	const env = await installRain(t, null);
	const early = await open(t, {}, { memory: kept(env) });
	assert.doesNotMatch(early.said(), /Ready to use/);
	const done = await open(t, { list: [plugin("rain", "Rain Window")] }, { memory: kept(env) });
	assert.match(done.said(), /Ready to use/);
});

test("an install that failed is forgotten, and said even when the person has moved on", async t => {
	const env = await installRain(t, { error: "Disk is full" });
	assert.match(env.said(), /Disk is full/);
	const again = await open(t, { list: [plugin("rain", "Rain Window")] }, { memory: kept(env) });
	assert.doesNotMatch(again.said(), /Ready to use/);
	const away = await installRain(t, null);
	await away.press("Back");
	await away.press("Settings");
	away.answer(away.sent("catalog_install")[0], { error: "Disk is full" });
	await settle();
	assert.match(away.document.body.textContent, /Rain Window was not installed: Disk is full/);
	assert.ok(away.find("Updates", "switch"), "the person stays where they were");
	assert.equal(JSON.parse(kept(away).fyHome).added, undefined);
});

test("the Store never promises a plugin it cannot add", async t => {
	const rows = [
		{
			id: "fan",
			name: "Fan Control",
			version: "1.0.0",
			platform: ["linux-aarch64"],
			compat: { state: "ok" },
			eligible: false,
			reason: "Requires Framey App signed privileged setup",
		},
	];
	const env = await open(t, { catalog_list: { rows, origin: "network" } });
	await env.press("Store");
	assert.doesNotMatch(env.said(), /Should work/);
	await env.press(/^Fan Control/);
	assert.match(env.said(), /The Framey app for your computer adds this one/);
	assert.doesNotMatch(env.said(), /privileged/);
});

test("a saved list says what is needed before something can be installed from it", async t => {
	const rows = [{ id: "lamp", name: "Desk Lamp Two", compat: { state: "ok" }, eligible: true, identity: "a".repeat(64) }];
	for (const [hold, button] of [
		[null, "Install"],
		[{ reason: "old", message: "Made-up: too old." }, "Refresh first"],
		[{ reason: "newer_list", message: "Made-up: update first." }, "Update Framey"],
	]) {
		const env = await open(t, { catalog_list: { rows, origin: "cache", stale: true, hold } });
		await env.press("Store");
		assert.match(env.said(), /Saved list/);
		await env.press(/^Desk Lamp Two/);
		assert.equal(env.box().querySelector(".fyh-go").textContent, button);
		assert.equal(env.said().includes("Made-up"), !!hold);
		assert.equal(!!env.box().querySelector(".fyh-card"), !hold, "the reason takes the room of the card");
	}
});

test("a refresh without a connection says so, and what still works", async t => {
	const rows = [{ id: "lamp", name: "Desk Lamp Two", compat: { state: "ok" }, eligible: true, identity: "a".repeat(64) }];
	const old = { reason: "old", message: "Made-up: too old." };
	const line = "No connection. You can look, but not install.";
	for (const hold of [null, old]) {
		const saved = { rows, origin: "cache", stale: true, hold };
		const env = await open(t, { catalog_list: { ...saved, no_connection: true } });
		await env.press("Store");
		assert.match(env.said(), /Saved list/, "nobody asked for a refresh yet");
		assert.doesNotMatch(env.said(), /No connection/);
		if (hold) {
			await env.press(/^Desk Lamp Two/);
			await env.press("Refresh first");
		} else await env.press("Refresh");
		assert.ok(env.said().includes(line), env.said());
		assert.doesNotMatch(env.said(), /Saved list/, "one line is enough");
		assert.ok(env.find("Refresh"), "it can be tried again at once");
		env.replies.catalog_list = saved;
		await env.press("Refresh");
		assert.doesNotMatch(env.said(), /No connection/);
		assert.match(env.said(), /Saved list/);
	}
});

test("a plugin copied in by hand says it needs starting, and Start is its main button", async t => {
	const env = await open(t, { list: [plugin("copied", "My First Plugin")] });
	assert.match(env.said(), /My First PluginNeeds starting/);
	await env.press(/^My First Plugin/);
	assert.match(env.said(), /Not started yet/);
	assert.doesNotMatch(env.said(), /Running on/);
	assert.equal(env.box().querySelectorAll(".fyh-go").length, 1);
	assert.equal(env.box().querySelector(".fyh-go").textContent, "Start");
	/* The service loads the page before it answers. */
	env.replies.reload_one = () => {
		env.plugin("copied", { name: "My First Plugin" });
		return { ok: true };
	};
	await env.press("Start");
	assert.equal(env.sent("reload_one")[0].arg, "copied");
	assert.match(env.said(), /Started/);
	assert.match(env.said(), /Running on this headset/);
	assert.equal(env.box().querySelector(".fyh-go").textContent, "Open");
	await env.press("Back");
	assert.doesNotMatch(env.said(), /Needs starting/);
});

test("a plugin without a page of its own is not offered Start again and again", async t => {
	const quiet = plugin("quiet", "Quiet Helper", { page: "never" });
	const env = await open(t, { list: () => [{ ...quiet }], reload_one: () => ((quiet.page = "loaded"), { ok: true }) });
	await env.press(/^Quiet Helper/);
	await env.press("Start");
	assert.match(env.said(), /no page to open/);
	assert.equal(env.find("Start"), undefined);
	await env.press("Back");
	assert.doesNotMatch(env.said(), /Needs starting/);
	const told = await open(t, { list: [plugin("quiet", "Quiet Helper", { has_page: false })] });
	assert.doesNotMatch(told.said(), /Needs starting/);
});

const REVIEWED = JSON.parse(
	require("node:fs").readFileSync(require("node:path").join(__dirname, "../../decky_runtime/compat/reviewed.json"), "utf8"),
).packages;
test("every note of Framey's own list stands on the plugin's page, whatever state it is in", async t => {
	const states = [{}, { enabled: false }, { fail: { msg: "made-up fault" } }, { waiting: true }, { has_page: false }];
	for (const { name, note } of Object.values(REVIEWED))
		for (const state of states) {
			const env = await open(t, { list: [plugin("noted", name, { decky_compat: { note }, ...state })] });
			await env.press(new RegExp("^" + name));
			assert.ok(env.said().includes(note), name + " " + JSON.stringify(state));
		}
});

test("Start is not offered where it cannot help", async t => {
	const cases = [
		plugin("a", "Turned Off", { enabled: false }),
		plugin("b", "Broken One", { fail: { msg: "made-up fault" } }),
		plugin("c", "Half Updated", { pending: true }),
		plugin("d", "From Decky", { decky_runtime_available: false }),
	];
	const env = await open(t, { list: cases });
	assert.doesNotMatch(env.said(), /Needs starting/);
	const safe = await open(t, {
		list: [plugin("e", "Paused One")],
		state_get: { order: [], hidden: [], prefs, safe: true },
	});
	assert.doesNotMatch(safe.said(), /Needs starting/);
	await safe.press(/^Paused One/);
	assert.equal(safe.find("Start"), undefined);
});

test("Start does not promise that once is enough", async t => {
	const env = await open(t, { list: [plugin("copied", "My First Plugin")] });
	await env.press(/^My First Plugin/);
	assert.match(env.said(), /Press Start to load it\./);
	assert.doesNotMatch(env.said(), /only do this once/);
});

test("a start that fails says why and can be tried again", async t => {
	const env = await open(t, { list: [plugin("copied", "My First Plugin")], reload_one: { error: "made-up reason" } });
	await env.press(/^My First Plugin/);
	await env.press("Start");
	assert.match(env.said(), /made-up reason/);
	assert.ok(env.find("Start"));
});

test("a repair of the settings file that fails says why", async t => {
	const env = await open(t, { status: { settings_state: "corrupt" }, settings_repair: { error: "The disk is full" } });
	await env.press("Fix it");
	assert.match(env.said(), /The disk is full/);
	assert.ok(env.find("Try again"));
	env.replies.settings_repair = { ok: true };
	env.replies.status = { settings_state: "ok" };
	await env.press("Try again");
	assert.match(env.said(), /Fixed/);
});

const LONG_FAULT = "The made-up plugin could not be changed because another made-up job is still using its files";
test("a long failure gets a screen of its own, with a way back and a way to report it", async t => {
	const env = await open(t, { disable: { error: LONG_FAULT }, prefs_set: { error: LONG_FAULT } });
	await env.press("Night Clock", "switch");
	assert.ok(env.said().includes(LONG_FAULT));
	assert.ok(env.find("Report"));
	await env.press("Back");
	assert.ok(env.find(/^Night Clock/));
	env.replies.list = [plugin("clock", "Night Clock", { kept: { version: "0.9.0", older: true }, fail: { msg: "made-up fault" } })];
	Object.assign(env.replies, { reload_one: { error: LONG_FAULT }, versions_back: { error: LONG_FAULT } });
	for (const steps of [
		["Try again"],
		["More for Night Clock", /^Restart/],
		["Go back"],
	]) {
		await env.press("Store");
		await env.press("Plugins");
		await env.press(/^Night Clock/);
		for (const step of steps) await env.press(step);
		assert.ok(env.said().includes(LONG_FAULT), "after " + steps);
		assert.ok(env.find("Report"));
		assert.match(env.said(), /That did not work/, "on a screen of its own");
		await env.press("Back");
		await env.press("Back");
	}
	await env.press("Store");
	await env.press("Settings");
	await env.press("Updates", "switch");
	assert.ok(env.said().includes(LONG_FAULT));
	await env.press("Back");
	assert.ok(env.find("Updates", "switch"));
});

test("a message on a paged list leaves out the page count, and a longer one the button too", async t => {
	const env = await open(t, { list: many, check: { error: "The list could not be fetched today" } });
	assert.match(env.said(), /1 of 2/);
	await env.press("Made up 0", "switch");
	assert.match(env.said(), /Turned off/);
	assert.doesNotMatch(env.said(), /1 of 2/);
	assert.ok(env.find("Next page"));
	await env.press("Check for updates");
	assert.match(env.said(), /The list could not be fetched today/);
	assert.equal(env.find("Check for updates"), undefined);
	await env.press("Next page");
	assert.ok(env.find("Check for updates"));
});

test("on a single page there is room for a message and the button", async t => {
	const env = await open(t, { check: { checked: { clock: { state: "error" } } } });
	await env.press("Check for updates");
	assert.match(env.said(), /1 could not be checked/);
	assert.ok(env.find("Check for updates"));
});

test("Close, Back and the tabs always work, even while the service is busy", async t => {
	const env = await open(t, { check: null, reload_one: null, loader_check: null });
	env.find("Check for updates").click();
	await env.press("Night Clock", "switch");
	assert.equal(env.sent("disable").length, 0, "other controls wait");
	await env.press("Store");
	assert.match(env.said(), /The Store is empty/);
	env.answer(env.sent("check")[0], { checked: {} });
	await settle();
	assert.match(env.said(), /The Store is empty/, "a late answer does not pull the person back");
	await env.press("Plugins");
	await env.press(/^Night Clock/);
	env.find("Start").click();
	await env.press("Back");
	assert.ok(env.find("Settings"));
	await env.press("Settings");
	env.find("Check for updates").click();
	env.find("Close").click();
	await settle();
	assert.equal(env.document.querySelector(".fy-panel").style.display, "none");
});

test("what an uninstall could not finish is told, with a way to report it", async t => {
	const LEFT = "clock was removed, but its settings could not be: the made-up disk is full";
	const env = await open(t, {
		list: [plugin("clock", "Night Clock", { has_page: false }), plugin("lamp", "Desk Lamp", { enabled: false })],
		uninstall: { ok: true, warning: LEFT },
	});
	await env.press(/^Night Clock/);
	await env.press("More for Night Clock");
	await env.press(/^Remove/);
	await env.press("Remove");
	assert.ok(env.said().includes(LEFT));
	assert.match(env.said(), /Night Clock is gone/);
	assert.doesNotMatch(env.said(), /That did not work/);
	assert.ok(env.find("Report"));
	const after = await open(t, {}, rebuilt(env));
	assert.ok(after.said().includes(LEFT), "it is still there when the service has loaded the window again");
	assert.match(after.said(), /Night Clock is gone/);
	const later = await open(t, {}, rebuilt(after));
	assert.ok(!later.said().includes(LEFT), "but it is told once");
	await env.press("Done");
	assert.ok(env.find(/^Desk Lamp/), "back to the list");
	assert.ok(!env.window.sessionStorage.getItem("fyHomeNews"), "nothing waits for a later window");
	const done = await open(t, {}, rebuilt(env));
	assert.ok(!done.said().includes(LEFT), "Done means done, also when the window is loaded again after it");
});

test("Close on that screen is enough: the next opening shows the plugins, without a word about the one that is gone", async t => {
	const env = await open(t, {
		list: [plugin("clock", "Night Clock", { has_page: false }), plugin("lamp", "Desk Lamp", { enabled: false })],
		uninstall: { ok: true, warning: "clock was removed, but its settings could not be: [Errno 28] No space left on device" },
	});
	await env.press(/^Night Clock/);
	await env.press("More for Night Clock");
	await env.press(/^Remove/);
	await env.press("Remove");
	assert.match(env.said(), /its settings could not be: the disk is full/);
	assert.doesNotMatch(env.said(), /Errno/);
	env.replies.list = [plugin("lamp", "Desk Lamp", { enabled: false })];
	await env.press("Close");
	env.window.Framey.open("#home");
	await settle();
	assert.ok(env.find(/^Desk Lamp/));
	assert.doesNotMatch(env.said(), /no longer installed/);
});

test("settings that could not be deleted are told in words that fit, however long the name is", async t => {
	const name = "A made-up plugin with a very long name indeed";
	const env = await open(t, {
		list: [plugin("clock", name, { has_page: false }), plugin("lamp", "Desk Lamp", { enabled: false })],
		uninstall: { ok: true, purge_failed: ["a"] },
	});
	await env.press(new RegExp("^" + name));
	await env.press("More for " + name);
	await env.press(/^Remove/);
	await env.press("Remove");
	const words = env.box().querySelector(".fyh-said").textContent;
	assert.match(words, /some of its settings could not be deleted/);
	assert.ok(words.length < 80, words);
});

test("a plugin that was removed while it updated is calm news", async t => {
	const env = await open(t, {
		list: [plugin("clock", "Night Clock", { has_page: false }), plugin("lamp", "Desk Lamp", { enabled: false })],
		update: null,
	});
	await env.press(/^Night Clock/);
	await env.press("More for Night Clock");
	await env.press(/^Update/);
	env.replies.list = [plugin("lamp", "Desk Lamp", { enabled: false })];
	env.answer(env.sent("update")[0], { error: "This plugin was removed while its update was on the way.", code: "removed" });
	await settle();
	assert.match(env.said(), /Night Clock was removed, so it was not updated/);
	assert.doesNotMatch(env.said(), /That did not work/);
	assert.ok(env.find(/^Desk Lamp/));
});

test("Settings tell what Framey could not find in Steam, and that it opened inside Steam", async t => {
	const none = await open(t, { panel_status: { mode: "window" } });
	await none.press("Settings");
	assert.ok(none.find(/^Help, Report a problem/));
	await none.press(/^Help/);
	assert.doesNotMatch(none.said(), /inside Steam/);
	const some = await open(t, {
		panel_status: {
			mode: "embedded",
			inside_steam: true,
			problems: [
				{ check: "popup", state: "changed", message: "Steam changed how it opens windows." },
				{ check: "links", state: "missing", message: "SteamOS cannot open web links for Framey." },
			],
		},
	});
	await some.press("Settings");
	assert.ok(some.find(/^Help, Something in Steam has changed/));
	await some.press(/^Help/);
	assert.match(some.said(), /Framey opened inside Steam/);
	assert.match(some.said(), /Steam changed how it opens windows\. And 1 more\./);
	const inside = await open(t, { panel_status: { mode: "embedded", inside_steam: true } });
	await inside.press("Settings");
	await inside.press(/^Help/);
	assert.match(inside.said(), /Framey opened inside Steam/);
});
