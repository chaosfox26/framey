"use strict";
/* Sorting a Store's list in the Framey window: one page with every choice, one press for each, and it is remembered. */
const assert = require("node:assert/strict");
const { boot, entry, run } = require("./catalog-window-fixture.cjs");
const tests = [];
const t = (name, check) => tests.push([name, check]);

const DAY = 86400000,
	ago = days => new Date(Date.now() - days * DAY).toISOString();
const item = (id, name, updated, used, decky) =>
	entry(id, {
		name,
		updated,
		used,
		...(decky && { format: "decky", read_only: true, versions: [{ name: "1", identity: "v-" + id, hash: "a".repeat(64) }] }),
	});
const SHELF = decky => [
	item("a", "Apple", ago(3), 5, decky),
	item("b", "Bell", ago(21), 533235, decky),
	item("c", "Clock", "", 40, decky),
];
/* Answers as the service does, for the orders that are used here. */
const answer = (rows, { counted = true, found } = {}) => arg => {
	const hits = rows.filter(x => x.name.toLowerCase().includes(arg.query.toLowerCase()));
	const plain = arg.sort === "relevance" || (arg.sort === "downloads" && !counted),
		by = { updated: x => x.updated, downloads: x => x.used }[!plain && arg.sort] || (x => x.name);
	hits.sort((x, y) => (by(x) < by(y) ? -1 : 1) * (!plain && arg.order === "desc" ? -1 : 1));
	return {
		rows: hits.map(({ used, ...x }) => x),
		total: hits.length,
		origin: "downloaded",
		counted,
		...(counted && arg.sort === "downloads" && { used: hits.map(x => x.used) }),
		...(arg.query && { found: found || [hits.length, 0, 0] }),
		...(arg.query && arg.order && { fits: hits.map(() => 0) }),
	};
};
const start = async (decky, options = {}, saved = {}) => {
	const c = boot(decky, { catalog_list: answer(options.rows || SHELF(decky), options) }, saved);
	c.w.FRAMEY_DECKY_HELD = {};
	c.w.FY_RUNTIME.decky_compat = { profile: 1, import: true };
	c.w.sessionStorage.fyDeckyShows = "all";
	await c.open();
	return c;
};
const names = c => [...c.box.querySelectorAll("[data-catalog-result]")].map(e => e.getAttribute("aria-label").slice(9));
const choices = c => [...c.box.querySelectorAll("[aria-pressed]")].map(e => e.getAttribute("aria-label"));
const chosen = c => c.box.querySelector('[aria-pressed="true"]').getAttribute("aria-label");
const asked = c => {
	const { sort, order } = c.last("catalog_list");
	return [sort, order];
};

t("two presses give any order, all choices stand on one page, and then the list is there again", async () => {
	const c = await start(true);
	for (const [name, wanted, sent] of [
		["Name, Z to A", ["Clock", "Bell", "Apple"], ["name", "desc"]],
		["Name, A to Z", ["Apple", "Bell", "Clock"], ["name", "asc"]],
		["Newest first", ["Apple", "Bell", "Clock"], ["updated", "desc"]],
		["Oldest first", ["Clock", "Bell", "Apple"], ["updated", "asc"]],
		["Most used", ["Bell", "Clock", "Apple"], ["downloads", "desc"]],
		["Least used", ["Apple", "Clock", "Bell"], ["downloads", "asc"]],
	]) {
		await c.click("Sort");
		assert.equal(choices(c).length, 7);
		await c.click(name);
		assert.deepEqual([names(c), asked(c)], [wanted, sent], name);
		await c.click("Sort");
		assert.equal(chosen(c), name);
		await c.click("Back");
	}
	assert.equal(c.filled(), 0);
});

t("each card says what it is sorted by", async () => {
	const c = await start(true);
	const says = name => c.find("Details: " + name).textContent;
	assert.doesNotMatch(says("Bell"), /downloads|changed/);
	await c.click("Sort");
	await c.click("Most used");
	assert.match(says("Bell"), /533,235 downloads/);
	await c.click("Sort");
	await c.click("Newest first");
	assert.match(says("Bell"), /Last changed 3 weeks ago/);
	assert.doesNotMatch(says("Clock"), /changed/, "a day nobody knows is not made up");
});

t("pressing the one that is chosen changes nothing and leads back", async () => {
	const c = await start(true);
	const before = c.sent("catalog_list").length;
	await c.click("Sort");
	assert.equal(chosen(c), "What works first, then by name");
	await c.click("What works first, then by name");
	assert.deepEqual(names(c), ["Apple", "Bell", "Clock"]);
	assert.equal(c.sent("catalog_list").length, before);
});

t("Framey's own list offers no number of uses, because nobody counts them", async () => {
	const c = await start(false, { counted: false });
	await c.click("Sort");
	assert.deepEqual(choices(c), ["Name, A to Z", "Name, Z to A", "Newest first", "Oldest first"]);
	assert.equal(chosen(c), "Name, A to Z");
	assert.doesNotMatch(c.text(), /used/i);
});

t("the choice is remembered, for each Store by itself", async () => {
	const c = await start(true);
	await c.click("Sort");
	await c.click("Most used");
	const again = await start(true, {}, c.saved());
	assert.deepEqual([names(again), asked(again)], [["Bell", "Clock", "Apple"], ["downloads", "desc"]]);
	const other = await start(false, { counted: false }, c.saved());
	assert.deepEqual(asked(other), ["name", undefined], "Framey's own Store has a choice of its own");
	await other.click("Sort");
	await other.click("Newest first");
	assert.deepEqual(asked(await start(true, {}, other.saved())), ["downloads", "desc"]);
});

t("a remembered Most used is no trouble for a list without numbers", async () => {
	const c = await start(true);
	await c.click("Sort");
	await c.click("Most used");
	const own = await start(true, { counted: false }, c.saved());
	assert.deepEqual(names(own), ["Apple", "Bell", "Clock"]);
	await own.click("Sort");
	assert.equal(chosen(own), "What works first, then by name");
	assert.ok(!own.has("Most used"));
});

t("a remembered word nobody knows counts as nothing", async () => {
	for (const word of ["stars", "constructor", "", "[object Object]"]) {
		const c = await start(true, {}, { "fySort:decky": word });
		assert.deepEqual(asked(c), ["name", undefined], word);
	}
});

t("a search shows the best match first, whatever was chosen for the list, until the person chooses otherwise", async () => {
	const rows = [item("x", "The bell", ago(1), 1, true), item("b", "Bell", ago(9), 9, true), item("d", "Doorbell", ago(5), 5, true)];
	const c = await start(true, { rows });
	await c.click("Sort");
	await c.click("Name, Z to A");
	await c.search("bell");
	assert.deepEqual(asked(c), ["relevance", undefined]);
	await c.click("Sort");
	assert.equal(chosen(c), "Best match first");
	assert.ok(!c.has("What works first, then by name"));
	await c.click("Newest first");
	assert.deepEqual([names(c), asked(c)], [["The bell", "Doorbell", "Bell"], ["updated", "desc"]]);
	await c.search("");
	assert.deepEqual(asked(c), ["name", "desc"], "the list keeps the order that was chosen for it");
	await c.search("bell");
	assert.deepEqual(asked(c), ["relevance", undefined], "and the next search begins with the best match");
});

t("a plugin that is called so stands before one that only speaks of it, however well that works", async () => {
	const rows = [
		{ ...item("a", "Alarm", "", 0, true), description: "Rings a bell.", installed: true },
		item("b", "Bell", "", 0, true),
	];
	const c = boot(true, {
		catalog_list: () => ({ rows, total: 2, origin: "downloaded", counted: false, found: [2, 0, 0] }),
	});
	c.w.sessionStorage.fyDeckyShows = "all";
	await c.open();
	await c.search("bell");
	assert.deepEqual(names(c), ["Bell", "Alarm"]);
});

t("Sort is no longer hidden among the filters, and resetting those leaves the order alone", async () => {
	const c = await start(true);
	await c.click("Sort");
	await c.click("Newest first");
	await c.click("Filters");
	assert.ok(!c.has("Sort"));
	assert.ok(c.has("Custom catalog URL"), "all filters stand on one page now");
	await c.click("Back");
	await c.search("nothing at all");
	await c.click("Reset filters");
	assert.deepEqual(asked(c), ["updated", "desc"]);
});

run(tests);
