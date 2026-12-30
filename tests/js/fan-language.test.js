"use strict";
/* Fan Control's page in German. Its texts are about heat, so each keeps the numbers and every "not" of the English one,
   and the page never waits for its German words. When they arrive late, they change the words and nothing else. */
const assert = require("node:assert/strict");
const { existsSync, readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { makeDom } = require("./harness");

const FAN = join(__dirname, "../../modules/fan");
if (!existsSync(FAN)) return; // This copy of Framey has no Fan Control.
const source = readFileSync(join(FAN, "main.js"), "utf8"),
	german = JSON.parse(readFileSync(join(FAN, "locales/de.json"), "utf8")),
	english = new Function(source.slice(source.indexOf("const INSTALL = "), source.indexOf("const LANGUAGES")) + "return WORDS;")();
const flush = async () => {
	for (let i = 0; i < 8; i++) await new Promise(resolve => setImmediate(resolve));
};
const sorted = (text, what) => (text.match(what) || []).sort();

test("German has each text of the page, and nothing else", () => {
	assert.ok(Object.keys(english).length > 90);
	assert.deepEqual(Object.keys(german).sort(), Object.keys(english).sort());
	for (const [key, text] of Object.entries(german)) assert.match(text, /\S/, key + " is empty");
});

test("every number, gap, button of the App and name of a profile stays as it is", () => {
	for (const [key, text] of Object.entries(english))
		for (const what of [/\d+(?: °C|%)?/g, /\{\w+\}/g, /Install \/ Update/g, /Framey App/g, /\bStock\b/g, /SteamOS/g])
			assert.deepEqual(sorted(german[key], what), sorted(text, what), key);
});

test("what is not so in English is not so in German", () => {
	const NOT = /\b(not|cannot|nothing|no|without|never)\b/gi,
		NICHT = /\b(nicht|nichts|kein|keine|ohne|nie)\b/gi;
	for (const [key, text] of Object.entries(english))
		assert.equal((german[key].match(NICHT) || []).length, (text.match(NOT) || []).length, key + ": " + german[key]);
});

const STATE = {
	applied: { stock: true },
	profiles: [{ name: "Stock", stock: true }, { name: "Custom 1", floor: 40, ceil: 98, t0: 30, t1: 75, s: 0, custom: true }],
	temp: 91.4,
	rpm: 4310,
	pwm: 49,
	control: "none",
	settling: false,
	notices: ["lost", "hot"],
};
/* With late, the words wait until env.arrive() is called. */
const open = async (t, lang, strings, late = false, state = STATE) => {
	const env = makeDom({
		loadFiles: ["fy-api.js", "fy-ui.js", "fy-pages.js"],
		before(window) {
			window.FY_RUNTIME = { trusted_input: "off", lang };
			window.IntersectionObserver = class {
				constructor(told) {
					this.told = told;
				}
				observe() {
					this.told([{ isIntersecting: true }]);
				}
				disconnect() {}
			};
		},
	});
	t.after(() => env.window.close());
	env.onCall(raw => {
		const call = JSON.parse(raw);
		env.calls.push(call);
		if (call.method === "get" && state) setImmediate(() => env.answer(call, state));
		if (call.method !== "locale" || !strings) return;
		const arrive = () => env.answer(call, { strings });
		if (late) env.arrive = () => (arrive(), flush());
		else setImmediate(arrive);
	});
	env.loadPlugin("fan", "modules/fan/main.js", { name: "Fan Control", version: "1.0.3" });
	env.window.Framey.open("fan");
	await flush();
	env.said = () => env.document.querySelector(".fan").textContent;
	return env;
};

test("the page speaks German, with a warning first", async t => {
	const env = await open(t, "de", german);
	for (const text of [
		"Nichts steuert den Lüfter",
		"Beende das Spiel und lass das Headset abkühlen",
		"Außerdem: Zu heiß.",
		"Lüfter bei 50%",
		"4.310 Umdrehungen pro Minute",
		"Dein eigenes Profil",
	])
		assert.ok(env.said().includes(text), text + " is not in: " + env.said());
	assert.equal(env.document.querySelectorAll(".fan-card").length, 1, "drawn again, not twice");
	assert.ok(env.said().includes("Custom 1"), "a profile keeps its name");
});

test("without its words, or while they are on their way, the warning is there in English", async t => {
	for (const strings of [null, {}, { hot: "Zu heiß" }, { lost: "", "lost.do": " " }]) {
		const env = await open(t, "de", strings);
		assert.ok(env.said().includes("Nothing is controlling the fan"), env.said());
		assert.ok(env.said().includes("let the headset cool down"));
	}
});

/* What a person sees and does, by the words on the button. */
const handle = env => {
	const all = what => [...env.document.querySelectorAll(".fan " + what)];
	const named = name => all(".fan-b").find(e => e.getAttribute("aria-label") === name);
	return {
		all,
		named,
		press(name, times = 1) {
			for (let i = 0; i < times; i++) {
				assert.ok(named(name), "no button " + name + " in: " + env.said());
				named(name).click();
			}
		},
		values: () => all(".fan-label b").map(e => e.textContent),
		focused: () => env.document.activeElement.getAttribute("aria-label"),
	};
};

test("late words leave the person in the editor, with the values they set", async t => {
	const env = await open(t, "de", german, true),
		{ press, values, named, focused } = handle(env);
	press("Make your own");
	press("Rising");
	press("Slowest, less", 3);
	press("Speeds up from, more", 2);
	named("Speeds up from, more").focus();
	const set = values();
	await env.arrive();
	assert.deepEqual(values().slice(0, 4), set.slice(0, 4));
	assert.equal(values()[4], german["bend.even"], "the words are German now");
	assert.equal(named("Anstieg").getAttribute("aria-pressed"), "true");
	assert.equal(focused(), german.more.replace("{what}", german.from), "the same button is selected");
	press("Zurück zu den Profilen");
	press("Eigenes Profil");
	assert.deepEqual(values().slice(0, 4), set.slice(0, 4), "and they are still there after a look at the list");
	assert.equal(env.sent("set").length + env.sent("save").length, 0, "the fan was asked for nothing");
});

test("a first answer about the fan that comes late does not replace the values that were set", async t => {
	const env = await open(t, "de", german, true, null),
		{ press, values } = handle(env);
	press("Make your own");
	press("Rising");
	const set = values();
	env.answer(env.sent("get")[0], { ...STATE, applied: { floor: 80, ceil: 90, t0: 40, t1: 60, s: 0 } });
	await env.arrive();
	assert.deepEqual(values().slice(0, 4), set.slice(0, 4));
	press(german.use);
	const { floor, ceil, t0, t1 } = env.sent("set")[0].arg;
	assert.deepEqual([floor, ceil, t0, t1], [68, 98, 30, 75], "what is shown is what is sent");
});

const RUNNING = { ...STATE, applied: { floor: 80, ceil: 90, t0: 40, t1: 60, s: 0 } };
const running = ["82%", "92%", "40 °C", "60 °C"];

test("an editor that was opened before the first answer takes over the profile that runs", async t => {
	const env = await open(t, "en", null, false, null),
		{ press, values, named, focused } = handle(env);
	press("Make your own");
	named("Speed, more").focus();
	assert.deepEqual(values(), ["100%"], "nothing is known yet");
	env.answer(env.sent("get")[0], RUNNING);
	await flush();
	assert.equal(named("Rising").getAttribute("aria-pressed"), "true");
	assert.deepEqual(values().slice(0, 4), running);
	assert.equal(focused(), "Rising", "the selection stays in the editor, on nothing that changes the fan");
	press("Slowest, less");
	press("Back to profiles");
	press("Make your own");
	assert.deepEqual(values().slice(0, 2), ["81%", "92%"], "and what is set from here on stays");
	assert.equal(env.sent("set").length + env.sent("save").length, 0, "the fan was asked for nothing");
});

test("so does one that was left again without a change, and a curve", async t => {
	const env = await open(t, "en", null, false, null),
		{ press, values, all } = handle(env);
	press("Make your own");
	press("Back to profiles");
	env.answer(env.sent("get")[0], RUNNING);
	await flush();
	press("Make your own");
	assert.deepEqual(values().slice(0, 4), running);

	const points = [[30, 40], [40, 45], [50, 50], [60, 60], [70, 70], [80, 80], [90, 98]];
	const other = await open(t, "en", null, false, null),
		curve = handle(other);
	curve.press("Make your own");
	other.answer(other.sent("get")[0], { ...STATE, applied: { points } });
	await flush();
	assert.deepEqual(curve.all(".fan-step").map(e => e.textContent), ["30 °C", "41%"]);
	assert.equal(all(".fan-step").length, 0);
});

test("values that were set stay, also when the first answer finds the person back at the list", async t => {
	for (const back of [false, true]) {
		const env = await open(t, "en", null, false, null),
			{ press, values } = handle(env);
		press("Make your own");
		press("Speed, less", 8);
		const set = values();
		if (back) press("Back to profiles");
		env.answer(env.sent("get")[0], RUNNING);
		await flush();
		if (back) press("Make your own");
		assert.deepEqual(values(), set);
	}
});

test("what was asked for with Use this stays, although the first answer still names the old profile", async t => {
	const env = await open(t, "en", null, false, null),
		{ press, values } = handle(env);
	press("Make your own");
	press("Use this");
	env.answer(env.sent("get")[0], RUNNING);
	await flush();
	assert.deepEqual(values(), ["100%"]);
	assert.equal(env.sent("set")[0].arg.ceil, 98);
});

test("late words keep the chosen point of a curve", async t => {
	const env = await open(t, "de", german, true),
		{ press, all, named } = handle(env);
	press("Make your own");
	press("Curve");
	press("Next point", 2);
	press("Point speed, more", 4);
	const steps = () => all(".fan-step").map(e => e.textContent),
		line = () => all("polyline")[0].getAttribute("points");
	const [set, drawn] = [steps(), line()];
	await env.arrive();
	assert.deepEqual([steps(), line()], [set, drawn]);
	assert.equal(all(".fan-count")[0].textContent, "Punkt 3 von 7");
	named("Zurück zu den Profilen").click();
	press("Eigenes Profil");
	assert.equal(all(".fan-count")[0].textContent, "Punkt 1 von 7", "opened anew, it begins at the first point");
});

test("late words do not hide a switch that is under way", async t => {
	const env = await open(t, "de", german, true),
		{ all } = handle(env);
	const row = () => all(".fan-open")[1].textContent;
	all(".fan-open")[1].click();
	assert.match(row(), /Switching…/);
	await env.arrive();
	assert.ok(row().includes(german.switching), row());
	assert.equal(env.sent("set").length, 1);
});

test("late words keep the question whether to remove a profile, and the page of the list", async t => {
	const many = Array.from({ length: 7 }, (_, i) => ({ ...STATE.profiles[1], name: "Custom " + (i + 1), ceil: 90 + i }));
	const env = await open(t, "de", german, true, { ...STATE, profiles: [STATE.profiles[0], ...many] }),
		{ press, all } = handle(env);
	const names = () => all(".fan-name").slice(1).map(e => e.textContent);
	press("Next page");
	const shown = names();
	assert.ok(!shown.includes("Stock"));
	await env.arrive();
	assert.deepEqual(names(), shown);

	const other = await open(t, "de", german, true),
		asked = handle(other);
	asked.press("Remove Custom 1");
	await other.arrive();
	assert.ok(other.said().includes(german["remove.ask"].replace("{name}", "Custom 1")), other.said());
	assert.equal(other.sent("delete").length, 0);
});

test("late words that come after the person went on to another page ask the fan for nothing", async t => {
	const env = await open(t, "de", german, true);
	env.plugin("other");
	env.window.Framey.open("other");
	await flush();
	const reads = env.sent("get").length;
	await env.arrive();
	assert.equal(env.sent("get").length, reads);
	assert.equal(env.document.querySelectorAll(".fan-card").length, 0);
});

test("in English, or in a language it does not have, it asks for nothing", async t => {
	for (const lang of ["", "en", "fr"]) {
		const env = await open(t, lang, german);
		assert.ok(env.said().includes("4,310 turns a minute"), env.said());
		assert.equal(env.sent("locale").length, 0);
	}
});
