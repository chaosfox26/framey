"use strict";
/* The Decky Store page for a plugin that is on the headset: another version comes in place, with the settings kept. */
const assert = require("node:assert/strict");
const { boot, entry, run } = require("./catalog-window-fixture.cjs");

const tests = [];
const t = (name, check) => tests.push([name, check]);

const VERSIONS = ["3.0", "2.0", "1.0"].map((name, index) => ({
	name,
	identity: "version-" + name,
	hash: String(index + 1).repeat(64),
}));
const show = async (extra = {}, replies = {}, trusted, layout) => {
	const item = entry("first", {
		name: "Example",
		format: "decky",
		read_only: true,
		version: "3.0",
		hash: VERSIONS[0].hash,
		versions: VERSIONS,
		installed: true,
		catalog_managed: true,
		installed_version: "2.0",
		update_available: true,
		...extra,
	});
	const sent = [];
	const answers = {
		catalog_list: () => ({ rows: [item], total: 1, origin: "downloaded" }),
		catalog_details: arg => ({
			entry: item,
			origin: "downloaded",
			...(arg.measure && { download: { bytes: 75100000, free: 9e9 } }),
		}),
		catalog_import: arg => {
			sent.push(arg);
			Object.assign(item, { installed_version: arg.version_identity.slice(8), update_available: false });
			return { ok: arg.id, updated: true };
		},
		...replies,
	};
	const c = boot(true, answers, {}, trusted, layout);
	c.w.FRAMEY_DECKY_HELD = {};
	c.w.FY_RUNTIME.decky_compat = { profile: 1, import: true };
	const places = [];
	c.w.__S.K.openHome = place => places.push({ ...place });
	await c.open();
	const list = c.text();
	await c.click("Details: Example");
	return { c, sent, item, list, places };
};

t("a newer version is offered in the list and updates in place", async () => {
	const { c, sent, list } = await show();
	assert.match(list, /Update/);
	assert.match(c.text(), /Version 2\.0 is on this headset\. Its settings stay when you change it\./);
	await c.click("Review update");
	assert.match(c.text(), /Update this plugin\?/);
	assert.match(c.text(), /You have version 2\.0\. Its settings stay, and you can go back to it\./);
	assert.match(c.text(), /75 MB · 9\.0 GB free/);
	await c.click("Update to this version");
	assert.equal(sent.length, 1);
	assert.equal(sent[0].update, true);
	assert.equal(sent[0].version_identity, "version-3.0");
	assert.match(c.text(), /Update complete\./);
	assert.ok(!c.has("Review update"), "it has the newest one now");
});

t("Manage opens the page of this plugin, not the start of the list", async () => {
	const { c, places } = await show({ installed_version: "3.0", update_available: false });
	await c.click("Manage Example");
	assert.deepEqual(places, [{ tab: "plugins", plugin: "first" }]);
});

t("an update says what stays allowed, on the page and under Read details", async () => {
	const still = "It may still change Steam's pages. If Framey finds that it wants more, it waits for your yes.";
	for (const allowed of [[still, "It may still change Steam's pages."], null, undefined]) {
		const { c } = await show({ still_allowed: allowed });
		await c.click("Review update");
		assert.equal(c.text().includes(still), !!allowed);
		await c.click("Read details");
		await c.click("Read: Review");
		assert.equal(c.text().includes(still), !!allowed);
	}
});

t("where a yes stays with the update, only a person's own press starts it", async () => {
	const yes = { still_allowed: ["It may still change Steam's pages."] };
	for (const [layout, first] of [
		["window", "Review update"],
		["compact", "Review experimental import"],
	]) {
		const free = await show(yes, {}, "off", layout);
		await free.c.click(first);
		await free.c.click("Update to this version");
		assert.equal(free.sent.length, 1, "it does update in " + layout);
		const none = await show({}, {}, "auto", layout);
		await none.c.click(first);
		await none.c.click("Update to this version");
		assert.equal(none.sent.length, 1, "without a yes every press counts in " + layout);
		const { c, sent } = await show(yes, {}, "auto", layout);
		await c.click(first);
		await c.click("Update to this version");
		c.w.FY_RUNTIME.trusted_input = "off";
		c.box.querySelectorAll("[class]").forEach(each => each.setAttribute("class", "fys-b"));
		await c.click("Update to this version");
		assert.equal(sent.length, 0, layout);
	}
});

t("an older version and the same one again have their own words", async () => {
	const { c, sent } = await show();
	await c.click("Read details");
	await c.click("Version");
	await c.click("1.0");
	await c.click("Review older version");
	assert.match(c.text(), /Change to this older version\?/);
	await c.click("Change to this version");
	assert.equal(sent[0].version_identity, "version-1.0");
	const again = await show({ installed_version: "3.0", update_available: false });
	assert.ok(!/Update/.test(again.list));
	assert.match(again.c.text(), /It is on this headset\./);
	await again.c.click("Review import again");
	assert.match(again.c.text(), /Import this version again\?/);
});

t("when the store withdrew the installed version, an older one is no update", async () => {
	const gone = { installed_version: "4.0", update_available: false };
	const { c, sent, list } = await show(gone);
	assert.ok(!/Update/.test(list));
	assert.match(c.text(), /Version 4\.0 is on this headset\. The store no longer has it\. Its settings stay when you change it\./);
	assert.ok(!c.has("Review update"));
	await c.click("Review another version");
	assert.match(c.text(), /Change to this version\?/);
	await c.click("Change to this version");
	assert.equal(sent[0].update, true);
	const part = await show({ ...gone, versions_truncated: true });
	assert.ok(!/no longer has it/.test(part.c.text()), "the page did not get the whole list");
	const newer = await show({ ...gone, update_available: true });
	assert.match(newer.list, /Update/);
	assert.ok(newer.c.has("Review update"), "one that came out later still is an update");
});

t("a failed update says that the former version is back", async () => {
	const words = "The update did not start, so the version and settings you had are back.";
	const { c } = await show({}, { catalog_import: () => ({ error: words, code: "load_failed" }) });
	await c.click("Review update");
	await c.click("Update to this version");
	assert.ok(c.text().includes(words));
	assert.match(c.text(), /Update failed\./);
	assert.ok(!/Import failed/.test(c.text()));
	assert.ok(c.has("Review update"), "it can be tried again");
});

t("what Framey did not import itself is never changed", async () => {
	for (const extra of [{ catalog_managed: false }, { linked: true }]) {
		const { c, list } = await show(extra);
		assert.ok(!/Update/.test(list));
		for (const button of ["Review update", "Review experimental import"]) assert.ok(!c.has(button), button);
		assert.match(c.text(), /remove it under Plugins first/);
	}
});

run(tests);
