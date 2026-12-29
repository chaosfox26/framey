"use strict";
// The colour chooser, the carousel and the ready-made error frame from @decky/ui.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { RENDERERS, withBoth, openPlugin, panel } = require("./decky-renderers.cjs");

/* Dialogs look at what was drawn at once, so they are only tested with the renderer they are used with. */
const withFramey = (title, run) => test(title, t => run(t, RENDERERS["Framey's renderer"]));
const fine = e => {
	assert.equal(e.host.status().panel, "mounted");
	assert.deepEqual(e.host.status().unsupported, []);
	assert.deepEqual(e.host.status().errors, []);
	assert.deepEqual(e.warnings, []);
};

/* As CSS Loader and Brightness Bar open it. */
const chooser = props =>
	panel(
		`h(DFL.ButtonItem,{onClick:()=>DFL.showModal(h(DFL.ColorPickerModal,{onConfirm:color=>window.log.push(color),closeModal:()=>window.log.push("closed"),${props}}))},"Pick")`,
		"window.log=[]",
	);
const openChooser = async (t, create, props) => {
	const e = await openPlugin(t, create, chooser(props));
	e.click(e.find("main button"));
	return e;
};
const slider = (e, name) => e.all("dialog label").find(label => label.textContent.startsWith(name));
const move = (e, name, value) =>
	e.act(() => {
		const input = slider(e, name).querySelector("input");
		input.value = value;
		input.dispatchEvent(new e.realm.Event("input", { bubbles: true }));
	});
const press = (e, name) => e.click(e.all("dialog button").find(button => button.textContent === name));
const log = e => [...e.realm.log];

withFramey("the chosen colour is given back once, in the form Decky documents", async (t, create) => {
	const e = await openChooser(t, create, `title:"Bar colour",defaultH:210,defaultS:40,defaultL:60,defaultA:0.5`);
	assert.equal(e.find("dialog [role=heading]").textContent, "Bar colour");
	assert.deepEqual(
		["Colour", "Strength", "Brightness", "Opacity"].map(name => slider(e, name).querySelector("input").value),
		["210", "40", "60", "50"],
	);
	move(e, "Colour", "33");
	move(e, "Opacity", "80");
	assert.match(slider(e, "Opacity").textContent, /80 %/);
	press(e, "Use this colour");
	assert.deepEqual(log(e), ["hsla(33, 40%, 60%, 0.8)", "closed"]);
	assert.equal(e.find("dialog"), null);
	fine(e);
});

withFramey("leaving it takes nothing", async (t, create) => {
	const e = await openChooser(t, create, "defaultH:10");
	move(e, "Colour", "99");
	press(e, "Cancel");
	assert.deepEqual(log(e), ["closed"]);
	fine(e);
});

withFramey("an untouched colour is given back exactly, without rounding", async (t, create) => {
	const e = await openChooser(t, create, "defaultH:210.52,defaultS:33.3,defaultL:12.25,defaultA:0.333");
	press(e, "Use this colour");
	assert.equal(log(e)[0], "hsla(210.52, 33.3%, 12.25%, 0.333)");
	fine(e);
});

withFramey("without a colour, or with one that is none, it starts with a plain one", async (t, create) => {
	for (const props of ["", "defaultH:NaN,defaultS:undefined,defaultL:'much',defaultA:null"]) {
		const e = await openChooser(t, create, props);
		assert.equal(e.find("dialog [role=heading]").textContent, "Choose a colour");
		press(e, "Use this colour");
		assert.equal(log(e)[0], "hsla(0, 100%, 50%, 1)");
	}
	const e = await openChooser(t, create, "defaultH:900,defaultS:-5,defaultL:50,defaultA:7");
	press(e, "Use this colour");
	assert.equal(log(e)[0], "hsla(360, 0%, 50%, 1)");
});

const row = more =>
	panel(
		`const [n,set]=R.useState(20);window.count=set;return h(DFL.Carousel,{name:"Notes",nNumItems:n,nItemHeight:80,nHeight:90,
			fnGetColumnWidth:at=>100+at,fnGetId:at=>at*10,initialColumn:4,
			fnItemRenderer:id=>{window.drawn.add(id);return h("button",null,"Item "+id)}${more || ""}})`,
		"window.drawn=new Set()",
	);
const named = (e, name) => e.find(`button[aria-label="${name}"]`);
const here = e => e.find("[aria-current=true]").textContent;

withBoth(test, "the carousel starts where it is told, and its arrows go one further", async (t, create) => {
	const e = await openPlugin(t, create, row());
	assert.equal(e.find("[role=group]").getAttribute("aria-label"), "Notes");
	assert.equal(here(e), "Item 40");
	e.click(named(e, "Next"));
	assert.equal(here(e), "Item 50");
	e.click(named(e, "Previous"));
	e.click(named(e, "Previous"));
	assert.equal(here(e), "Item 30");
	assert.equal(e.find("[aria-current=true]").style.width, "103px");
	assert.equal(e.find("[aria-current=true]").style.height, "80px");
	fine(e);
});

withBoth(test, "arrow keys and the focus move it too, and it stops at its ends", async (t, create) => {
	const e = await openPlugin(t, create, row(",initialColumn:0"));
	assert.equal(named(e, "Previous").disabled, true);
	e.press(e.find("[aria-current=true] button"), "ArrowRight");
	assert.equal(here(e), "Item 10");
	e.act(() =>
		e
			.all("button")
			.find(button => button.textContent === "Item 20")
			.focus(),
	);
	assert.equal(here(e), "Item 20");
	for (let i = 0; i < 30; i++) e.press(e.find("[role=group]"), "ArrowRight");
	assert.equal(here(e), "Item 190");
	assert.equal(named(e, "Next").disabled, true);
	fine(e);
});

withBoth(test, "only what is near is drawn, and fewer items never leave it empty", async (t, create) => {
	const e = await openPlugin(t, create, row());
	assert.deepEqual([...e.realm.drawn], [20, 30, 40, 50, 60]);
	e.act(() => e.realm.count(2));
	assert.equal(here(e), "Item 10");
	e.act(() => e.realm.count(0));
	assert.equal(e.find("[aria-current=true]"), null);
	fine(e);
});

withBoth(test, "Decky's error frame says that a part broke, and can try again", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(`h("div",null,"before ",h(DFL.ErrorBoundary,null,h(Bad)))`, `window.bad=true;
			const Bad=()=>{if(window.bad)throw new Error("broken");return "fine"};`),
	);
	assert.equal(e.text(), "before This part of the plugin stopped working.Try again");
	e.click(e.find("button"));
	assert.equal(e.text(), "before This part of the plugin stopped working.Try again");
	e.realm.bad = false;
	e.click(e.find("button"));
	assert.equal(e.text(), "before fine");
	assert.equal(e.host.status().panel, "mounted");
	assert.deepEqual(e.host.status().unsupported, []);
});
