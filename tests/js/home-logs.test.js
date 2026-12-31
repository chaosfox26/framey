"use strict";
/* The logs in Framey's window. The answers of the service are made up. */
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { open, plugin, settle } = require("./home-fixture");

const read = file => readFileSync(join(__dirname, "../..", file), "utf8");
const FAMILY = JSON.parse(read("fy_frontend.py").match(/\nFAMILY = (".*")\n/)[1]);
/* As the service brings the file, only when it is asked for. */
const bring = env =>
	env.window.eval("(" + FAMILY.replace("%s", () => read("fy-home-logs.js")) + ")").call(env.window.__S.K);

const AT = Date.UTC(2025, 11, 30, 13, 2, 11) / 1000;
const LOGS = [
	{ id: "", name: "Framey", at: null, failed: false },
	{ id: "tide", name: "Tide Table", version: "1.0.0", at: AT, failed: true },
	{ id: "clock", name: "Night Clock", version: "1.2.0", at: AT, failed: false },
	{ id: "lamp", name: "Desk Lamp", version: "1.0.0", at: null, failed: false },
	{ id: "moon", name: "Moon Phase", version: "1.0.0", at: null, failed: false },
];
const entry = (tone, ...lines) => ({ at: AT, tone, lines });
const CLOCK = {
	about: "Night Clock 1.2.0 on Framey 1.1.0, linux-aarch64, Python 3.13",
	short: false,
	parts: [
		{ kind: "log", title: "plugin.log", at: AT, code: "", entries: [entry("", "INFO first"), entry("bad", "ERROR second", "  third"), entry("", "INFO last")] },
		{ kind: "errors", title: "worker.err", at: AT - 60, code: "", entries: [{ at: null, tone: "bad", lines: ["it failed"] }] },
	],
};
const look = async (t, log = CLOCK, more = {}) => {
	const env = await open(t, {
		log_list: arg => {
			if (arg && arg.page === true) bring(env);
			return { logs: LOGS };
		},
		log_read: log,
		...more,
	});
	env.copied = [];
	Object.defineProperty(env.window.navigator, "clipboard", {
		configurable: true,
		value: { writeText: async words => void env.copied.push(words) },
	});
	return env;
};
const toLogs = async env => {
	await env.press("Settings");
	await env.press(/^Help/);
	await env.press("Logs");
};
const asked = env => env.calls.filter(c => c.method === "log_read").map(c => c.arg);
const lines = env => [...env.box().querySelectorAll(".fyh-log div")].map(e => e.textContent);

test("Settings leads to the list: Framey first, then what has a mistake", async t => {
	const env = await look(t);
	assert.ok(!env.calls.some(c => c.method === "log_list"), "nothing is asked before somebody opens it");
	await toLogs(env);
	const names = [...env.box().querySelectorAll(".fyh-name")].map(e => e.textContent);
	assert.deepEqual(names, ["Framey", "Tide Table", "Night Clock", "Desk Lamp"]);
	assert.ok(env.find("Tide Table, Stopped working"));
	assert.ok(env.find(/^Night Clock, Last wrote .*30/));
	assert.ok(env.find("Desk Lamp, Nothing written yet"));
	await env.press("Next page");
	assert.ok(env.find(/^Moon Phase/));
	await env.press("Back");
	assert.ok(env.find("Logs") && env.find("Report a problem"), "back where the button is");
});

test("the newest line is first, an error keeps its order, and mistakes stand out", async t => {
	const env = await look(t);
	await toLogs(env);
	await env.press(/^Night Clock/);
	assert.deepEqual(asked(env), [{ id: "clock" }]);
	const said = lines(env);
	assert.match(said[0], /^What it wrote down, last /);
	assert.match(said[1], /\d\d:\d\d INFO last$/);
	assert.match(said[2], /\d\d:\d\d ERROR second$/);
	assert.equal(said[3], "  third");
	assert.match(said[4], /INFO first$/);
	assert.match(said[5], /^What its program printed, last /);
	assert.equal(said[6], "it failed");
	assert.deepEqual([...env.box().querySelectorAll(".fyh-log .fyh-bad")].map(e => e.textContent), [said[2], said[3], said[6]]);
	assert.match(env.said(), /Look through it before you send it/);
	await env.press("Back");
	assert.ok(env.find(/^Desk Lamp/), "back on the list");
});

test("only the mistakes, and all again", async t => {
	const env = await look(t);
	await toLogs(env);
	await env.press(/^Night Clock/);
	await env.press("Mistakes only");
	assert.doesNotMatch(env.said(), /INFO/);
	assert.match(env.said(), /ERROR second.*third.*it failed/);
	await env.press("Copy");
	assert.doesNotMatch(env.copied[0], /INFO/);
	await env.press("Show all");
	assert.match(env.said(), /INFO first/);
	assert.equal(asked(env).length, 1, "the service is asked once");
});

test("what is copied is in the order it was written, and says what it belongs to", async t => {
	const env = await look(t);
	await toLogs(env);
	await env.press(/^Night Clock/);
	await env.press("Copy");
	assert.equal(
		env.copied[0],
		CLOCK.about +
			"\n== worker.err\nit failed\n\n== plugin.log\n2025-12-30T13:02:11Z INFO first\n" +
			"2025-12-30T13:02:11Z ERROR second\n  third\n2025-12-30T13:02:11Z INFO last\n",
	);
	assert.match(env.said(), /Copied\. Look through it before you send it/);
});

test("a log that is too long to send keeps its newest lines", async t => {
	const many = Array.from({ length: 3000 }, (_, i) => entry("", "line " + i));
	const env = await look(t, { ...CLOCK, parts: [{ kind: "log", title: "plugin.log", at: AT, code: "", entries: many }] });
	await toLogs(env);
	await env.press(/^Night Clock/);
	await env.press("Copy");
	assert.ok(env.copied[0].length < 30200);
	assert.match(env.copied[0], /^Night Clock.*\n\[\.\.\.\]\n2025[^\n]* line \d+\n/);
	assert.match(env.copied[0], /line 2999\n$/);
});

test("the list is called the same as its button, in every language", async t => {
	const env = await look(t),
		{ words } = JSON.parse(read("words/de.json"));
	env.window.__S.K.str("de", words);
	env.window.Framey.i18n.setLang("de");
	for (const name of ["Settings", /^Hilfe/, "Protokolle"]) await env.press(name);
	assert.equal(env.box().querySelector(".fyh-title").textContent, "Protokolle");
});

test("where Copy does not work, the same text stands in a field, selected, and Back leads to the log", async t => {
	for (const clipboard of [undefined, { writeText: async () => Promise.reject(new Error("no")) }]) {
		const env = await look(t);
		Object.defineProperty(env.window.navigator, "clipboard", { configurable: true, value: clipboard });
		await toLogs(env);
		await env.press(/^Night Clock/);
		await env.press("Mistakes only");
		await env.press("Copy");
		assert.match(env.said(), /Copy did not work here/);
		const field = env.box().querySelector("textarea");
		assert.equal(
			field.value,
			CLOCK.about + "\n== worker.err\nit failed\n\n== plugin.log\n2025-12-30T13:02:11Z ERROR second\n  third\n",
		);
		assert.equal(field.readOnly, true);
		assert.equal(env.window.document.activeElement, field);
		assert.deepEqual([field.selectionStart, field.selectionEnd], [0, field.value.length]);
		await env.press("Back");
		assert.ok(env.find("Show all") && !env.box().querySelector("textarea"), "the log, as it was left");
	}
});

test("an empty log, one that cannot be read, and a plugin that is gone each say so in plain words", async t => {
	const bare = parts => ({ about: "x", short: false, parts });
	const unreadable = { kind: "log", title: "plugin.log", at: AT, code: "unreadable", entries: [] };
	for (const [reply, words] of [
		[bare([]), /Night Clock has written nothing yet/],
		[bare([unreadable]), /What it wrote down cannot be read/],
		[{ error: "That plugin is not installed any more." }, /not installed any more/],
	]) {
		const env = await look(t, reply);
		await toLogs(env);
		await env.press(/^Night Clock/);
		assert.match(env.said(), words);
		assert.ok(!env.find("Copy"), "there is nothing to copy");
		await env.press("Back");
		assert.ok(env.find(/^Night Clock/));
	}
	const env = await look(t, CLOCK, { log_list: { error: "fy_logs unavailable" } });
	await toLogs(env);
	assert.match(env.said(), /That did not work/);
	await env.press("Back");
	assert.ok(env.find("Logs"));
});

test("Framey's own log says when the older lines are missing", async t => {
	const env = await look(t, { about: "Framey 1.1.0", short: true, parts: [{ kind: "log", title: "Framey's log", at: null, code: "", entries: [entry("", "started")] }] });
	await toLogs(env);
	await env.press(/^Framey/);
	assert.deepEqual(asked(env), [{ id: "" }]);
	assert.equal(lines(env)[0], "SteamOS did not give the older lines.");
	await env.press("Copy");
	assert.match(env.copied[0], /^Framey 1\.1\.0\n== Framey's log\n/);
});

test("the card of a plugin that stopped leads to its log at once, and Back to the card", async t => {
	const list = [plugin("clock", "Night Clock", { fail: { what: "render", msg: "TypeError: made up" } }), plugin("lamp", "Desk Lamp")];
	const env = await look(t, CLOCK, { list });
	await env.press("Plugins");
	await env.press(/^Night Clock/);
	await env.press("Show the log");
	assert.deepEqual(asked(env), [{ id: "clock" }]);
	assert.match(env.said(), /ERROR second/);
	await env.press("Back");
	assert.ok(env.find("Try again"));
	const without = await open(t, { list }, { without: ["fy-home-settings.js"] });
	await without.press(/^Night Clock/);
	assert.ok(without.find("Try again") && !without.find("Show the log"));
});

test("an answer that comes after the person has left draws nothing", async t => {
	let answer;
	const env = await look(t, () => new Promise(done => (answer = done)));
	await toLogs(env);
	await env.press(/^Night Clock/);
	await env.press("Back");
	answer(CLOCK);
	await settle();
	assert.ok(!env.box().querySelector(".fyh-log"));
});
