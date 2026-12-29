"use strict";
/* The Decky Store's compatibility check on a slow line: the service may work for ten minutes, the page never waits
   longer than 55 seconds for one answer. Until the service is done, the page says how far it is and can stop it. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { boot, entry, settle, wait } = require("./catalog-window-fixture.cjs");

const VERSIONS = [
	{ name: "2", identity: "version-two", hash: "c".repeat(64) },
	{ name: "1", identity: "version-one", hash: "b".repeat(64) },
];
const step = (extra = {}) => ({
	job: 4,
	id: "first",
	action: "check",
	version: "version-one",
	stage: "download",
	index: 2,
	total: 3,
	label: "Downloading",
	state: "running",
	measured: { done: 30e6, total: 75e6 },
	error: null,
	can_cancel: true,
	...extra,
});
const checked = {
	id: "first",
	format: "decky",
	read_only: true,
	version: "1",
	hash: "b".repeat(64),
	assessment: { not_executed: true, verified_sha256: true, architecture: "x86_64", reasons: [] },
};
const listed = (check, versions) => ({
	entry: entry("first", { format: "decky", read_only: true, versions: versions || [VERSIONS[1]], ...(check && { check }) }),
	origin: "downloaded",
});
const tell = async (c, value) => {
	c.w.__S.K.event("_core", "catalog_progress", value);
	await settle();
};
const pass = async (c, seconds) => {
	c.clock.tick(seconds * 1000);
	await settle();
};
const FAILED = /did not finish|did not reply|failed/i;
/* A check whose answer comes when the test says so. asked: each request for it. */
const slow = async (replies = {}) => {
	const done = wait(),
		asked = [];
	const c = boot(true, {
		catalog_details: () => listed(),
		catalog_assess: arg => {
			asked.push(arg);
			return done.reply;
		},
		...replies,
	});
	await c.open();
	await c.click("Details: Module first");
	await c.click("Inspect compatibility");
	await tell(c, step());
	return { c, done, asked };
};

test("on a slow line the check goes on after 55 seconds, says how far it is, and can still be stopped", async () => {
	const { c, done, asked } = await slow();
	assert.match(c.text(), /Downloading, 40%/);
	for (let minute = 0; minute < 9; minute++) {
		await pass(c, 60);
		assert.ok(!FAILED.test(c.text()), "after " + (minute + 1) + " minutes");
		assert.ok(c.has("Stop the check"));
	}
	await tell(c, step({ measured: { done: 60e6, total: 75e6 } }));
	assert.match(c.text(), /Downloading, 80%/);
	assert.ok(!asked[0].again && asked.slice(1).every(arg => arg.again === true), "one check, asked about again");
	assert.equal(asked.length, 10);
	await done.answer(checked);
	assert.ok(!c.has("Stop the check"));
	assert.ok(!FAILED.test(c.text()));
	assert.match(c.text(), /Its program is made for PC chips/);
	await pass(c, 600);
	assert.equal(asked.length, 10, "and then nothing keeps asking");
});

test("a service that never answers is not asked for ever", async () => {
	const { c, asked } = await slow();
	for (let turn = 0; turn < 20; turn++) await pass(c, 60);
	assert.ok(asked.length < 15);
	assert.ok(!c.has("Stop the check"));
	assert.match(c.text(), /The check did not finish/);
});

test("the check is found again after the page was left, and its result is shown", async () => {
	const { c, done, asked } = await slow();
	await c.click("Back");
	assert.ok(!c.has("Stop the check"));
	await c.click("Details: Module first");
	assert.match(c.text(), /Downloading, 40%/);
	assert.ok(c.has("Stop the check"));
	c.box.replaceChildren();
	await c.open(); // Another page of Framey was opened, and then the Store again.
	await c.click("Details: Module first");
	assert.match(c.text(), /Downloading, 40%/);
	assert.ok(c.has("Stop the check"));
	assert.equal(asked.length, 1);
	await done.answer(checked);
	assert.match(c.text(), /Its program is made for PC chips/);
	assert.ok(!c.has("Stop the check"));
});

test("a result that came while nobody looked is there when the page is opened again", async () => {
	const { c, done, asked } = await slow();
	await c.click("Back");
	c.box.replaceChildren();
	await done.answer(checked);
	await c.open();
	await c.click("Details: Module first");
	assert.match(c.text(), /Its program is made for PC chips/);
	assert.equal(asked.length, 1);
});

test("an ending without a result is told once: also when nobody looked, and never again", async () => {
	const { c, done } = await slow();
	await c.click("Back");
	c.box.replaceChildren();
	await done.answer({ error: "Example: the line was cut.", code: "network" });
	for (const told of [true, false]) {
		await c.open();
		await c.click("Details: Module first");
		assert.equal(c.text().includes("Example: the line was cut."), told);
		assert.ok(c.has("Inspect compatibility"));
		c.box.replaceChildren();
	}
});

test("a new window finds the running check of the version it was started for", async () => {
	let told = null;
	const { c, done, asked } = await slow({ catalog_details: () => listed(told, told && VERSIONS) });
	told = step();
	await c.rebuild();
	await c.click("Details: Module first");
	await tell(c, step());
	assert.equal(asked.at(-1).again, true);
	assert.equal(asked.at(-1).version_identity, "version-one");
	assert.match(c.text(), /Downloading, 40%/);
	assert.ok(c.has("Stop the check"));
	await done.answer(checked);
	assert.match(c.text(), /Its program is made for PC chips/);
	assert.ok(!FAILED.test(c.text()));
});

test("the check stops when asked, also before the first step was heard", async () => {
	for (const heard of [true, false]) {
		const done = wait(),
			stops = [];
		const c = boot(true, {
			catalog_details: () => listed(),
			catalog_assess: () => done.reply,
			catalog_job: arg => ({ job: arg.action === "check" ? step() : null }),
			catalog_cancel: arg => (stops.push({ ...arg }), { ok: true, job: arg.job }),
		});
		await c.open();
		await c.click("Details: Module first");
		await c.click("Inspect compatibility");
		if (heard) await tell(c, step());
		await c.click("Stop the check");
		assert.deepEqual(stops, [{ job: 4, action: "check" }]);
		assert.match(c.text(), /Stopping the check/);
		assert.ok(!c.has("Stop the check"), "once is enough");
		await done.answer({ error: "The check was stopped. Nothing was kept.", code: "cancelled" });
		assert.match(c.text(), /The check was stopped\. Nothing was kept\./);
		assert.ok(!FAILED.test(c.text()));
	}
});

test("a stop that did not get through is said and can be tried again", async () => {
	const { c } = await slow({ catalog_cancel: () => ({ error: "Example: not now." }) });
	await c.click("Stop the check");
	assert.match(c.text(), /Example: not now\./);
	assert.ok(c.has("Stop the check"));
	assert.match(c.text(), /Downloading, 40%/);
});

test("the steps of an install of the same plugin are not taken for the check's, nor the other way round", async () => {
	const { c } = await slow();
	await tell(c, step({ action: "import", measured: { done: 1, total: 100 } }));
	assert.match(c.text(), /Downloading, 40%/);
	const going = boot(true, { catalog_details: () => listed(), catalog_import: () => new Promise(() => {}) });
	going.w.FY_RUNTIME.decky_compat = { profile: 1, import: true };
	await going.open();
	await going.click("Details: Module first");
	await going.click("Review experimental import");
	await going.click("Import experimental profile");
	await tell(going, step({ action: "import", total: 5, measured: { done: 1, total: 4 } }));
	await tell(going, step({ measured: { done: 9, total: 10 } }));
	assert.match(going.text(), /Downloading, 25%/);
});
