"use strict";
/* A problem that is reported under a code nobody counts is a problem nobody sees. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const { makeDom, ROOT } = require("./harness");

test("every problem code used by a window file is counted", t => {
	const files = fs.readdirSync(ROOT).filter(name => /^(inject|fy-[\w-]+)\.js$/.test(name));
	const used = new Set();
	for (const file of files)
		for (const [, code] of fs
			.readFileSync(path.join(ROOT, file), "utf8")
			.matchAll(/"((?:core|api|page|ui|picker)\.[a-z_]+_failed)"/g))
			used.add(code);
	assert.ok(used.size > 20);
	const env = makeDom();
	t.after(() => env.window.close());
	const core = env.window.__S.K;
	const before = new Map(core.diagnostics().map(row => [row.code, row.count]));
	const missed = [...used].filter(code => {
		core.diagnostic(code);
		const row = core.diagnostics().find(x => x.code === code);
		return !row || row.count !== (before.get(code) || 0) + 1;
	});
	assert.deepEqual(missed, []);
});
