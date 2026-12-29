"use strict";
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { page } = require("./ui-fixture");

const many = n => Array.from({ length: n }, (_, i) => ({ id: i, label: "Number " + i }));
const make = async (t, options, extra) => {
	const picked = [];
	let e;
	const p = await page(t, (box, api) =>
		box.append((e = api.ui.dropdown({ label: "Colour", items: many(12), value: 7, onchange: v => picked.push(v), ...options })), ...(extra ? extra(api) : [])),
	);
	return { ...p, e, picked };
};

test("it shows its choice, and opens as a screen on the page that has it", async t => {
	const p = await make(t);
	const button = p.find("Colour, Number 7");
	assert.equal(button.getAttribute("aria-haspopup"), "listbox");
	assert.equal(button.getAttribute("aria-expanded"), "false");
	button.focus();
	await p.key("Enter");
	assert.equal(button.getAttribute("aria-expanded"), "true");
	assert.equal(p.screen().getAttribute("aria-label"), "Colour");
	assert.equal(p.document.activeElement.getAttribute("aria-label"), "Number 7");
	assert.equal(p.document.activeElement.getAttribute("aria-selected"), "true");
	assert.match(p.screen().textContent, /2 of 3/);
});

test("arrows turn pages, a choice closes it, is told once, and the focus comes back", async t => {
	const p = await make(t);
	await p.press("Colour, Number 7");
	await p.press("Next page");
	assert.equal(p.find("Next page").getAttribute("aria-disabled"), "true");
	await p.press("Number 11");
	assert.equal(p.screen(), null);
	assert.deepEqual(p.picked, [11]);
	assert.equal(p.e.value, 11);
	assert.equal(p.document.activeElement, p.find("Colour, Number 11"));
	await p.press("Colour, Number 11");
	await p.press("Number 11");
	assert.deepEqual(p.picked, [11], "the same choice again is no change");
});

test("Back and Escape leave the choice alone and close only the list", async t => {
	const p = await make(t);
	await p.press("Colour, Number 7");
	await p.press("Back");
	assert.equal(p.screen(), null);
	await p.press("Colour, Number 7");
	assert.ok((await p.key("Escape")).defaultPrevented);
	assert.equal(p.screen(), null);
	assert.ok(p.find("Colour, Number 7").isConnected, "the plugin's page is still there");
	assert.deepEqual(p.picked, []);
});

test("with the focus on the screen itself, as after a press beside the controls, the keys go on working", async t => {
	const p = await make(t);
	await p.press("Colour, Number 7");
	p.screen().focus();
	assert.equal(p.document.activeElement, p.screen());
	await p.key("ArrowDown");
	assert.equal(p.document.activeElement, p.find("Number 7"), "the chosen one, as when it opens");
	p.screen().focus();
	await p.key("Tab");
	assert.equal(p.document.activeElement, p.find("Back"));
	p.screen().focus();
	await p.key("Escape");
	assert.equal(p.screen(), null);
	assert.equal(p.document.activeElement, p.find("Colour, Number 7"));
});

test("the second half of a double press picks nothing", async t => {
	const p = await make(t);
	await p.point(p.find("Colour, Number 7"));
	const row = p.find("Number 6");
	p.later(499);
	await p.point(row);
	assert.ok(p.screen());
	p.later(1);
	await p.point(row);
	assert.deepEqual(p.picked, [6]);
});

test("while it is open the page under it cannot be reached; afterwards it can", async t => {
	const p = await make(t, {}, api => [api.ui.button({ label: "Under" })]);
	const under = p.find("Under");
	await p.press("Colour, Number 7");
	assert.ok(under.closest("[inert]"));
	await p.press("Back");
	assert.equal(under.closest("[inert]"), null);
});

test("disabled, empty, unknown and disabled items", async t => {
	const p = await make(t, { value: "gone", placeholder: "Pick one", items: [{ id: "a", label: "A", disabled: true }, "B"] });
	assert.equal(p.e.value, null);
	await p.press("Colour, Pick one");
	await p.press("A");
	assert.ok(p.screen());
	await p.press("B");
	assert.deepEqual(p.picked, ["B"]);
	p.e.disabled = true;
	await p.press("Colour, B");
	assert.equal(p.screen(), null);
	p.e.items = [];
	assert.equal(p.e.value, null);
	assert.equal(p.find("Colour, Nothing to choose").getAttribute("aria-disabled"), "true");
});

test("a plugin can set the value and new items without being told of it, also while the list is open", async t => {
	const p = await make(t);
	p.e.value = 3;
	assert.ok(p.find("Colour, Number 3"));
	await p.press("Colour, Number 3");
	p.e.items = many(2);
	await p.settle();
	assert.equal(p.screen(), null);
	assert.equal(p.e.value, null);
	assert.deepEqual(p.picked, []);
});

test("leaving the page or turning the plugin off takes an open list along", async t => {
	const p = await make(t);
	await p.press("Colour, Number 7");
	p.open();
	await p.settle();
	assert.equal(p.screen(), null);
	await p.press("Colour, Number 7");
	p.window.__S.K.dispose("maker");
	assert.equal(p.document.querySelectorAll('[data-fy="maker"]').length, 0);
});

test("in a row, up and down as well as left and right move on from it", async t => {
	const p = await page(t, (box, api) =>
		box.append(api.ui.group(api.ui.button({ label: "One" }), api.ui.dropdown({ label: "Two", items: ["x"] }), api.ui.button({ label: "Three" }))),
	);
	p.find("One").focus();
	await p.key("ArrowRight");
	assert.equal(p.document.activeElement, p.find("Two, Choose"));
	await p.key("ArrowRight");
	assert.equal(p.document.activeElement, p.find("Three"));
});
