"use strict";
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { boot: bootWindow, settle } = require("./window-fixture");
const plain = value => JSON.parse(JSON.stringify(value));
const candidate = { tag: "v2.0.0", commit: "a".repeat(40), published: "2026-10-01" };
function boot(over = {}) {
	const replies = {
		loader: { commit: "1234567", kept: true },
		loader_done: { ok: true },
		state_get: {
			prefs: {
				autocheck: false,
				notify_loader: true,
				notify_plugins: false,
				workers_max: 2,
				channel: "stable",
				dev: { enabled: false },
			},
			safe: true,
		},
		autocheck_status: { enabled: false, last: 0 },
		maint_prefs: { "maint.enabled_background": true, "maint.window_days": 365 },
		status: {},
		panel_status: {
			mode: "window",
			layout: "window",
			placements: { compact: true, window: true },
			active: true,
			available: true,
		},
		loader_check: { loader: { state: "update", notes: "fixture notes" }, candidate, installed: { version: "1.0.0" } },
		...over,
	};
	const c = bootWindow(replies);
	return {
		...c,
		requests: c.calls,
		open: (name = "preferences") => c.open("#settings:" + name),
	};
}
test("private window routes open focused screens and #settings defaults to Preferences", async () => {
	const c = boot();
	assert.deepEqual(
		Array.from(c.K.windowPages, page => page.id),
		[
			"#settings:preferences",
			"#settings:updates",
			"#settings:decky",
			"#settings:maintenance",
			"#settings:worker",
			"#settings:support",
		],
	);
	await c.open();
	for (const label of ["Check automatically", "Tell me about Framey updates", "Tell me about plugin updates"])
		assert.ok(c.control(label), label);
	assert.equal(c.title(), "More settings");
	await c.click("About safe mode");
	assert.ok((await c.all()).includes("Safe mode is on"));
	await c.click("Back");
	assert.equal(c.control("Updates"), undefined);
	assert.equal(c.K.pageNavigation?.()?.count > 1, false);
	c.FY.open("#settings");
	await settle();
	assert.ok(c.control("Check automatically"));
	c.close();
});
test("Updates has one filled button that follows what is known, and confirms the exact version first", async () => {
	const c = boot({ loader_update: { ok: true } });
	await c.open("updates");
	assert.equal(c.title(), "Versions and notes");
	assert.deepEqual(c.filled().map(e => e.textContent), ["Check for updates"]);
	assert.equal(c.text().match(/Not checked yet/g).length, 1);
	for (const label of ["History", "Keep this version", "Go back a version"]) assert.ok(c.control(label), label);
	await c.click("Check for updates");
	assert.deepEqual(c.filled().map(e => e.textContent), ["Update"]);
	assert.ok(await c.find("Release notes"));
	await c.click("Update");
	assert.ok(c.text().includes("Available: v2.0.0"));
	assert.equal(c.sent("loader_update").length, 0);
	await c.click("Update now");
	assert.deepEqual(plain(c.sent("loader_update")[0].arg), {
		confirm: false,
		candidate: { tag: candidate.tag, commit: candidate.commit },
	});
	assert.ok(c.text().includes("Updated, Framey is restarting"));
	assert.ok(c.control("Back"));
	c.close();
});
test("leaving a window route ignores its pending loader check", async () => {
	let release;
	const c = boot({
		loader_check: () =>
			new Promise(resolve => {
				release = resolve;
			}),
	});
	await c.open("updates");
	await c.click("Check for updates");
	assert.match(c.text(), /Checking\.\.\./);
	await c.open("preferences");
	const text = c.text();
	release({ loader: { state: "update" }, candidate });
	await settle();
	assert.equal(c.text(), text);
	assert.equal(c.control("Update now"), undefined);
	c.close();
});
test("the version list keeps later server pages and reaches every version", async () => {
	const versions = Array.from({ length: 20 }, (_, i) => ({
		tag: "v" + i,
		version: "build " + i,
		eligible: true,
		published: "2026-10-01",
	}));
	const c = boot({
		ver_list: arg => ({ versions: arg.page === 1 ? versions.slice(0, 10) : versions.slice(10), more: arg.page === 1 }),
	});
	await c.open("updates");
	await c.click("History");
	assert.equal(c.box().querySelectorAll(".fyp-row").length, 6);
	await c.click("Show more versions");
	await c.click("build 19");
	assert.ok(c.text().includes("2026-10-01"));
	assert.ok(c.control("Install this version"));
	c.close();
});
test("Panel diagnostics are contextual and stale replies never replace Support", async () => {
	let release;
	const c = boot({
		panel_status: () =>
			new Promise(resolve => {
				release = resolve;
			}),
	});
	await c.open("support");
	await c.click("Panel status");
	assert.ok(c.text().includes("Loading"));
	await c.click("Back");
	const text = c.text();
	release({ mode: "window", layout: "window", available: true, active: true });
	await settle();
	assert.equal(c.text(), text);
	assert.ok(c.control("Panel status"));
	c.close();
});
test("window switches retain pending saves and unrelated preference values", async () => {
	let release;
	const c = boot({
		prefs_set: () =>
			new Promise(resolve => {
				release = resolve;
			}),
	});
	await c.open();
	await c.click("Tell me about Framey updates");
	const toggle = c.control("Tell me about Framey updates");
	assert.equal(toggle.getAttribute("aria-busy"), "true");
	toggle.click();
	await settle();
	assert.equal(c.requests.filter(request => request.method === "prefs_set").length, 1);
	release({ prefs: { notify_loader: false } });
	await settle();
	assert.equal(toggle.value, false);
	assert.equal(c.control("Tell me about plugin updates").value, false);
	c.close();
});
test("contextual notes retain every character, including newline-heavy text and long tails", async () => {
	const notes = "Header\n" + "\n".repeat(80) + "W".repeat(1000) + " FINAL NOTE";
	const c = boot({ notes: { notes } });
	await c.open("updates");
	await c.click("Check for updates");
	await c.click("Release notes");
	assert.equal(await c.all(), notes);
	await c.click("Back");
	assert.ok(c.control("History"));
	c.close();
});
test("a failed loader transport releases busy state and leaves check/report actions available", async () => {
	const c = boot({
		loader_check: () => {
			throw new Error("fixture check failed");
		},
	});
	await c.open("updates");
	await c.click("Check for updates");
	assert.ok(c.text().includes("fixture check failed"));
	assert.ok(c.control("Report to Framey"));
	c.replies.loader_check = { loader: { state: "current" } };
	await c.click("Check for updates");
	assert.ok(c.text().includes("Up to date"));
	c.close();
});
test("version history downgrade confirmation pins the selected tag before installation", async () => {
	const c = boot({
		ver_list: { versions: [{ version: "Old build", tag: "v0.9", eligible: true, downgrade: true }], more: false },
		ver_install: { ok: true },
	});
	await c.open("updates");
	await c.click("History");
	await c.click("Old build");
	await c.click("Go back to this version");
	assert.equal(c.requests.filter(request => request.method === "ver_install").length, 0);
	await c.click("Go back to this version");
	assert.equal(c.requests.filter(request => request.method === "ver_install").length, 0);
	await c.click("Continue");
	assert.deepEqual(plain(c.requests.find(request => request.method === "ver_install").arg), {
		id: "_loader",
		tag: "v0.9",
		confirm: true,
	});
	c.close();
});
test("operation completion survives opening contextual progress details", async () => {
	let release;
	const c = boot({
		loader_update: () =>
			new Promise(resolve => {
				release = resolve;
			}),
	});
	await c.open("updates");
	await c.click("Check for updates");
	await c.click("Update");
	await c.click("Update now");
	await c.click("Progress details");
	release({ ok: true });
	await settle();
	assert.ok(c.text().includes("Updated, Framey is restarting"));
	c.close();
});

test("Decky support remains off until the explicit download and enable succeeds", async () => {
	let release;
	const off = {
		installed: false,
		enabled: false,
		requested_enabled: false,
		version: null,
		previous_version: null,
		generation: 0,
		phase: "off",
		error: null,
	};
	const c = boot({
		decky_runtime_status: off,
		decky_runtime_enable: () =>
			new Promise(resolve => {
				release = resolve;
			}),
	});
	await c.open("decky");
	assert.equal(c.control("Use Decky plugins").value, false);
	assert.match(c.text(), /download/i);
	assert.equal(c.requests.filter(r => r.method === "decky_runtime_enable").length, 0);
	await c.click("Use Decky plugins");
	assert.deepEqual(plain(c.requests.find(r => r.method === "decky_runtime_enable").arg), { enabled: true });
	const pending = c.control("Use Decky plugins");
	assert.equal(pending.value, false);
	assert.equal(pending.getAttribute("aria-busy"), "true");
	pending.click();
	await settle();
	assert.equal(c.requests.filter(r => r.method === "decky_runtime_enable").length, 1);
	release({
		...off,
		installed: true,
		enabled: true,
		requested_enabled: true,
		generation: 1,
		version: "1.0.0",
		phase: "enabled",
	});
	await settle();
	assert.equal(c.control("Use Decky plugins").value, true);
	assert.ok(c.text().includes("1.0.0"));
	assert.equal(c.requests.filter(r => r.method === "prefs_set").length, 0);
	c.close();
});
test("unpublished Decky download is an honest failure with the switch still off", async () => {
	const off = {
		installed: false,
		enabled: false,
		requested_enabled: false,
		version: null,
		previous_version: null,
		generation: 0,
		phase: "off",
		error: null,
	};
	const c = boot({
		decky_runtime_status: off,
		decky_runtime_enable: { ...off, phase: "error", error: "No runtime release has been published" },
	});
	await c.open("decky");
	await c.click("Use Decky plugins");
	assert.equal(c.control("Use Decky plugins").value, false);
	assert.match(c.text(), /No runtime release has been published/);
	assert.ok(c.control("Refresh status"));
	c.close();
});
test("Decky disable and removal use manager RPCs while retained plugin preferences are untouched", async () => {
	const on = {
		installed: true,
		enabled: true,
		requested_enabled: true,
		version: "1.0.0",
		previous_version: null,
		generation: 2,
		phase: "enabled",
		error: null,
	};
	const off = { ...on, enabled: false, requested_enabled: false, generation: 3, phase: "off" };
	const c = boot({
		decky_runtime_status: on,
		decky_runtime_enable: off,
		decky_runtime_remove: { ...off, installed: false, version: null, generation: 4 },
	});
	await c.open("decky");
	await c.click("Use Decky plugins");
	assert.deepEqual(plain(c.requests.find(r => r.method === "decky_runtime_enable").arg), { enabled: false });
	assert.equal(c.control("Use Decky plugins").value, false);
	await c.click("Remove support package");
	assert.equal(c.requests.some(r => r.method === "decky_runtime_remove"), false);
	await c.click("Remove support package");
	assert.deepEqual(plain(c.requests.find(r => r.method === "decky_runtime_remove").arg), {});
	assert.equal(c.control("Remove support package"), undefined);
	assert.equal(
		c.requests.some(r => ["prefs_set", "enable", "disable", "remove", "purge"].includes(r.method)),
		false,
	);
	c.close();
});
test("a late Decky enable reply cannot replace a different Settings window", async () => {
	let release;
	const off = {
		installed: false,
		enabled: false,
		requested_enabled: false,
		version: null,
		previous_version: null,
		generation: 0,
		phase: "off",
		error: null,
	};
	const c = boot({
		decky_runtime_status: off,
		decky_runtime_enable: () =>
			new Promise(resolve => {
				release = resolve;
			}),
	});
	await c.open("decky");
	await c.click("Use Decky plugins");
	await c.open("preferences");
	const text = c.text();
	release({ ...off, installed: true, enabled: true, requested_enabled: true, generation: 1, phase: "enabled" });
	await settle();
	assert.equal(c.text(), text);
	assert.ok(c.control("Check automatically"));
	c.close();
});

test("refreshing the same enabled runtime status never tears down its provider", async () => {
	const on = {
		installed: true,
		enabled: true,
		requested_enabled: true,
		version: "1.0.0",
		previous_version: null,
		generation: 4,
		phase: "enabled",
		error: null,
	};
	const c = boot({ decky_runtime_status: on });
	let invalidations = 0;
	c.K.optionalRuntime = {
		state: () => ({ generation: 4, active: true }),
		invalidate() {
			invalidations++;
		},
	};
	await c.open("decky");
	await c.click("Refresh status");
	assert.equal(invalidations, 0);
	c.close();
});
test("cancelling an in-flight download stays off when the old enable response arrives", async () => {
	let finishEnable;
	const off = {
		installed: false,
		enabled: false,
		requested_enabled: false,
		version: null,
		previous_version: null,
		generation: 0,
		phase: "absent",
		error: null,
	};
	const c = boot({
		decky_runtime_status: off,
		decky_runtime_enable: arg =>
			arg.enabled
				? new Promise(resolve => {
						finishEnable = resolve;
					})
				: { ...off, generation: 2 },
	});
	await c.open("decky");
	await c.click("Use Decky plugins");
	await c.click("Cancel download");
	assert.deepEqual(
		c.requests.filter(r => r.method === "decky_runtime_enable").map(r => r.arg),
		[{ enabled: true }, { enabled: false }],
	);
	assert.equal(c.control("Use Decky plugins").value, false);
	finishEnable({
		...off,
		installed: true,
		enabled: true,
		requested_enabled: true,
		version: "late",
		generation: 1,
		phase: "enabled",
	});
	await settle();
	assert.equal(c.control("Use Decky plugins").value, false);
	assert.equal(c.text().includes("late"), false);
	c.close();
});
test("unknown refresh results preserve last known runtime state and report uncertainty", async () => {
	const on = {
		installed: true,
		enabled: true,
		requested_enabled: true,
		version: "1",
		previous_version: null,
		generation: 4,
		phase: "enabled",
		error: null,
	};
	const c = boot({ decky_runtime_status: on });
	await c.open("decky");
	c.replies.decky_runtime_status = { error: "Status could not be read" };
	await c.click("Refresh status");
	assert.equal(c.control("Use Decky plugins").value, true);
	assert.match(c.text(), /Status could not be read/);
	c.close();
});
test("the direct Decky Settings route also opens the bounded compact controls", async () => {
	const off = {
		installed: false,
		enabled: false,
		requested_enabled: false,
		version: null,
		previous_version: null,
		generation: 0,
		phase: "absent",
		error: null,
	};
	const c = boot({ decky_runtime_status: off });
	c.K.singleWindow = () => false;
	c.K.panelLayout = () => "compact";
	await c.open("decky");
	assert.ok(c.control("Use Decky plugins"));
	assert.equal(c.requests.filter(r => r.method === "decky_runtime_status").length, 1);
	c.close();
});

test("leaving the version list while more are loading does not lock it", async () => {
	let release;
	const c = boot({
		ver_list: arg =>
			arg.page === 1
				? { versions: [{ tag: "v1", version: "build 1", eligible: true }], more: true }
				: new Promise(resolve => {
						release = resolve;
					}),
	});
	await c.open("updates");
	await c.click("History");
	await c.click("Show more versions");
	assert.match(c.text(), /Working\.\.\./);
	await c.click("Back");
	release({ versions: [], more: true });
	await settle();
	await c.click("History");
	assert.notEqual(c.control("Show more versions").getAttribute("aria-disabled"), "true");
	await c.click("Show more versions");
	release({ versions: [{ tag: "v2", version: "build 2", eligible: true }], more: false });
	await settle();
	await c.click("build 2");
	assert.ok(c.control("Install this version"));
	c.close();
});
test("an update that was just installed is not offered again", async () => {
	const c = boot({ loader_update: { ok: true } });
	await c.open("updates");
	await c.click("Check for updates");
	await c.click("Update");
	await c.click("Update now");
	await c.click("Back");
	assert.ok(c.control("Check for updates"));
	assert.equal(c.control("Update"), undefined);
	c.close();
});
test("each page's title is the name of the row that opens it", async () => {
	const c = boot();
	for (const [route, title] of [
		["#settings:updates", "Versions and notes"],
		["#settings:decky", "Decky support package"],
		["#settings:support", "Status"],
		["#settings:preferences", "More settings"],
		["#settings:maintenance", "Upkeep checks"],
		["#settings:worker", "Memory"],
	]) {
		await c.FY.open(route);
		await settle();
		assert.equal(c.title(), title, route);
	}
	c.close();
});
test("Panel status lists what Framey could not find in Steam, and that it opened inside Steam", async () => {
	const status = { mode: "embedded", layout: "compact", active: true, available: false };
	const problems = [
		{ check: "main_page", state: "missing", message: "Framey cannot add its button to Steam." },
		{ check: "menu", state: "changed", message: "Plugins cannot open Steam's menus." },
		{ check: "broken", state: "missing", message: { text: "not words" } },
		null,
	];
	const c = boot({ panel_status: { ...status, inside_steam: true, problems } });
	await c.open("support");
	await c.click("Panel status");
	const shown = await c.all();
	assert.match(shown, /Framey opened inside Steam because its own window did not work/);
	assert.match(shown, /Framey cannot add its button to Steam\./);
	assert.match(shown, /Plugins cannot open Steam's menus\./);
	assert.doesNotMatch(shown, /not words|object|Everything Framey looks for/);
	c.close();
});
test("Panel status says when nothing is missing, and claims nothing when the service does not say", async () => {
	const status = { mode: "window", layout: "window", active: true, available: true };
	for (const [reply, said] of [
		[{ ...status, problems: [] }, true],
		[status, false],
		[{ ...status, problems: "none" }, false],
	]) {
		const c = boot({ panel_status: reply });
		await c.open("support");
		await c.click("Panel status");
		const shown = await c.all();
		assert.equal(/No problems found with Steam/.test(shown), said);
		assert.doesNotMatch(shown, /opened inside Steam/);
		c.close();
	}
});
