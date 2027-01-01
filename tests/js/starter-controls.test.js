"use strict";
/* The card "Every control": each kind is there, draws itself without a fault, and stands beside the lines that ran. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const { page } = require("./ui-fixture");

const SOURCE = fs.readFileSync(path.join(__dirname, "../../starters/controls.js"), "utf8");
/* Runs the card as a plugin's file runs: with Framey, and what it registers belongs to the plugin on the screen. */
const card = async t => {
	const p = await page(t, () => {});
	const taken = [];
	p.window.navigator.clipboard = undefined;
	Object.defineProperty(p.window.navigator, "clipboard", {
		configurable: true,
		value: { writeText: async text => void taken.push(text) },
	});
	let given;
	const Framey = {
		el: p.window.Framey.el,
		register: made => {
			given = made;
			return p.api;
		},
	};
	new p.window.Function("Framey", "navigator", "document", SOURCE)(Framey, p.window.navigator, p.document);
	given.render(p.box());
	const kinds = new p.window.Function("Framey", "document", SOURCE + "\nreturn KINDS;")(
		{ ...Framey, register: () => ({ pages: { register() {} } }) },
		p.document,
	);
	return { ...p, taken, kinds };
};
const shown = p => p.document.querySelector("[role='dialog'],[data-fy-page]") || p.document.body;

test("every kind that a plugin can make is in it", async t => {
	const p = await card(t);
	const all = Object.values(p.kinds).map(String).join("\n");
	for (const name of Object.keys(p.api.ui)) assert.match(all, new RegExp(`\\bui\\.${name}\\(`), name);
});

test("each one draws itself, and nothing in it is refused", async t => {
	const p = await card(t);
	for (const [name, make] of Object.entries(p.kinds)) {
		const box = p.document.createElement("div");
		p.box().replaceChildren(box);
		make(box, p.api);
		await p.arrive();
		await p.arrive();
		assert.ok(box.childElementCount, name);
		assert.equal(box.querySelector(".fy-no,[aria-busy='true'].fy-w"), null, name + ": " + box.textContent);
	}
	assert.deepEqual(p.said, []);
});

test("one goes through them, and copies the lines that ran", async t => {
	const p = await card(t);
	await p.press("Show me every control");
	await p.arrive();
	await p.arrive();
	const press = async name => {
		[...shown(p).querySelectorAll("[role='button']")].find(e => e.textContent === name).click();
		await p.arrive();
	};
	await press("Next");
	await press("Copy");
	assert.match(p.taken[0], /^box\.append\(api\.ui\.toggle\(\{\n {2}label: "Light",/);
	assert.ok(shown(p).textContent.includes("Copied"));
	await press("Before");
	await press("Before");
	await press("Copy");
	assert.match(p.taken[1], /api\.ui\.group/, "from the first one it goes to the last");
});
