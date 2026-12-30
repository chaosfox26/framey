"use strict";
// What the Decky Store says about a plugin that gets administrator rights: one warning, and one press as the whole yes.
const assert = require("assert");
const { boot, entry, run } = require("./catalog-window-fixture.cjs");
const tests = [];
const t = (name, check) => tests.push([name, check]);
const HASH = "123456789abc".padEnd(64, "0");
const WARNING = /It needs administrator rights: it can change the headset's whole network\./;
const USUAL = /can do anything you can do/;

const shown = async (rights, { reply = { ok: "first" }, installed = "" } = {}) => {
	const version = (name, hash) => ({ name, identity: "version-" + name, hash });
	const item = entry("first", {
		name: "Example",
		format: "decky",
		read_only: true,
		version: "2",
		hash: HASH,
		versions: [version("2", HASH), version("1", "b".repeat(64))],
		...(installed && {
			installed: true,
			installed_version: "1",
			catalog_managed: true,
			update_available: true,
			...installed,
		}),
	});
	const assessment = {
		not_executed: true,
		verified_sha256: true,
		root_required: true,
		native_binaries: [],
		has_frontend: true,
		own_scripts: 2,
		programs: { why: "", needs: [], words: [] },
	};
	const replies = {
		catalog_list: () => ({ rows: [item], total: 1, origin: "downloaded" }),
		catalog_details: () => ({ entry: item, origin: "downloaded" }),
		catalog_assess: () => ({ id: "first", format: "decky", read_only: true, version: "2", hash: HASH, assessment }),
		catalog_import: () => reply,
	};
	/* The check for a person's own press is on, as on a headset. */
	const c = boot(true, replies, {}, "auto");
	c.w.FRAMEY_DECKY_HELD = {};
	c.w.FRAMEY_DECKY_RIGHTS = rights;
	c.w.FY_RUNTIME.decky_compat = { profile: 1, import: true };
	c.w.sessionStorage.fyDeckyShows = "all";
	await c.open();
	await c.click("Details: Example");
	await c.look();
	c.card = c.text();
	return c;
};

t("the card says it, one warning stands before the yes, and the yes names the right", async () => {
	const c = await shown({ [HASH]: "network" });
	assert.match(c.card, /Needs administrator rights/);
	await c.click("Install");
	assert.match(c.text(), WARNING);
	assert.match(c.text(), /You can remove it at any time/);
	assert.doesNotMatch(c.text(), USUAL, "one warning, not two");
	assert.equal(c.sent("catalog_import").length, 0);
	await c.click("Install anyway");
	assert.equal(c.sent("catalog_import").length, 0, "a script pressed it");
	await c.byHand("Install anyway");
	assert.equal(c.sent("catalog_import").length, 1);
	assert.equal(c.sent("catalog_import")[0].arg.administrator, "network");
});

t("Cancel sends nothing", async () => {
	const c = await shown({ [HASH]: "network" });
	await c.click("Install");
	await c.click("Cancel");
	assert.equal(c.sent("catalog_import").length, 0);
});

t("a package that is not on Framey's list stays out, whatever is listed beside it", async () => {
	for (const rights of [{}, { ["c".repeat(64)]: "network" }, undefined]) {
		const c = await shown(rights);
		assert.match(c.card, /Needs administrator rights\. That is coming/);
		assert.ok(!c.has("Install"));
	}
});

t("without the part of Framey that gives rights, the answer says what to do", async () => {
	const error = "Framey needs your password once for this. Open the newest Framey App on your computer.";
	const c = await shown({ [HASH]: "network" }, { reply: { error, code: "administrator_missing" } });
	await c.click("Install");
	await c.byHand("Install anyway");
	assert.ok(c.text().includes("Framey needs your password once"), c.text());
});

t("an update asks again only when the new version needs more than the plugin has", async () => {
	for (const [has, warns] of [
		["network", false],
		["", true],
	]) {
		const c = await shown({ [HASH]: "network" }, { installed: { installed_right: has } });
		await c.click("Update");
		assert.equal(WARNING.test(c.text()), warns, c.text());
		assert.equal(c.has("Install anyway"), warns);
		assert.equal(c.sent("catalog_import").length, warns ? 0 : 1);
		if (warns) await c.byHand("Install anyway");
		assert.equal(c.sent("catalog_import")[0].arg.administrator, "network");
	}
});

run(tests);
