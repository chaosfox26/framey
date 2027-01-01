"use strict";
/* Adding a plugin from a ZIP on the headset: Framey's own file picker, the look inside, and the one press. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { open, settle } = require("./home-fixture");

const LISTED = {
	root: "downloads",
	path: "",
	parent: null,
	truncated: false,
	roots: [{ id: "downloads", label: "Downloads" }],
	entries: [
		/* The made-up browser has no sizes, so the picker shows one line per page: the file comes first. */
		{ name: "rain.zip", type: "file", size: 900 },
		{ name: "older", type: "dir" },
	],
};
const SEEN = {
	format: "framey",
	id: "rain",
	name: "Rain Window",
	version: "2.0.0",
	maker: "example-maker",
	page: true,
	program: true,
	downloads: 0,
	installed: "",
	older: false,
	compat: { state: "ok" },
	platform: ["linux-aarch64"],
	api: 1,
	eligible: true,
	code: "",
	reason: "",
	identity: "a".repeat(64),
};
const PICKER = ["fy-ui.js", "fy-picker.js"];
const store = (t, answers, options) =>
	open(t, { file_places: LISTED, file_look: SEEN, ...answers }, { more: PICKER, ...options });
const picker = env => env.document.querySelector('[role="dialog"]');
const choose = async (env, name = "rain.zip") => {
	const file = [...picker(env).querySelectorAll('[role="option"]')].find(e => e.textContent.startsWith(name));
	assert.ok(file, name + " in: " + picker(env).textContent);
	file.click();
	await settle();
};
const toLook = async (t, answers, options) => {
	const env = await store(t, answers, options);
	await env.press("Store");
	await env.press("File or link");
	await env.press(/^From a file/);
	await choose(env);
	return env;
};
const sent = (env, method) => env.calls.filter(x => x.method === method).map(x => x.arg);

test("nothing is looked at until the button is pressed, and the picker is Framey's own", async t => {
	const env = await store(t);
	await env.press("Store");
	assert.equal(sent(env, "file_places").length, 0);
	await env.press("File or link");
	await env.press(/^From a file/);
	assert.match(picker(env).textContent, /Choose a plugin's ZIP/);
	assert.match(picker(env).textContent, /rain\.zip/);
	assert.match(picker(env).textContent, /Downloads/, "the folder's name, not Framey's word for it");
	assert.equal(sent(env, "files_list").length, 0, "not the list that plugins use");
	assert.equal(sent(env, "file_look").length, 0);
});

test("one press on the file shows what is inside, and nothing is installed yet", async t => {
	const env = await toLook(t);
	assert.equal(picker(env), null);
	assert.deepEqual(sent(env, "file_look"), [{ place: "downloads", path: "rain.zip" }]);
	for (const words of [/Rain Window/, /Version 2\.0\.0/, /example-maker/, /a page and a program/, /It says it is by "example-maker"\. Nobody has checked that/])
		assert.match(env.said(), words);
	assert.ok(env.find("Install"));
	assert.equal(sent(env, "file_install").length, 0);
});

test("Install sends exactly what was shown", async t => {
	const env = await toLook(t, { file_install: null });
	await env.press("Install");
	assert.match(env.said(), /Installing/);
	assert.deepEqual(sent(env, "file_install"), [
		{ place: "downloads", path: "rain.zip", identity: SEEN.identity, confirm: true },
	]);
	assert.match(env.window.localStorage.getItem("fyHome"), /"added":"rain"/);
});

test("a maker who is not named is said to be unknown", async t => {
	const env = await toLook(t, { file_look: { ...SEEN, maker: "", version: "" } });
	assert.match(env.said(), /No version/);
	assert.match(env.said(), /does not say who made it/);
});

test("replacing a plugin says which version is there, also when the file is older", async t => {
	const env = await toLook(t, { file_look: { ...SEEN, installed: "1.0.0" } });
	assert.match(env.said(), /You have 1\.0\.0/);
	assert.ok(env.find("Update"));
	const older = await toLook(t, { file_look: { ...SEEN, installed: "3.0.0", older: true } });
	assert.match(older.said(), /Older than your 3\.0\.0/);
	assert.ok(older.find("Install older"));
});

test("a plugin that cannot go in says why, and offers another file instead of Install", async t => {
	for (const [code, reason, button] of [
		["protected", "It needs administrator rights.", "Another file"],
		["frozen", "This plugin is set to stay on its version.", "Manage"],
		["aside", "Restart Framey to bring it back.", "Another file"],
	]) {
		const env = await toLook(t, { file_look: { ...SEEN, eligible: false, code, reason, installed: "1.0.0" } });
		assert.ok(env.said().includes(reason), env.said());
		assert.equal(env.find("Install") || env.find("Update"), undefined);
		assert.ok(env.find(button));
		assert.equal(!!env.find("Manage"), button === "Manage");
	}
});

test("one made for a newer Framey leads to updating Framey", async t => {
	const compat = { state: "incompatible", reasons: ["needs Framey 9.0.0"] };
	const env = await toLook(t, { file_look: { ...SEEN, compat, eligible: false, code: "incompatible", reason: "x" } });
	assert.match(env.said(), /Made for Framey 9\.0\.0 or newer/);
	assert.ok(env.find("Update Framey"));
});

const DECKY = {
	format: "decky",
	id: "decky-desk-lamp",
	name: "Desk Lamp",
	version: "4.5.6",
	maker: "Example Maker",
	page: true,
	program: true,
	eligible: true,
	code: "",
	reason: "",
	installed: "",
	older: false,
	listed: "",
	administrator: "",
	rights_here: false,
	note: "",
	lacks: [],
	programs: { needs: [], words: [] },
	identity: "sha256:" + "d".repeat(64),
};
/* Decky support as Framey gets it: a text that makes the provider. expected is what its list of plugins answers. */
const toDecky = async (t, answers, expected) => {
	const source = "() => ({ abi: 1, attach() {}, expected: seen => window.expectedOfDecky(seen) })";
	const frontend = expected ? { abi: 1, generation: 1, version: "1.0.0", source } : { error: "Not there", code: "x" };
	const env = await store(t, { decky_runtime_frontend: frontend, ...answers }, { more: [...PICKER, "fy-optional.js"] });
	env.window.expectedOfDecky = expected;
	await env.press("Store");
	await env.press("File or link");
	await env.press(/^From a file/);
	await choose(env);
	return env;
};

test("a Decky package says what it is, who made it and that nobody looked at it, and one press installs it", async t => {
	const env = await toDecky(t, { file_look: DECKY, file_install: null }, () => null);
	for (const words of [
		/Desk Lamp/,
		/Decky plugin/,
		/Version 4\.5\.6/,
		/It can do anything you can do on this headset/,
		/It says it is by "Example Maker"\. Nobody has checked that/,
		/Not checked on Frame/,
		/Nobody has looked at this package for Framey/,
	])
		assert.match(env.said(), words);
	assert.doesNotMatch(env.said(), /administrator/);
	assert.equal(sent(env, "file_install").length, 0);
	await env.press("Install");
	assert.deepEqual(sent(env, "file_install"), [
		{ place: "downloads", path: "rain.zip", identity: DECKY.identity, confirm: true, programs: [] },
	]);
});

test("what of a Decky package will not work here comes from the same list as in its Store", async t => {
	const asked = [];
	const seen = { ...DECKY, lacks: ["7", "5"], listed: "name" };
	const env = await toDecky(t, { file_look: seen }, given => {
		asked.push(given);
		return { tone: "ask", label: "Some features may not work", lines: ["Changes Steam's own pages"] };
	});
	assert.deepEqual(JSON.parse(JSON.stringify(asked)), [{ hash: DECKY.identity, name: "Desk Lamp", lacks: ["7", "5"] }]);
	assert.match(env.said(), /Some features may not work/);
	assert.match(env.said(), /Changes Steam's own pages/);
	assert.match(env.said(), /The Decky Store has this plugin, but not this package/);
	const same = await toDecky(t, { file_look: { ...DECKY, listed: "same" } }, () => null);
	assert.match(same.said(), /The same package as in the Decky Store/);
	assert.doesNotMatch(same.said(), /Nobody has looked at this package/);
});

test("administrator rights are named before the install, with where the switch is or why there is none", async t => {
	const here = await toDecky(t, { file_look: { ...DECKY, administrator: "backend", rights_here: true } }, () => null);
	assert.match(here.said(), /It has a switch for administrator rights on its card, off at first/);
	assert.ok(here.box().querySelector(".fyh-warn, .fyh-ask"));
	const elsewhere = await toDecky(t, { file_look: { ...DECKY, administrator: "backend" } }, () => null);
	assert.match(elsewhere.said(), /only to the newest version in the Decky Store/);
	assert.ok(elsewhere.find("Install"), "it can go in without them");
});

test("rights that are on already are said to stay on, or to end", async t => {
	const now = { ...DECKY, installed: "4.0.0", administrator: "backend", rights_on: true };
	const stays = await toDecky(t, { file_look: { ...now, rights_here: true } }, () => null);
	assert.match(stays.said(), /Its administrator rights are on, and they stay on/);
	assert.doesNotMatch(stays.said(), /off at first/);
	const ends = await toDecky(t, { file_look: now }, () => null);
	assert.match(ends.said(), /It loses its administrator rights/);
	assert.match(ends.said(), /only to the newest version in the Decky Store/);
});

test("another maker's Decky plugin of the same name replaces, and is not called an update", async t => {
	const seen = { ...DECKY, installed: "4.0.0", replaces: "Desk Lamp by Old Maker" };
	const env = await toDecky(t, { file_look: seen }, () => null);
	assert.match(env.said(), /It replaces "Desk Lamp by Old Maker" and gets its settings/);
	assert.ok(env.find("Replace"));
	assert.equal(env.find("Update"), undefined);
});

test("a package that was only read says so, whatever is expected of it", () => {
	const { readFileSync } = require("node:fs");
	const read = name => readFileSync(require("node:path").join(__dirname, "../../decky_runtime/frontend", name), "utf8");
	const all = "const FRAMEY_DECKY_HELD = {};" + read("known.js") + read("expect.js");
	const { file, known, facts } = new Function(all + "return { file: frameyDeckyFile, known: FRAMEY_DECKY_KNOWN, facts: FRAMEY_DECKY_FACTS };")();
	/* Whom it tells about a person's games is said here as on the Store's card, first, because a small window drops what stands last. */
	assert.ok(facts.size > 10);
	for (const [hash, [first, ...more]] of facts) {
		const said = file({ hash, name: "Desk Lamp", lacks: [] });
		if (said) assert.deepEqual([said.lines[0], more.every(each => said.lines.includes(each))], [first, true], hash);
	}
	for (const hash of known.keys()) {
		const said = file({ hash, name: "Desk Lamp", lacks: [] });
		assert.match(said.lines.at(-1), /^(Judged by reading it\. Nobody has run it here|(It started in our test room\. )?Nobody has tried it in the headset yet)$/, said.label);
	}
});

test("programs that Decky's plugin fetches are named first, and the yes counts for exactly those", async t => {
	const programs = { needs: [{ name: "lamp", host: "example.com", bytes: 10, sha256: "a".repeat(64) }], words: ["It needs lamp from example.com."] };
	const env = await toDecky(t, { file_look: { ...DECKY, programs }, file_install: null }, () => null);
	assert.equal(env.find("Install"), undefined);
	await env.press("Next");
	assert.match(env.said(), /It needs lamp from example\.com/);
	assert.equal(sent(env, "file_install").length, 0);
	await env.press("Fetch it too");
	assert.deepEqual(sent(env, "file_install")[0].programs, ["a".repeat(64)]);
});

test("a Decky package over the installed one is an update, and an older one says so", async t => {
	const update = await toDecky(t, { file_look: { ...DECKY, installed: "4.0.0" } }, () => null);
	assert.match(update.said(), /You have 4\.0\.0/);
	assert.ok(update.find("Update"));
	const older = await toDecky(t, { file_look: { ...DECKY, installed: "5.0.0", older: true } }, () => null);
	assert.match(older.said(), /Older than your 5\.0\.0/);
	assert.ok(older.find("Install older"));
});

const OFF = { ...DECKY, eligible: false, code: "decky_off", reason: "This is a Decky plugin, and Decky support is off. Turn it on to add this one." };

test("Decky support that was never there comes by itself, and then the look goes on", async t => {
	let on = false;
	const answers = {
		file_look: () => (on ? DECKY : { ...OFF, starts: true }),
		decky_runtime_enable: () => ((on = true), { enabled: true, generation: 1 }),
	};
	const env = await toDecky(t, answers, () => null);
	assert.deepEqual(sent(env, "decky_runtime_enable"), [{ enabled: true }]);
	assert.ok(env.find("Install"));
});

test("Decky support that somebody turned off waits for a press", async t => {
	let on = false;
	const answers = {
		file_look: () => (on ? DECKY : { ...OFF, starts: false }),
		decky_runtime_enable: () => ((on = true), { enabled: true, generation: 1 }),
	};
	const env = await toDecky(t, answers, () => null);
	assert.equal(sent(env, "decky_runtime_enable").length, 0);
	assert.match(env.said(), /Decky support is off/);
	await env.press("Turn on");
	assert.ok(env.find("Install"));
});

test("Decky support that does not start says why, once, and can be tried again", async t => {
	const answers = { file_look: { ...OFF, starts: true }, decky_runtime_enable: { error: "The headset is offline.", code: "x" } };
	const env = await toDecky(t, answers, () => null);
	assert.equal(sent(env, "decky_runtime_enable").length, 1);
	assert.match(env.said(), /The headset is offline/);
	await env.press("Turn on");
	assert.equal(sent(env, "decky_runtime_enable").length, 2);
});

test("a Decky package that cannot run here says why and offers another file", async t => {
	const seen = { ...DECKY, page: false, eligible: false, code: "not_built", reason: "This is only the source of a Decky plugin." };
	const env = await toDecky(t, { file_look: seen }, () => null);
	assert.match(env.said(), /only the source of a Decky plugin/);
	assert.doesNotMatch(env.said(), /It has|Another plugin can use it/);
	assert.equal(env.find("Install"), undefined);
	assert.ok(env.find("Another file"));
	const old = await toDecky(t, { file_look: { ...seen, code: "decky_old", reason: "Your Decky support is older." } }, () => null);
	assert.ok(old.find("Manage"));
});

test("without the list of what works, a Decky package still says that nobody checked it", async t => {
	const env = await toDecky(t, { file_look: DECKY });
	assert.match(env.said(), /Not checked on Frame/);
	assert.ok(env.find("Install"));
});

test("a file that is no plugin is told in one sentence, and another can be chosen", async t => {
	const env = await toLook(t, { file_look: { error: "There is no Framey plugin in this file.", code: "not_a_plugin" } });
	assert.match(env.said(), /rain\.zip/);
	assert.match(env.said(), /There is no Framey plugin in this file\./);
	await env.press("Another file");
	assert.ok(picker(env));
});

test("a file that changed is looked at again, not installed again", async t => {
	const env = await toLook(t, { file_install: { error: "The file is not the one you just looked at.", code: "changed" } });
	await env.press("Install");
	assert.match(env.said(), /not the one you just looked at/);
	await env.press("Try again");
	assert.equal(sent(env, "file_look").length, 2);
	assert.equal(sent(env, "file_install").length, 1);
});

test("a failed install says so and can be tried again", async t => {
	const env = await toLook(t, { file_install: { error: "The headset is full.", code: "storage_full" } });
	await env.press("Install");
	assert.match(env.said(), /The headset is full/);
	await env.press("Try again");
	assert.equal(sent(env, "file_install").length, 2);
});

test("a folder that cannot be read says so in the picker, with a way to try again", async t => {
	const env = await store(t, { file_places: { error: "There is no Downloads folder.", code: "no_place" } });
	await env.press("Store");
	await env.press("File or link");
	await env.press(/^From a file/);
	assert.match(picker(env).textContent, /There is no Downloads folder/);
	assert.doesNotMatch(picker(env).textContent, /loader\.json/);
});

test("Cancel in the picker leads back to the choice", async t => {
	const env = await store(t);
	await env.press("Store");
	await env.press("File or link");
	await env.press(/^From a file/);
	[...picker(env).querySelectorAll('[role="button"]')].find(e => e.textContent === "Cancel").click();
	await settle();
	assert.equal(picker(env), null);
	assert.ok(env.find(/^From a file/));
	await env.press("Back");
	assert.ok(env.find("Search"));
});

test("without the page the button is not there and the Store works", async t => {
	for (const without of ["fy-home-file.js"]) {
		const env = await store(t, {}, { without: [without] });
		await env.press("Store");
		assert.equal(env.find("File or link"), undefined, without);
		assert.ok(env.find("Search"));
	}
});

test("plugins keep their own picker and their own folders", async t => {
	const env = await store(t, { files_list: { ...LISTED, root: "data", roots: ["data"] } });
	const api = env.window.__bindFramey("guest", "fixture-token-guest", { name: "Guest" }).register({ render() {} });
	api.pickFile({ exts: ["zip"] });
	await settle();
	assert.equal(sent(env, "file_places").length, 0);
	assert.equal(sent(env, "files_list").length > 0, true);
});

test("without the picker a link still works", async t => {
	const env = await store(t, {}, { without: ["fy-picker.js"] });
	await env.press("Store");
	await env.press("File or link");
	assert.equal(env.find(/^From a file/), undefined);
	assert.ok(env.find(/^From a link/));
});

const LINK = "https://example.com/rain.zip";
const toLink = async (t, answers, clipboard) => {
	const env = await store(t, { link_look: SEEN, ...answers });
	if (clipboard) {
		const { read, state } = clipboard;
		Object.defineProperty(env.window.navigator, "clipboard", { value: { readText: read }, configurable: true });
		Object.defineProperty(env.window.navigator, "permissions", {
			value: { query: async () => ({ state }) },
			configurable: true,
		});
	}
	await env.press("Store");
	await env.press("File or link");
	await env.press(/^From a link/);
	env.field = env.box().querySelector("input");
	return env;
};
const look = async (env, link = LINK) => {
	env.field.value = link;
	await env.press("Look inside");
};

test("a link gives the same look inside, says where it is from, and installs what was shown", async t => {
	const env = await toLink(t, { file_install: null });
	await look(env, "  " + LINK + " ");
	assert.deepEqual(sent(env, "link_look"), [{ link: LINK }]);
	assert.match(env.said(), /^example\.com/m);
	assert.match(env.said(), /It says it is by "example-maker"\. Nobody has checked that/);
	assert.equal(sent(env, "file_install").length, 0);
	await env.press("Install");
	assert.deepEqual(sent(env, "file_install"), [{ link: LINK, identity: SEEN.identity, confirm: true }]);
});

test("a link that does not work says why and keeps what was typed", async t => {
	const env = await toLink(t, { link_look: { error: "There is nothing at that address.", code: "link_failed" } });
	await look(env);
	assert.match(env.said(), /There is nothing at that address/);
	assert.equal(env.box().querySelector("input").value, LINK);
	await env.press("Back");
	assert.ok(env.find(/^From a link/));
});

test("an empty field asks for a link and sends nothing", async t => {
	const env = await toLink(t);
	await look(env, " ");
	assert.equal(sent(env, "link_look").length, 0);
	assert.match(env.said(), /Type or paste the link/);
});

test("a link in the clipboard is offered when Framey may already read it", async t => {
	const env = await toLink(t, {}, { state: "granted", read: async () => LINK + "\n" });
	assert.equal(env.field.value, LINK);
	assert.match(env.said(), /from your clipboard/);
	assert.equal(sent(env, "link_look").length, 0, "it is offered, not followed");
});

test("the clipboard is left alone when that needs a permission, fails, or holds something else", async t => {
	let reads = 0;
	const read = async () => (reads++, LINK);
	for (const state of ["prompt", "denied"]) assert.equal((await toLink(t, {}, { state, read })).field.value, "");
	assert.equal(reads, 0);
	const secret = await toLink(t, {}, { state: "granted", read: async () => "made-up secret words" });
	assert.equal(secret.field.value, "");
	assert.doesNotMatch(secret.said(), /secret/);
	const fails = await toLink(t, {}, { state: "granted", read: () => Promise.reject(new Error("no")) });
	assert.equal(fails.field.value, "");
});

test("a clipboard that answers late does not replace what was typed", async t => {
	let give;
	const env = await toLink(t, {}, { state: "granted", read: () => new Promise(done => (give = done)) });
	env.field.value = "https://example.com/mine.zip";
	give(LINK);
	await settle();
	assert.equal(env.field.value, "https://example.com/mine.zip");
});

test("the words before the install say that the maker is only a claim", async t => {
	const env = await toLook(t, { file_look: { ...SEEN, maker: 'Framey". Checked by "Framey' } });
	assert.match(env.said(), /It says it is by "Framey\. Checked by Framey"\. Nobody has checked that\./);
	const nobody = await toLook(t, { file_look: { ...SEEN, maker: "" } });
	assert.match(nobody.said(), /It does not say who made it\./);
});

test("an add-on without a page or program of its own can be installed, and that is said", async t => {
	const env = await toLook(t, { file_look: { ...SEEN, page: false, program: false } });
	assert.match(env.said(), /It has no page of its own\. Another plugin can use it\./);
	assert.ok(env.find("Install"));
});

test("another plugin with the same id replaces, and is not called an update", async t => {
	const other = { ...SEEN, name: "Steam Helper", installed: "1.0.0", replaces: "Rain Window" };
	const env = await toLook(t, { file_look: other });
	assert.match(env.said(), /It replaces "Rain Window" and gets its settings\./);
	assert.equal(env.find("Update"), undefined);
	assert.ok(env.find("Replace"));
	const older = await toLook(t, { file_look: { ...other, older: true } });
	assert.ok(older.find("Replace"));
});

test("only a project page or a release names its owner on GitHub", async t => {
	for (const [link, title] of [
		["https://github.com/good/lamp", "github.com/good"],
		["https://github.com/good/lamp.git", "github.com/good"],
		["https://github.com/good/lamp/releases/download/v1/x.zip", "github.com/good"],
		["https://github.com/good/lamp/files/123/x.zip", "github.com"],
		["https://github.com/good/lamp/archive/" + "a".repeat(40) + ".zip", "github.com"],
		["https://github.com/good/lamp/tree/" + "a".repeat(40), "github.com"],
		["https://github.com//evil/lamp", "github.com"],
	]) {
		const env = await toLink(t);
		await look(env, link);
		assert.equal(env.box().querySelector(".fyh-title").textContent, title, link);
	}
});

test("a release with several packages asks which one, and the chosen address is the one that is installed", async t => {
	const at = name => "https://github.com/example-maker/lamp/releases/download/v1/" + name;
	const files = Array.from({ length: 6 }, (_, i) => ({ name: "lamp-" + i + ".zip", link: at("lamp-" + i + ".zip") }));
	const env = await toLink(t, {
		link_look: arg => (arg.link === at("lamp-5.zip") ? SEEN : { format: "choice", name: "lamp", files }),
		file_install: null,
	});
	await look(env, "https://github.com/example-maker/lamp");
	assert.match(env.said(), /several files\. Which one/);
	assert.match(env.said(), /lamp-0\.zip/);
	await env.press("Next page");
	await env.press(/^lamp-5\.zip/);
	await env.press("Install");
	assert.equal(sent(env, "file_install")[0].link, at("lamp-5.zip"));
});

test("a project page installs from the address that was really looked at", async t => {
	const real = "https://github.com/example-maker/lamp/releases/download/v1/lamp.zip";
	const env = await toLink(t, { link_look: { ...SEEN, link: real }, file_install: null });
	await look(env, "https://github.com/example-maker/lamp");
	await env.press("Install");
	assert.equal(sent(env, "file_install")[0].link, real);
});
