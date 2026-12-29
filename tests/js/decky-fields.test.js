"use strict";
// The smaller @decky/ui controls, in a real host.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { withBoth, openPlugin, panel } = require("./decky-renderers.cjs");

const fire = (e, node, name) => e.act(() => node.dispatchEvent(new e.realm.Event(name)));

withBoth(test, "a picture keeps its place, then shows, and starts again with a new one", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [src,set]=R.useState("data:image/png;base64,AA==");window.next=set;return h(DFL.SuspensefulImage,{src,suspenseWidth:"90px",style:{maxWidth:"85%"},onLoad:()=>{window.loads=(window.loads||0)+1}})`,
		),
	);
	assert.equal(e.find("[role=status]").style.width, "90px");
	assert.equal(e.find("img").style.display, "none");
	fire(e, e.find("img"), "load");
	assert.equal(e.find("[role=status]"), null);
	assert.equal(e.find("img").style.display, "");
	assert.equal(e.find("img").style.maxWidth, "85%");
	assert.equal(e.realm.loads, 1);
	e.act(() => e.realm.next("data:image/png;base64,AB=="));
	assert.match(e.text(), /Loading/);
	fire(e, e.find("img"), "error");
	assert.equal(e.text(), "This picture could not be loaded");
	assert.equal(e.find("img"), null);
	e.act(() => e.realm.next(""));
	assert.equal(e.text(), "This picture could not be loaded");
	assert.deepEqual(e.warnings, []);
});

withBoth(test, "a check box keeps its own tick and tells the plugin", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(`h(DFL.DialogCheckbox,{label:"Keep",description:"why",onChange:v=>window.said.push(v)})`, "window.said=[]"),
	);
	e.click(e.find("input"));
	assert.equal(e.find("input").checked, true);
	e.click(e.find("label span"));
	assert.equal(e.find("input").checked, false);
	assert.deepEqual([...e.realm.said], [true, false]);
	assert.equal(e.text(), "Keepwhy");
});

withBoth(test, "a check box follows the plugin's value when that changes", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(`const [on,set]=R.useState(false);window.set=set;return h(DFL.DialogCheckbox,{label:"x",checked:on})`),
	);
	e.act(() => e.realm.set(true));
	assert.equal(e.find("input").checked, true);
	e.click(e.find("input"));
	assert.equal(e.find("input").checked, false);
});

withBoth(test, "after a press by hand, a check box still follows the plugin back", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [on,set]=R.useState(false);window.set=set;return h(DFL.DialogCheckbox,{label:"x",checked:on,onChange:set})`,
		),
	);
	const box = () => e.find("input").checked;
	e.click(e.find("input"));
	assert.equal(box(), true);
	e.act(() => e.realm.set(false));
	assert.equal(box(), false, "the plugin clears what was ticked by hand");
	e.act(() => e.realm.set(true));
	e.click(e.find("input"));
	assert.equal(box(), false);
	e.act(() => e.realm.set(true));
	assert.equal(box(), true, "the plugin ticks what was cleared by hand");
	assert.deepEqual(e.warnings, []);
});

withBoth(test, "a check box takes anything that counts as yes, also when it is new at every drawing", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [n,set]=R.useState(1);window.set=set;return h(DFL.DialogCheckbox,{label:"x",checked:n?[n].filter(Boolean):0})`,
		),
	);
	assert.equal(e.find("input").checked, true);
	e.act(() => e.realm.set(2));
	assert.equal(e.find("input").checked, true);
	e.act(() => e.realm.set(0));
	assert.equal(e.find("input").checked, false);
	assert.deepEqual(e.warnings, []);
});

withBoth(test, "a check box the plugin controls shows only what the plugin says", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [on,set]=R.useState(false);return h("div",null,h(DFL.DialogCheckbox,{controlled:true,checked:on,onClick:()=>set(x=>!x),onChange:v=>set(v)}),h(DFL.DialogCheckbox,{controlled:true,checked:false,onChange:()=>{}}))`,
		),
	);
	const [follows, refuses] = e.all("input");
	e.click(follows);
	e.click(refuses);
	assert.equal(follows.checked, true);
	assert.equal(refuses.checked, false);
});

withBoth(test, "progress is shown in per cent, never past its ends, and the words beside it", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`h("div",null,h(DFL.ProgressBar,{nProgress:30,nTransitionSec:2}),h(DFL.ProgressBar,{nProgress:900}),h(DFL.ProgressBar,{nProgress:"x"}),h(DFL.ProgressBar,{indeterminate:true}),h(DFL.ProgressBarWithInfo,{label:"Copy",nProgress:5,sOperationText:"file 1",description:"slow"}),h(DFL.ProgressBarItem,{nProgress:6}))`,
		),
	);
	const bars = e.all("[role=progressbar]");
	assert.deepEqual(
		bars.map(bar => bar.getAttribute("aria-valuenow")),
		["30", "100", "0", null, "5", "6"],
	);
	assert.equal(bars[0].firstChild.style.width, "30%");
	assert.equal(bars[4].getAttribute("aria-label"), "Copy");
	assert.equal(e.text(), "Copyfile 1slow");
	assert.deepEqual(e.warnings, []);
	assert.deepEqual(e.host.status().unsupported, []);
});

withBoth(test, "a plain dialog and a row of controls draw what is inside", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`h("div",null,h(DFL.SimpleModal,{active:true},h(DFL.ModalPosition,null,"dialog ")),h(DFL.SimpleModal,{active:false},"hidden"),h(DFL.ControlsList,{alignItems:"right",spacing:"extra"},h("i",null,"a"),h("b",null,"b")))`,
		),
	);
	assert.equal(e.text(), "dialog ab");
	assert.equal(e.find(".fy-decky-controls").style.justifyContent, "flex-end");
	assert.deepEqual(e.host.status().unsupported, []);
	assert.deepEqual(e.warnings, []);
});

withBoth(test, "a plugin hears from both places when its page is out of sight and back", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`return h("p",null,String(DFL.useQuickAccessVisible()),"/",String(window.decky.useQuickAccessVisible()))`,
			`window.decky=window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit.connect(2,"Example")`,
		),
	);
	assert.equal(e.realm.decky.useQuickAccessVisible, e.realm.DFL.useQuickAccessVisible);
	assert.equal(e.text(), "true/true");
	e.show(false);
	assert.equal(e.text(), "false/false");
	e.show(true);
	assert.equal(e.text(), "true/true");
	assert.ok(e.listening() > 0);
	e.act(() => e.host.dispose());
	assert.equal(e.listening(), 0, "Nothing listens after the page is left");
});

withBoth(test, "a group in a menu shows its name, and its items work", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`h("button",{onClick:event=>DFL.showContextMenu(h(DFL.Menu,{label:"Menu"},h(DFL.MenuItem,null,"Plain"),h(DFL.MenuGroup,{label:"More"},h(DFL.MenuItem,{onSelected:()=>{window.chosen="inner"}},"Inner")),h(DFL.MenuGroup,{label:"Off",disabled:true},h(DFL.MenuItem,null,"Never"))),event.currentTarget)},"Open")`,
		),
	);
	const item = text => e.all("[role=menuitem]").find(node => node.textContent === text);
	// Pressed as a browser does it. Inside act, React 19 would draw the menu only afterwards.
	e.find("main button").click();
	assert.equal(e.find("[role=group]").getAttribute("aria-label"), "More");
	assert.equal(item("Never").disabled, true);
	assert.equal(item("Plain").disabled, false);
	e.press(e.page.activeElement, "ArrowDown");
	assert.equal(e.page.activeElement, item("Inner"));
	e.click(item("Inner"));
	assert.equal(e.realm.chosen, "inner");
	assert.equal(e.find("[role=menu]"), null);
	assert.deepEqual(e.failures, []);
});
