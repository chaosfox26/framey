"use strict";
/* Small things that the older kinds learned: drawings, marks beside a tab's name, groups in a choice, a field that can be
   emptied, and a colour that lets something through. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { page } = require("./ui-fixture");

const make = async (t, name, options) => {
	let e;
	const told = [];
	const p = await page(t, (box, api) => box.append((e = api.ui[name]({ ...options, onchange: x => told.push(x) }))));
	return { ...p, e, told };
};

test("a button, a switch and a slider take a drawing, and keep their name", async t => {
	for (const name of ["button", "toggle", "slider"]) {
		const p = await make(t, name, { label: "Fan", icon: "fan" });
		assert.ok(p.e.querySelector(".fy-ui-i svg"), name);
		assert.equal(p.e.getAttribute("aria-label") || p.e.textContent, "Fan");
		const plain = await make(t, name, { label: "Fan" });
		assert.equal(plain.e.querySelector(".fy-ui-i"), null);
	}
});

test("tabs and sections show a drawing and a small mark, and read the mark out", async t => {
	for (const name of ["tabs", "sections"]) {
		const items = [
			{ label: "News", icon: "globe", badge: 3, render: box => box.append("Three") },
			{ label: "Old", render: box => box.append("None") },
		];
		const p = await make(t, name, { items });
		const [news, old] = p.all("[role='tab']");
		assert.equal(news.getAttribute("aria-label"), "News, 3");
		assert.ok(news.querySelector("svg"));
		assert.equal(old.querySelector("svg"), null);
		assert.equal(old.getAttribute("aria-label") || old.textContent, "Old");
	}
});

test("a choice may have groups, and each thing says which one it is in", async t => {
	const p = await make(t, "dropdown", {
		label: "Font",
		items: ["Plain", { label: "Fancy", items: ["Curly", { id: "g", label: "Gothic" }] }],
	});
	await p.press(p.all("[role='button']")[0]);
	const names = p.all("[role='option']").map(x => x.textContent);
	assert.deepEqual(names, ["Plain", "CurlyFancy", "GothicFancy"]);
	await p.press(p.all("[role='option']")[2]);
	assert.deepEqual([p.e.value, p.told], ["g", ["g"]]);
});

test("a field can be emptied with one press, and only while there is something in it", async t => {
	const p = await make(t, "text", { label: "Search", value: "cat", clear: true });
	const out = p.find("Clear");
	assert.equal(out.style.visibility, "");
	await p.press("Clear");
	assert.deepEqual([p.e.value, p.told], ["", [""]]);
	assert.equal(out.style.visibility, "hidden");
	assert.equal(p.document.activeElement, p.e.querySelector("input"));
	p.e.value = "dog";
	assert.equal(out.style.visibility, "");
	assert.equal((await make(t, "text", { label: "Search", value: "cat" })).find("Clear"), undefined);
});

test("a colour may let something through", async t => {
	const p = await make(t, "color", { label: "Glass", value: "#5585ff80", alpha: true });
	await p.press(p.all("[role='button']")[0]);
	await p.press("Mix your own");
	const sliders = p.all("[role='slider']");
	assert.equal(sliders.length, 4);
	assert.equal(sliders[3].getAttribute("aria-valuenow"), "50");
	await p.key("Home", sliders[3]);
	await p.press("Use this colour");
	assert.match(p.e.value, /^#[0-9a-f]{6}00$/);
	p.e.value = "#FFFFFF";
	assert.equal(p.e.value, "#ffffff", "one without it is still a colour");
	const plain = await make(t, "color", { label: "Wall", value: "#5585ff80" });
	assert.match(plain.e.textContent, /is not a colour/);
});

test("a picture in the row may be drawn by the plugin", async t => {
	const p = await make(t, "pictures", { items: [{ label: "One", render: box => box.append("1") }] });
	assert.match(p.find("One").textContent, /1One/);
});
