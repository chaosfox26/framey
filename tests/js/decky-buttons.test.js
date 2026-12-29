"use strict";
// What a controller's buttons do on a plugin's page, offered to a pointer and a keyboard, in a real host.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { withBoth, openPlugin, panel } = require("./decky-renderers.cjs");

const open = (t, create, content, before) => openPlugin(t, create, panel(content, "window.said=[];" + (before ?? "")));
const point = (e, node) =>
	e.act(() => node.dispatchEvent(new e.realm.MouseEvent("pointerover", { bubbles: true, cancelable: true })));
// Pressed without `act`: Framey's menu is drawn at once and takes the focus.
const more = e => e.find(".fy-decky-more");
const listed = e => e.all("[role=menuitem]:not(.fy-decky-menu-cancel)").map(item => item.textContent);
const choose = (e, words) => {
	const item = e.all("[role=menuitem]").find(each => each.textContent === words);
	assert.ok(item, words + " is offered");
	e.click(item);
};
/* What the plugin wrote down, as plain text: it comes from another realm. */
const said = e => JSON.stringify(e.realm.said);

const TILE = `h(DFL.Focusable, { id: "page", onOptionsButton: () => said.push("options"), onOptionsActionDescription: "Sort" },
	h(DFL.DialogButton, { id: "tile", onClick: () => said.push("open"),
		onSecondaryButton: event => said.push("x " + event.detail.button + " " + event.currentTarget.id + " " + event.target.id),
		onSecondaryActionDescription: "Show QR code" }, "Open"),
	h("p", { id: "words" }, "Words"))`;

withBoth(test, "the button that is pointed at offers its actions and those around it, by name", async (t, create) => {
	const e = await open(t, create, TILE);
	assert.equal(more(e), null, "quiet until something is pointed at");
	point(e, e.find("#tile"));
	assert.ok(more(e));
	more(e).click();
	assert.deepEqual(listed(e), ["Show QR code", "Sort"]);
	choose(e, "Show QR code");
	assert.equal(said(e), '["x 3 tile tile"]');
	more(e).click();
	choose(e, "Sort");
	assert.equal(said(e), '["x 3 tile tile","options"]');
	e.click(e.find("#tile"));
	assert.equal(said(e), '["x 3 tile tile","options","open"]');
	assert.deepEqual(e.failures, []);
	assert.deepEqual([...e.host.status().unsupported], []);
});

withBoth(test, "a part without actions of its own offers those of the page around it", async (t, create) => {
	const e = await open(t, create, `h("div", null, ${TILE}, h("p", { id: "outside" }, "Outside"))`);
	point(e, e.find("#words"));
	more(e).click();
	assert.deepEqual(listed(e), ["Sort"]);
	choose(e, "Sort");
	point(e, e.find("#outside"));
	assert.equal(more(e), null);
});

withBoth(test, "always the handlers of the newest drawing, and none while the control is off", async (t, create) => {
	const e = await open(
		t,
		create,
		`const [n, set] = R.useState(0); return h("div", null,
			h("button", { id: "next", onClick: () => set(n + 1) }, "Next"),
			h(DFL.DialogButton, { id: "tile", disabled: n === 2, onMenuButton: () => said.push(n) }, "Tile"))`,
	);
	point(e, e.find("#tile"));
	e.click(e.find("#next"));
	more(e).click();
	choose(e, "Menu button");
	assert.equal(said(e), "[1]");
	e.click(e.find("#next"));
	point(e, e.find("#next"));
	point(e, e.find("#tile"));
	assert.equal(more(e), null);
});

withBoth(test, "a button that only onButtonDown waits for is offered when the plugin names it", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.Focusable, { id: "page", onButtonDown: event => said.push("down " + event.detail.button), onButtonUp: event => said.push("up " + event.detail.button),
			actionDescriptionMap: { [DFL.GamepadButton.BUMPER_LEFT]: "Previous page", [DFL.GamepadButton.OK]: "Choose", [DFL.GamepadButton.BUMPER_RIGHT]: undefined } }, "Page")`,
	);
	point(e, e.find("#page"));
	more(e).click();
	assert.deepEqual(listed(e), ["Previous page"]);
	choose(e, "Previous page");
	assert.equal(said(e), '["down 5","up 5"]');
	assert.deepEqual([...e.host.status().unsupported], []);
});

withBoth(test, "Escape goes back from the inside out, until a control has dealt with it", async (t, create) => {
	const e = await open(
		t,
		create,
		`return h(DFL.Focusable, { onCancelButton: () => said.push("outer") },
			h(DFL.Focusable, { onCancel: () => { said.push("inner"); return window.pass; } }, h("button", { id: "in" }, "In")))`,
	);
	assert.equal(e.press(e.find("#in"), "Escape").defaultPrevented, true);
	assert.equal(said(e), '["inner"]');
	e.realm.pass = false;
	e.press(e.find("#in"), "Escape");
	assert.equal(said(e), '["inner","inner","outer"]');
});

withBoth(test, "arrow keys are the direction pad, but not in a field that is written in", async (t, create) => {
	const e = await open(
		t,
		create,
		`return h(DFL.Focusable, { onGamepadDirection: event => { said.push(event.detail.button); return event.detail.button === 9; } },
			h("button", { id: "in" }, "In"), h("input", { id: "field" }))`,
	);
	assert.equal(e.press(e.find("#in"), "ArrowUp").defaultPrevented, true);
	assert.equal(e.press(e.find("#in"), "ArrowRight").defaultPrevented, false, "the page may still scroll");
	e.press(e.find("#field"), "ArrowUp");
	assert.equal(said(e), "[9,12]");
});

withBoth(test, "focus is told when it enters and leaves, not when it moves inside", async (t, create) => {
	const e = await open(
		t,
		create,
		`h("div", null, h(DFL.Focusable, { onGamepadFocus: () => said.push("in"), onGamepadBlur: () => said.push("out") },
			h("button", { id: "one" }, "One"), h("button", { id: "two" }, "Two")), h("button", { id: "away" }, "Away"))`,
	);
	for (const id of ["one", "two", "away"]) e.act(() => e.find("#" + id).focus());
	assert.equal(said(e), '["in","out"]');
});

withBoth(test, "a plugin's own ref still gets its element, once", async (t, create) => {
	const e = await open(
		t,
		create,
		`const own = R.useRef(null), [n, set] = R.useState(0), told = R.useCallback(node => { said.push(node ? node.id : "gone"); }, []);
		return h("div", null, h(DFL.Focusable, { id: "a", ref: own }), h(DFL.DialogButton, { id: "b", ref: told, onClick: () => { said.push(own.current.id); set(n + 1); } }, "B"))`,
	);
	e.click(e.find("#b"));
	assert.equal(said(e), '["b","a"]');
});

withBoth(test, "a handler that fails is written down, and the page stays", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.Focusable, { onCancel: () => { throw new Error("made up"); } }, h("button", { id: "in" }, "In"))`,
	);
	e.press(e.find("#in"), "Escape");
	assert.match(JSON.stringify(e.host.status()), /made up/);
	assert.ok(e.find("#in"));
});

withBoth(test, "a named button that Framey cannot offer is still said to be missing", async (t, create) => {
	const e = await open(t, create, `h(DFL.Focusable, { onButtonDown() {} }, "Page")`);
	assert.deepEqual([...e.host.status().unsupported], ["DFL.Focusable.onButtonDown"]);
});

withBoth(test, "a bundle may ask a control what it draws while nothing is drawn", async (t, create) => {
	const kinds = ["Focusable", "Field", "DialogButton"].map(name => `DFL.${name}.render({}).type`);
	const e = await open(t, create, `h("p", null, window.kinds.join())`, `window.kinds=[${kinds}];`);
	assert.equal(e.text(), "div,label,button");
});
