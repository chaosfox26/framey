"use strict";
/* Another element or promise is another value; what a menu, a row and the card say; found by the review of row M10. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const { page } = require("./ui-fixture");

const make = async (t, name, options) => {
	let e;
	const p = await page(t, (box, api) => box.append((e = api.ui[name](options(api)))));
	return { ...p, e };
};

test("another button at the end of a row takes the place of the first", async t => {
	const p = await make(t, "row", api => ({ label: "Clock", end: api.ui.button({ label: "Stop" }) }));
	p.e.end = p.api.ui.button({ label: "Start" });
	assert.ok(p.find("Start"));
	assert.equal(p.find("Stop"), undefined);
	p.e.end = [p.api.ui.button({ label: "One" })];
	p.e.end = [p.api.ui.button({ label: "Two" })];
	assert.ok(p.find("Two"));
});

test("another picture of the maker's own, and another promise of one, are shown", async t => {
	const row = await make(t, "row", () => ({ label: "Clock" }));
	const drawn = alt => Object.assign(row.document.createElement("img"), { alt });
	row.e.icon = drawn("sun");
	row.e.icon = drawn("moon");
	assert.ok(row.e.querySelector("img[alt=moon]"));
	const p = await make(t, "picture", () => ({ label: "Cover", src: Promise.resolve("data:a") }));
	await p.settle();
	p.e.src = Promise.resolve("data:b");
	await p.settle();
	assert.equal(p.e.querySelector("img").getAttribute("src"), "data:b");
});

test("leaving the page from an inner menu is no choice, and no fault", async t => {
	const answers = [];
	const items = [{ label: "Sort", items: ["By name"] }, "Leave"];
	const p = await page(t, (box, api) =>
		box.append(
			api.ui.button({
				label: "Menu",
				onclick: () =>
					void api.ui.menu({ title: "Cat", items }).then(
						x => answers.push(x),
						x => answers.push(x.message),
					),
			}),
		),
	);
	await p.press("Menu");
	await p.arrive();
	await p.press("Sort");
	await p.press("Close");
	await p.pause();
	assert.deepEqual(answers, [null]);
});

test("words at the end of a row that is pressed are read out", async t => {
	const p = await make(t, "row", () => ({ label: "Covers", end: "9 pictures", onclick() {} }));
	assert.ok(p.find("Covers, 9 pictures"));
	p.e.end = "10 pictures";
	assert.ok(p.find("Covers, 10 pictures"));
});

test("the screen for an exact number says whose it is", async t => {
	const p = await make(t, "slider", () => ({ label: "Loud", exact: true }));
	await p.key("Enter", p.e);
	await p.arrive();
	assert.match(p.screen().textContent, /From your plugin: Maker/);
});

test("the lines of each kind on the card run alone, and show what they promise", async t => {
	const source = fs.readFileSync(path.join(__dirname, "../../starters/controls.js"), "utf8");
	const p = await page(t, () => {});
	const kinds = new p.window.Function("Framey", source + "\nreturn KINDS;")({
		register: () => ({ pages: { register() {} } }),
	});
	for (const [name, kind] of Object.entries(kinds)) {
		const box = p.document.createElement("div");
		p.box().replaceChildren(box);
		const lines = String(kind).split("\n").slice(1, -1).join("\n");
		assert.doesNotThrow(() => new p.window.Function("box", "api", lines)(box, p.api), name);
		await p.arrive();
		await p.arrive();
		if (name === "A list") assert.equal(box.querySelectorAll("[role='option']").length, 2);
	}
});
