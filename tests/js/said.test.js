"use strict";
/* Texts that are written where they are used: the Store, the frame around a page, the tiles, messages and the controls
   for plugins speak the chosen language. What a plugin or its maker wrote stays as it is. */
const assert = require("node:assert/strict");
const { readdirSync, readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { makeDom, registerAs, TOK } = require("./harness");
const fixture = require("./catalog-window-fixture.cjs");

const german = JSON.parse(readFileSync(join(__dirname, "../../words/de.json"), "utf8"));
const flush = async () => {
	for (let i = 0; i < 8; i++) await new Promise(resolve => setImmediate(resolve));
};
/* As the window gets it: fy-said.js, then what fy_language.py sends, the words and the sentences. */
const boot = (t, { said = german.said, files = [], runtime = {} } = {}) => {
	const env = makeDom({
		loadFiles: ["fy-api.js", "fy-strings-en.js", "fy-words-home.js", "fy-fit.js"],
		before(window) {
			window.FY_RUNTIME = { trusted_input: "off", lang: said ? "de" : "en", ...runtime };
			window.matchMedia = () => ({ matches: false });
		},
	});
	t.after(() => env.window.close());
	env.K = env.window.__S.K;
	env.FY = env.window.Framey;
	if (said) {
		env.load("fy-said.js");
		env.K.str("de", german.words);
		env.K.saying(said);
	}
	files.forEach(env.load);
	return env;
};

test("a text is found whole, with its gaps, by its sentences, and otherwise stays", t => {
	const { K } = boot(t);
	const say = {
		"Search": "Suchen",
		"By Example Maker": "Von Example Maker",
		"Version 1.2.0 is on this headset": "Version 1.2.0 ist auf diesem Headset",
		"Should work on this headset.": "Sollte auf diesem Headset laufen.",
		"Downloading, 45%": "Wird heruntergeladen, 45%",
		"Night Clock was not installed: The download took too long. Try again.":
			"Night Clock wurde nicht installiert: Der Download hat zu lange gedauert. Versuch es nochmal.",
		"Its settings stay when you change it. Nobody knows this one.":
			"Seine Einstellungen bleiben, wenn du wechselst. Nobody knows this one.",
	};
	for (const [english, chosen] of Object.entries(say)) assert.equal(K.say(english), chosen);
	assert.equal(K.say("Loading…"), "Wird geladen…", "the list knows it by its key");
});

test("what a question says before an update is German to its end", t => {
	const { K } = boot(t);
	const say = {
		"Its maker is now Example. It was Other. Its settings stay, and you can go back to version 1.2.":
			"Es kommt jetzt von Example. Vorher kam es von Other. Seine Einstellungen bleiben, und du kannst zu Version 1.2 zurück.",
		"Its maker is now Example. It was Other. You have version 1.2. Its settings stay, and you can go back to it. A maker's own note is here.":
			"Es kommt jetzt von Example. Vorher kam es von Other. Du hast Version 1.2. Seine Einstellungen bleiben, und du kannst zu ihr zurück. A maker's own note is here.",
		"Framey also fetches a from a.example (up to 100 MB), b from b.example (20 MB) and c from c.example (3 MB).":
			"Framey holt auch a von a.example (bis zu 100 MB), b von b.example (20 MB) und c von c.example (3 MB).",
		"Framey also fetches a from a.example (20 MB).": "Framey holt auch a von a.example (20 MB).",
	};
	for (const [english, chosen] of Object.entries(say)) assert.equal(K.say(english), chosen);
});

test("why a plugin is still off after an update from the card in Steam is German to its end", t => {
	const { K } = boot(t);
	const now = " On the Plugins page you can update it, turn it on or remove it.",
		jetzt = " Auf der Seite Plugins kannst du es aktualisieren, einschalten oder entfernen.";
	const say = {
		"Clock stays off, because it could not be updated: Framey could not reach GitHub. Check the headset's internet connection, then try again.":
			"Clock bleibt aus, weil es nicht aktualisiert werden konnte: " +
			german.said["Framey could not reach GitHub. Check the headset's internet connection, then try again."],
		"Clock stays off, because it could not be updated: This plugin is frozen. Unfreeze it first.":
			"Clock bleibt aus, weil es nicht aktualisiert werden konnte: " +
			german.said["This plugin is frozen. Unfreeze it first."],
		"Clock stays off, because its new version does not start.":
			"Clock bleibt aus, weil seine neue Version nicht startet.",
		"It was turned off because of an error in Steam.": "Es wurde wegen eines Fehlers in Steam ausgeschaltet.",
	};
	for (const [english, chosen] of Object.entries(say)) assert.equal(K.say(english + now), chosen + jetzt);
});

test("a sentence that only begins like a button is not torn apart", t => {
	const { K } = boot(t);
	for (const words of [
		"Update the thing in your drawer.",
		"Install nothing here.",
		"A box of plugins",
		"From here on, nothing works.",
		"",
	])
		assert.equal(K.say(words), words);
	assert.equal(K.say(undefined), undefined);
});

/* The questions and warnings of the service about Steam's windows, as inside_steam/words.py puts them together. */
test("what a plugin may do in Steam is said in German, each part of the list too", t => {
	const { K } = boot(t);
	assert.equal(
		K.say("It may change Steam's pages, and use your games, account, headset and files."),
		"Es kann Steams Seiten ändern und nutzt: deine Spiele, Konto, Headset und Dateien.",
	);
	assert.equal(K.say("It may use your games."), "Es kann nutzen: deine Spiele.");
	assert.equal(
		K.say("It may still use your games, and more. If Framey finds that it wants more, it waits for your yes."),
		"Es kann weiter nutzen: deine Spiele, und mehr. Merkt Framey, dass es mehr will, wartet es auf dein Ja.",
	);
	assert.equal(
		K.say("Steam needs a restart to recover. Then turn Night Clock on again."),
		"Steam braucht einen Neustart, um sich zu erholen. Dann schalte Night Clock wieder ein.",
	);
});

test("in English nothing is changed and nothing has to be loaded", t => {
	const { K } = boot(t, { said: null });
	assert.equal(K.saying, undefined);
	assert.equal(K.say("Search"), "Search");
	assert.equal(K.dates(), undefined, "dates stay as the headset writes them");
});

test("a message of Framey's is translated, and one of a plugin's is not", t => {
	const { FY, K, document } = boot(t);
	const shown = () => document.body.textContent;
	K.event("_core", "notice", {
		title: "Plugin updates available (2)",
		body: "Updates are ready for: Search, Battery",
		actions: [{ id: "open:modules", label: "Open Plugins" }],
	});
	assert.match(shown(), /Updates für Plugins \(2\)/);
	assert.match(shown(), /Updates sind bereit für: Search, Battery/, "the names stay");
	assert.match(shown(), /Plugins öffnen/);
	FY.fail("clock", new Error("No response was received."));
	assert.match(shown(), /Fehler in clock: Es kam keine Antwort\./);
	const own = K.bind("maker", "maker-token-0000", { name: "Maker" });
	own.toast("Night Clock is updated");
	assert.match(shown(), /Night Clock is updated/);
});

test("the frame around a plugin's page has German buttons, and the plugin keeps its name", async t => {
	const env = boot(t, { files: ["fy-pages.js"], runtime: { panel_navigation: "launcher", panel_layout: "window" } });
	registerAs(env.FY, { id: "one", name: "Search", render: box => (box.textContent = "Back") });
	env.FY.open("one");
	await flush();
	const panel = env.document.querySelector(".fy-panel");
	const names = [...panel.querySelectorAll("[aria-label]")].map(e => e.getAttribute("aria-label"));
	assert.ok(names.includes("Schließen"), names.join());
	assert.ok(!names.includes("Close"));
	assert.match(panel.textContent, /Search/);
	assert.match(panel.querySelector('[role="tabpanel"]').textContent, /^Back$/, "what the plugin draws is its own");
});

test("the buttons that turn a page are found by the rules in German too", async t => {
	const env = boot(t, { files: ["fy-pages.js"] });
	env.FY.open("#plugins");
	await flush();
	env.K.setPageNavigation({ count: 3, index: 0, onPage() {} });
	const row = env.document.querySelector('.fy-panel [role="navigation"]'),
		[before, after] = row.querySelectorAll('[role="button"]');
	assert.equal(row.getAttribute("aria-label"), "Seiten");
	assert.equal(before.getAttribute("aria-label"), "Vorige", "Back is Zurück, so this one is not");
	const seen = e => env.window.getComputedStyle(e).opacity || "1";
	assert.equal(seen(before), "0.45", "the first page has none before it");
	assert.equal(seen(after), "1");
});

test("after an update the focus goes to Back in German too", async () => {
	const { boot: settings } = require("./settings-fixture.js");
	const c = settings({ loader_update: { ok: true } }, "off", true);
	c.env.load("fy-said.js");
	c.w.__S.K.saying({ Back: "Zurück" });
	await c.open();
	await c.click("Update");
	await c.click("Update now");
	const back = c.d.activeElement;
	assert.ok(back.classList.contains("fy-back"), back.outerHTML.slice(0, 120));
	assert.equal(back.getAttribute("aria-label"), "Zurück");
});

/* A name is in the chosen language, so a rule or a search that asks for the English one finds nothing in German. */
test("no file of the window looks for a part by a name that is translated", () => {
	const root = join(__dirname, "../..");
	for (const file of readdirSync(root).filter(name => /^fy-.*\.js$/.test(name)))
		for (const [asked, name] of readFileSync(join(root, file), "utf8").matchAll(/\[aria-label=\\?"([^"\\]+)\\?"\]/g))
			assert.ok(!(name in german.said), file + ": " + asked);
});

test("the strip of tiles is German", async t => {
	const env = boot(t, { files: ["fy-pages.js"], runtime: { panel_layout: "compact" } });
	env.FY.toggle();
	await flush();
	const menu = env.document.querySelector('[role="toolbar"]');
	const names = [...menu.querySelectorAll('[role="button"]')].map(e => e.getAttribute("aria-label")).join(" | ");
	assert.match(names, /Optionen/);
	assert.doesNotMatch(names, /Options|Plugin tools|Framey Store/);
});

/* The pages of a Store with made-up answers, which speak German from the start. */
const store = async (decky, replies) => {
	const c = fixture.boot(decky, replies);
	const said = readFileSync(join(__dirname, "../../fy-said.js"), "utf8");
	c.w.eval("(function(__fyt,__FY){" + said + "\n})")(TOK, c.w.__S.FY);
	c.w.__S.K.str("de", german.words);
	c.w.__S.K.saying(german.said);
	c.w.Framey.i18n.setLang("de");
	await c.open();
	return c;
};
/* Every label and text on the page that still has an English word in it. */
const ENGLISH = /\b(the|this|is|not|and|of|for|by|from|it|your|page|search|install|installed|version of|checked|works?)\b/i;
const left = (c, theirs) => {
	const seen = [...c.box.querySelectorAll("[aria-label]")].map(e => e.getAttribute("aria-label")),
		walk = c.w.document.createTreeWalker(c.box, 4);
	while (walk.nextNode()) seen.push(walk.currentNode.data);
	return seen.map(text => theirs.reduce((rest, own) => rest.replaceAll(own, ""), text)).filter(text => ENGLISH.test(text));
};

for (const origin of ["downloaded", "bundled"])
	test("the full Store is German with a list that was " + origin, async () => {
		const row = fixture.entry("one", { name: "Search", author: "Install", description: "No description is available" });
		const c = await store(false, {
			catalog_list: () => ({ rows: [row], total: 9, origin }),
			catalog_details: () => ({ entry: row, origin }),
		});
		const theirs = ["No description is available", "Search", "Install", "Declared requirements match."],
			whole = () => assert.deepEqual(left(c, theirs), []);
		assert.ok(c.has("Suchen"));
		assert.match(c.text(), /Von Install/);
		whole();
		await c.click("Filter");
		whole();
		await c.click("Zurück");
		await c.click("Details: Search");
		assert.ok(c.has("Search installieren"));
		whole();
		await c.click("Alle Details");
		const more = () => c.find("Nächste Seite") && !c.find("Nächste Seite").hidden;
		whole();
		while (!c.has("Lesen: Beschreibung") && more()) {
			await c.click("Nächste Seite");
			whole();
		}
		await c.click("Lesen: Beschreibung");
		assert.match(c.text(), /No description is available/, "the maker's own words");
		await c.click("Zurück");
		await c.click("Zurück");
		if (origin === "bundled") return;
		await c.click("Search installieren");
		assert.match(c.text(), /Dieses Plugin installieren\?/);
		assert.match(c.text(), /kann alles, was du auf diesem Headset kannst/);
		whole();
	});

test("the buttons of the full Store still do their work in German", async () => {
	const c = await store(false, {});
	await c.click("Suchen");
	c.type("zzzz");
	await c.click("Suchen");
	assert.equal(c.last("catalog_list").query, "zzzz");
	await c.click("Details: Module first");
	await c.click("Module first installieren");
	c.clock.tick(1000);
	await c.click("Installation bestätigen").catch(() => c.click("Installieren"));
	assert.equal(c.sent("catalog_install").length, 1);
});

test("Decky's list inside Framey is German too", async () => {
	const c = await store(true, {});
	const theirs = [fixture.description, "A complete description", "Final line", "Module first"];
	assert.deepEqual(left(c, theirs), []);
	await c.click("Details: Module first");
	assert.deepEqual(left(c, theirs), []);
});
