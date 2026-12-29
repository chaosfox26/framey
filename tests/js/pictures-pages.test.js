"use strict";
/* Where the tiles and the makers' names are: the Plugins and Store pages, the full Store, and the launcher. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { makeDom, TOK } = require("./harness");
const home = require("./home-fixture");
const full = require("./catalog-window-fixture.cjs");

const LONG = "the-longest-name-an-owner-can-have-there";
const listed = (id, name, more) => ({
	id,
	name,
	version: "1.0.0",
	description: "Rain on your desk.",
	eligible: true,
	identity: id,
	compat: { state: "ok" },
	picture: true,
	maker: "example",
	...more,
});
const shapes = box => box.querySelectorAll(".fyi > .fyi-shape").length;
const plain = value => JSON.parse(JSON.stringify(value));

test("the Plugins page has a shape on every tile, and asks only for the icon that exists", async t => {
	const list = [
		{ id: "clock", name: "Night Clock", version: "1.0.0", enabled: true, compat: { state: "ok" } },
		{ id: "lamp", name: "Desk Lamp", version: "1.0.0", enabled: false, icon: "lamp.png", compat: { state: "ok" } },
	];
	const env = await home.open(t, { list, picture: { none: "none" } });
	assert.equal(shapes(env.box()), 2);
	assert.deepEqual(plain(env.sent("picture").map(call => call.arg)), [{ plugin: "lamp" }]);
	assert.ok(env.box().querySelector(".fyh-off .fyi-off"), "a plugin that is off is grey");
});

test("the Store page names every maker, whole, also to a screen reader", async t => {
	const rows = [listed("rain", "Rain Window"), listed("lamp", "Lamp", { maker: LONG, picture: false })];
	const env = await home.open(t, { catalog_list: { rows, origin: "network" }, picture: { none: "none" } });
	await env.press("Store");
	const makers = [...env.box().querySelectorAll(".fyh-maker")].map(e => e.textContent);
	assert.deepEqual(makers, ["By example", "By " + LONG]);
	assert.ok(env.find(/^Rain Window, By example, Rain on your desk\./));
	assert.deepEqual(plain(env.sent("picture").map(call => call.arg)), [{ source: "stable", id: "rain" }]);
	await env.press(/^Lamp/);
	assert.ok(env.said().includes("By " + LONG));
});

test("without fy-pictures.js the pages keep their letters", async t => {
	const env = await home.open(t, {}, { without: ["fy-pictures.js"] });
	assert.equal(shapes(env.box()), 0);
	assert.equal(env.box().querySelector(".fyh-tile").textContent, "N");
	assert.equal(env.sent("picture").length, 0);
});

test("the full Store asks for the pictures of the cards that are shown, one after the other", async () => {
	const rows = arg => {
		const found = full.rowsFrom(arg, 9);
		found.rows.forEach(row => Object.assign(row, { picture: true, maker: "example" }));
		return found;
	};
	const c = full.boot(false, { catalog_list: rows, picture: () => ({ none: "none" }) });
	await c.open();
	await full.settle();
	assert.deepEqual(plain(c.sent("picture").map(call => call.arg.id)), ["0", "1", "2", "3"]);
	assert.equal(c.last("picture").source, "stable");
	assert.equal(c.box.querySelectorAll(".fys-maker").length, 4);
	await c.click("Next page");
	assert.deepEqual(plain(c.sent("picture").map(call => call.arg.id)).slice(4), ["4", "5", "6", "7"]);
	c.w.close();
});

test("a Decky plugin has a wide picture that opens large, and says when it cannot be loaded", async () => {
	const row = full.entry("first", { format: "decky", read_only: true, picture: true, author: "Example Author" });
	row.versions = [{ name: "1", identity: "one", hash: "b".repeat(64) }];
	const c = full.boot(true, {
		catalog_list: () => ({ rows: [row], total: 1, origin: "downloaded" }),
		catalog_details: () => ({ entry: row, origin: "downloaded" }),
		picture: () => ({ none: "later" }),
	});
	await c.open();
	assert.equal(c.box.querySelectorAll(".fys-wide").length, 1);
	assert.match(c.text(), /By Example Author/);
	await c.click("Details: Module first");
	assert.match(c.text(), /By Example Author/);
	await c.click("See the picture");
	assert.match(c.text(), /The picture could not be loaded\./);
	assert.equal(c.last("picture").source, "decky_stable");
	await c.click("Back");
	assert.ok(c.has("See the picture"));
	c.w.close();
});

test("the launcher has the same shape as the list, and a plugin's own icon", async t => {
	const env = makeDom({
		loadFiles: ["fy-api.js", "fy-pictures.js", "fy-pages.js"],
		before(window) {
			window.FY_RUNTIME = { panel_layout: "compact", trusted_input: "off" };
		},
	});
	t.after(() => env.window.close());
	env.window.__bindFramey("lamp", "tok-lamp-0000", { name: "Lamp", icon: "lamp.png" }).register({ render() {} });
	env.window.Framey._k(TOK).openLauncher();
	await full.settle();
	const mark = env.document.querySelector('[data-fy-launch="lamp"] .fy-launcher-mark');
	assert.equal(mark.textContent, "L");
	const tile = env.document.createElement("span");
	env.window.Framey._k(TOK).pictures.dress(tile, { id: "lamp" });
	assert.equal(mark.querySelector("svg").outerHTML, tile.querySelector("svg").outerHTML);
	assert.deepEqual(plain(env.sent("picture").map(call => call.arg)), [{ plugin: "lamp" }]);
});
