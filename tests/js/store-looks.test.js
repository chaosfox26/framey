"use strict";
/* How a listed version was checked: in one line under its name, whole under All details, and never more than is known. */
const assert = require("node:assert/strict");
const test = require("node:test");
const { open: openHome } = require("./home-fixture");
const { boot, entry } = require("./catalog-window-fixture.cjs");

const KEYS = ["files", "package", "asks", "internet", "programs", "opened", "old", "large"];
const look = (changes = {}, more = {}) => ({
	day: "2026-12-31",
	checks: Object.fromEntries(KEYS.map(key => [key, { end: "fine", names: [], why: "", ...changes[key] }])),
	read: [],
	...more,
});
const RAIN = {
	id: "rain",
	name: "Rain Window",
	version: "1.0.0",
	eligible: true,
	compat: { state: "ok" },
	description: "Rain.",
	updated: "2024-06-01",
};
const home = async (t, looked) => {
	const rows = [{ ...RAIN, looked }];
	const env = await openHome(t, { catalog_list: { rows, origin: "network" } }, { more: ["fy-store-data.js"] });
	await env.press("Store");
	await env.press(/^Rain Window/);
	return env;
};
const full = async looked => {
	const item = entry("first", { version: "1.2.0", updated: "2024-06-01", looked });
	const c = boot(false, {
		catalog_list: () => ({ rows: [item], total: 1, origin: "downloaded" }),
		catalog_details: () => ({ entry: item, origin: "downloaded" }),
	});
	await c.open();
	await c.click("Details: Module first");
	return c;
};
/* All details has several pages. Stops at the one that has it, or at the last. */
const turnTo = async (c, label) => {
	await c.click("All details");
	for (let i = 0; i < 6 && !c.has(label); i++) await c.click("Next page");
	return c.has(label);
};
const whole = async looked => {
	const c = await full(looked);
	assert.ok(await turnTo(c, "Read: How it was checked"));
	await c.click("Read: How it was checked");
	return c.text();
};

test("one line says when it was checked and the worst that came out", async t => {
	const env = await home(t, look());
	const { looked } = env.window.__S.K.storeData.facts;
	const [note, fault, not_run] = ["note", "fault", "not_run"].map(end => ({ end }));
	for (const [changes, words] of [
		[{}, "nothing stood out"],
		[{ asks: note }, "1 thing to know"],
		[{ asks: note, internet: note }, "2 things to know"],
		[{ opened: not_run }, "1 check did not run"],
		[{ opened: not_run, files: not_run, asks: note }, "2 checks did not run"],
		[{ opened: fault, old: not_run }, "1 check went wrong"],
		[{ opened: fault, old: fault }, "2 checks went wrong"],
		[{ opened: { end: "splendid" } }, "1 check did not run"],
	])
		assert.equal(looked({ looked: look(changes) }), "Checked Dec 31, 2026: " + words);
	for (const nothing of [
		undefined,
		false,
		null,
		{},
		"yes",
		look({}, { day: "soon" }),
		look({}, { checks: {} }),
		look({}, { checks: null }),
	])
		assert.equal(looked({ looked: nothing }), "", JSON.stringify(nothing));
});

test("both Store pages say it in the place of the last change, which All details keeps", async t => {
	const env = await home(t, look({ opened: { end: "not_run" } }));
	assert.match(env.said(), /Version 1\.0\.0 · Checked Dec 31, 2026: 1 check did not run/);
	assert.ok(env.find("Install"), "it never stands in the way");
	const c = await full(look({ asks: { end: "note" } }));
	assert.match(c.text(), /v1\.2\.0 .*· Checked Dec 31, 2026: 1 thing to know/);
	for (const said of [env.said(), c.text()]) assert.doesNotMatch(said, /Last changed/);
	await c.click("All details");
	assert.match(c.text(), /Last changed in June 2024/);
	assert.match((await home(t, false)).said(), /Version 1\.0\.0 · Last changed in June 2024/);
});

test("All details names each check, what it found and why one did not run", async () => {
	const said = await whole(
		look({
			asks: { end: "note", names: ["administrator", "something-later"] },
			internet: { end: "note", names: ["example.org (main.js)"] },
			programs: { end: "fault", names: ["bin/tool (x86_64)"] },
			opened: { end: "not_run", why: "room" },
			large: { end: "not_run", why: "a-later-reason" },
		}),
	);
	for (const words of [
		"Version 1.2.0 was checked on Dec 31, 2026. That does not mean that it is safe.",
		"What it asks for: to know\n- Administrator rights\n- something-later",
		"Internet: to know\n- example.org (main.js)",
		"Programs: went wrong\n- bin/tool (x86_64)",
		"Opening and closing: did not run. There was no closed test room.",
		"Files over 1 MB: did not run",
		"Its files: the same as the listed ones",
		"Old calls: nothing stood out",
	])
		assert.ok(said.includes(words), words + "\nin: " + said);
	assert.ok(!said.includes("a-later-reason"));
});

test("a part with administrator rights is said not to have been started", async () => {
	const said = await whole(look({ asks: { end: "note", names: ["administrator"] } }));
	assert.ok(
		said.includes(
			"Opening and closing: worked in the closed test room, but its part with administrator rights was not started there",
		),
		said,
	);
});

test("who read the code: a person by the given name, an AI as an AI, or nobody yet", async () => {
	const NOBODY = "No person has written down yet that they read this version.";
	assert.ok((await whole(look())).includes(NOBODY));
	const ai = await whole(
		look({}, { read: [{ by: "ai", name: "Made-up Model", day: "2026-12-30", not_read: ["tests/", "docs/"] }] }),
	);
	assert.ok(
		ai.includes(
			"An AI (Made-up Model) read the code on Dec 30, 2026. That is not a person's judgement. Not read: tests/, docs/.",
		),
		ai,
	);
	assert.ok(ai.includes(NOBODY), "an AI is not a person");
	const both = await whole(
		look(
			{},
			{
				read: [
					{ by: "person", name: "somebody", day: "2026-12-30" },
					{ by: "person", name: "", day: "2026-12-29" },
				],
			},
		),
	);
	assert.ok(both.includes("somebody read the code on Dec 30, 2026."));
	assert.ok(both.includes("A person read the code on Dec 29, 2026."));
	assert.ok(!both.includes(NOBODY) && !both.includes("An AI"));
});

test("nothing on record is said under All details alone, and not known is not said at all", async t => {
	assert.doesNotMatch((await home(t, false)).said(), /Checked/);
	assert.ok((await whole(false)).includes("Nothing is written down about a check of this version."));
	const c = await full(undefined);
	assert.doesNotMatch(c.text(), /Checked /);
	assert.ok(!(await turnTo(c, "Read: How it was checked")));
});

test("no word promises that a plugin is safe", async () => {
	const said = await whole(look());
	assert.doesNotMatch(said.replace("That does not mean that it is safe.", ""), /safe|approved|trust|verified|passed/i);
});
