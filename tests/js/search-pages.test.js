"use strict";
/* The search that forgives on every page with a search field: what a person sees there. */
const assert = require("node:assert/strict");
const test = require("node:test");
const { open, settle } = require("./home-fixture");
const { boot: bootWindow } = require("./window-fixture");
const { boot: bootStore, entry } = require("./catalog-window-fixture.cjs");

const SAID = "Nothing here is called exactly that. Did you mean:";
const sold = (id, name, description = "", tags = []) => ({
	id,
	name,
	description,
	tags,
	version: "1.0.0",
	eligible: true,
	compat: { state: "ok" },
});
const SHELF = [
	sold("css-loader", "CSS Loader", "Changes colours."),
	sold("battery", "Battery Limit", "Stops charging early."),
	sold("cafe", "Café Timer", "A break."),
	{ ...sold("clock", "Night Clock", "Shows the time."), maker: "nightowls" },
	...[1, 2, 3, 4, 5].map(n => sold("lantern" + n, "Lantern " + n, "It glows.")),
];

const home = async (t, asset) => {
	const env = await open(t, {
		catalog_list: { rows: SHELF, origin: "network" },
		asset: asset || (arg => (arg.name === "search" && env.load("fy-search.js"), { ok: true })),
	});
	await env.press("Store");
	await env.press("Search");
	env.type = async words => {
		const field = env.box().querySelector(".fyh-field");
		field.value = words;
		field.dispatchEvent(new env.window.Event("input"));
		await settle();
	};
	env.names = () => [...env.box().querySelectorAll(".fyh-row .fyh-name")].map(e => e.textContent);
	return env;
};

test("the first Store page forgives, says so in one line, and asks the service only once for its search", async t => {
	const env = await home(t);
	assert.equal(env.names().length, 4, "nothing typed shows everything");
	await env.type("cssloader");
	assert.deepEqual(env.names(), ["CSS Loader"]);
	assert.doesNotMatch(env.said(), /Did you mean/);
	await env.type("batery");
	assert.deepEqual(env.names(), ["Battery Limit"]);
	assert.ok(env.said().includes(SAID));
	await env.type("cafe");
	assert.deepEqual(env.names(), ["Café Timer"]);
	await env.type("qqqqq");
	assert.match(env.said(), /Nothing matches/);
	assert.doesNotMatch(env.said(), /Did you mean/);
	await env.type("night-owls");
	assert.deepEqual(env.names(), ["Night Clock"], "found by its maker");
	assert.equal(env.sent("asset").length, 1);
	assert.equal(env.sent("catalog_list").length, 1);
});

test("with the line above them one row less stands on a page, and the pages count right", async t => {
	const env = await home(t);
	await env.type("lantren");
	assert.deepEqual(env.names(), ["Lantern 1", "Lantern 2", "Lantern 3"]);
	await env.press("Next page");
	assert.deepEqual(env.names(), ["Lantern 4", "Lantern 5"]);
	assert.ok(env.said().includes(SAID));
});

test("a letter typed before the search is here is searched again once it is", async t => {
	let come;
	const env = await home(t, () => new Promise(done => (come = done)));
	await env.type("batery");
	assert.match(env.said(), /Nothing matches/);
	env.load("fy-search.js");
	come({ ok: true });
	await settle();
	assert.deepEqual(env.names(), ["Battery Limit"]);
});

test("without its file the Store still finds words letter for letter", async t => {
	const env = await home(t, () => ({ ok: true }));
	await env.type("clock night");
	assert.deepEqual(env.names(), ["Night Clock"]);
	await env.type("batery");
	assert.match(env.said(), /Nothing matches/);
});

const installed = SHELF.map(x => ({ ...x, enabled: true, compat: { badge: "ok" }, commit: "a".repeat(40) }));
Object.assign(installed.at(-5), { name: "My evening lamp", own_name: "My evening lamp", maker_name: "Lantern 1" });
const tools = async asset => {
	const c = bootWindow({
		list: installed,
		store: [],
		state_get: { order: [], sort: "custom", hidden: [], frozen: {} },
		status: {},
		maint_prefs: {},
		maint_get: { records: {} },
		asset: asset || (arg => (arg.name === "search" && c.env.load("fy-search.js"), { ok: true })),
	});
	await c.open("#modules");
	c.names = () => [...c.box().querySelectorAll(".fyp-row .fyp-name")].map(e => e.textContent);
	c.asks = () => c.sent("asset").filter(x => x.arg.name === "search").length;
	return c;
};

test("the installed plugins are found by the same rules", async t => {
	const c = await tools();
	t.after(c.close);
	assert.equal(c.asks(), 0, "nothing is fetched for somebody who only looks");
	await c.type("Search your plugins", "batery");
	assert.deepEqual(c.names(), ["Battery Limit"]);
	assert.ok(c.text().includes(SAID));
	await c.type("Search your plugins", "clock night");
	assert.deepEqual(c.names(), ["Night Clock"]);
	assert.doesNotMatch(c.text(), /Did you mean/);
	await c.type("Search your plugins", "my evening lamp");
	assert.deepEqual(c.names(), ["My evening lamp"], "by the name the person gave it");
	await c.type("Search your plugins", "lantern 1");
	assert.equal(c.names()[0], "My evening lamp", "and by its maker's name");
	await c.type("Search your plugins", "zebra");
	assert.match(c.text(), /No plugin matches "zebra"/);
	assert.equal(c.asks(), 1);
});

test("without its file the installed plugins are still found letter for letter", async t => {
	const c = await tools(() => ({ ok: true }));
	t.after(c.close);
	await c.type("Search your plugins", "night cl");
	assert.deepEqual(c.names(), ["Night Clock"]);
});

const listed = (id, more) => entry(id, { name: id, ...more });
const store = async (found, rows) => {
	const c = bootStore(false, {
		catalog_list: arg => ({ rows, total: rows.length, offset: arg.offset, origin: "downloaded", found }),
	});
	await c.open();
	c.names = () => [...c.box.querySelectorAll("[data-catalog-result]")].map(e => e.getAttribute("aria-label").slice(9));
	return c;
};

test("the full Store says when everything it found was forgiven", async () => {
	const rows = ["a", "b", "c", "d"].map(id => listed(id));
	const close = await store([0, 0, 4], rows);
	assert.ok(close.text().includes(SAID));
	assert.deepEqual(close.names(), ["a", "b", "c"], "the line takes the room of one row");
	await close.click("Next page");
	assert.deepEqual(close.names(), ["d"]);
	for (const found of [[1, 0, 3], [0, 1, 3], undefined]) {
		const c = await store(found, rows);
		assert.doesNotMatch(c.text(), /Did you mean/);
		assert.equal(c.names().length, 4);
	}
});
