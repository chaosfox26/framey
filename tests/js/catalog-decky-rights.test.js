"use strict";
// What the Decky Store says about a plugin with a switch for administrator rights. Installing it is an ordinary install.
const assert = require("assert");
const { boot, entry, run } = require("./catalog-window-fixture.cjs");
const tests = [];
const t = (name, check) => tests.push([name, check]);
const HASH = "123456789abc".padEnd(64, "0");
const MARK = /It has a switch for administrator rights, off at first/;

const shown = async ({ reply = { ok: "first" }, installed = null } = {}) => {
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
	c.w.FY_RUNTIME.decky_compat = { profile: 1, import: true };
	c.w.sessionStorage.fyDeckyShows = "all";
	await c.open();
	await c.click("Details: Example");
	await c.look();
	c.card = c.text();
	return c;
};

t("the card says it before the install, and the install asks and sends nothing about it", async () => {
	const c = await shown();
	assert.match(c.card, MARK);
	assert.match(c.card, /With it on, the plugin can do everything on this headset/);
	await c.click("Install");
	assert.equal(c.sent("catalog_import").length, 1);
	assert.ok(!("administrator" in c.sent("catalog_import")[0].arg));
});

t("an update is an ordinary update too", async () => {
	const c = await shown({ installed: {} });
	await c.click("Update");
	assert.equal(c.sent("catalog_import").length, 1);
});

run(tests);
