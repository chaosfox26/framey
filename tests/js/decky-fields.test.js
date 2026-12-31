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

/* Types like a person: the page hears of it, and React does not take it for its own change. */
const type = (e, node, value) => {
	const { set } = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(node), "value");
	e.act(() => {
		set.call(node, value);
		node.dispatchEvent(new e.realm.Event("input", { bubbles: true }));
	});
};
const again = `const [n,set]=R.useState(0);window.again=()=>set(n+1);`;

withBoth(test, "a side menu opens with settings Framey does not know, and names each of them once", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`${again}return h(DFL.SidebarNavigation,{disableRouteReporting:true,somethingNew:1,pages:[{title:"First",content:h("p",null,"Text "+n)},{title:"Site",link:"https://example.com",content:null}]})`,
		),
	);
	assert.deepEqual(e.failures, []);
	e.act(() => e.realm.again());
	assert.equal(e.find("[role=tabpanel] p").textContent, "Text 1");
	e.click(e.all("[role=tab]")[1]);
	assert.equal(e.all("[role=tab]")[1].getAttribute("aria-selected"), "true");
	assert.deepEqual(e.host.status().unsupported.filter(name => name.startsWith("SidebarNavigation.")).sort(), [
		"SidebarNavigation.pages.link",
		"SidebarNavigation.props.disableRouteReporting",
		"SidebarNavigation.props.somethingNew",
	]);
});

for (const multiline of [false, true])
	withBoth(
		test,
		`a ${multiline ? "large " : ""}text field without a value keeps what was typed when its page is drawn again`,
		async (t, create) => {
			const e = await openPlugin(
				t,
				create,
				panel(
					`${again}return h("div",null,"Drawn "+n,h(DFL.TextField,{label:"Name",multiline:${multiline},onChange:window.again}),h(DFL.TextField,{label:"Address",multiline:${multiline},defaultValue:"example.com"}))`,
				),
			);
			const [name, address] = e.all("input,textarea");
			assert.equal(name.value, "");
			assert.equal(address.value, "example.com");
			type(e, name, "a");
			type(e, name, "ab");
			type(e, address, "example.org");
			e.act(() => e.realm.again());
			assert.match(e.text(), /Drawn 3/);
			assert.deepEqual([name.value, address.value], ["ab", "example.org"]);
			assert.deepEqual(e.all("input,textarea"), [name, address]);
			assert.deepEqual(e.warnings, []);
		},
	);

withBoth(test, "a text field with a value shows that value, also when the plugin empties it", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [value,set]=R.useState();window.give=set;return h(DFL.TextField,{value,onChange:event=>set(event.target.value.toUpperCase())})`,
		),
	);
	const field = e.find("input");
	type(e, field, "ab");
	assert.equal(field.value, "AB");
	e.act(() => e.realm.give("Example"));
	assert.equal(field.value, "Example");
	e.act(() => e.realm.give(undefined));
	assert.equal(field.value, "");
});

withBoth(test, "a slider shows its value, its unit and its explanation", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [value,set]=R.useState(15);window.give=set;return h(DFL.SliderField,{label:"Limit",description:"For each game",value,min:5,max:50,step:5,showValue:true,valueSuffix:" W",onChange:set})`,
		),
	);
	const slider = e.find("input[type=range]"),
		shown = () => e.find(".fy-decky-value").textContent;
	assert.equal(shown(), "15 W");
	assert.equal(slider.getAttribute("aria-valuetext"), "15 W");
	assert.equal(e.find("label").control, slider, "The label names the slider, not its number");
	assert.equal(e.find("label > span").textContent, "Limit");
	assert.equal(e.find("small").textContent, "For each game");
	type(e, slider, "20");
	assert.equal(shown(), "20 W");
	e.act(() => e.realm.give(0.1 + 0.2));
	assert.equal(shown(), "0.3 W");
	e.act(() => e.realm.give(undefined));
	assert.equal(e.find(".fy-decky-value"), null, "No number is made up");
});

withBoth(test, "a slider shows no number unless the plugin asks for it", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(`h(DFL.SliderField,{label:"Limit",value:15,min:0,max:50,valueSuffix:" W",onChange(){}})`),
	);
	assert.equal(e.text(), "Limit");
	assert.equal(e.find("input").hasAttribute("aria-valuetext"), false);
});

withBoth(test, "a button shows its label and its explanation, and only the button can be pressed", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [description,set]=R.useState();return h(DFL.ButtonItem,{label:"Delete all saves",description,onClick:()=>{window.said.push("run");set("Done")}},"Run")`,
			"window.said=[]",
		),
	);
	const button = e.find("button");
	assert.equal(button.textContent, "Run");
	assert.equal(e.text(), "Delete all savesRun");
	e.click(e.find(".fy-decky-field > span"));
	assert.deepEqual([...e.realm.said], []);
	e.click(button);
	assert.deepEqual([...e.realm.said], ["run"]);
	assert.equal(e.find("small").textContent, "Done");
	assert.equal(e.find("button"), button, "The button stays the same one while its explanation comes and goes");
	assert.equal(button.title, "");
	assert.deepEqual(e.host.status().unsupported, []);
});

withBoth(test, "a button with nothing beside it stays a plain button", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`h("main",null,h(DFL.ButtonItem,{onClick(){}},"Plain"),h(DFL.ButtonItem,{label:"Named",onClick(){}}),h(DFL.DialogButton,{label:"Words",description:"Hint"},"Dialog"))`,
		),
	);
	assert.deepEqual(
		e.all("button").map(node => node.textContent),
		["Plain", "Named", "Dialog"],
	);
	assert.equal(e.all("button")[0].parentElement.tagName, "MAIN");
	assert.equal(e.text(), "PlainNamedDialog", "No words are shown twice");
	assert.equal(e.all("button")[2].title, "Hint");
});
