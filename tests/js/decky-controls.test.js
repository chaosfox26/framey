"use strict";
// Framey's @decky/ui controls alone, drawn by Framey's own view into a jsdom page.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { makeDom } = require("./harness");
const createFrameyViewRuntime = require("./decky-compat-source.cjs").loadView();
const { createFrameyDeckyControls } = require("../../decky_runtime/compat/decky-controls.js");

function setup(t) {
	const { window, document } = makeDom({ loadFiles: [] });
	t.after(() => window.close());
	const view = createFrameyViewRuntime(document, {
		onError(error) {
			throw error;
		},
	});
	const missing = [];
	const ui = createFrameyDeckyControls({
		React: view.React,
		realm: window,
		options: {},
		provider: (_name, supplied) => supplied,
		missing: name => missing.push(name),
		unsupported(name) {
			throw new Error("unsupported " + name);
		},
		navigation: {},
		menus: null,
		sidebar: null,
		dialogs: {},
		routes: null,
	});
	const box = document.createElement("div");
	document.body.append(box);
	const root = view.ReactDOM.createRoot(box);
	return {
		ui,
		box,
		missing,
		window,
		h: view.React.createElement,
		R: view.React,
		draw: element => {
			root.render(element);
			return box;
		},
		key: (node, key) => {
			const event = new window.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true });
			node.dispatchEvent(event);
			return event;
		},
	};
}

for (const control of ["Focusable", "Field", "DialogButton", "ButtonItem"])
	for (const handler of ["onClick", "onActivate", "onOKButton"])
		test(`${control} calls ${handler} once for a click`, t => {
			const e = setup(t);
			let calls = 0;
			e.draw(e.h(e.ui[control], { [handler]: () => calls++, label: "Tile" }, "Open"));
			(e.box.querySelector("button") ?? e.box.firstElementChild).click(); // A ButtonItem has its label beside it.
			assert.equal(calls, 1);
		});

for (const control of ["Focusable", "Field"])
	test(`${control} can be reached and pressed from the keyboard`, t => {
		const e = setup(t);
		let calls = 0;
		e.draw(e.h(e.ui[control], { onActivate: () => calls++, label: "Tile" }, e.h("input", { id: "inside" })));
		const tile = e.box.firstElementChild;
		assert.equal(tile.tabIndex, 0);
		assert.equal(tile.getAttribute("role"), "button");
		assert.equal(e.key(tile, "Enter").defaultPrevented, true);
		e.key(tile, " ");
		assert.equal(calls, 2);
		e.key(e.box.querySelector("#inside"), "Enter");
		e.key(tile, "a");
		assert.equal(calls, 2);
	});

test("one press never calls two handlers", t => {
	const e = setup(t),
		calls = [];
	e.draw(e.h(e.ui.Focusable, { onClick: () => calls.push("click"), onActivate: () => calls.push("activate") }));
	e.box.firstElementChild.click();
	assert.deepEqual(calls, ["click"]);
});

test("pressing something inside a tile does not also press the tile", t => {
	const e = setup(t),
		calls = [];
	e.draw(
		e.h(
			e.ui.Focusable,
			{ onActivate: () => calls.push("outer") },
			e.h(e.ui.Focusable, { id: "inner", onActivate: () => calls.push("inner") }, "Inner"),
			e.h("button", { id: "own", onClick: () => calls.push("own") }, "Own"),
			e.h("span", { id: "text" }, "Text"),
		),
	);
	for (const id of ["inner", "own", "text"]) e.box.querySelector("#" + id).click();
	assert.deepEqual(calls, ["inner", "own", "outer"]);
});

test("Focusable passes on its ref, class and ordinary page properties", t => {
	const e = setup(t),
		ref = e.R.createRef();
	let hovered = 0;
	e.draw(
		e.h(
			e.ui.Focusable,
			{ ref, className: "cover-grid", id: "tiles", "data-kind": "grid", onMouseOver: () => hovered++, "flow-children": "row" },
			"Tiles",
		),
	);
	const node = e.box.firstElementChild;
	assert.equal(ref.current, node);
	assert.deepEqual([...node.classList], ["fy-decky-focusable", "cover-grid"]);
	assert.equal(node.id, "tiles");
	assert.equal(node.dataset.kind, "grid");
	node.dispatchEvent(new e.window.MouseEvent("mouseover", { bubbles: true }));
	assert.equal(hovered, 1);
	assert.equal(node.hasAttribute("role"), false);
	assert.equal(node.hasAttribute("tabindex"), false);
});

test("a control reports, once, a button handler Framey cannot deliver", t => {
	const e = setup(t),
		element = () => e.h(e.ui.Focusable, { onOptionsButton() {}, onClick() {}, noFocusRing: true }, "Tile");
	e.draw(element());
	e.draw(element());
	assert.deepEqual(e.missing, ["DFL.Focusable.onOptionsButton"]);
});

test("a field without an action stays a label for the control inside it", t => {
	const e = setup(t);
	e.draw(e.h(e.ui.Field, { label: "Name", icon: e.h("i", { id: "mark" }) }, e.h("input", { type: "checkbox" })));
	assert.equal(e.box.firstElementChild.tagName, "LABEL");
	assert.ok(e.box.querySelector("#mark"));
	e.box.querySelector("span").click();
	assert.equal(e.box.querySelector("input").checked, true);
});

test("password fields hide what is typed", t => {
	const e = setup(t);
	e.draw(e.h(e.ui.TextField, { label: "Key", bIsPassword: true, type: "text", value: "synthetic" }));
	assert.equal(e.box.querySelector("input").type, "password");
	e.draw(e.h(e.ui.TextField, { label: "Name", value: "synthetic" }));
	assert.equal(e.box.querySelector("input").type, "text");
});

test("a dropdown of objects reports the option that was chosen", t => {
	const e = setup(t),
		one = { speed: 1 },
		two = { speed: 2 },
		chosen = [];
	const rgOptions = [
		{ data: one, label: "One" },
		{ data: two, label: "Two" },
	];
	e.draw(e.h(e.ui.Dropdown, { rgOptions, selectedOption: two, onChange: option => chosen.push(option) }));
	const select = e.box.querySelector("select");
	assert.equal(select.selectedOptions[0].textContent, "Two");
	select.selectedIndex = 0;
	select.dispatchEvent(new e.window.Event("change", { bubbles: true }));
	assert.equal(chosen[0], rgOptions[0]);
});

test("a dropdown still finds a saved value stored as text", t => {
	const e = setup(t);
	const rgOptions = [
		{ data: 30, label: "Slow" },
		{ data: 60, label: "Fast" },
	];
	e.draw(e.h(e.ui.Dropdown, { rgOptions, selectedOption: "60" }));
	assert.equal(e.box.querySelector("select").selectedOptions[0].textContent, "Fast");
});

test("the words beside a switch belong to the switch, not to the tile around it", t => {
	const e = setup(t),
		calls = [];
	e.draw(
		e.h(
			e.ui.Focusable,
			{ onActivate: () => calls.push("tile") },
			e.h(e.ui.ToggleField, { label: "Night", checked: false, onChange: on => calls.push("switch " + on) }),
			e.h(e.ui.Field, { label: "Only words" }),
		),
	);
	const [toggle, words] = e.box.querySelectorAll("label");
	toggle.querySelector("span").click();
	assert.deepEqual(calls, ["switch true"]);
	words.querySelector("span").click();
	assert.deepEqual(calls, ["switch true", "tile"]);
});

const gamepad = ["onGamepadFocus", "onGamepadBlur", "onCancelButton", "onMenuButton"];
for (const control of ["Focusable", "Field", "DialogButton", "ScrollPanel", "PanelSectionRow", "PanelSection"])
	test(`${control} reports the controller events Framey cannot send, once each`, t => {
		const e = setup(t),
			handlers = Object.fromEntries(gamepad.map(name => [name, () => {}]));
		for (let i = 0; i < 2; i++) e.draw(e.h(e.ui[control], { ...handlers, label: "A" + i }, "Text"));
		const name = control === "DialogButton" ? "Button" : control;
		assert.deepEqual(
			e.missing,
			gamepad.map(key => `DFL.${name}.${key}`),
		);
	});

for (const control of ["ToggleField", "SliderField", "TextField", "Toggle", "Dropdown"])
	test(`${control} reports every button handler it does not call`, t => {
		const e = setup(t),
			names = [...gamepad, "onActivate", "onOKButton", "onClick"],
			handlers = Object.fromEntries(names.map(name => [name, () => {}]));
		e.draw(e.h(e.ui[control], { ...handlers, label: "A", onChange() {} }));
		assert.deepEqual(
			e.missing,
			names.map(key => `DFL.${control}.${key}`),
		);
	});

test("clicking the words beside a switch presses a tile with onClick once, not twice", t => {
	const e = setup(t),
		calls = [];
	const draw = disabled =>
		e.draw(
			e.h(
				e.ui.Focusable,
				{ onClick: () => calls.push("tile") },
				e.h(e.ui.ToggleField, { label: "Night", checked: false, disabled, onChange: () => calls.push("switch") }),
			),
		);
	draw(false);
	e.box.querySelector("label span").click();
	assert.deepEqual(calls.sort(), ["switch", "tile"]);
	calls.length = 0;
	e.box.querySelector("input").click();
	assert.deepEqual(calls.sort(), ["switch", "tile"]);
	calls.length = 0;
	draw(true); // The browser passes no click on to a disabled switch, so this one must count.
	e.box.querySelector("label span").click();
	assert.deepEqual(calls, ["tile"]);
});

test("a text field tells the plugin when it is entered and left, where many plugins save", t => {
	const e = setup(t),
		heard = [];
	e.draw(
		e.h(e.ui.TextField, {
			value: "Example",
			onFocus: () => heard.push("focus"),
			onBlur: event => heard.push("blur " + event.target.value),
		}),
	);
	const input = e.box.querySelector("input");
	input.focus();
	input.blur();
	assert.deepEqual(heard, ["focus", "blur Example"]);
});

test("a plugin that goes through the running games still draws where Framey does not know them", t => {
	const { ui, missing } = setup(t);
	assert.deepEqual(ui.Router.RunningApps, []);
	assert.equal(ui.Router.MainRunningApp, undefined);
	assert.deepEqual(missing, ["Router.RunningApps", "Router.MainRunningApp"]);
});
