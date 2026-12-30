"use strict";
/* Fan Control's page in German. Its texts are about heat, so each keeps the numbers and every "not" of the English one,
   and the page never waits for its German words. */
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
const open = async (t, lang, strings) => {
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
		if (call.method === "get") setImmediate(() => env.answer(call, STATE));
		if (call.method === "locale" && strings) setImmediate(() => env.answer(call, { strings }));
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
	for (const strings of [null, {}, { hot: "Zu heiß" }]) {
		const env = await open(t, "de", strings);
		assert.ok(env.said().includes("Nothing is controlling the fan"), env.said());
		assert.ok(env.said().includes("let the headset cool down"));
	}
});

test("in English, or in a language it does not have, it asks for nothing", async t => {
	for (const lang of ["", "en", "fr"]) {
		const env = await open(t, lang, german);
		assert.ok(env.said().includes("4,310 turns a minute"), env.said());
		assert.equal(env.sent("locale").length, 0);
	}
});
