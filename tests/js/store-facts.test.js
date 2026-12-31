"use strict";
/* When a plugin last changed, and that its project was closed: on its page, on its card, and never in the way. */
const assert = require("node:assert/strict");
const test = require("node:test");
const { open: openHome } = require("./home-fixture");
const { boot, entry, settle, wait } = require("./catalog-window-fixture.cjs");

process.env.TZ = "UTC"; // The days are told in the person's own time, so the test says which that is.
const DAY = 86400000;
const ago = days => new Date(Date.now() - days * DAY).toISOString();
const month = (days, more, lang = "en") =>
	new Date(Date.now() - days * DAY).toLocaleDateString(lang, { month: "long", timeZone: "UTC", ...more });
const CLOSED = /No longer looked after/,
	MEANS = "No longer looked after on GitHub. It may be finished, or have moved.";
const RAIN = { id: "rain", name: "Rain Window", version: "1.0.0", eligible: true, compat: { state: "ok" }, maker: "example" };
const LONG = "Rain on your window. " + "It rains harder when you turn it up, and it stops when you want it to. ".repeat(3);
const home = async (t, more) => {
	const rows = [{ ...RAIN, description: "Rain on your window.", ...more }];
	return openHome(t, { catalog_list: { rows, origin: "network" } }, { more: ["fy-store-data.js"] });
};
const listing = item => ({
	catalog_list: () => ({ rows: [item], total: 1, origin: "downloaded" }),
	catalog_details: () => ({ entry: item, origin: "downloaded" }),
});
const questions = c => c.sent("catalog_details").filter(call => call.arg.archived === true);

test("the day of the last change is said in words, and a day that says nothing is left out", async t => {
	const env = await home(t, {});
	const { changed } = env.window.__S.K.storeData.facts;
	for (const [updated, words] of [
		[ago(0), "Last changed today"],
		[ago(1), "Last changed yesterday"],
		[ago(3), "Last changed 3 days ago"],
		[ago(8), "Last changed 1 week ago"],
		[ago(22), "Last changed 3 weeks ago"],
		[ago(22).slice(0, 10), "Last changed 3 weeks ago"],
		[ago(22).replace("Z", "000+00:00"), "Last changed 3 weeks ago"],
		[ago(100), "Last changed in " + month(100)],
		[ago(900), "Last changed in " + month(900, { year: "numeric" })],
		[ago(-0.5), "Last changed today"],
		[ago(-3), ""],
		["", ""],
		["soon", ""],
		[5, ""],
		[undefined, ""],
		["Lamp 7", ""],
		["5", ""],
		["2026", ""],
		["20260402", ""],
		["2026-02-30", ""],
		["2026-13-01", ""],
		["2026-02-30T10:00:00Z", ""],
		["2026-04-021", ""],
		["from 2026-04-02", ""],
	])
		assert.equal(changed({ updated }), words, String(updated));
});

test("today and yesterday are the days of the person's calendar", async t => {
	const env = await home(t, {}),
		{ window } = env;
	const { changed } = window.__S.K.storeData.facts;
	const real = window.Date.now;
	t.after(() => {
		process.env.TZ = "UTC";
		window.Date.now = real;
	});
	for (const [zone, now, updated, words] of [
		["UTC", "2026-05-10T00:30:00Z", "2026-05-09T22:14:00Z", "yesterday"],
		["UTC", "2026-05-10T23:30:00Z", "2026-05-10T00:14:00Z", "today"],
		["UTC", "2026-05-10T00:30:00Z", "2026-05-08T23:14:00Z", "2 days ago"],
		["Asia/Tokyo", "2026-05-10T16:00:00Z", "2026-05-10T14:00:00Z", "yesterday"],
		["Asia/Tokyo", "2026-05-10T16:00:00Z", "2026-05-10", "yesterday"],
		["Pacific/Honolulu", "2026-05-10T02:00:00Z", "2026-05-10", "today"],
		["Pacific/Honolulu", "2026-05-10T02:00:00Z", "2026-05-10T01:00:00Z", "today"],
		["Pacific/Honolulu", "2026-05-10T12:00:00Z", "2026-05-10T01:00:00Z", "yesterday"],
		["UTC", "2026-05-10T12:00:00Z", "2026-05-09 or so", "yesterday"],
	]) {
		process.env.TZ = zone;
		window.Date.now = () => Date.parse(now);
		assert.equal(changed({ updated }), "Last changed " + words, [zone, now, updated].join());
	}
});

test("a plugin's own page under Plugins says it too, and its card does not", async t => {
	const mine = { id: "rain", name: "Rain Window", version: "1.0.0", enabled: true, page: "loaded", compat: { state: "ok" } };
	const env = await openHome(t, { list: [{ ...mine, archived: true, supported: true }] });
	assert.doesNotMatch(env.said(), CLOSED);
	await env.press(/^Rain Window/);
	assert.match(env.said(), /No longer looked after · Supported by Framey/);
	const quiet = await openHome(t, { list: [{ ...mine, archived: false }] });
	await quiet.press(/^Rain Window/);
	assert.doesNotMatch(quiet.said(), CLOSED);
});

test("Framey's own Store page says both, and only what is known", async t => {
	const env = await home(t, { updated: ago(22), archived: true, description: LONG });
	await env.press("Store");
	assert.ok(env.find(/^Rain Window, No longer looked after · By example, Rain on your window/), env.said());
	await env.press(/^Rain Window/);
	assert.match(env.said(), /Version 1\.0\.0 · Last changed 3 weeks ago · No longer looked after/);
	assert.ok(env.find("Install"), "it never stands in the way");
	await env.press("Read more");
	assert.ok(env.said().includes(MEANS), env.said());
	const quiet = await home(t, { updated: ago(2000) });
	await quiet.press("Store");
	await quiet.press(/^Rain Window/);
	assert.match(quiet.said(), /Last changed in /);
	assert.doesNotMatch(quiet.said(), CLOSED, "an old plugin can simply be finished");
	const unknown = await home(t, {});
	await unknown.press("Store");
	await unknown.press(/^Rain Window/);
	assert.doesNotMatch(unknown.said(), /Last changed|looked after/);
});

test("the Store page works when the file with these words is missing", async t => {
	const rows = [{ ...RAIN, updated: ago(22), archived: true }];
	const env = await openHome(t, { catalog_list: { rows, origin: "network" } });
	await env.press("Store");
	await env.press(/^Rain Window/);
	assert.ok(env.find("Install"));
});

test("the full Store says both on the page, on the card and under All details", async () => {
	const c = boot(false, listing(entry("first", { description: "Rain.", updated: ago(22), archived: true })));
	await c.open();
	const line = selector => c.box.querySelector("[data-catalog-result] " + selector).textContent;
	assert.match(line(".fys-maker"), /^No longer looked after( · By .+)?$/);
	assert.equal(line(".fys-sub"), "Rain.");
	assert.match(c.find("Details: Module first").getAttribute("aria-description"), /^No longer looked after/);
	await c.click("Details: Module first");
	assert.match(c.text(), /v1 · Last changed 3 weeks ago · No longer looked after/);
	assert.ok(c.has("Install Module first"));
	assert.equal(c.find("Install Module first").getAttribute("aria-disabled"), "false");
	await c.click("All details");
	await c.click("Read: Plugin");
	assert.ok(c.text().includes("Last changed 3 weeks ago\n\n" + MEANS), c.text());
	assert.equal(questions(c).length, 0, "what is known is not asked for");
});

test("without a day the category stands there, and nothing is said about its upkeep", async () => {
	const c = boot(false, listing(entry("first", { category: "audio", channel: "stable" })));
	await c.open();
	await c.click("Details: Module first");
	assert.match(c.text(), /v1 · audio/);
	assert.doesNotMatch(c.text(), /Last changed|looked after/);
	assert.equal(questions(c).length, 0);
});

test("a Decky plugin's page is there before GitHub answers, and then says it once", async () => {
	const answer = wait(),
		item = entry("first", { format: "decky", author: "example", updated: ago(100), versions: [], ask_archived: true });
	const replies = listing(item);
	const c = boot(true, { ...replies, catalog_details: arg => (arg.archived ? answer.reply : replies.catalog_details()) });
	await c.open();
	assert.equal(questions(c).length, 0, "never for a list");
	await c.click("Details: Module first");
	assert.match(c.text(), /Last changed in /);
	assert.doesNotMatch(c.text(), CLOSED);
	assert.deepEqual(questions(c).map(call => call.arg), [{ id: "first", source: "decky_stable", archived: true }]);
	c.find("All details").focus();
	await answer.answer({ archived: true });
	assert.match(c.text(), CLOSED);
	assert.equal(c.w.document.activeElement, c.find("All details"), "the person stays where they were");
	assert.equal(questions(c).length, 1);
	await c.click("Back");
	assert.match(c.text(), CLOSED, "its card knows it now");
});

test("a list that says closed is put right on the page when GitHub says today that it is not", async () => {
	const item = entry("first", { archived: true, ask_archived: true });
	const c = boot(false, {
		...listing(item),
		catalog_details: arg => (arg.archived ? { archived: false } : { entry: { ...item } }),
	});
	await c.open();
	assert.match(c.text(), CLOSED);
	await c.click("Details: Module first");
	assert.doesNotMatch(c.text(), CLOSED);
	await c.click("Back");
	assert.doesNotMatch(c.text(), CLOSED);
});

test("an answer that comes late, says no or fails changes nothing", async () => {
	for (const value of [{ archived: false }, { archived: null }, { error: "no", code: "x" }, {}]) {
		const item = entry("first", { ask_archived: true });
		const c = boot(false, { ...listing(item), catalog_details: arg => (arg.archived ? value : { entry: item }) });
		await c.open();
		await c.click("Details: Module first");
		assert.doesNotMatch(c.text(), CLOSED);
		assert.ok(c.has("Install Module first"));
	}
	const late = wait(),
		item = entry("first", { ask_archived: true });
	const c = boot(false, { ...listing(item), catalog_details: arg => (arg.archived ? late.reply : { entry: item }) });
	await c.open();
	await c.click("Details: Module first");
	await c.click("Install Module first");
	const before = c.text();
	await late.answer({ archived: true });
	await settle();
	assert.equal(c.text(), before, "the question on the screen stays as it is");
});
