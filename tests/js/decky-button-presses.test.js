"use strict";
// A press on the controller itself, or on the key that stands for it, on a Decky plugin's page in a real host.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { withBoth, openPlugin, panel } = require("./decky-renderers.cjs");

const open = (t, create, content, before) => openPlugin(t, create, panel(content, "window.said=[];" + (before ?? "")));
/* What the plugin wrote down, as plain text: it comes from another realm. */
const said = e => {
	const all = JSON.stringify(e.realm.said);
	e.realm.said.length = 0;
	return all;
};
/* As fy-move.js hands on what Steam sent. */
const button = (e, number, repeat = false) => e.act(() => e.page.frameyButtons.press(number, repeat));
const named = (e, id) =>
	e.page.frameyButtons
		.named(e.find(id))
		.map(({ number, label }) => number + " " + label)
		.join(", ");
const focus = (e, id) => e.act(() => e.find(id).focus());

const TILE = `h(DFL.Focusable, { id: "page", onOptionsButton: () => said.push("sort"), onOptionsActionDescription: "Sort" },
	h(DFL.DialogButton, { id: "tile", onClick: () => said.push("open"), onOKActionDescription: "Open it",
		onSecondaryButton: event => said.push("x " + event.detail.button + " " + event.currentTarget.id),
		onSecondaryActionDescription: h("span", null, h("i", null), "Show ", "QR code") }, "Open"),
	h("button", { id: "plain" }, "Plain"), h("input", { id: "field" }))`;

withBoth(test, "a button reaches the marked part, or the nearest one around it, and only once", async (t, create) => {
	const e = await open(t, create, TILE);
	focus(e, "#tile");
	assert.equal(button(e, 3), true);
	assert.equal(button(e, 3, true), true, "held: the page has it, but it counts once");
	assert.equal(said(e), '["x 3 tile"]');
	assert.equal(button(e, 4), true);
	assert.equal(said(e), '["sort"]');
	focus(e, "#plain");
	assert.equal(button(e, 3), false, "nothing around it waits for X");
	assert.equal(button(e, 4), true);
	assert.equal(said(e), '["sort"]');
	assert.deepEqual(e.failures, []);
});

withBoth(test, "on a keyboard the letters are the buttons, but never where somebody writes", async (t, create) => {
	const e = await open(t, create, TILE);
	focus(e, "#tile");
	assert.equal(e.press(e.find("#tile"), "x").defaultPrevented, true);
	assert.equal(e.press(e.find("#tile"), "Y").defaultPrevented, true);
	assert.equal(said(e), '["x 3 tile","sort"]');
	assert.equal(e.press(e.find("#field"), "y").defaultPrevented, false);
	assert.equal(e.press(e.find("#tile"), "m").defaultPrevented, false, "nothing waits for Menu");
	const copy = new e.realm.KeyboardEvent("keydown", { key: "x", ctrlKey: true, bubbles: true, cancelable: true });
	e.act(() => e.find("#tile").dispatchEvent(copy));
	assert.equal(copy.defaultPrevented, false);
	assert.equal(said(e), "[]");
});

withBoth(test, "onButtonDown hears every button, without a description too, and is not called missing", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.Focusable, { onButtonDown: event => said.push("down " + event.detail.button), onButtonUp: event => said.push("up " + event.detail.button) },
			h("button", { id: "in", onClick: () => said.push("click") }, "In"))`,
	);
	focus(e, "#in");
	for (const number of [3, 7, 13]) button(e, number);
	assert.equal(said(e), '["down 3","up 3","down 7","up 7","down 13","up 13"]');
	for (const key of ["v", "PageUp", "PageDown", "Enter"]) e.press(e.find("#in"), key);
	assert.equal(said(e), '["down 13","up 13","down 5","up 5","down 6","up 6","down 1","up 1"]');
	assert.equal(e.press(e.find("#in"), "PageDown").defaultPrevented, false, "nobody said what it does: the page may scroll");
	assert.deepEqual([...e.host.status().unsupported], []);
});

withBoth(test, "onButtonDown hears A before the part is pressed, and may keep it", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.Focusable, { onButtonDown: event => { said.push(event.detail.button); if (window.keep) event.stopPropagation(); } },
			h(DFL.Focusable, { id: "tile", onActivate: () => said.push("tile") }, "Tile"))`,
	);
	e.press(e.find("#tile"), "Enter");
	assert.equal(said(e), '[1,"tile"]');
	e.realm.keep = true;
	assert.equal(e.press(e.find("#tile"), "Enter").defaultPrevented, true);
	assert.equal(said(e), "[1]");
});

withBoth(test, "a shoulder button that the plugin names is the plugin's alone", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.Focusable, { onButtonDown: event => { said.push(event.detail.button); }, actionDescriptionMap: { 5: "Previous", 6: "Next" } }, h("button", { id: "in" }, "In"))`,
	);
	assert.equal(e.press(e.find("#in"), "PageDown").defaultPrevented, true);
	const held = new e.realm.KeyboardEvent("keydown", { key: "PageDown", repeat: true, bubbles: true, cancelable: true });
	e.act(() => e.find("#in").dispatchEvent(held));
	assert.equal(held.defaultPrevented, true);
	assert.equal(said(e), "[6]");
});

withBoth(test, "what works here is named in the plugin's own words, before it is pressed", async (t, create) => {
	const e = await open(t, create, TILE);
	assert.equal(named(e, "#tile"), "1 Open it, 3 Show QR code, 4 Sort");
	assert.equal(named(e, "#plain"), "4 Sort");
	const two = await open(
		t,
		create,
		`h("div", null,
			h(DFL.DialogButton, { id: "quiet", onClick() {}, onOKActionDescription: "", onSecondaryButton() {}, onMenuActionDescription: "Nothing waits for it" }, "a"),
			h(DFL.Focusable, { onCancel() {}, onCancelActionDescription: "Close the tab" }, h("button", { id: "in" }, "b")),
			h(DFL.Focusable, { onCancelActionDescription: "Go back to the Store" }, h("button", { id: "false" }, "c")),
			h(DFL.DialogButton, { id: "off", disabled: true, onClick() {}, onOKActionDescription: "Open" }, "d"))`,
	);
	assert.equal(named(two, "#quiet"), "1 ", "no words for A on purpose, and none for X");
	assert.equal(named(two, "#in"), "2 Close the tab");
	assert.equal(named(two, "#false"), "", "Framey's own step back leads somewhere else");
	assert.equal(named(two, "#off"), "");
});

withBoth(test, "where a key means itself, it is not named as a button; the controller's still is", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.Focusable, { onOptionsButton() {}, onOptionsActionDescription: "Sort", onButtonDown() {}, actionDescriptionMap: { 5: "Previous" } },
			h("input", { id: "field" }), h("input", { id: "range", type: "range" }))`,
	);
	const by = (id, keys) => e.page.frameyButtons.named(e.find(id), keys).map(each => each.label).join();
	assert.equal(by("#field", true), "");
	assert.equal(by("#field", false), "Sort,Previous");
	assert.equal(by("#range", true), "Sort");
});

withBoth(test, "whoever shows the names hears when a part was drawn anew, until told to stop", async (t, create) => {
	const e = await open(
		t,
		create,
		`const [on, set] = R.useState(false); return h(DFL.Focusable, { onSecondaryButton: () => set(!on), onSecondaryActionDescription: on ? "Save order" : "Reorder" }, h("button", { id: "in" }, "In"))`,
	);
	let times = 0;
	const stop = e.page.frameyButtons.watch(() => times++);
	focus(e, "#in");
	assert.equal(named(e, "#in"), "3 Reorder");
	button(e, 3);
	assert.equal(named(e, "#in"), "3 Save order");
	assert.ok(times > 0);
	stop();
	times = 0;
	button(e, 3);
	assert.equal(times, 0);
});

withBoth(test, "a second press at once is no press on the row that came after", async (t, create) => {
	const e = await open(
		t,
		create,
		`const [rows, set] = R.useState(["A", "B", "C"]); return h("div", null, rows.map(name => h(DFL.DialogButton, { key: name, id: name,
			onSecondaryButton: () => { said.push(name); set(rows.filter(each => each !== name)); } }, name)))`,
	);
	let now = 1000;
	e.realm.performance.now = () => now;
	focus(e, "#A");
	button(e, 3);
	focus(e, "#B"); // As Framey does by itself.
	now += 200;
	assert.equal(button(e, 3), true);
	assert.equal(said(e), '["A"]');
	now += 400;
	button(e, 3);
	assert.equal(said(e), '["B"]');
	focus(e, "#C");
	e.press(e.find("#C"), "ArrowDown"); // Whoever moves on means what is marked then.
	button(e, 3);
	assert.equal(said(e), '["C"]');
});

withBoth(test, "a part is never named with the words of another part's action", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.Focusable, { onSecondaryButton: () => said.push("sort"), onSecondaryActionDescription: "Sort", onOptionsActionDescription: "Pin" },
			h(DFL.DialogButton, { id: "row", onSecondaryButton: () => said.push("delete"), onOptionsButton() {} }, "Row"))`,
	);
	focus(e, "#row");
	button(e, 3);
	assert.equal(said(e), '["delete"]');
	assert.equal(named(e, "#row"), "4 Pin", "words around a part count for it, as long as nothing else there has that button");
});

withBoth(test, "an action that fails later is written down as well", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.DialogButton, { id: "in", onSecondaryButton: async () => { throw new Error("made up"); } }, "In")`,
	);
	focus(e, "#in");
	assert.equal(button(e, 3), true);
	await new Promise(done => setImmediate(done));
	assert.deepEqual([...e.host.status().errors], ["made up"]);
});
