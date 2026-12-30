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
	await c.click("Update");
	assert.equal(sent.length, 1);
	assert.equal(sent[0].update, true);
	assert.equal(sent[0].version_identity, "version-3.0");
	assert.match(c.text(), /Update complete\./);
	assert.ok(!c.has("Update"), "it has the newest one now");
});

t("an update by another maker says so first, and one more press is the yes", async () => {
	const { c, sent } = await show({ author: "Second Example", maker_before: "First Example" });
	await c.click("Update");
	assert.equal(sent.length, 0);
	assert.match(c.text(), /Its maker is now Second Example\. It was First Example\./);
	await c.click("Update");
	assert.equal(sent.length, 1);
	const unnamed = await show({ author: "", maker_before: "First Example" });
	await unnamed.c.click("Update");
	assert.match(unnamed.c.text(), /Its maker is now not named\. It was First Example\./);
});

t("a program that only the service knew of is asked about right after the maker", async () => {
	const need = { name: "tool 1.0", host: "tools.example.com", bytes: 20e6, sha256: "a".repeat(64) };
	const first = { error: "x", code: "programs_first", programs: { why: "", needs: [need], words: ["Brings a program."] } };
	const asked = [];
	const { c } = await show(
		{ maker_before: "First Example" },
		{ catalog_import: arg => (asked.push(arg), arg.programs ? { ok: "first", updated: true } : first) },
	);
	await c.click("Update");
	await c.click("Update");
	assert.equal(asked.length, 1);
	assert.match(c.text(), /Update this plugin\?/, "the question comes by itself");
	assert.match(c.text(), /Brings a program\./);
	assert.doesNotMatch(c.text(), /Its maker is now/, "that was answered with the press before");
	await c.click("Update");
	assert.deepEqual([...asked[1].programs], [need.sha256]);
});

t("Manage opens the page of this plugin, not the start of the list", async () => {
	const { c, places } = await show({ installed_version: "3.0", update_available: false });
	await c.click("Manage Example");
	assert.deepEqual(places, [{ tab: "plugins", plugin: "first" }]);
});

t("what stays allowed after an update is under All details", async () => {
	const still = "It may still change Steam's pages. If Framey finds that it wants more, it waits for your yes.";
	for (const allowed of [[still, "It may still change Steam's pages."], null, undefined]) {
		const { c } = await show({ still_allowed: allowed });
		await c.click("All details");
		while (!c.has("Read: What you allowed") && c.has("Next page") && !c.find("Next page").hidden) await c.click("Next page");
		assert.equal(c.has("Read: What you allowed"), !!allowed);
		if (!allowed) continue;
		await c.click("Read: What you allowed");
		assert.ok(c.text().includes(still));
	}
});

t("where a yes stays with the update, only a person's own press starts it", async () => {
	const yes = { still_allowed: ["It may still change Steam's pages."] };
	for (const layout of ["window", "compact"]) {
		const free = await show(yes, {}, "off", layout);
		await free.c.click("Update");
		assert.equal(free.sent.length, 1, "it does update in " + layout);
		const none = await show({}, {}, "auto", layout);
		await none.c.click("Update");
		assert.equal(none.sent.length, 1, "without a yes every press counts in " + layout);
		const { c, sent } = await show(yes, {}, "auto", layout);
		await c.click("Update");
		c.w.FY_RUNTIME.trusted_input = "off";
		c.box.querySelectorAll("[class]").forEach(each => each.setAttribute("class", "fys-b"));
		await c.click("Update");
		assert.equal(sent.length, 0, layout);
	}
});

t("an older version and the same one again have their own words", async () => {
	const { c, sent } = await show();
	await c.click("All details");
	await c.click("Version");
	await c.click("1.0");
	assert.ok(!c.has("Change version"), "one button beside All details is enough");
	await c.click("All details");
	await c.click("Change version");
	assert.match(c.text(), /Change to this older version\?/);
	assert.match(c.text(), /You have version 2\.0\. Its settings stay, and you can go back to it\./);
	assert.match(c.text(), /75 MB · 9\.0 GB free/);
	await c.click("Change to this version");
	assert.equal(sent[0].version_identity, "version-1.0");
	const again = await show({ installed_version: "3.0", update_available: false });
	assert.ok(!/Update/.test(again.list));
	assert.match(again.c.text(), /It is on this headset\./);
	await again.c.click("All details");
	await again.c.click("Install again");
	assert.match(again.c.text(), /Install this version again\?/);
});

t("when the store withdrew the installed version, an older one is no update", async () => {
	const gone = { installed_version: "4.0", update_available: false };
	const { c, sent, list } = await show(gone);
	assert.ok(!/Update/.test(list));
	assert.match(c.text(), /Version 4\.0 is on this headset\. The store no longer has it\. Its settings stay when you change it\./);
	assert.ok(!c.has("Update"));
	await c.click("All details");
	await c.click("Change version");
	assert.match(c.text(), /Change to this version\?/);
	await c.click("Change to this version");
	assert.equal(sent[0].update, true);
	const part = await show({ ...gone, versions_truncated: true });
	assert.ok(!/no longer has it/.test(part.c.text()), "the page did not get the whole list");
	const newer = await show({ ...gone, update_available: true });
	assert.match(newer.list, /Update/);
	assert.ok(newer.c.has("Update"), "one that came out later still is an update");
});

t("a failed update says that the former version is back", async () => {
	const words = "The update did not start, so the version and settings you had are back.";
	const { c } = await show({}, { catalog_import: () => ({ error: words, code: "load_failed" }) });
	await c.click("Update");
	assert.ok(c.text().includes(words));
	assert.match(c.text(), /Update failed\./);
	assert.ok(!/Installation failed/.test(c.text()));
	assert.ok(c.has("Update"), "it can be tried again");
});

t("what Framey did not import itself is never changed", async () => {
	for (const extra of [{ catalog_managed: false }, { linked: true }]) {
		const { c, list } = await show(extra);
		assert.ok(!/Update/.test(list));
		for (const button of ["Update", "Install"]) assert.ok(!c.has(button), button);
		assert.match(c.text(), /remove it under Plugins first/);
	}
});

run(tests);
