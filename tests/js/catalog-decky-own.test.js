"use strict";
// Decky's three lists in the Framey window: chosen, left and remembered as Framey's own ones are.
const assert = require("assert");
const fs = require("node:fs");
const path = require("node:path");
const { ROOT } = require("./harness");
const { boot, entry, run, settle } = require("./catalog-window-fixture.cjs");
const tests = [];
const t = (name, check) => tests.push([name, check]);
const OWN = "https://example.com/decky/plugins";
const source = fs.readFileSync(path.join(ROOT, "decky_runtime/frontend/known.js"), "utf8");
/* One that should work and one with administrator rights, by their packages in Decky's ordinary list. */
const known = name => source.match(new RegExp("^([0-9a-f]{12}) \\S+ " + name + "$", "m"))[1].padEnd(64, "0");
const plugin = (name, extra = {}) => {
	const hash = known(name);
	return entry("decky-7", {
		name,
		format: "decky",
		read_only: true,
		hash,
		versions: [{ name: "1", identity: "version-one", hash }],
		...extra,
	});
};
const start = (item = plugin("Volume Mixer"), replies = {}, saved = {}) => {
	const c = boot(
		true,
		{
			catalog_list: () => ({ rows: [item], total: 1, origin: "downloaded" }),
			catalog_details: () => ({ entry: item, origin: "downloaded" }),
			catalog_import: () => ({ ok: item.id, version: "1" }),
			...replies,
		},
		saved,
	);
	c.w.FRAMEY_DECKY_HELD = {};
	c.w.FY_RUNTIME.decky_compat = { profile: 1, import: true };
	c.w.sessionStorage.fyDeckyShows = "all";
	return c;
};
/* Decky's Filters have one row more than Framey's, so the address stands on their second page. */
const address = async c => {
	await c.click("Filters");
	await c.click("Next page");
	await c.click("Custom catalog URL");
};
const choose = async (c, url) => {
	await address(c);
	c.type(url);
	await c.click("Apply source");
};

t("an own address is told about first, and its list is asked for as one of Decky's kind", async () => {
	const c = start();
	await c.open();
	await address(c);
	assert.match(c.text(), /Framey does not check what is on it/);
	c.type(OWN);
	await c.click("Apply source");
	assert.deepEqual([c.last("catalog_list").source, c.last("catalog_list").url], ["decky_custom", OWN]);
	assert.match(c.text(), /Custom/);
	assert.ok(!c.sent("catalog_sources").some(call => call.arg && call.arg.source), "Framey's own choice stays");
});

t("the check, the question and the import name the same list", async () => {
	const c = start();
	await c.open();
	await choose(c, OWN);
	await c.click("Details: Volume Mixer");
	assert.deepEqual([c.last("catalog_details").source, c.last("catalog_details").url], ["decky_custom", OWN]);
	await c.click("Install");
	await settle();
	assert.deepEqual([c.last("catalog_import").source, c.last("catalog_import").url], ["decky_custom", OWN]);
	await c.look();
	assert.deepEqual([c.last("catalog_assess").source, c.last("catalog_assess").url], ["decky_custom", OWN]);
});

t("one press leads back to Decky's own list, also when the address is silent", async () => {
	for (const silent of [false, true]) {
		const item = plugin("Volume Mixer");
		const c = start(item, {
			catalog_list: arg =>
				silent && arg.source === "decky_custom"
					? { error: "Example address silent", code: "no_answer" }
					: { rows: [item], total: 1, origin: "downloaded" },
		});
		await c.open();
		await choose(c, OWN);
		assert.equal(c.has("Details: Volume Mixer"), !silent);
		if (silent) assert.match(c.text(), /Example address silent/);
		await c.click("Back to Decky's own list");
		assert.equal(c.last("catalog_list").source, "decky_stable");
		assert.ok(!c.has("Back to Decky's own list") && c.has("Details: Volume Mixer"));
	}
});

t("the address is still there after a restart, and Framey's own one never stands in its place", async () => {
	const framey = () => ({ source: { id: "custom", url: "https://example.com/framey.json" }, custom_url: "https://example.com/framey.json" });
	const c = start(undefined, { catalog_sources: framey }, { fyDeckyOwnList: OWN });
	await c.open();
	assert.equal(c.last("catalog_list").source, "decky_stable");
	await address(c);
	assert.equal(c.box.querySelector("input").value, OWN);
	const fresh = start(undefined, { catalog_sources: framey });
	await fresh.open();
	await address(fresh);
	assert.equal(fresh.box.querySelector("input").value, "");
});

t("the chosen list is still there after a restart, with the same one press back", async () => {
	const c = start();
	await c.open();
	await choose(c, OWN);
	const again = start(undefined, {}, { ...c.w.localStorage });
	await again.open();
	assert.deepEqual([again.last("catalog_list").source, again.last("catalog_list").url], ["decky_custom", OWN]);
	assert.match(again.text(), /Decky: Custom/);
	await again.click("Back to Decky's own list");
	assert.equal(again.last("catalog_list").source, "decky_stable");
	const later = start(undefined, {}, { ...again.w.localStorage });
	await later.open();
	assert.equal(later.last("catalog_list").source, "decky_stable");
	const lost = start(undefined, {}, { fyDeckyCatalogSource: "custom" });
	await lost.open();
	assert.equal(lost.last("catalog_list").source, "decky_stable", "without an address there is no such list");
});

t("only Decky's ordinary list says what reading its plugins told", async () => {
	const c = start();
	await c.open();
	assert.match(c.text(), /Should work/);
	await choose(c, OWN);
	assert.doesNotMatch(c.text(), /Should work/);
	await c.click("Details: Volume Mixer");
	assert.doesNotMatch(c.text(), /Should work|Judged by reading/);
	assert.match(c.text(), /Not checked on Frame/);
});

t("a plugin of another list is not promised the switch for administrator rights", async () => {
	const c = start(plugin("SSH Switch"));
	await c.open();
	await c.click("Details: SSH Switch");
	assert.match(c.text(), /It has a switch for administrator rights/);
	await c.click("Back");
	await choose(c, OWN);
	await c.click("Details: SSH Switch");
	assert.match(c.text(), /only to plugins from Decky's ordinary list/);
	assert.doesNotMatch(c.text(), /It has a switch/);
});

t("another page opens the Store on a plugin of somebody's own list", async () => {
	const c = start();
	c.w.Framey.open = () => {};
	c.w.__S.K.openInDeckyStore("decky-7", { source: "decky_custom", url: OWN });
	await c.open();
	assert.deepEqual([c.last("catalog_details").source, c.last("catalog_details").url], ["decky_custom", OWN]);
});

run(tests);
