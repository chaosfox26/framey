"use strict";
/* How long the panel waits for each kind of service call. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const { makeDom, ROOT, TOK } = require("./harness");

const loader = fs.readFileSync(path.join(ROOT, "framey.py"), "utf8").replace(/\r/g, "");
const block = name => {
	const found = loader.match(new RegExp("\\n" + name + " = (?:frozenset\\(\\s*\\(|\\{)([\\s\\S]*?)\\n[)}]"));
	assert.ok(found, name + " is still in framey.py");
	return [...found[1].matchAll(/"([a-z_]+)"/g)].map(match => match[1]);
};
/* These take the loader's one-job-at-a-time lock, or go to the network, so a slow one is still working. */
const NETWORK = [
	"batch_plan",
	"catalog_assess",
	"catalog_details",
	"catalog_list",
	"decky_runtime_enable",
	"decky_runtime_remove",
	"fetch",
	"install",
	"maint_refresh",
	"notes",
	"settings_repair",
	"ver_list",
];
const waits = (t, method) => {
	const env = makeDom();
	t.after(() => env.window.close());
	const core = env.window.Framey._k(TOK);
	let reply;
	core.call(method, {}).then(value => (reply = value));
	return async ms => {
		env.clock.tick(ms);
		await new Promise(resolve => setImmediate(resolve));
		return reply;
	};
};

test("a job that downloads, installs or switches windows is not called failed after 15 seconds", async t => {
	const jobs = [...new Set([...block("JOBS"), ...block("LOCKED"), ...NETWORK])];
	assert.ok(jobs.includes("catalog_import") && jobs.includes("update") && jobs.includes("panel_launch"));
	const early = [];
	for (const method of jobs) if (await waits(t, method)(50000)) early.push(method);
	assert.deepEqual(early, []);
});

test("turning on Decky support or importing a plugin may take several minutes", async t => {
	for (const method of ["catalog_import", "decky_runtime_enable", "decky_runtime_remove", "catalog_install"])
		assert.equal(await waits(t, method)(599999), undefined, method);
});

test("an ordinary question still gives up after 15 seconds", async t => {
	const after = waits(t, "state_get");
	assert.equal(await after(14999), undefined);
	assert.match((await after(1)).error, /did not reply in 15 s/);
});
