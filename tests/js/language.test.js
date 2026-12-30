"use strict";
/* The page on which somebody chooses the language of Framey. It says honestly who has read it, and how much is there. */
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { open, settle } = require("./home-fixture");

const core = env => env.window.__S.K;
const english = env => core(env).wordsIn("en");
/* As the service brings the file, only now, and with nothing but the private object: see FAMILY in fy_frontend.py. */
const read = file => readFileSync(join(__dirname, "../..", file), "utf8");
const FAMILY = JSON.parse(read("fy_frontend.py").match(/\nFAMILY = (".*")\n/)[1]);
const bring = env =>
	env.window.eval("(" + FAMILY.replace("%s", () => read("fy-language.js")) + ")").call(core(env));
/* One text, whether it has a form for one and for many or not. */
const one = key => key.replace(/_(zero|one|other)$/, "");
/* The answer of the service: a language with this share of the English texts. */
const lang = (env, code, name, share, read_by = "") => {
	const all = english(env),
		texts = [...new Set(all.map(one))],
		there = new Set(texts.slice(0, Math.ceil(texts.length * share)));
	return { code, name, read_by, keys: all.filter(key => there.has(one(key))) };
};
const show = async (t, make, answers = {}) => {
	const env = await open(t, answers);
	bring(env);
	const found = { chosen: "", languages: [], damaged: [], ...make(env) };
	const ui = Object.assign(core(env).homeKit.make(env.box(), () => null), {
		remember: place => (env.place = place),
	});
	core(env).homeLanguage(ui, () => (env.left = true), found);
	await settle();
	return env;
};
const TWO = env => ({ languages: [lang(env, "de", "Deutsch", 1, "Example Reader"), lang(env, "fr", "Français", 0.5)] });

test("English is first and in use, and every language says who has read it", async t => {
	const env = await show(t, TWO);
	const names = [...env.box().querySelectorAll(".fyh-open")].map(e => e.getAttribute("aria-label"));
	assert.equal(names.length, 3);
	assert.match(names[0], /^English, .*In use$/);
	assert.match(names[1], /^Deutsch, Read by Example Reader$/);
	assert.match(names[2], /^Français, Made by machine.*50%$/);
});

test("before a language made by machine is used, its page says so and asks for corrections", async t => {
	const env = await show(t, TWO, { language_set: { ok: true } });
	await env.press(/^Français/);
	assert.match(env.said(), /Made by machine/);
	assert.match(env.said(), /corrections/i);
	assert.match(env.said(), /50 of 100 texts/);
	assert.ok(env.find("Suggest a fix"));
	await env.press("Use it");
	assert.deepEqual(env.sent("language_set").at(-1).arg, { code: "fr" });
	assert.deepEqual({ ...env.place }, { tab: "settings", section: "language" }, "the next window comes back here");
});

test("one that somebody has read does not say that a machine made it", async t => {
	const env = await show(t, TWO);
	await env.press(/^Deutsch/);
	assert.match(env.said(), /Example Reader/);
	assert.doesNotMatch(env.said(), /machine/);
	assert.doesNotMatch(env.said(), /of 100/);
});

test("the language in use offers no button to use it, and English is the way back", async t => {
	const env = await show(t, env => ({ ...TWO(env), chosen: "de" }), { language_set: { ok: true } });
	await env.press(/^Deutsch, .*In use$/);
	assert.equal(env.find("Use it"), undefined);
	await env.press("Back");
	await env.press(/^English/);
	await env.press("Use it");
	assert.deepEqual(env.sent("language_set").at(-1).arg, { code: "en" });
});

test("a choice that could not be saved is said on the page", async t => {
	const env = await show(t, TWO, { language_set: { error: "Your settings cannot be saved right now." } });
	await env.press(/^Deutsch/);
	await env.press("Use it");
	assert.match(env.said(), /cannot be saved right now/);
});

test("a damaged file is named, and without any language the page says that only English is there", async t => {
	const damaged = await show(t, () => ({ damaged: ["de"] }));
	assert.match(damaged.said(), /The file for de is damaged/);
	const none = await show(t, () => ({}));
	assert.match(none.said(), /No other language is ready yet/);
});

test("every text of the page is in the one list", async t => {
	const env = await open(t);
	const source = read("fy-language.js");
	const used = new Set([...source.matchAll(/"(l\.[a-z_]+)"/g)].map(m => m[1]));
	const known = new Set(english(env).filter(key => key.startsWith("l.")));
	assert.ok(used.size > 5);
	assert.deepEqual([...used].sort(), [...known].sort());
	/* What the window knows besides the list could never be translated, and no language would ever be complete. */
	const listed = new Set([...(read("fy-strings-en.js") + read("fy-words-home.js")).matchAll(/^\t\t"([a-z][\w.]*)":/gm)].map(m => m[1]));
	assert.deepEqual([...english(env)].filter(key => !listed.has(key)), []);
});

test("Settings leads to the languages, and Back leads to where the row is", async t => {
	let env;
	const language_list = arg => {
		assert.equal(arg.page, true);
		bring(env);
		return { chosen: "", damaged: [], languages: [lang(env, "de", "Deutsch", 1)] };
	};
	env = await open(t, { language_list });
	await env.press("Settings");
	/* It lies on the first page, for somebody who cannot read the words either. */
	await env.press("Language");
	assert.ok(env.find(/^Deutsch, Made by machine, corrections welcome/));
	await env.press("Back");
	assert.ok(env.find(/^Advanced/), "back on the first page of Settings");
	assert.ok(env.find("Language"));
	env.replies.language_list = { error: "The languages could not be read" };
	await env.press(/^Language/);
	assert.match(env.said(), /The languages could not be read/);
});

test("in another language, its English name stands beside the globe and in the title", async t => {
	let env;
	const { words } = JSON.parse(read("words/de.json"));
	const language_list = () => {
		bring(env);
		return { chosen: "de", damaged: [], languages: [lang(env, "de", "Deutsch", 1)] };
	};
	env = await open(t, { language_list });
	await env.press("Settings");
	const globe = () => env.box().querySelector(".fyh-globe");
	assert.equal(globe().textContent, "", "in English the picture and its name are enough");
	core(env).str("de", words);
	env.window.Framey.i18n.setLang("de");
	await env.press("Settings");
	assert.equal(globe().getAttribute("aria-label"), "Sprache, Language");
	assert.equal(globe().textContent, "Language");
	await env.press("Sprache, Language");
	assert.equal(env.box().querySelector(".fyh-title").textContent, "Sprache · Language");
	await env.press(/^Deutsch/);
	assert.match(env.said(), /Noch Englisch: die Entwicklerseite/);
});

test("German has every text of the window's own pages, and the window speaks it", async t => {
	const env = await open(t),
		{ words, read_by } = JSON.parse(read("words/de.json"));
	const later = /^d\./;
	assert.deepEqual([...english(env)].filter(key => !words[key] && !later.test(key)), []);
	/* Going back to the old Framey: the fan is set before that, and in Fan Control, because the page does not run there. */
	assert.match(words["s.first_text"], /Stelle deshalb vorher in Fan Control Stock ein\./);
	assert.equal(read_by, "", "when somebody has read it, their name stands here and this line goes");
	core(env).str("de", words);
	env.window.Framey.i18n.setLang("de");
	await env.press("Settings");
	await env.press(/^Hilfe/);
	assert.match(env.said(), /Framey schreibt die Meldung für dich/);
});
