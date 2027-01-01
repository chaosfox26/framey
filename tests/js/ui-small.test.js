"use strict";
/* The check box, the label with a value, the order and the colour. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { page } = require("./ui-fixture");

const make = async (t, name, options) => {
	const told = [];
	let e;
	const p = await page(t, (box, api) => box.append((e = api.ui[name]({ onchange: v => told.push(v), ...options }))));
	return { ...p, e, told };
};

test("check box: a press turns it over and tells the plugin; setting it does not", async t => {
	const p = await make(t, "check", { label: "Remember this" });
	const box = p.find("Remember this");
	assert.equal(box.getAttribute("role"), "checkbox");
	assert.equal(box.getAttribute("aria-checked"), "false");
	box.focus();
	await p.key(" ");
	assert.equal(box.getAttribute("aria-checked"), "true");
	p.e.value = false;
	assert.equal(box.getAttribute("aria-checked"), "false");
	p.e.disabled = true;
	await p.press(box);
	assert.deepEqual([p.told, p.e.value], [[true], false]);
});

test("a value beside its label changes in place, and is read as one thing", async t => {
	const p = await make(t, "value", { label: "Battery", value: "80%", onchange: undefined });
	const row = p.e.querySelector("[role='group']");
	assert.equal(row.getAttribute("aria-label"), "Battery: 80%");
	p.e.value = 0;
	assert.equal(p.e.querySelector("[role='group']"), row);
	assert.equal(row.getAttribute("aria-label"), "Battery: 0");
	p.e.value = null;
	assert.equal(row.getAttribute("aria-label"), "Battery: –");
});

const seven = ["One", "Two", "Three", "Four", "Five", "Six", "Seven"];
test("order: a row moves up and down, across pages too, with the focus on it", async t => {
	const p = await make(t, "order", { label: "Tiles", items: seven });
	await p.press("Tiles, One, Two, Three and 4 more");
	assert.equal(p.find("One up").getAttribute("aria-disabled"), "true");
	p.find("Four down").focus();
	await p.key("Enter");
	assert.deepEqual([...p.told.pop()], ["One", "Two", "Three", "Five", "Four", "Six", "Seven"]);
	assert.equal(p.document.activeElement, p.find("Four down"));
	await p.key("Enter");
	assert.match(p.screen().textContent, /2 of 2/);
	assert.equal(p.document.activeElement, p.find("Four down"));
	await p.key("Enter");
	assert.equal(p.find("Four down").getAttribute("aria-disabled"), "true");
	assert.equal(p.document.activeElement, p.find("Four up"), "the end is reached");
	await p.press("Back");
	assert.deepEqual([...p.e.value], ["One", "Two", "Three", "Five", "Six", "Seven", "Four"]);
	assert.equal(p.told.length, 2);
});

test("order: a saved order is followed; what is new goes to the end and what is gone is left out", async t => {
	const p = await make(t, "order", { label: "Tiles", items: ["a", "b", "c"], value: ["c", "gone", "a"] });
	assert.deepEqual([...p.e.value], ["c", "a", "b"]);
	p.e.value = ["b"];
	assert.deepEqual([...p.e.value], ["b", "a", "c"]);
	assert.deepEqual(p.told, []);
	p.e.items = ["only"];
	assert.equal(p.find("Tiles, only").getAttribute("aria-disabled"), "true", "nothing to put in order");
});

/* Rows with buttons of the plugin's own. */
const withButtons = async (t, more = {}) => {
	const pressed = [];
	const p = await make(t, "order", {
		label: "Tiles",
		items: seven,
		buttons: [
			{ label: "Rename", icon: "wrench", onclick: id => pressed.push("rename " + id) },
			{ label: "Remove", icon: "bin", onclick: id => (pressed.push("remove " + id), (p.e.items = p.e.items.filter(x => x !== id))) },
		],
		...more,
	});
	return Object.assign(p, { pressed });
};
test("order: the plugin's buttons stand in each row, and the arrows keep the first place", async t => {
	const p = await withButtons(t);
	await p.press("Tiles, One, Two, Three and 4 more");
	assert.equal(p.document.activeElement, p.find("One down"), "a careless press moves a row and removes nothing");
	const row = p.find("One down").parentNode;
	assert.deepEqual(
		[...row.querySelectorAll("[role='button']")].map(e => e.getAttribute("aria-label")),
		["One Rename", "One Remove", "One up", "One down"],
	);
	await p.press("Two Rename");
	assert.deepEqual([p.pressed, p.told], [["rename Two"], []], "it is told which row, and nothing moves");
	p.find("Two down").focus();
	await p.key("Enter");
	assert.equal(p.document.activeElement, p.find("Two down"), "moving goes on as without them");
});
test("order: a row that its button removes leaves the list open, with the next row at hand", async t => {
	const p = await withButtons(t);
	await p.press("Tiles, One, Two, Three and 4 more");
	p.find("Two Remove").focus();
	await p.key("Enter");
	assert.ok(p.screen(), "the list stays open");
	assert.equal(p.find("Two down"), undefined);
	assert.equal(p.document.activeElement, p.find("Three Remove"));
	assert.deepEqual(p.told, [], "the plugin did that itself");
	for (const name of ["Three", "Four", "Five", "Six", "Seven", "One"]) await p.press(p.find(name + " Remove"));
	assert.deepEqual([...p.e.value], []);
	assert.equal(p.document.activeElement, p.find("Back"));
	await p.press("Back");
	assert.equal(p.find("Tiles, Nothing here").getAttribute("aria-disabled"), "true");
});
test("order: the last page stays when its row goes, and one row alone can still be opened for its buttons", async t => {
	const p = await withButtons(t, { items: seven.slice(0, 6) });
	await p.press("Tiles, One, Two, Three and 3 more");
	await p.press("Next page");
	p.find("Six Remove").focus();
	await p.key("Enter");
	assert.ok(p.find("Five Remove"), "the page that is left");
	p.e.items = ["Only"];
	assert.equal(p.document.activeElement, p.find("Only Remove"));
	await p.press("Back");
	await p.press("Tiles, Only");
	assert.equal(p.document.activeElement, p.find("Back"), "nobody chose to remove anything yet");
	await p.press("Back");
	assert.equal(p.find("Tiles, Only").getAttribute("aria-disabled"), "false");
});
test("order: a row may have buttons of its own, or none, and one may rest", async t => {
	const p = await withButtons(t, {
		items: [{ id: 1, label: "One", buttons: [] }, { id: 2, label: "Two", buttons: [{ label: "Lock", icon: "bin", disabled: true, onclick: () => p.pressed.push("no") }] }, { id: 3, label: "Three" }],
	});
	await p.press("Tiles, One, Two, Three");
	assert.equal(p.find("One Rename"), undefined);
	assert.equal(p.find("Two Lock").getAttribute("aria-disabled"), "true");
	await p.press("Two Lock");
	await p.press("Three Rename");
	assert.deepEqual(p.pressed, ["rename 3"], "its id, not its name");
});
test("order: a mistake in the buttons is said in words", async t => {
	const one = { label: "A", icon: "bin", onclick() {} };
	for (const [buttons, says] of [
		[[one, one, one], /at most 2 buttons in a row.*api\.ui\.menu/],
		[[{ icon: "bin", onclick() {} }], /needs a label/],
		[[{ label: "A", onclick() {} }], /"A" needs an icon/],
		["bin", /buttons needs a list/],
	]) {
		const p = await withButtons(t, { buttons });
		assert.match(p.box().textContent, says);
	}
});

test("colour: chosen from the ones offered, and shown", async t => {
	const p = await make(t, "color", { label: "Light", value: "#FF0000" });
	assert.equal(p.e.value, "#ff0000");
	await p.press("Light, #ff0000");
	const blue = p.all("[role='option']").find(e => e.getAttribute("aria-label") === "Blue");
	await p.press(blue);
	assert.equal(p.screen(), null);
	assert.match(p.e.value, /^#[0-9a-f]{6}$/);
	assert.deepEqual(p.told, [p.e.value]);
	assert.ok(p.find("Light, Blue"));
});

test("colour: a mixed one is used only when it is said to be", async t => {
	const p = await make(t, "color", { label: "Light", value: "#ff0000" });
	const mix = async () => {
		await p.press("Light, #ff0000");
		await p.press("Mix your own");
		const hue = p.all("[role='slider']").find(e => e.getAttribute("aria-label") === "Colour");
		assert.equal(hue.getAttribute("aria-valuenow"), "0");
		hue.focus();
		await p.key("End", hue);
		await p.key("ArrowLeft", hue);
	};
	await mix();
	await p.press("Back");
	assert.equal(p.e.value, "#ff0000");
	await mix();
	await p.press("Use this colour");
	assert.equal(p.told.length, 1);
	assert.notEqual(p.e.value, "#ff0000");
	assert.equal(p.screen(), null);
});

test("colour: the plugin's own colours, and wrong ones said", async t => {
	const p = await make(t, "color", { label: "Light", value: null, items: [{ id: "#00ff00", label: "Go" }, "#123456"] });
	await p.press("Light, Choose");
	assert.deepEqual(p.all("[role='option']").map(e => e.getAttribute("aria-label")), ["Go", "#123456"]);
	await p.press("Go");
	p.e.value = "red";
	assert.match(p.box().textContent, /color "Light": "red" is not a colour such as "#5585ff"\./);
	p.e.value = "#5585ff";
	assert.ok(p.find("Light, #5585ff"));
});

test("colour: the same one again tells the plugin nothing", async t => {
	const p = await make(t, "color", { label: "Light", value: "#00ff00", items: [{ id: "#00ff00", label: "Go" }] });
	await p.press("Light, Go");
	await p.press("Go");
	assert.deepEqual(p.told, []);
});
