"use strict";
// What the Decky Store says about each plugin before anyone has run it: a judgement from reading, tied to one package.
const assert = require("assert");
const fs = require("node:fs");
const path = require("node:path");
const { ROOT } = require("./harness");
const { boot, entry, run } = require("./catalog-window-fixture.cjs");
const source = fs.readFileSync(path.join(ROOT, "decky_runtime/frontend/known.js"), "utf8");
const table = [...source.matchAll(/^([0-9a-f]{12}) ([0-9]+D?|ok|tried|later|[a-z]1?) ([^|\n]+?)(?: \| (.+))?$/gm)].map(
	([, hash, needs, name, own]) => ({ hash, needs, name, own: own ? own.split(" | ") : [] }),
);
const tests = [];
const t = (name, check) => tests.push([name, check]);
const named = name => table.find(each => each.name === name);
/* Refused by name, in every version. The importer owns this list and puts it before store.js in the bundle. */
const HELD = {
	muradeck: "It changes the picture of the whole screen. Nobody has tried that on this headset",
	"quick user switcher": "It closes Steam by force and changes its sign-in files. Nobody has tried that on this headset",
	autoflatpaks: "Framey does not run it for now. It needs another look first",
};
const MISSING = "no list at all";
const show = async (known, extra = {}, replies = {}, held = HELD, list = {}) => {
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
	assert.equal(table.filter(each => /^[a-z]1?$/.test(each.needs)).length, 11);
	for (const each of table)
		if (/^(later|tried)$/.test(each.needs)) assert.ok(each.own.length, each.name + " says why in its own words");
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
	await c.click("Read details");
	while (!c.has("Read: Compatibility")) await c.click("Next page");
	await c.click("Read: Compatibility");
	for (const why of [/package check/, /May use controls Framey does not have/, /about your games/, /Steam's own pages/])
		assert.match(c.text(), why);
});

t("the 21 that opened in the trial of 28 December say just that, and never that they work", async () => {
	const tried = table.filter(each => each.needs === "tried");
	assert.equal(tried.length, 21);
	for (const each of tried) {
		assert.ok(!/\bworks (here|on)\b|tested/i.test(each.own.join(" ")), each.name);
		const { c, row, text } = await show(each);
		assert.match(row, /Opened once/, each.name);
		assert.match(text, /Opened in our test room/, each.name);
		assert.ok(text.includes(each.own[0]), each.name + " says what was missing");
		assert.match(text, /Nobody has tried it in the headset yet/, each.name);
		assert.ok(!/Judged by reading|Works on\b|Should work/.test(text), each.name);
		assert.ok(c.has("Review experimental import"), each.name);
		assert.equal(c.filled(), 0, each.name + ": it is there, but not pushed");
	}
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
 * (tools/decky_run in the notes), the last two on 29 December. CSS Loader and Web Browser wait for a question (steam_door.py). */
const LET_IN = `ProtonDB Badges, Animation Changer, vibrantDeck, Storage Cleaner, Junk-Store, HLTB for Deck,
	IsThereAnyDeal for Deck, PlayCount, Volume Mixer, Discord Status, Volume Boost, MangoPeel, Reshadeck,
	Picture in Picture, MusicControl, Brightness Bar, RadiYo!, BT Wake Control, KDE Connect, Notebook, AutoSuspend,
	Decky Terminal, Music Control, Speed Test, Tailscale Control, Decky Proton Launch, Non-Steam Badges, Decky-Lookup,
	Deck Shelves, ScreenshotUploader, Simple Timer, Dimmer Deck, Crosshair, Deck Progress Tracker, Download All,
	Decky Notifications, Steam Status, SuggestMe, ScreenSaver, DeckySpy, Desktop Apps, Pause Games, DeckPass, MagicBlack,
	Mixer, Audio Output Switcher, Deckamine, WiFi Locker, TunnelDeck, Network Sentinel, Audio Loader, Battery Tracker,
	MuteOnSleep, EmuDecky, Bluetooth, Steamback, SteamGridDB, Free Loader, Launch Options, Decky Ludusavi, DeckSP,
	Virtual Surround Sound, Game Sync, PlayTime, CheatDeck, Deck Settings, TabMaster, Shotty, AlarMe,
	Quick Launch, Better Keyboard`.split(/,\s+/);

t("Import is left out for exactly the plugins that the importer does not let in", () => {
	const left = held => {
		const expected = new Function("FRAMEY_DECKY_HELD", source + "\nreturn frameyDeckyExpected;")(held);
		return table.filter(({ hash, name }) => expected(hash, name).refused).map(each => each.name);
	};
	const all = table.map(each => each.name);
	assert.deepEqual(left(HELD).sort(), all.filter(name => !LET_IN.includes(name)).sort());
	assert.equal(left(HELD).length, 50);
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
			assert.ok(!c.has("Review experimental import"));
			assert.equal(c.filled(), 0);
			/* What the check of the package finds must not bring the button back. */
			await c.click("Inspect compatibility");
			assert.ok(!c.has("Review experimental import"));
			assert.match(c.text(), what);
		}
		const alone = await show(known, {}, {}, MISSING);
		assert.ok(!alone.c.has("Review experimental import"), "without the importer's list");
		assert.match(alone.text, /package check still refuses it|Needs administrator rights/);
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
			assert.ok(!c.has("Review experimental import"), which);
			await c.click("Inspect compatibility");
			assert.ok(!c.has("Review experimental import"), which);
		}
	const read = await show(named("Volume Mixer"), {}, {}, null);
	assert.ok(read.c.has("Review experimental import"), "a package somebody has read needs no list");
	const nobody = await show({ hash: "123456789abc", name: "Example" }, {}, {}, {});
	assert.ok(nobody.c.has("Review experimental import"), "an empty list holds nobody back");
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

t("three that can be imported but cannot do their job yet say so and why, before Import is pressed", async () => {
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
		assert.ok(c.has("Review experimental import"), name);
		assert.equal(c.filled(), 0, name);
		await c.click("Review experimental import");
		assert.match(c.text(), name === "Audio Loader" ? /probably not work yet/ : /Nobody has tried it in the headset yet/, name);
		assert.match(c.text(), why, name);
	}
});

/* The service's words for every package that asks for administrator rights. */
const HELPER =
	"Requests administrator access through Decky; it needs a Steam Frame helper before it can be used here.";
/* Every page of "Read details", then back on the plugin's page. */
const everything = async c => {
	await c.click("Read details");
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
t("every note of Framey's own list is read whole before the import: on the plugin's page, under it, and in the question", async () => {
	assert.ok(Object.keys(REVIEWED).length >= 2);
	for (const [hash, { name, note }] of Object.entries(REVIEWED)) {
		const { c, text } = await show({ name, hash }, { tags: ["root"] });
		assert.ok(text.includes(note), name + ": its page");
		const lines = [...c.box.querySelectorAll(".fys-line")].map(line => line.textContent);
		assert.ok(lines[0].includes(note), name + ": the line that always stays");
		await c.click("Review experimental import");
		assert.ok(c.text().includes(note), name + ": the question");
		assert.ok((await everything(await show({ name, hash }).then(each => each.c))).includes(note), name + ": its details");
	}
});

t("whoever has the plugin reads the note on its page in the Store too, and another package has none", async () => {
	const [[hash, { name, note }]] = Object.entries(REVIEWED);
	const here = { installed: true, catalog_managed: true, installed_version: "1" };
	assert.ok((await show({ name, hash }, here)).text.includes(note));
	assert.ok(!(await show({ name, hash: "f" + hash.slice(1) }, here)).text.includes(note));
});

t("the packages this page calls fine without administrator rights are those of Framey's own list", () => {
	const here = table.filter(each => each.own.some(line => /runs it without them/.test(line)));
	assert.deepEqual(here.map(each => each.name).sort(), ["Better Keyboard", "Quick Launch", "TunnelDeck", "WiFi Locker"]);
	assert.ok(here.every(each => ["ok", "later", "tried"].includes(each.needs)));
	/* The list arrives when round1/decky-easy is joined; until then there is nothing to compare with. */
	if (!fs.existsSync(reviewedFile)) return;
	const listed = Object.keys(JSON.parse(fs.readFileSync(reviewedFile, "utf8")).packages);
	assert.deepEqual(here.map(each => each.hash).sort(), listed.map(hash => hash.slice(0, 12)).sort());
});

t("a package that Framey's own list lets in is offered although the store's tag says root", async () => {
	for (const [name, limit] of [
		["WiFi Locker", /can stay tied to one router\. If trying again does not help, forget the network in Steam's settings/],
		["TunnelDeck", /cannot install OpenVPN, even if its switch shows on/],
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
		assert.match(text, /Asks for administrator rights\. Framey runs it without them/, name);
		assert.ok(!/Nothing missing was found|tested/i.test(text), name);
		assert.equal(c.filled(), 1, name);
		await c.click("Inspect compatibility");
		assert.match(c.text(), /Should work/, name);
		const all = await everything(c);
		assert.ok(!/needs a Steam Frame helper|required by package metadata/.test(all), name);
		assert.match(all, /A made-up second finding/, "what else the check found stays");
		await c.click("Review experimental import");
		assert.match(c.text(), /Asks for administrator rights\. Framey runs it without them/, name);
	}
	const other = { name: "Example", hash: "123456789abc" };
	const { c } = await show(other, {}, checked(other, { root_required: true, flags: ["root"], reasons: [HELPER] }));
	await c.click("Inspect compatibility");
	assert.match(await everything(c), /needs a Steam Frame helper/, "true for every other package");
});

t("a plugin that needs a program the headset lacks is not said to contain one for PC chips", async () => {
	const { c, text } = await show(named("KDE Connect"));
	assert.match(text, /Needs a program this headset does not have/);
	assert.ok(!/PC chips/.test(text));
	assert.ok(c.has("Review experimental import"));
	assert.equal(c.filled(), 0);
	const other = await show(named("PowerTools"));
	assert.match(other.text, /Made for AMD processors/);
	assert.ok(!other.c.has("Review experimental import"));
});

t("an import that would certainly be refused is not offered, and the card says why", async () => {
	for (const name of ["Game Theme Music", "Decky Cloud Save", "Wine Cellar"]) {
		const { c, text } = await show(named(name));
		assert.ok(!c.has("Review experimental import"), name);
		assert.match(text, /package check still refuses it|administrator rights|made for PC chips/, name);
		assert.ok(c.has("Inspect compatibility"), "the check may stay");
		assert.equal(c.filled(), 0);
	}
	const rights = await show({ ...named("Volume Mixer"), hash: "123456789abc" }, { tags: ["root"] });
	assert.ok(!rights.c.has("Review experimental import"));
	assert.match(rights.text, /administrator rights/);
});

t("a saved list promises no import for a plugin that would be refused anyway", async () => {
	const saved = known => show(known, {}, {}, HELD, { origin: "cache", stale: true });
	const held = await saved(named("MuraDeck"));
	assert.ok(!/Refresh it before importing/.test(held.text), "refreshing brings no Import button");
	assert.match(held.text, /changes the picture of the whole screen/);
	const other = await saved(named("Audio Loader"));
	assert.match(other.text, /Refresh it before importing/);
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
	await c.click("Inspect compatibility");
	assert.ok(!c.has("Review experimental import"));
	assert.match(c.text(), /Its helper seems to change Steam's pages, and Framey cannot ask you about that yet/);
	const listed = await show(named("CSS Loader"));
	assert.ok(!listed.c.has("Review experimental import"));
	assert.match(listed.text, /Framey cannot ask you about that yet/);
});

t("a flag that asks for nothing is no refusal, any other one is", async () => {
	const known = { name: "Example", hash: "123456789abc" };
	const fine = await show(known, {}, checked(known, { flags: HARMLESS }));
	await fine.c.click("Inspect compatibility");
	assert.ok(fine.c.has("Review experimental import"));
	const other = await show(known, {}, checked(known, { flags: ["debug", "example_flag"] }));
	await other.c.click("Inspect compatibility");
	assert.ok(!other.c.has("Review experimental import"));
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

/* The page shown before an import: the owner's helper asked for this when unmarked scripts were allowed to run. */
t("before an import the page says that the plugin runs scripts of its own", async () => {
	const known = { name: "Example", hash: "123456789abc" };
	const page = async scripts => {
		const { c } = await show(known, {}, checked(known, scripts === undefined ? {} : { own_scripts: scripts }));
		await c.click("Inspect compatibility");
		await c.click("Review experimental import");
		return c.text();
	};
	assert.match(await page(2), /It can run 2 scripts of its own, never as administrator\./);
	assert.match(await page(1), /It can run 1 script of its own, never as administrator\./);
	assert.ok(!/scripts? of its own/.test(await page(0)));
	/* An answer without the number, or no check at all: say what may be, not nothing. */
	const unsure = /It may run scripts of its own, never as administrator\./;
	assert.match(await page(undefined), unsure);
	assert.match(await page("2 <b>"), unsure);
	const { c } = await show(known);
	await c.click("Review experimental import");
	assert.match(c.text(), unsure);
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
	await c.click("Inspect compatibility");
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

t("before an import the page says how large it is and where it is kept", async () => {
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
					}),
					origin: "downloaded",
				};
				if (!arg.measure) return reply;
				return download === "broken" ? { error: "offline", code: "network" } : { ...reply, download };
			},
		});
		assert.deepEqual(asked, [undefined], "opening the details measures nothing");
		await c.click("Review experimental import");
		assert.deepEqual(asked, [undefined, "version-one"]);
		assert.ok(c.has("Import experimental profile"), "the question is still there");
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
	const { c, row } = await show(known, { tags: ["root"] }, checked(known, {}));
	assert.match(row, /Not yet/);
	assert.ok(!c.has("Review experimental import"));
	await c.click("Inspect compatibility");
	assert.ok(c.has("Review experimental import"));
	assert.ok(!/administrator rights/.test(c.text()));
	await c.click("Back");
	assert.ok(!/Not yet/.test(c.find("Details: Example").textContent));
	const real = await show(known, {}, checked(known, { root_required: true, flags: ["root"] }));
	await real.c.click("Inspect compatibility");
	assert.match(real.c.text(), /administrator rights/);
	await real.c.click("Back");
	assert.match(real.c.find("Details: Example").textContent, /Not yet/);
});

t("a plugin that will probably not work can be imported, but not as the main button", async () => {
	const { c } = await show(named("ProtonDB Badges"));
	assert.ok(c.has("Review experimental import"));
	assert.equal(c.filled(), 0);
	await c.click("Review experimental import");
	assert.match(c.text(), /probably not work yet/);
	assert.equal(c.sent("catalog_import").length, 0);
	const good = await show(named("Volume Mixer"));
	assert.equal(good.c.filled(), 1);
	await good.c.click("Review experimental import");
	assert.match(good.c.text(), /should work, but nobody has run it/);
});

run(tests);
