"use strict";
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { page } = require("./ui-fixture");

const make = async (t, name, options) => {
	let e;
	const p = await page(t, (box, api) => box.append((e = api.ui[name](options))));
	return { ...p, e, bar: () => e.querySelector("[role='progressbar']") };
};
const now = bar => bar.getAttribute("aria-valuenow");

test("progress shows how far, in a bar and in words", async t => {
	const p = await make(t, "progress", { label: "Copying", value: 3, max: 12, note: "Three of twelve" });
	assert.equal(p.bar().getAttribute("aria-label"), "Copying");
	assert.equal(now(p.bar()), "25");
	assert.match(p.e.textContent, /Copying.*25%.*Three of twelve/);
	const bar = p.bar();
	p.e.value = 6;
	p.e.note = "Half way";
	p.e.label = "Moving";
	assert.equal(p.bar(), bar, "an update does not draw it anew");
	assert.equal(now(bar), "50");
	assert.equal(bar.getAttribute("aria-label"), "Moving");
	assert.match(p.e.textContent, /Moving.*50%.*Half way/);
});

test("progress stays within its ends, and no number means working", async t => {
	const p = await make(t, "progress", { label: "Copying" });
	const working = () => p.bar().hasAttribute("data-working");
	assert.ok(working());
	assert.equal(now(p.bar()), null);
	assert.doesNotMatch(p.e.textContent, /%/);
	for (const [value, shown] of [[-5, "0"], [250, "100"], [33.4, "33"], [99.9, "99"]]) {
		p.e.value = value;
		assert.equal(now(p.bar()), shown);
		assert.equal(working(), false);
	}
	for (const value of [null, NaN, "soon"]) {
		p.e.value = value;
		assert.ok(working(), String(value));
	}
	p.e.max = 0;
	p.e.value = 0;
	assert.ok(working(), "nothing to do yet is not a number of percent");
});

test("the spinner says what is going on, in words that can change", async t => {
	const p = await make(t, "spinner", { label: "Looking for games" });
	const e = p.e.querySelector("[role='status']");
	assert.equal(e.textContent, "Looking for games");
	p.e.label = "Almost done";
	assert.equal(p.e.querySelector("[role='status']"), e);
	assert.equal(e.textContent, "Almost done");
	const plain = p.api.ui.spinner();
	assert.equal(plain.querySelector("[role='status']").getAttribute("aria-label"), "Working");
});
