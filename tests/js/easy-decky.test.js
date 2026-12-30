"use strict";
/* Decky's plugins as easy as ours: one row in the Store, no switch to find first, one press, and no words of the trade. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { open, settle } = require("./home-fixture");
const { boot, entry } = require("./catalog-window-fixture.cjs");

const TRADE = /experimental|\bprofile|\bimport|sha-?256/i;
const ours = count =>
	Array.from({ length: count }, (_, n) => ({
		id: "own" + n,
		name: "Own " + n,
		version: "1.0.0",
		eligible: true,
		compat: { state: "ok" },
	}));
const store = async (t, count) => {
	const env = await open(t, { catalog_list: { rows: ours(count), origin: "network" } });
	env.window.Framey.pages.decky_store = { render() {}, leave() {} };
	await env.press("Store");
	return env;
};
const names = env => [...env.box().querySelectorAll(".fyh-rows .fyh-name")].map(e => e.textContent);

test("Decky's plugins are the last row of the Store's first page, below ours", async t => {
	const env = await store(t, 9);
	assert.deepEqual(names(env), ["Own 0", "Own 1", "Own 2", "Decky plugins"]);
	const seen = names(env).slice(0, 3);
	for (let page = 1; page < 3; page++) {
		await env.press("Next page");
		seen.push(...names(env));
	}
	assert.deepEqual(seen, ours(9).map(each => each.name), "every plugin of ours once, on three pages");
	assert.ok(!env.find("Next page") || env.find("Next page").getAttribute("aria-disabled") === "true" || env.find("Next page").hidden);
	await env.press("Previous page");
	await env.press(/^Own 6/);
	await env.press("Back");
	assert.deepEqual(names(env), ["Own 3", "Own 4", "Own 5", "Own 6"], "back on the page it stands on");
});

test("the row is there while the Store of ours is empty, and nothing of Decky was asked for before it is pressed", async t => {
	const env = await store(t, 0);
	assert.deepEqual(names(env), ["Decky plugins"]);
	assert.match(env.said(), /The Store is empty right now/);
	const asked = env.calls.filter(call => /decky/.test(call.method + JSON.stringify(call.arg ?? "")));
	assert.deepEqual(asked.filter(call => call.method !== "decky_runtime_status"), []);
	const opened = [];
	env.window.Framey.open = where => opened.push(where);
	await env.press(/^Decky plugins/);
	assert.deepEqual(opened, ["#decky-store"]);
});

const OFF = { installed: false, enabled: false, requested_enabled: false, resting: false, error: null };
const ON = { ...OFF, installed: true, enabled: true, requested_enabled: true };
const HASH = "123456789abc".padEnd(64, "0");
const example = (more = {}) =>
	entry("first", {
		name: "Example",
		author: "Somebody",
		format: "decky",
		read_only: true,
		hash: HASH,
		versions: [{ name: "1", identity: "version-one", hash: HASH }],
		description: "A made-up plugin.",
		...more,
	});
const decky = async ({ status = ON, enable = () => ON, item = example(), ...replies } = {}) => {
	let now = status;
	const c = boot(true, {
		decky_runtime_status: () => now,
		decky_runtime_enable: async arg => {
			const reply = await enable(arg);
			if (reply.enabled) now = reply;
			return reply;
		},
		catalog_list: () => ({ rows: [item], total: 1, origin: "downloaded" }),
		catalog_details: () => ({ entry: item, origin: "downloaded" }),
		catalog_import: () => ({ ok: "first" }),
		...replies,
	});
	c.w.FY_RUNTIME.decky_compat = { profile: 1, import: true };
	await c.open();
	return c;
};

test("the first opening gets Decky support by itself, says so, and then shows the list", async () => {
	let done;
	const c = await decky({ status: OFF, enable: () => new Promise(resolve => (done = resolve)) });
	assert.match(c.text(), /Getting Decky support…/);
	assert.match(c.text(), /This happens once/);
	assert.ok(c.box.querySelector('[role="progressbar"]'));
	assert.equal(c.sent("catalog_list").length, 0, "Decky's store is not asked before the support is there");
	done(ON);
	await settle();
	assert.deepEqual(c.sent("decky_runtime_enable").map(call => ({ ...call.arg })), [{ enabled: true }]);
	assert.ok(c.has("Details: Example"), c.text());
});

test("support that rests is woken without a word about getting it", async () => {
	const c = await decky({ status: { ...ON, enabled: false, resting: true }, enable: () => new Promise(() => {}) });
	assert.match(c.text(), /Opening Decky's list…/);
	assert.doesNotMatch(c.text(), /Getting|happens once/);
});

test("support the person turned off stays off until they press Turn on", async () => {
	const c = await decky({ status: { ...OFF, installed: true } });
	assert.match(c.text(), /Decky plugins are turned off/);
	assert.equal(c.sent("decky_runtime_enable").length, 0);
	await c.click("Turn on");
	assert.equal(c.sent("decky_runtime_enable").length, 1);
	assert.ok(c.has("Details: Example"));
});

test("after Remove Decky support, the plugins that were kept start only after Turn on", async () => {
	const c = await decky({ status: { ...OFF, plugins_wait: true }, enable: () => new Promise(() => {}) });
	assert.match(c.text(), /Decky plugins are turned off/);
	assert.equal(c.sent("decky_runtime_enable").length, 0);
	await c.click("Turn on");
	assert.equal(c.sent("decky_runtime_enable").length, 1);
	assert.match(c.text(), /Getting Decky support…/, "it has to be fetched again, and that is said");
});

test("without internet the reason is there, and Try again tries again", async () => {
	let tries = 0;
	const reason = "Example: no internet connection.";
	const c = await decky({ status: OFF, enable: () => (tries++ ? ON : { ...OFF, error: reason }) });
	assert.ok(c.text().includes(reason));
	assert.ok(c.has("Decky settings"));
	await c.click("Try again");
	assert.equal(tries, 2);
	assert.ok(c.has("Details: Example"));
});

test("a page that was left while the support came does not open over another one", async () => {
	let done;
	const c = await decky({ status: OFF, enable: () => new Promise(resolve => (done = resolve)) });
	c.w.Framey.pages.decky_store.leave();
	c.box.replaceChildren("something else");
	done(ON);
	await settle();
	assert.equal(c.box.textContent, "something else");
});

test("a saved list says from which day it is", async () => {
	const at = 1766000000;
	const c = await decky({
		catalog_list: () => ({ rows: [example()], total: 1, origin: "cache", stale: true, downloaded_at: at }),
	});
	assert.ok(c.text().includes("Seen on " + new Date(at * 1000).toLocaleDateString()), c.text());
	assert.match(c.text(), /Press to look again/);
});

test("one press installs, and nothing on the way speaks of the trade", async () => {
	let done;
	const c = await decky({ catalog_import: () => new Promise(resolve => (done = resolve)) });
	const plain = where => {
		assert.doesNotMatch(c.text(), TRADE, where);
		for (const each of c.box.querySelectorAll("[aria-label],[aria-description]"))
			for (const words of [each.getAttribute("aria-label"), each.getAttribute("aria-description")])
				assert.doesNotMatch(words || "", TRADE, where);
	};
	plain("the list");
	await c.click("Details: Example");
	plain("the card");
	assert.match(c.text(), /By Somebody/);
	assert.match(c.text(), /It can do anything you can do on this headset\./);
	assert.match(c.text(), /Nobody has recorded a test in VR/, "what is known about it stays on the card");
	assert.equal(c.filled(), 1);
	await c.click("Install");
	plain("while it installs");
	const [{ arg }] = c.sent("catalog_import");
	assert.equal(arg.version_identity, "version-one");
	assert.equal(arg.confirm, true);
	done({ ok: "first" });
	await settle();
	plain("when it is done");
	assert.match(c.text(), /Installation complete/);
	const failing = await decky({ catalog_import: () => ({ error: "Example: the disk is full.", code: "storage_full" }) });
	await failing.click("Details: Example");
	await failing.click("Install");
	assert.match(failing.text(), /Installation failed.*the disk is full/);
	assert.doesNotMatch(failing.text(), TRADE);
	const older = await decky({ item: example({ installed: true, catalog_managed: true, installed_version: "1" }) });
	await older.click("Details: Example");
	await older.click("All details");
	await older.click("Install again");
	assert.match(older.text(), /Install this version again\?/);
	assert.doesNotMatch(older.text(), TRADE, "the question too");
});

test("what the service says about an install is free of the trade as well", () => {
	const fs = require("node:fs"),
		path = require("node:path"),
		{ ROOT } = require("./harness");
	for (const file of ["decky_runtime/catalog.py", "decky_runtime/install.py"]) {
		const said = [...fs.readFileSync(path.join(ROOT, file), "utf8").matchAll(/CatalogError\(\s*"\w+",\s*((?:"[^"]*"\s*)+)/g)];
		assert.ok(said.length > 1, file);
		for (const [, words] of said) assert.doesNotMatch(words, TRADE, file);
	}
});

test("a Decky plugin takes no more presses from its list than one of ours", async t => {
	const own = await store(t, 1);
	own.replies.catalog_install = { ok: "own0" };
	const count = async (press, done) => {
		let presses = 0;
		for (const name of [undefined, "Install", "Install"]) {
			if (done()) break;
			await press(name);
			presses++;
		}
		assert.ok(done());
		return presses;
	};
	const forOurs = await count(
		name => own.press(name || /^Own 0/),
		() => own.calls.some(call => call.method === "catalog_install"),
	);
	const c = await decky();
	const forDecky = await count(
		name => c.click(name || "Details: Example"),
		() => c.sent("catalog_import").length > 0,
	);
	assert.equal(forDecky, 2, "the plugin, and Install");
	assert.ok(forDecky <= forOurs, forDecky + " presses instead of " + forOurs);
});

test("the second half of a double press on the list does not install", async () => {
	const c = await decky();
	c.w.performance.now = (now => () => now)(c.w.performance.now());
	await c.click("Details: Example");
	c.find("Install").dispatchEvent(new c.w.MouseEvent("click", { bubbles: true, cancelable: true, detail: 2 }));
	await settle();
	assert.equal(c.sent("catalog_import").length, 0);
});

test("the update of a plugin that asks for administrator rights says so on its card", async () => {
	const c = await decky({
		item: example({
			tags: ["root"],
			installed: true,
			catalog_managed: true,
			installed_version: "0.9",
			update_available: true,
		}),
	});
	await c.click("Details: Example");
	assert.match(c.text(), /It has a switch for administrator rights, off at first/);
	assert.ok(c.has("Update"));
});
