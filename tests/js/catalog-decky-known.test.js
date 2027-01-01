"use strict";
// What the Decky Store says about each plugin before anyone has run it: a judgement from reading, tied to one package.
const assert = require("assert");
const fs = require("node:fs");
const path = require("node:path");
const { ROOT } = require("./harness");
const { boot, entry, run } = require("./catalog-window-fixture.cjs");
const source = fs.readFileSync(path.join(ROOT, "decky_runtime/frontend/known.js"), "utf8");
const table = [...source.matchAll(/^([0-9a-f]{12}) ([0-9]+D?|ok|(?:tried|later)D?|[a-z][14]?) ([^|\n]+?)(?: \| (.+))?$/gm)].map(
	([, hash, needs, name, own]) => ({ hash, needs, name, own: own ? own.split(" | ") : [] }),
);
const tests = [];
const t = (name, check) => tests.push([name, check]);
const named = name => table.find(each => each.name === name);
/* Refused by name, in every version. The importer owns this list and puts it before store.js in the bundle. */
const HELD = {
	muradeck: "It changes the picture of the whole screen. Nobody has tried that on this headset",
	"quick user switcher": "If the headset stops in that moment, everybody on it has to sign in to Steam again",
	"web browser": "It shows websites in a window of Steam's own",
	autoflatpaks: "Framey does not run it for now. It needs another look first",
};
const MISSING = "no list at all";
const show = async (known, extra = {}, replies = {}, held = HELD, list = {}, rooms = false) => {
	const hash = known.hash.padEnd(64, "0");
	const item = entry("first", {
		name: known.name,
		format: "decky",
		read_only: true,
		hash,
		versions: [{ name: "1", identity: "version-one", hash }],
		...extra,
	});
	const c = boot(true, {
		catalog_list: () => ({ rows: [item], total: 1, origin: "downloaded", ...list }),
		catalog_details: () => ({ entry: item, origin: "downloaded" }),
		...replies,
	});
	if (held === MISSING) delete c.w.FRAMEY_DECKY_HELD;
	else c.w.FRAMEY_DECKY_HELD = held;
	c.w.FRAMEY_DECKY_NOTES = NOTES;
	c.w.FRAMEY_DECKY_ROOMS = rooms;
	c.w.FY_RUNTIME.decky_compat = { profile: 1, import: true };
	c.w.sessionStorage.fyDeckyShows = "all"; /* Which ones the list leaves out at first: catalog-decky-filter.test.js. */
	await c.open();
	const row = c.text();
	await c.click("Details: " + known.name);
	return { c, row, text: c.text() };
};

t("the table has all 121 plugins once, and 15 that should work", () => {
	assert.equal(table.length, 121);
	assert.equal(new Set(table.map(each => each.hash)).size, 121);
	assert.equal(table.filter(each => each.needs === "ok").length, 15);
	assert.equal(table.filter(each => /^[a-z][14]?$/.test(each.needs)).length, 11);
	for (const each of table)
		if (/^(later|tried)D?$/.test(each.needs)) assert.ok(each.own.length, each.name + " says why in its own words");
});

t("the card of an installed one hears the same from the service, for every plugin", () => {
	const ask = `import json,sys
from decky_runtime.steam.decky_plugins import judged
all = json.load(sys.stdin)
print(json.dumps([[judged(it, rooms) for it in all] for rooms in (False, True)]))`;
	const hashes = table.map(each => each.hash.padEnd(64, "0"));
	const said = JSON.parse(
		require("node:child_process").execFileSync("python3", ["-B", "-c", ask], { cwd: ROOT, input: JSON.stringify(hashes) }),
	);
	for (const [at, rooms] of [false, true].entries()) {
		const expected = new Function("FRAMEY_DECKY_HELD", "FRAMEY_DECKY_ROOMS", source + "\nreturn frameyDeckyExpected;")({}, rooms);
		assert.deepEqual(said[at], hashes.map(hash => expected(hash)?.status ?? ""), "rooms: " + rooms);
	}
});

t("where rooms are, a plugin that only waited for them is not judged yet, and nobody says that it should work", async () => {
	for (const name of ["Deck Shelves", "Pause Games", "Reshadeck"]) {
		assert.match((await show(named(name))).text, /Not ready for Framey yet/, name);
		const { text } = await show(named(name), {}, {}, HELD, {}, true);
		assert.doesNotMatch(text, /Not ready for Framey yet|Should work/, name);
		assert.match(text, /Not checked/, name);
	}
	assert.match((await show(named("HLTB for Deck"), {}, {}, HELD, {}, true)).text, /Not ready for Framey yet/);
});

t("a plugin that should work says so, and that nobody has run it", async () => {
	const { row, text } = await show(named("Volume Mixer"));
	assert.match(row, /Should work/);
	assert.match(text, /Should work on this headset/);
	assert.match(text, /Judged by reading it/);
	assert.match(text, /Nothing missing was found/);
	assert.ok(!/everything it uses/.test(text), "more than reading can tell");
	assert.ok(!/tested/i.test(text), "never called tested");
});

t("a plugin Framey is not ready for says what is missing, in full in its details", async () => {
	const { c, row, text } = await show(named("Game Theme Music"));
	assert.match(row, /Not yet/);
	assert.match(text, /Not ready for Framey yet/);
	assert.match(text, /Changes Steam's own pages/);
	await c.click("All details");
	while (!c.has("Read: Compatibility")) await c.click("Next page");
	await c.click("Read: Compatibility");
	for (const why of [/May use controls Framey does not have/, /about your games/, /Steam's own pages/])
		assert.match(c.text(), why);
});

t("the 28 that opened in the trials of 28 and 31 December say just that, and never that they work", async () => {
	const tried = table.filter(each => each.needs === "tried");
	assert.equal(tried.length, 28);
	for (const each of tried) {
		assert.ok(!/\bworks (here|on)\b|tested/i.test(each.own.join(" ")), each.name);
		const { c, row, text } = await show(each);
		assert.match(row, /Opened once/, each.name);
		assert.match(text, /Opened in our test room/, each.name);
		assert.ok(text.includes(each.own[0]), each.name + " says what was missing");
		assert.match(text, /Nobody has tried it in the headset yet/, each.name);
		assert.ok(!/Judged by reading|Works on\b|Should work/.test(text), each.name);
		assert.ok(c.has("Install"), each.name);
		assert.equal(c.filled(), 0, each.name + ": it is there, but not pushed");
	}
});

/* Both ran in the sealed room on 31 December. No card may say that nobody ran them. */
t("CSS Loader and VARTA say what was seen of them, and wait for Framey's question", async () => {
	for (const [name, label] of [
		["CSS Loader", /Opened in our test room/],
		["VARTA", /Not ready for Framey yet/],
	]) {
		const asks = await show(named(name), {}, {}, HELD, {}, true);
		assert.match(asks.text, label, name);
		assert.match(asks.text, /Nobody has tried it in the headset yet/, name);
		assert.ok(!/Judged by reading|Nobody has run it here/.test(asks.text), name);
		assert.ok(asks.c.has("Install"), name);
		const waits = await show(named(name));
		assert.match(waits.text, /Not ready for Framey yet/, name);
		assert.match(waits.text, /Framey cannot ask you about that yet/, name);
		assert.ok(!waits.c.has("Install"), name);
	}
});

t("LetMeReShade says before the install what a person has to do by hand for each game", async () => {
	const { text } = await show(named("LetMeReShade"));
	assert.match(text, /you set the launch options yourself/);
	assert.match(named("LetMeReShade").own.join(" "), /Patch shows an error/);
});

t("a plugin for other hardware says which", async () => {
	const { row, text } = await show(named("PowerTools"));
	assert.match(row, /Won't work/);
	assert.match(text, /AMD processors/);
});

t("a different package of the same plugin is not judged", async () => {
	const { text } = await show({ ...named("Volume Mixer"), hash: "123456789abc" });
	assert.match(text, /Not checked on Frame/);
	assert.ok(!/Should work/.test(text));
});

/* Framey's package check lets in these packages and no others: tried with all 121 on 28 December 2026
 * (tools/decky_run in the notes), six of them on 29 December, those with the flag "root" on 30 December and the six
 * whose program Steam's translator runs on 31 December. Decky Zerotier,
 * Decky Clash, ShadowDeck and XIVOmega come in as well, but bring a program for PC chips, which that check does not see. CSS Loader and VARTA wait for a question
 * (steam_door.py): they come in where Framey asks it. */
const LET_IN = `ProtonDB Badges, Animation Changer, vibrantDeck, Storage Cleaner, Junk-Store, HLTB for Deck,
	IsThereAnyDeal for Deck, PlayCount, Volume Mixer, Discord Status, Volume Boost, MangoPeel, Reshadeck,
	Picture in Picture, MusicControl, Brightness Bar, RadiYo!, BT Wake Control, KDE Connect, Notebook, AutoSuspend,
	Decky Terminal, Music Control, Speed Test, Tailscale Control, Decky Proton Launch, Non-Steam Badges, Decky-Lookup,
	Deck Shelves, ScreenshotUploader, Simple Timer, Dimmer Deck, Crosshair, Deck Progress Tracker, Download All,
	Decky Notifications, Steam Status, SuggestMe, ScreenSaver, DeckySpy, Desktop Apps, Pause Games, DeckPass, MagicBlack,
	Mixer, Audio Output Switcher, Deckamine, WiFi Locker, TunnelDeck, Network Sentinel, Audio Loader, Battery Tracker,
	MuteOnSleep, EmuDecky, Bluetooth, Steamback, SteamGridDB, Free Loader, Launch Options, Decky Ludusavi, DeckSP,
	Virtual Surround Sound, Game Sync, PlayTime, CheatDeck, Deck Settings, TabMaster, Shotty, AlarMe,
	Quick Launch, Better Keyboard, MoonDeck, Activity, Decky Cloud Save, Game Theme Music,
	Decky DoT DNS, Decky Sunshine, IPv6 Enabler Plugin, SSH Switch, DeckyClocker, steamdeck-input-disabler,
	Controller Tools, DeckyFileServer, Syncthing, Wine Cellar, MicroSDeck, Decky Localsend,
	Games Prefix Manager, Docky, Output Manager, Decky Zerotier, Decky Clash, ShadowDeck, XIVOmega,
	Decky-Framegen, LetMeReShade`.split(/,\s+/);

t("Install is left out for exactly the plugins that the importer does not let in", () => {
	const left = (held, asks = false) => {
		const expected = new Function(
			"FRAMEY_DECKY_HELD",
			"FRAMEY_DECKY_ROOMS",
			source + "\nreturn frameyDeckyExpected;",
		)(held, asks);
		return table.filter(({ hash, name }) => expected(hash, name)?.refused).map(each => each.name);
	};
	const all = table.map(each => each.name);
	assert.deepEqual(left(HELD).sort(), all.filter(name => !LET_IN.includes(name)).sort());
	assert.equal(left(HELD).length, 25);
	const waits = left(HELD).filter(name => !left(HELD, true).includes(name));
	assert.deepEqual(waits.sort(), ["CSS Loader", "VARTA"], "where Framey asks about Steam's windows");
	assert.deepEqual(left(undefined), left(HELD), "also when the importer's list is missing");
});

for (const name of ["MuraDeck", "Quick User Switcher", "AutoFlatpaks"])
	t(name + " is not offered yet, in any version, and the card says why", async () => {
		const known = named(name),
			what = new RegExp(HELD[name.toLowerCase()]);
		for (const each of [known, { ...known, hash: "123456789abc" }, { hash: "123456789abc", name: name.replace(/ /g, "  ") }]) {
			const { c, row, text } = await show(each, { tags: ["root"] }, checked(each, { flags: ["_root"] }));
			assert.match(row, /Not yet/);
			assert.match(text, /Not offered yet/);
			assert.match(text, what);
			assert.ok(!/Won't work|administrator rights|cannot import such|tested/.test(text), text);
			assert.ok(!c.has("Install"));
			assert.equal(c.filled(), 0);
			/* What the check of the package finds must not bring the button back. */
			await c.look();
			assert.ok(!c.has("Install"));
			assert.match(c.text(), what);
		}
		const alone = await show(known, {}, {}, MISSING);
		assert.ok(!alone.c.has("Install"), "without the importer's list");
		assert.match(alone.text, /package check still refuses it|list of plugins it holds back is missing|Needs|May use/);
	});

t("without a usable list of what is held back, a package nobody has read is not offered, and the page says why", async () => {
	for (const held of [MISSING, null, [], "text"])
		for (const name of ["MuraDeck", "Example"]) {
			const each = { hash: "123456789abc", name };
			const { c, row, text } = await show(each, {}, checked(each, {}), held);
			const which = name + " with " + JSON.stringify(held);
			assert.match(row, /Not yet/, which);
			assert.match(text, /list of plugins it holds back is missing/, which);
			assert.ok(!/Judged by reading|cannot import such/.test(text), which);
			assert.ok(!c.has("Install"), which);
			await c.look();
			assert.ok(!c.has("Install"), which);
		}
	const read = await show(named("Volume Mixer"), {}, {}, null);
	assert.ok(read.c.has("Install"), "a package somebody has read needs no list");
	const nobody = await show({ hash: "123456789abc", name: "Example" }, {}, {}, {});
	assert.ok(nobody.c.has("Install"), "an empty list holds nobody back");
});

t("controls that Framey may have learned since are not called missing", async () => {
	for (const name of ["MangoPeel", "Storage Cleaner", "KDE Connect"]) {
		const { c } = await show(named(name));
		assert.ok(!/Uses controls Framey does not have/.test(await everything(c)), name);
	}
	assert.match((await show(named("Notebook"))).text, /May use controls Framey does not have/);
	const { text } = await show(named("MangoPeel"));
	assert.match(text, /Not ready for Framey yet/);
	assert.match(text, /Waits for Steam's own performance settings, which Framey cannot give it yet/);
});

t("three that can be installed but cannot do their job yet say so and why, before Install is pressed", async () => {
	for (const [name, why] of [
		["Audio Loader", /sounds inside Steam's own pages, which Framey cannot do yet/],
		["Battery Tracker", /Steam Deck's battery file, which this headset does not have/],
		["MuteOnSleep", /Cannot see the headset going to sleep, so nothing would be muted/],
	]) {
		const known = named(name);
		const { c, row, text } = await show(known, {}, checked(known, { flags: ["_root"] }));
		assert.match(row, name === "Audio Loader" ? /Not yet/ : /Opened once/, name);
		assert.match(text, name === "Audio Loader" ? /Not ready for Framey yet/ : /Opened in our test room/, name);
		assert.match(text, why, name);
		assert.ok(c.has("Install"), name);
		assert.equal(c.filled(), 0, name);
		assert.equal(c.sent("catalog_import").length, 0, name);
	}
});

/* The service's words for every package that asks for administrator rights. */
const HELPER =
	"It asks for administrator rights. Its card has a switch for them, off at first.";
/* Every page of "All details", then back on the plugin's page. */
const everything = async c => {
	await c.click("All details");
	let all = c.text();
	const rows = () => [...c.box.querySelectorAll("[aria-label^='Read: ']")].map(row => row.getAttribute("aria-label"));
	const more = () => {
		const next = c.find("Next page");
		return !!next && !next.hidden;
	};
	for (;;) {
		for (const label of rows()) {
			await c.click(label);
			for (all += c.text(); more(); all += c.text()) await c.click("Next page");
			await c.click("Back");
		}
		if (!more()) break;
		await c.click("Next page");
	}
	await c.click("Back");
	return all;
};
const reviewedFile = path.join(ROOT, "decky_runtime/compat/reviewed.json");
const REVIEWED = JSON.parse(fs.readFileSync(reviewedFile, "utf8")).packages;
/* The importer puts these before the page's own files, as it does with the plugins it holds back. */
const NOTES = Object.fromEntries(Object.entries(REVIEWED).map(([hash, { note }]) => [hash, note]));

/* Read by somebody who has not decided yet, and again by whoever has the plugin. fy-home-plugins.js: home.test.js. */
t("every note of Framey's own list is read whole before the install: on the plugin's page and in its details", async () => {
	assert.ok(Object.keys(REVIEWED).length >= 2);
	for (const [hash, { name, note }] of Object.entries(REVIEWED)) {
		const { c, text } = await show({ name, hash }, { tags: ["root"] });
		assert.ok(text.includes(note), name + ": its page");
		const lines = [...c.box.querySelectorAll(".fys-line")].map(line => line.textContent);
		assert.ok(lines[0].includes(note), name + ": the line that always stays");
		assert.ok((await everything(await show({ name, hash }).then(each => each.c))).includes(note), name + ": its details");
	}
});

t("whoever has the plugin reads the note on its page in the Store too, and another package has none", async () => {
	const [[hash, { name, note }]] = Object.entries(REVIEWED);
	const here = { installed: true, catalog_managed: true, installed_version: "1" };
	assert.ok((await show({ name, hash }, here)).text.includes(note));
	assert.ok(!(await show({ name, hash: "f" + hash.slice(1) }, here)).text.includes(note));
	/* An update is one press, so a long sentence about the version may not take the place of the warning. */
	const older = { ...here, installed_version: "1.0.0-beta.12", update_available: true };
	const { text } = await show({ name, hash }, older);
	assert.match(text, /1\.0\.0-beta\.12 is on this headset\. The store no longer has it\./);
	assert.ok(text.includes(note));
});

t("the packages this page calls fine without administrator rights are those of Framey's own list", () => {
	const here = table.filter(each => each.own.some(line => /^Works without administrator rights, too/.test(line)));
	assert.deepEqual(here.map(each => each.name).sort(), ["Better Keyboard", "Quick Launch", "TunnelDeck", "WiFi Locker"]);
	assert.ok(here.every(each => ["ok", "later", "tried"].includes(each.needs)));
	const listed = Object.keys(JSON.parse(fs.readFileSync(reviewedFile, "utf8")).packages);
	for (const { hash } of here) assert.ok(listed.some(each => each.startsWith(hash)));
});

t("a package that works without the rights says that, and that it has a switch for them", async () => {
	for (const [name, limit] of [
		["WiFi Locker", /can stay tied to one router\. If trying again does not help, forget the network in Steam's settings/],
		["TunnelDeck", /Installing OpenVPN needs administrator rights, even if its switch shows on/],
	]) {
		const [hash] = Object.entries(REVIEWED).find(([, entry]) => entry.name === name);
		const known = { ...named(name), hash };
		const { c, row, text } = await show(
			known,
			{ tags: ["root"] },
			checked(known, { root_required: true, flags: ["root"], reasons: [HELPER, "A made-up second finding."] }),
		);
		assert.match(row, /Should work/, name);
		assert.match(text, limit, name);
		assert.match(text, /Works without administrator rights, too/, name);
		assert.ok(!/Nothing missing was found|tested/i.test(text), name);
		assert.equal(c.filled(), 1, name);
		await c.look();
		assert.match(c.text(), /Should work/, name);
		const all = await everything(c);
		assert.ok(!/That is coming|required by package metadata/.test(all), name);
		assert.match(all, /A made-up second finding/, "what else the check found stays");
	}
	const other = { name: "Example", hash: "123456789abc" };
	const { c } = await show(other, {}, checked(other, { root_required: true, flags: ["root"], reasons: [HELPER] }));
	await c.look();
	assert.ok(c.has("Install"));
	assert.match(c.text(), /It has a switch for administrator rights, off at first/);
	assert.match(await everything(c), /Its card has a switch for them/);
});

t("a plugin that needs a program the headset lacks is not said to contain one for PC chips", async () => {
	const { c, text } = await show(named("KDE Connect"));
	assert.match(text, /Needs a program this headset does not have/);
	assert.ok(!/PC chips/.test(text));
	assert.ok(c.has("Install"));
	assert.equal(c.filled(), 0);
	const other = await show(named("PowerTools"));
	assert.match(other.text, /Made for AMD processors/);
	assert.ok(!other.c.has("Install"));
});

t("an import that would certainly be refused is not offered, and the card says why", async () => {
	for (const name of ["Emuchievements", "MagicPods", "Pixel Buddy"]) {
		const { c, text } = await show(named(name));
		assert.ok(!c.has("Install"), name);
		assert.match(text, /package check still refuses it|made for PC chips/, name);
		assert.ok((await c.offers("See what it needs")), "the check may stay");
		assert.equal(c.filled(), 0);
	}
	const rights = await show({ ...named("Volume Mixer"), hash: "123456789abc" }, { tags: ["root"] });
	assert.ok(rights.c.has("Install"));
	assert.match(rights.text, /switch for administrator rights, off at first/);
});

t("whoever looks at a plugin with a translated program reads that before Install, and what it costs", async () => {
	const translated = JSON.parse(fs.readFileSync(path.join(ROOT, "decky_runtime/programs.json"), "utf8")).translate;
	assert.equal(translated.length, 6);
	for (const { plugin } of translated) {
		const { c, text } = await show(named(plugin));
		assert.match(text, /Made for PC processors\. The headset translates it, which costs some battery/, plugin);
		assert.ok(c.has("Install"), plugin);
		assert.equal(c.filled(), 0, plugin);
	}
	const others = table.filter(({ own, name }) => own.some(line => /translates/.test(line)) && !translated.some(it => it.plugin === name));
	assert.deepEqual(others, []);
});

t("a saved list promises no import for a plugin that would be refused anyway", async () => {
	const saved = known => show(known, {}, {}, HELD, { origin: "cache", stale: true });
	const held = await saved(named("MuraDeck"));
	assert.ok(!/Refresh it before installing/.test(held.text), "refreshing brings no Install button");
	assert.match(held.text, /changes the picture of the whole screen/);
	const other = await saved(named("Audio Loader"));
	assert.match(other.text, /Refresh it before installing/);
});

/* What the check of a package answers. */
const checked = (known, extra) => ({
	catalog_assess: () => ({
		id: "first",
		format: "decky",
		read_only: true,
		version: "1",
		hash: known.hash.padEnd(64, "0"),
		assessment: {
			not_executed: true,
			verified_sha256: true,
			root_required: false,
			has_frontend: true,
			flags: [],
			native_binaries: [],
			...extra,
		},
	}),
});

/* The importer's own list of flags that ask for nothing. This page may not refuse what the importer lets in. */
const flagsFile = path.join(ROOT, "decky_runtime/compat/decky_flags.py");
const HARMLESS = ["debug", "_debug", "_root", "global-dfl"];

t("a package whose helper changes Steam's pages by itself is not offered, whatever its name", async () => {
	const known = { name: "Example", hash: "123456789abc" };
	const { c } = await show(known, {}, checked(known, { steam_door: true }));
	await c.look();
	assert.ok(!c.has("Install"));
	assert.match(c.text(), /Its helper seems to change Steam's pages, and Framey cannot ask you about that yet/);
	for (const name of ["CSS Loader", "VARTA"]) {
		const listed = await show(named(name));
		assert.ok(!listed.c.has("Install"), name);
		assert.match(listed.text, /Framey cannot ask you about that yet/, name);
	}
});

t("once Framey asks about Steam's windows, those are offered, and nothing says that it cannot ask", async () => {
	const known = { name: "Example", hash: "123456789abc" };
	const { c } = await show(known, {}, checked(known, { steam_door: true }), HELD, {}, true);
	await c.look();
	assert.ok(c.has("Install"));
	assert.ok(!/cannot ask/.test(c.text()));
	for (const name of ["CSS Loader", "VARTA"]) {
		const listed = await show(named(name), {}, {}, HELD, {}, true);
		assert.ok(listed.c.has("Install"), name);
		assert.ok(!/cannot ask/.test(await everything(listed.c)), name);
	}
});

/* Read in the code of each: who is told of the person's games or account, and whatever else Framey does not change. */
const FACTS = new Function(source + "\nreturn FRAMEY_DECKY_FACTS;")();
t("a plugin that tells somebody about a person's games says so on its card and in its details, before the install", async () => {
	assert.ok(FACTS.size >= 18);
	for (const [hash, facts] of FACTS) {
		const known = table.find(each => each.hash === hash);
		assert.ok(known, hash + " is in the table");
		const { c, text } = await show(known);
		/* What keeps a plugin out has the card to itself, for nobody can install it. */
		const held = Object.hasOwn(HELD, known.name.toLowerCase());
		assert.equal(text.includes(facts[0]), !held, known.name + ": its page");
		if (held) assert.ok(text.includes(HELD[known.name.toLowerCase()]), known.name);
		const all = await everything(c);
		for (const fact of facts) {
			assert.ok(all.includes(fact), known.name + ": its details");
			assert.ok(fact.length <= 100, known.name + ": " + fact.length);
			assert.ok(!/[.;]$|spies|steal|secretly/i.test(fact), known.name);
		}
	}
	const { text } = await show(named("Deck Progress Tracker"));
	assert.match(text, /It sends the names of your games to howlongtobeat\.com/);
	const other = await show({ ...named("Deck Progress Tracker"), hash: "123456789abc" });
	assert.ok(!/howlongtobeat/.test(other.text), "another package was not read");
});

t("what limits a plugin stays on its card beside such a line, and so does how Framey knows", async () => {
	const { text } = await show(named("SuggestMe"));
	for (const part of [/protondb\.com/, /Is not told yet when a game starts or ends/, /Nobody has tried it in the headset yet/])
		assert.match(text, part);
});

t("VARTA's card says what it sends and that Framey brings its updates", () => {
	const facts = FACTS.get("7c01464c55d8").join(" ");
	for (const part of [/its maker how you use it/, /error reports/, /Framey brings its updates/, /Steam's store/])
		assert.match(facts, part);
	/* Its maker's server gives out whole lists and hears of no game. The only way to report one is a button in Steam's
	 * store, which does not show here, and a plugin gets a made-up account number: see docs/decky.md. */
	assert.match(facts, /It asks prystanok\.com\.ua about games you look at/);
	assert.ok(!/maker's server|account number/.test(facts), facts);
});

/* Epic/store.sh asks the second one at each install and by the button "Update UMU Id". */
t("Junk-Store's card names both places that hear of a person's games", () => {
	assert.match(FACTS.get("f7ad2a0103c8")[0], /gamesdb\.gog\.com and umu\.openwinecomponents\.org/);
});

t("Decky Translator's card names everybody who may get pictures of the screen", () => {
	assert.match(FACTS.get("3def99993c41")[0], /pictures of it to Google or ocr\.space/);
});

/* Both are started by a game's launch options. Left there after the files are gone, the game does not start, and Steam's
 * check of its files changes nothing about that. */
t("for a PC game that no longer starts, the card names both things that help", () => {
	for (const name of ["Decky-Framegen", "LetMeReShade"])
		assert.match(named(name).own.join(" "), /empty its launch options and let Steam check its files/, name);
});

t("a flag that asks for nothing is no refusal, any other one is", async () => {
	const known = { name: "Example", hash: "123456789abc" };
	const fine = await show(known, {}, checked(known, { flags: HARMLESS }));
	await fine.c.look();
	assert.ok(fine.c.has("Install"));
	const other = await show(known, {}, checked(known, { flags: ["debug", "example_flag"] }));
	await other.c.look();
	assert.ok(!other.c.has("Install"));
	assert.match(other.c.text(), /package check still refuses it/);
});

t("this page and the importer know the same harmless flags", () => {
	const page = /FRAMEY_DECKY_HARMLESS = (\[[^\]]*\])/.exec(source);
	assert.ok(page, "the page's list");
	assert.deepEqual(JSON.parse(page[1]).sort(), [...HARMLESS].sort());
	/* The importer's list arrives when round1/decky-easy is joined; until then there is nothing to compare with. */
	if (!fs.existsSync(flagsFile)) return;
	const [, listed] = /HARMLESS = frozenset\(\(([^)]*)\)\)/.exec(fs.readFileSync(flagsFile, "utf8"));
	assert.deepEqual([...listed.matchAll(/"([^"]+)"/g)].map(found => found[1]).sort(), [...HARMLESS].sort());
});

/* The owner's helper asked for this when unmarked scripts were allowed to run. The card says the larger thing. */
t("before an install the details say that the plugin runs scripts of its own", async () => {
	const known = { name: "Example", hash: "123456789abc" };
	const page = async (scripts, more = {}) => {
		const { c } = await show(known, {}, checked(known, { ...(scripts !== undefined && { own_scripts: scripts }), ...more }));
		await c.look();
		assert.match(c.text(), /It can do anything you can do on this headset\./);
		return everything(c);
	};
	assert.match(await page(2), /It can run 2 scripts of its own, never as administrator\./);
	assert.match(await page(1), /It can run 1 script of its own, never as administrator\./);
	assert.ok(!/scripts? of its own/.test(await page(0)));
	assert.match(await page(2, { root_required: true }), /scripts of its own, as administrator only while its switch for that is on\./);
	/* An answer without the number, or no check at all: say what may be, not nothing. */
	const unsure = /It may run scripts of its own, never as administrator\./;
	assert.match(await page(undefined), unsure);
	assert.match(await page("2 <b>"), unsure);
	const { c } = await show(known);
	assert.match(await everything(c), unsure);
});

t("a compatibility check says how large a big package is before it downloads it, and can be stopped", async () => {
	const known = { name: "Example", hash: "123456789abc" };
	const says = "The download is 75 MB, and this headset has 9.0 GB free. It is deleted after the check.";
	const asked = [];
	let answer;
	const { c } = await show(
		known,
		{},
		{
			catalog_job: () => ({ job: { job: 3 } }),
			catalog_cancel: arg => {
				asked.push("stop");
				assert.deepEqual({ ...arg }, { job: 3, action: "check" });
				answer({ error: "The check was stopped. Nothing was kept.", code: "cancelled" });
				return { ok: true, job: 3 };
			},
			catalog_assess: arg => {
				asked.push(arg.large === true ? "large" : "check");
				if (arg.large !== true) return { error: says, code: "large_download" };
				return new Promise(resolve => (answer = resolve));
			},
		},
	);
	await c.look();
	assert.ok(c.text().includes(says));
	assert.ok(!/Inspection failed|did not finish/.test(c.text()), "a question is no failure");
	assert.ok(!c.has("Stop the check"), "nothing is running");

	await c.click("Download and check");
	assert.deepEqual(asked, ["check", "large"]);
	await c.click("Stop the check");
	assert.equal(asked[2], "stop");
	assert.match(c.text(), /The check was stopped\. Nothing was kept\./);
	assert.ok(!/Inspection failed|did not finish/.test(c.text()), "a stop is no failure");

	await c.click("Download and check");
	answer(checked(known, {}).catalog_assess());
	await new Promise(resolve => setTimeout(resolve, 20));
	assert.ok(!c.has("Stop the check"), "it is over");
	assert.ok(!c.text().includes(says));
});

t("before a version is put in again the page says how large it is and where it is kept", async () => {
	const known = { name: "Example", hash: "123456789abc" };
	const page = async download => {
		const asked = [];
		const { c } = await show(known, {}, {
			catalog_details: arg => {
				asked.push(arg.measure);
				const hash = known.hash.padEnd(64, "0");
				const reply = {
					entry: entry("first", {
						name: known.name,
						format: "decky",
						read_only: true,
						hash,
						versions: [{ name: "1", identity: "version-one", hash }],
						installed: true,
						catalog_managed: true,
						installed_version: "1",
					}),
					origin: "downloaded",
				};
				if (!arg.measure) return reply;
				return download === "broken" ? { error: "offline", code: "network" } : { ...reply, download };
			},
		});
		assert.deepEqual(asked, [undefined], "opening the details measures nothing");
		await c.click("All details");
		await c.click("Install again");
		assert.deepEqual(asked, [undefined, "version-one"]);
		assert.ok(c.has("Install again"), "the question is still there");
		return c.text();
	};
	const kept = / · 9\.0 GB free · Decky/;
	const large = await page({ bytes: 75100000, free: 9e9 });
	assert.match(large, /75 MB · /);
	assert.match(large, kept);
	assert.match(await page({ bytes: 26000, free: 9e9 }), /Less than 1 MB · /);
	assert.match(await page({ bytes: 100000001, free: 9e9 }), /Over 100 MB, too large/);
	const unknown = await page({ bytes: null, free: 9e9 });
	assert.match(unknown, /Size not known · /);
	assert.match(unknown, kept);
	for (const wrong of ["broken", undefined, { bytes: "75 <b>", free: -1 }])
		assert.match(await page(wrong), /Size not known · Decky/);
});

t("once a version has been checked, the check decides and not the store's tag, on the list too", async () => {
	const known = { name: "Example", hash: "123456789abc" };
	const { c, row, text } = await show(known, { tags: ["root"] }, checked(known, {}));
	assert.ok(!/Not yet/.test(row));
	assert.match(text, /administrator rights/);
	await c.look();
	assert.ok(!/administrator rights/.test(c.text()));
	const real = await show(known, {}, checked(known, { root_required: true, flags: ["root"] }));
	assert.ok(!/administrator rights/.test(real.text));
	await real.c.look();
	assert.match(real.c.text(), /administrator rights/);
});

t("a plugin that will probably not work can be installed, but not as the main button", async () => {
	const { c } = await show(named("ProtonDB Badges"));
	assert.ok(c.has("Install"));
	assert.equal(c.filled(), 0);
	await c.click("Install");
	assert.equal(c.sent("catalog_import").length, 1);
	const good = await show(named("Volume Mixer"));
	assert.equal(good.c.filled(), 1);
});

run(tests);
