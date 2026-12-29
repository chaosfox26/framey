"use strict";
// The file and folder picker when Framey is in its own window: whole names, not 14 letters a line.
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { boot, FILES, settle } = require("./window-fixture");
const LONG = "A folder with a long name ".repeat(9) + "END";
const open = async (t, files_list) => {
	const w = boot({ files_list, list: [], store: [], state_get: {}, maint_get: {} }, [...FILES, "fy-picker.js"]);
	t.after(() => w.close());
	await w.open("#modules");
	const answer = w.env.plugin("demo").pickFolder({ title: "Pick" });
	await settle();
	const view = w.d.querySelector('[role="dialog"]');
	const button = name => [...view.querySelectorAll('[role="button"]')].find(e => e.textContent === name);
	return { ...w, answer, view, button };
};
const folder = { root: "data", path: "", parent: null, roots: [{ id: "data", label: "data" }], entries: [{ name: LONG, type: "dir" }] };

test("a long name is shown whole on one page before it is opened", async t => {
	const w = await open(t, folder);
	assert.ok(w.view.classList.contains("fy-pick-window"));
	w.view.querySelector('[role="option"]').click();
	await settle();
	assert.equal(w.view.querySelector("[data-picker-details]").textContent, LONG);
	assert.equal(w.button("Next").getAttribute("aria-disabled"), "true");
	w.button("Cancel").click();
	assert.equal(await w.answer, null);
	assert.equal(w.d.querySelector(".fy-pick-window"), null);
});
test("a long error is shown whole on one page", async t => {
	const w = await open(t, { error: "This folder could not be read because the drive went away. ".repeat(4), code: "x" });
	assert.match(w.view.querySelector("[data-picker-details]").textContent, /went away\. $/);
	assert.equal(w.button("Next").getAttribute("aria-disabled"), "true");
});
