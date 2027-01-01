"use strict";
/* The page of versions in the window: choosing another one, the same again, and going back from a plugin that stopped. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { open, plugin, prefs } = require("./home-fixture");

const read = file => readFileSync(join(__dirname, "../..", file), "utf8");
const FAMILY = JSON.parse(read("fy_frontend.py").match(/\nFAMILY = (".*")\n/)[1]);
const plain = value => JSON.parse(JSON.stringify(value));
const version = (n, more = {}) => ({
	key: "key-" + n,
	identity: "identity-" + n,
	version: n,
	day: "2026-11-0" + (Number(n[2]) + 1),
	notes: "",
	newest: false,
	here: false,
	kept: false,
	test: false,
	fits: true,
	why: "",
	...more,
});
const THREE = [
	version("1.3.0", { newest: true, notes: "It rains more softly." }),
	version("1.2.0", { here: true }),
	version("1.1.0", { kept: true, worked: true }),
	version("1.0.0", { fits: false, why: "Made for an older Framey." }),
];
const state = (frozen = {}) => ({ order: ["clock"], hidden: [], frozen, prefs });
const answer = (versions, more) => ({ id: "clock", version: "1.2.0", stays: false, note: "", more: 0, versions, ...more });

/* As the service: the page's file comes when it is asked for. */
const start = async (t, { clock = {}, found = answer(THREE), frozen, ...answers } = {}) => {
	const env = await open(t, {
		list: [plugin("clock", "Night Clock", { version: "1.2.0", ...clock })],
		state_get: state(frozen),
		versions_back: { ok: "clock", version: "1.1.0", settings: false },
		versions_take: { ok: "clock", version: "1.3.0" },
		mod_freeze: state(),
		...answers,
	});
	env.replies.versions_list = arg => {
		if (!arg.page) return typeof found === "function" ? found(arg) : found;
		env.window.eval("(" + FAMILY.replace("%s", () => read("fy-home-versions.js")) + ")").call(env.window.__S.K);
		return { ok: true };
	};
	return env;
};
const toPage = async env => {
	await env.press(/^Night Clock/);
	await env.press("More for Night Clock");
	await env.press(/^Versions/);
};
const args = (env, method) => env.sent(method).map(c => plain(c.arg));
const rows = env => [...env.box().querySelectorAll(".fyh-row")].map(e => e.textContent);

test("nothing is asked before the page is opened, and then each version says what is known", async t => {
	const env = await start(t);
	await env.press(/^Night Clock/);
	await env.press("More for Night Clock");
	assert.equal(env.sent("versions_list").length, 0);
	await env.press(/^Versions/);
	assert.deepEqual(args(env, "versions_list"), [{ page: true }, { id: "clock" }]);
	const [newest, here, kept, unfit] = rows(env);
	assert.match(newest, /1\.3\.0.*4 Nov 2026|1\.3\.0.*Nov 4, 2026/);
	assert.match(newest, /Newest/);
	assert.match(here, /1\.2\.0.*Installed/);
	assert.match(kept, /Worked here before/);
	assert.match(unfit, /Made for an older Framey/);
});

test("another version is installed from its own page, with what the list said of it", async t => {
	const env = await start(t);
	await toPage(env);
	await env.press(/^1\.3\.0/);
	assert.match(env.said(), /It rains more softly/);
	await env.press("Install");
	assert.deepEqual(args(env, "versions_take"), [{ id: "clock", key: "key-1.3.0", identity: "identity-1.3.0" }]);
	assert.match(env.said(), /Night Clock is ready/);
});

test("the one that is here is put back clean, and the kept one needs one press and no fetching", async t => {
	const env = await start(t);
	await toPage(env);
	await env.press(/^1\.2\.0/);
	assert.match(env.said(), /Your settings stay/);
	assert.ok(env.find("Put it back clean"));
	await env.press("Back");
	await env.press(/^1\.1\.0/);
	await env.press("Use this version");
	assert.deepEqual(args(env, "versions_back"), [{ id: "clock" }]);
	assert.equal(env.sent("versions_take").length, 0);
	assert.match(env.said(), /Version 1\.1\.0 is back/);
});

test("it is put back clean with one press on a page that is there: from the dots, and from the page of one that stopped", async t => {
	for (const [clock, way] of [
		[{}, ["More for Night Clock"]],
		[{ fail: { msg: "made-up fault" } }, []],
	]) {
		const env = await start(t, { clock, versions_take: { ok: "clock", version: "1.2.0" } });
		await env.press(/^Night Clock/);
		for (const press of way) await env.press(press);
		assert.match(env.said(), /Fetches it again\. Its settings stay/);
		await env.press(/^Put it back clean/);
		assert.deepEqual(args(env, "versions_take"), [{ id: "clock", key: "key-1.2.0", identity: "identity-1.2.0" }]);
		assert.match(env.said(), /Night Clock is ready/);
	}
});

test("when it cannot be fetched again, the list says why and nothing is changed", async t => {
	const alone = version("1.2.0", { key: "kept", here: true, fits: false, why: "Framey knows only that it is here." });
	for (const [note, said] of [
		["There is no connection.", /There is no connection/],
		["", /Framey knows only that it is here/],
	]) {
		const env = await start(t, { found: answer([alone], { note }) });
		await env.press(/^Night Clock/);
		await env.press("More for Night Clock");
		await env.press(/^Put it back clean/);
		assert.match(env.said(), said);
		assert.equal(env.sent("versions_take").length, 0);
	}
});

test("a plugin from a file that stopped has no such row", async t => {
	const env = await start(t, { clock: { fail: { msg: "made-up fault" }, nosource: "it came from a file" } });
	await env.press(/^Night Clock/);
	assert.doesNotMatch(env.said(), /Put it back clean/);
	assert.match(env.said(), /Try again, or send a report/);
});

test("a plugin that is turned off can go back as well, and one that does not fit has room for it", async t => {
	const kept = { version: "1.1.0", older: true, worked: true };
	const env = await start(t, { clock: { enabled: false, kept } });
	await env.press(/^Night Clock/);
	assert.ok(env.find("Turn on"));
	await env.press("Go back");
	assert.deepEqual(args(env, "versions_back"), [{ id: "clock" }]);
	const unfit = await start(t, { clock: { enabled: false, kept, compat: { state: "incompatible", reasons: ["built for x86_64"] } } });
	await unfit.press(/^Night Clock/);
	assert.ok(unfit.find("Go back"));
	assert.ok(unfit.box().querySelectorAll(".fyh-foot .fyh-act").length < 4);
});

test("the page says where settings from another version are kept", async t => {
	const env = await start(t, { clock: { aside: "~/.config/framey/plugins/clock.settings-1.3.0" } });
	await env.press(/^Night Clock/);
	assert.match(env.said(), /Settings from before are kept in ~\/\.config\/framey\/plugins\/clock\.settings-1\.3\.0\./);
});

test("an older version that got the settings of now says so", async t => {
	const env = await start(t, { clock: { kept: { version: "1.1.0", older: true, worked: true } }, versions_back: { ok: "clock", version: "1.1.0", settings: false, todays: true } });
	await env.press(/^Night Clock/);
	env.replies.list = [plugin("clock", "Night Clock", { version: "1.1.0" })];
	await env.press("Go back");
	assert.match(env.said(), /with the settings of now\. It may not understand all of them/);
});

test("the page of an older one that has to be fetched says what happens to the settings", async t => {
	const older = version("1.0.0");
	const env = await start(t, { found: answer([version("1.2.0", { here: true, newest: true }), older]) });
	await toPage(env);
	await env.press(/^1\.0\.0/);
	assert.match(env.said(), /It gets your settings of now, and a copy of them stays in a folder\./);
	assert.match(env.said(), /stays at this version until you let it update/);
	const newer = await start(t);
	await toPage(newer);
	await newer.press(/^1\.3\.0/);
	assert.match(newer.said(), /Your settings stay\./);
	assert.doesNotMatch(newer.said(), /a copy of them/);
	/* One that is not here has no settings that could be handed on. */
	const none = await start(t, { found: answer([version("1.2.0", { newest: true }), older], { version: "" }) });
	await toPage(none);
	await none.press(/^1\.0\.0/);
	assert.doesNotMatch(none.said(), /a copy of them/);
});

test("the page of the kept one says what stays behind, that it will hold, and why it was withdrawn", async t => {
	const kept = version("1.1.0", { kept: true, worked: true, why: "It lost what people had saved." });
	const env = await start(t, { found: answer([version("1.2.0", { here: true, newest: true }), kept]) });
	await toPage(env);
	assert.match(rows(env)[1], /It lost what people had saved/);
	await env.press(/^1\.1\.0/);
	assert.match(env.said(), /It lost what people had saved/);
	assert.match(env.said(), /settings from then may come back, other files stay as they are/);
	assert.match(env.said(), /stays at this version until you let it update/);
	assert.ok(env.find("Use this version"));
});

test("a kept one that is newer does not claim that it will stay", async t => {
	const found = answer([version("1.3.0", { newest: true }), version("1.2.0", { kept: true, worked: true }), version("1.1.0", { here: true })], {
		version: "1.1.0",
	});
	const env = await start(t, { found });
	await toPage(env);
	await env.press(/^1\.2\.0/);
	assert.doesNotMatch(env.said(), /until you let it update/);
});

test("one that does not fit says why and has no button", async t => {
	const env = await start(t);
	await toPage(env);
	await env.press(/^1\.0\.0/);
	assert.match(env.said(), /Made for an older Framey/);
	assert.equal(env.box().querySelectorAll(".fyh-foot .fyh-act").length, 0);
});

test("a plugin that stopped goes back with one press, and it says so when its settings came too", async t => {
	const env = await start(t, {
		clock: { fail: { msg: "made-up fault" }, kept: { version: "1.1.0", older: true, worked: true } },
		versions_back: { ok: "clock", version: "1.1.0", settings: true },
	});
	await env.press(/^Night Clock/);
	env.replies.list = [plugin("clock", "Night Clock", { version: "1.1.0" })];
	await env.press("Go back");
	assert.deepEqual(args(env, "versions_back"), [{ id: "clock" }]);
	assert.match(env.said(), /Version 1\.1\.0 is back, with its settings from then/);
});

test("a plugin that runs has the same button, but only while an older copy is kept", async t => {
	for (const [kept, there] of [
		[undefined, false],
		[{ version: "1.1.0", older: true, worked: true }, true],
		[{ version: "1.3.0", older: false, worked: false }, false],
	]) {
		const env = await start(t, { clock: { kept } });
		await env.press(/^Night Clock/);
		assert.equal(!!env.find("Go back"), there, JSON.stringify(kept));
	}
});

test("who went back stays there, in one line, and one press lets it go on", async t => {
	const env = await start(t, { frozen: { clock: { at: 5, version: "1.2.0" } } });
	await env.press(/^Night Clock/);
	assert.match(env.said(), /It stays at version 1\.2\.0\./);
	await env.press("More for Night Clock");
	assert.ok(env.find(/^Let it update/), "it stands where Update stood");
	await env.press("Back");
	env.replies.state_get = state();
	await env.press("Let it update");
	assert.deepEqual(args(env, "mod_freeze"), [{ id: "clock", frozen: false }]);
	assert.match(env.said(), /It takes updates again/);
	assert.equal(env.find("Let it update"), undefined);
});

test("a version that went meanwhile brings the new list and says why", async t => {
	const env = await start(t, { versions_take: { error: "This version is not on the list any more.", code: "stale_catalog" } });
	await toPage(env);
	await env.press(/^1\.3\.0/);
	await env.press("Install");
	assert.equal(args(env, "versions_list").length, 3);
	assert.match(env.said(), /not on the list any more/);
	assert.ok(env.find(/^1\.2\.0/));
});

test("a program from elsewhere is named first, and the yes counts for exactly that one", async t => {
	const sha = "ab".repeat(32);
	const env = await start(t, {
		versions_take: arg =>
			arg.programs
				? { ok: "clock", version: "1.3.0" }
				: {
						error: "x",
						code: "programs_first",
						programs: { needs: [{ sha256: sha }], words: ["Brings a program: Made-up helper."] },
					},
	});
	await toPage(env);
	await env.press(/^1\.3\.0/);
	await env.press("Install");
	assert.match(env.said(), /Made-up helper/);
	await env.press("Fetch it too");
	assert.deepEqual(args(env, "versions_take")[1].programs, [sha]);
});

test("a failure keeps the reason, and forty versions are pages", async t => {
	const forty = Array.from({ length: 40 }, (_, i) => version("2." + (40 - i) + ".0", { day: "2026-10-01", newest: !i }));
	const env = await start(t, { found: answer(forty, { note: "Made-up note.", stays: true }) });
	await toPage(env);
	assert.match(env.said(), /It stays at version 1\.2\.0\. Made-up note\./);
	assert.equal(rows(env).length, 3);
	for (let i = 0; i < 13; i++) await env.press("Next page");
	assert.match(env.said(), /14 of 14/);
	assert.equal(rows(env).length, 1);
	env.replies.versions_take = { error: "The made-up disk is full" };
	await env.press(/^2\.1\.0/);
	await env.press("Install");
	assert.match(env.said(), /The made-up disk is full/);
});

test("what cannot be read is said, with a way back", async t => {
	const env = await start(t, { found: { error: "The made-up list is away", code: "x" } });
	await toPage(env);
	assert.match(env.said(), /The made-up list is away/);
	await env.press("Back");
	assert.ok(env.find(/^Versions/));
});

test("the installed one stands there once, also when only the next answer names it", async t => {
	const own = { key: "kept", identity: "kept", fits: false, why: "Only that it is here." };
	const env = await start(t, {
		found: arg =>
			arg.more
				? answer([version("1.2.0", { here: true }), version("1.1.0", { kept: true, worked: true })])
				: answer([version("1.3.0", { newest: true }), version("1.2.0", { here: true, ...own })], { more: 2 }),
	});
	await toPage(env);
	await env.press("Older ones");
	assert.deepEqual(
		rows(env).map(x => x.slice(0, 5)),
		["1.3.0", "1.2.0", "1.1.0"],
	);
});

test("older ones of a long history are fetched when somebody goes there", async t => {
	const found = arg =>
		arg.more ? answer([version("0.9.0", { newest: false })], { more: 0 }) : answer(THREE, { more: 2 });
	const env = await start(t, { found });
	await toPage(env);
	await env.press("Older ones");
	assert.deepEqual(args(env, "versions_list").at(-1), { id: "clock", more: 2 });
	await env.press(/^0\.9\.0/);
	await env.press("Install");
	assert.equal(args(env, "versions_take")[0].page, 2);
});

test("a plugin of the Store that is not here yet has its versions too", async t => {
	const row = { id: "rain", name: "Rain Window", version: "1.3.0", eligible: true, identity: "x", compat: { state: "ok" } };
	const env = await start(t, {
		catalog_list: { rows: [row], origin: "network" },
		found: answer([version("1.3.0", { newest: true }), version("1.2.0")], { id: "rain", version: "" }),
		versions_take: { ok: "rain", version: "1.2.0" },
	});
	await env.press("Store");
	await env.press(/^Rain Window/);
	await env.press("Versions");
	assert.deepEqual(args(env, "versions_list").at(-1), { id: "rain", source: "stable" });
	await env.press(/^1\.2\.0/);
	assert.match(env.said(), /stays at this version until you let it update/);
	await env.press("Install");
	assert.deepEqual(args(env, "versions_take"), [
		{ id: "rain", source: "stable", key: "key-1.2.0", identity: "identity-1.2.0" },
	]);
});
