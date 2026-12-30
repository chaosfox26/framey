"use strict";
// Framey's own updates and the Decky support package, in the window. The made-up service keeps state like the real one:
// an update works while an older copy is kept, and replaces that copy only once the new Framey is in place.
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { boot, settle } = require("./window-fixture");
const plain = value => JSON.parse(JSON.stringify(value));
const NEXT = { tag: "v2.0.0", commit: "a".repeat(40), published: "2026-10-01" };
const open = async (t, { route = "#settings:updates", state = {}, over = {} } = {}) => {
	const now = { kept: false, channel: "stable", decky: { installed: true, enabled: true, version: "1.4.0" }, ...state };
	const decky = () => ({ generation: 1, phase: now.decky.enabled ? "enabled" : "disabled", error: null, ...now.decky });
	const w = boot({
		loader: () => ({ commit: "1234567", kept: now.kept }),
		state_get: () => ({ prefs: { channel: now.channel, autocheck: false } }),
		autocheck_status: {},
		maint_prefs: {},
		status: {},
		loader_check: { loader: { state: "update", latest: "2.0.0", notes: "Faster." }, candidate: NEXT },
		loader_done: () => (now.kept ? ((now.kept = false), { ok: true }) : { error: "nothing to finish" }),
		loader_roll: () => (now.kept ? { ok: true } : { error: "nothing to roll back" }),
		loader_update: () => ((now.kept = true), { ok: "framey", tag: NEXT.tag, restart: true }),
		notes: ({ tag }) => ({ notes: "Everything new in " + tag }),
		ver_list: {
			versions: [
				{ tag: "v1.0.0", version: "1.0.0", eligible: true, current: true },
				{ tag: "v1.1.0", version: "1.1.0", eligible: true },
				{ tag: "v0.9.0", version: "0.9.0", eligible: true, downgrade: true },
			],
		},
		ver_install: ({ tag }) => ((now.kept = true), { ok: true, version: tag.slice(1) }),
		decky_runtime_status: decky,
		decky_runtime_enable: ({ enabled }) => ((now.decky.enabled = enabled), decky()),
		decky_runtime_remove: () => ((now.decky = { installed: false, enabled: false, version: null }), decky()),
		...over,
	});
	t.after(() => w.close());
	await w.open(route);
	return Object.assign(w, { now });
};
const order = (w, ...methods) => w.calls.map(c => c.method).filter(m => methods.includes(m));

test("Keep this version asks before it deletes the kept copy, and then the rows about it go away", async t => {
	const w = await open(t, { state: { kept: true } });
	await w.click("Keep this version");
	assert.match(w.text(), /deletes the copy of the Framey you had before/);
	await w.click("Cancel");
	assert.equal(w.sent("loader_done").length, 0);
	await w.click("Keep this version");
	assert.equal(w.d.activeElement, w.control("Cancel"));
	await w.click("Keep this version");
	assert.equal(w.sent("loader_done").length, 1);
	await w.click("Back");
	assert.equal(w.control("Keep this version"), undefined);
	assert.equal(w.control("Go back a version"), undefined);
});
test("Framey 1.0.1 is one row among the others, and it asks before it goes back", async t => {
	for (const kept of [false, true]) {
		const w = await open(t, { over: { loader: { commit: "1234567", kept, first: "1.0.1" }, loader_roll: { ok: true } } });
		assert.equal(w.control("Go back a version"), undefined);
		assert.equal(!!w.control("Keep this version"), kept);
		await w.click("Use Framey 1.0.1");
		assert.equal(w.title(), "Go back to Framey 1.0.1?");
		assert.match(w.text(), /no safe mode/);
		assert.equal(w.d.activeElement, w.control("Cancel"));
		assert.equal(w.sent("loader_roll").length, 0);
		await w.click("Go back");
		assert.equal(w.sent("loader_roll")[0].arg, "first");
	}
});
/* Two words that differ in English can be one in another language. A button is what it does, not what it is called. */
const FIRST = { over: { loader: { commit: "1234567", kept: true, first: "1.0.1" }, loader_roll: { ok: true } } };
test("Back stays Back where another button is called the same", async t => {
	const w = await open(t, FIRST);
	w.K.str("de", { "c.back": "Zurück", "s.first_go": "Zurück", "c.cancel": "Zurück" });
	w.FY.i18n.setLang("de");
	await w.click("Use Framey 1.0.1");
	assert.equal(w.filled().length, 1, "the red button is there");
	const ways = w.controls().filter(e => e.getAttribute("aria-label") === "Zurück" && !e.matches(".fyp-stop"));
	assert.ok(ways.length);
	ways.at(-1).click();
	await settle();
	assert.equal(w.sent("loader_roll").length, 0);
	assert.notEqual(w.title(), "Go back to Framey 1.0.1?");
});
const PLACES = ["#settings:updates", "#settings:decky", "#settings:status", "#settings:maintenance", "#modules", "#discover"];
test("no control is lost where every word is the same", async t => {
	const count = async same => {
		const found = [];
		for (const route of PLACES) {
			const w = await open(t, FIRST);
			if (same) {
				w.K.str("de", Object.fromEntries(w.K.wordsIn("en").map(key => [key, "Wort"])));
				w.FY.i18n.setLang("de");
			}
			await w.open(route);
			let all = 0;
			for (let turn = 0; turn < 20; turn++) {
				all += w.box().querySelectorAll("[role='button'],[role='switch']").length;
				const next = w.control("Next page");
				if (!next || next.getAttribute("aria-disabled") === "true") break;
				next.click();
				await settle();
			}
			found.push(route + " " + all);
		}
		return found;
	};
	assert.deepEqual(await count(true), await count(false));
});
test("without a kept copy there is nothing to keep or go back to", async t => {
	const w = await open(t);
	assert.equal(w.control("Keep this version"), undefined);
	assert.equal(w.control("Go back a version"), undefined);
});
test("Go back a version asks first, and Cancel changes nothing", async t => {
	const w = await open(t, { state: { kept: true } });
	/* Somebody whose update went wrong must meet the way back before the button that deletes it. */
	assert.ok(w.text().indexOf("Go back a version") < w.text().indexOf("Keep this version"));
	await w.click("Go back a version");
	await w.click("Cancel");
	assert.equal(w.sent("loader_roll").length, 0);
	await w.click("Go back a version");
	await w.click("Go back a version");
	assert.equal(w.sent("loader_roll").length, 1);
	assert.match(w.text(), /restarting/);
});
test("a second update says which version is kept afterwards, and never deletes the older copy itself", async t => {
	const w = await open(t, { state: { kept: true } });
	await w.click("Check for updates");
	await w.click("Update");
	assert.match(await w.all(), /After this update, that is the Framey you use now/);
	await w.click("Update now");
	assert.deepEqual(order(w, "loader_done", "loader_update"), ["loader_update"]);
	assert.match(w.text(), /restarting/);
});
for (const [name, answer] of [
	["a failed download", { error: "The download stopped" }],
	["a release that changed", { error: "Framey release changed; check for updates again" }],
	["an older version that is not wanted after all", { confirm: "This is older than the one you have." }],
])
	test("after " + name + " the way back is still there", async t => {
		const w = await open(t, { state: { kept: true }, over: { loader_update: answer } });
		await w.click("Check for updates");
		await w.click("Update");
		await w.click("Update now");
		if (answer.confirm) await w.click("Cancel");
		else {
			assert.ok(w.text().includes(answer.error));
			await w.click("Back");
		}
		assert.equal(w.sent("loader_done").length, 0);
		assert.ok(await w.find("Go back a version"));
	});
test("an update without a kept copy asks nothing about one", async t => {
	const w = await open(t);
	await w.click("Check for updates");
	await w.click("Update");
	assert.doesNotMatch(await w.all(), /After this, that is/);
	await w.click("Update now");
	assert.deepEqual(order(w, "loader_done", "loader_update"), ["loader_update"]);
	assert.deepEqual(plain(w.sent("loader_update")[0].arg.candidate), { tag: NEXT.tag, commit: NEXT.commit });
});
test("release notes of the offered version open and come back", async t => {
	const w = await open(t);
	await w.click("Check for updates");
	await w.click("Release notes");
	assert.match(w.text(), /Everything new in v2\.0\.0/);
	await w.click("Back");
	assert.ok(w.control("Update"));
});
test("another version of Framey can be chosen and installed", async t => {
	const w = await open(t);
	await w.click("History");
	await w.click("1.1.0");
	await w.click("Install this version");
	assert.deepEqual(plain(w.sent("ver_install")[0].arg), { id: "_loader", tag: "v1.1.0", confirm: false });
	assert.match(w.text(), /Installed 1\.1\.0/);
});
test("choosing a version while a copy is kept says first which one is kept afterwards", async t => {
	const w = await open(t, { state: { kept: true } });
	await w.click("History");
	await w.click("1.1.0");
	await w.click("Install this version");
	assert.match(w.text(), /After this update, that is the Framey you use now/);
	await w.click("Cancel");
	assert.deepEqual(order(w, "loader_done", "ver_install"), []);
	await w.click("Install this version");
	await w.click("Continue");
	assert.deepEqual(order(w, "loader_done", "ver_install"), ["ver_install"]);
	assert.match(w.text(), /Installed 1\.1\.0/);
});
test("the exact build and the update channel are shown", async t => {
	const w = await open(t, { state: { channel: "prerelease" } });
	assert.match(w.text(), /Version 1\.0\.0\. Build 1234567/);
	assert.match(w.control("Update channel").getAttribute("aria-label"), /Early test versions too/);
	await w.click("Update channel");
	assert.match(w.text(), /prerelease|early/i);
	await w.click("Back");
	assert.ok(w.control("Update channel"));
});
for (const enabled of [true, false])
	test("Remove support package asks first, with Decky " + (enabled ? "on" : "off"), async t => {
		const w = await open(t, {
			route: "#settings:decky",
			state: { decky: { installed: true, enabled, version: "1.4.0" } },
		});
		assert.match(w.text(), /1\.4\.0/);
		await w.click("Remove support package");
		assert.match(w.text(), /plugins and their settings stay/);
		assert.equal(w.sent("decky_runtime_remove").length, 0);
		await w.click("Cancel");
		assert.equal(w.sent("decky_runtime_remove").length, 0);
		await w.click("Remove support package");
		assert.equal(w.filled().length, 1);
		await w.click("Remove support package");
		assert.equal(w.sent("decky_runtime_remove").length, 1);
		assert.equal(w.control("Remove support package"), undefined);
		assert.equal(w.control("Use Decky plugins").getAttribute("aria-checked"), "false");
	});
test("a failed removal says why and can be tried again", async t => {
	const failed = { installed: true, enabled: false, version: "1.4.0", generation: 2, phase: "error", error: "The disk is full" };
	const w = await open(t, { route: "#settings:decky", over: { decky_runtime_remove: failed } });
	await w.click("Remove support package");
	await w.click("Remove support package");
	assert.match(w.text(), /The disk is full/);
	assert.ok(w.control("Remove support package"));
});
test("a download can be cancelled while it runs", async t => {
	let finish;
	const w = await open(t, {
		route: "#settings:decky",
		state: { decky: { installed: false, enabled: false, version: null } },
		over: {
			decky_runtime_enable: ({ enabled }) =>
				enabled
					? new Promise(done => (finish = done))
					: { installed: false, enabled: false, version: null, generation: 3, phase: "absent", error: null },
		},
	});
	await w.click("Use Decky plugins");
	await w.click("Cancel download");
	assert.deepEqual(plain(w.sent("decky_runtime_enable").map(c => c.arg)), [{ enabled: true }, { enabled: false }]);
	assert.equal(w.control("Cancel download"), undefined);
	finish({ installed: true, enabled: true, version: "1.4.0", generation: 2, phase: "enabled", error: null });
	await settle();
	assert.equal(w.control("Use Decky plugins").getAttribute("aria-checked"), "false");
});
test("Refresh status asks the service again", async t => {
	const w = await open(t, { route: "#settings:decky" });
	const before = w.sent("decky_runtime_status").length;
	w.now.decky.version = "1.5.0";
	await w.click("Refresh status");
	assert.equal(w.sent("decky_runtime_status").length, before + 1);
	assert.match(w.text(), /1\.5\.0/);
});
