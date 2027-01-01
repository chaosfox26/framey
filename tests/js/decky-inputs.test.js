"use strict";
// What Decky's sliders, choice lists, text fields and rows promise beyond a value, in a real host.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { withBoth, openPlugin, panel } = require("./decky-renderers.cjs");

const said = "window.said=[]";
const open = (t, create, content, before = said) => openPlugin(t, create, panel(content, before));
const type = (e, node, value) =>
	e.act(() => {
		// React notices a new value only when it comes past its own setter.
		Object.getOwnPropertyDescriptor(Object.getPrototypeOf(node), "value").set.call(node, value);
		node.dispatchEvent(new e.realm.Event("input", { bubbles: true }));
	});
const choose = (e, index) =>
	e.act(() => {
		const select = e.find("select");
		select.selectedIndex = index;
		select.dispatchEvent(new e.realm.Event("change", { bubbles: true }));
	});
const heard = e => JSON.parse(JSON.stringify(e.realm.said));
const button = (e, words) => e.all("button").find(node => node.textContent === words);
/* Compared here, because a failed comparison of page elements writes out the whole page. */
const same = (one, two, words) => assert.ok(one === two, words);
const fine = e => assert.deepEqual([e.warnings, e.failures], [[], []]);

/* ---------- sliders ---------- */

const MARKS = `const [value,set]=R.useState(1);return h(DFL.SliderField,{label:"Strength",value,min:0,max:2,notchCount:3,notchTicksVisible:true,
	notchLabels:[{notchIndex:0,label:"Low"},{notchIndex:1,label:"Middle"},{notchIndex:2,label:"High"}],onChange:v=>{window.said.push(v);set(v)}})`;

withBoth(test, "a slider shows its marks with their words, and a press on a word goes there", async (t, create) => {
	const e = await open(t, create, MARKS);
	assert.equal(e.all(".fy-decky-tick").length, 3);
	const words = e.all(".fy-decky-mark");
	assert.deepEqual(
		words.map(node => node.textContent),
		["Low", "Middle", "High"],
	);
	assert.deepEqual(
		e.all(".fy-decky-tick").map(node => node.style.left),
		["0%", "50%", "100%"],
	);
	const slider = e.find("input[type=range]");
	assert.equal(slider.getAttribute("aria-valuetext"), "Middle", "A screen reader hears the word, not the number");
	e.click(words[2]);
	assert.deepEqual(heard(e), [2]);
	assert.equal(slider.value, "2");
	assert.equal(slider.getAttribute("aria-valuetext"), "High");
	fine(e);
});

withBoth(test, "more marks than fit: some words are left out, and the chosen one is said beside the label", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.SliderField,{label:"Look ahead",value:6,min:0,max:45,step:3,notchCount:16,notchTicksVisible:true,
			notchLabels:Array.from({length:16},(_,i)=>({notchIndex:i,label:i*3+" milliseconds"})),onChange(){}})`,
	);
	const words = e.all(".fy-decky-mark").map(node => node.textContent);
	assert.ok(words.length < 8, words.join());
	assert.equal(words[0], "0 milliseconds");
	assert.equal(words.at(-1), "45 milliseconds");
	assert.equal(e.all(".fy-decky-tick").length, 16);
	assert.equal(e.find(".fy-decky-value").textContent, "6 milliseconds");
	fine(e);
});

withBoth(test, "words that stand close together, or long ones at an edge, never run into each other", async (t, create) => {
	const e = await open(
		t,
		create,
		`h("div",null,...[[[0,"0 ms"],[3,"9 ms"],[6,"18 ms"],[9,"27 ms"],[12,"36 ms"],[15,"45 ms"]],[[0,"Off"],[12,"Nearly everything"],[15,"Everything there is"]],[[0,"Low"],[7,"In the middle"],[15,"High"]]].map((all,key)=>
			h(DFL.SliderField,{key,value:0,min:0,max:15,notchCount:16,notchLabels:all.map(([notchIndex,label])=>({notchIndex,label})),onChange(){}})))`,
	);
	const shown = e.all(".fy-decky-field").map(field => [...field.querySelectorAll(".fy-decky-mark")].map(node => node.textContent));
	assert.deepEqual(shown, [
		["0 ms", "18 ms", "45 ms"],
		["Off", "Everything there is"],
		["Low", "In the middle", "High"],
	]);
	fine(e);
});

withBoth(test, "a word too long for its half of the line is said in full beside the label", async (t, create) => {
	const long = "Everything there is, and then some more";
	const e = await open(
		t,
		create,
		`h(DFL.SliderField,{label:"How much",value:1,min:0,max:1,notchCount:2,notchLabels:[{notchIndex:0,label:"Nothing at all, not even a bit"},{notchIndex:1,label:"${long}"}],onChange(){}})`,
	);
	assert.equal(e.find(".fy-decky-value")?.textContent, long);
	fine(e);
});

withBoth(test, "a slider can be put back, and the button says to what", async (t, create) => {
	const e = await open(
		t,
		create,
		`const [value,set]=R.useState(50);return h(DFL.SliderField,{label:"Size",value,min:0,max:100,step:5,showValue:true,valueSuffix:"%",resetValue:50,onChange:v=>{window.said.push(v);set(v)}})`,
	);
	const back = button(e, "Reset to 50%");
	assert.equal(back.style.visibility, "hidden", "There is nothing to put back yet");
	type(e, e.find("input"), "70");
	assert.equal(back.style.visibility, "");
	e.click(back);
	assert.deepEqual(heard(e), [70, 50]);
	assert.equal(e.find("input").value, "50");
	same(e.page.activeElement, e.find("input"), "The button goes, so the ring is on the slider");
	fine(e);
});

withBoth(test, "a slider stops only where the plugin allows it", async (t, create) => {
	const e = await open(
		t,
		create,
		`const [value,set]=R.useState(10);return h(DFL.SliderField,{label:"Speed",value,min:0,max:100,validValues:v=>v%10===0&&v!==50,onChange:v=>{window.said.push(v);set(v)}})`,
	);
	const slider = e.find("input");
	for (const [to, at] of [
		["33", 30],
		["47", 40],
		["100", 100],
	]) {
		type(e, slider, to);
		assert.equal(slider.value, String(at));
	}
	assert.deepEqual(heard(e), [30, 40, 100]);
	type(e, slider, "99");
	assert.equal(slider.value, "100");
	fine(e);
});

withBoth(test, "a slider's number can be typed, and stays within its limits", async (t, create) => {
	const e = await open(
		t,
		create,
		`const [value,set]=R.useState(50);return h(DFL.SliderField,{label:"Volume",value,min:0,max:150,step:5,showValue:true,editableValue:true,valueSuffix:" %",onChange:v=>{window.said.push(v);set(v)}})`,
	);
	const number = e.find("input[type=number]");
	assert.equal(number.value, "50");
	same(e.find("label").control, e.find("input[type=range]"));
	type(e, number, "13");
	assert.deepEqual(heard(e), [], "Not while somebody is still typing");
	e.press(number, "Enter");
	assert.deepEqual(heard(e), [15]);
	assert.equal(number.value, "15");
	for (const [text, at] of [
		["900", "150"],
		["", "150"],
	]) {
		type(e, number, text);
		e.act(() => number.focus());
		e.act(() => number.blur());
		assert.equal(number.value, at);
	}
	assert.deepEqual(heard(e), [15, 150]);
	fine(e);
});

withBoth(test, "a slider with fractions and no step moves in small steps, one with whole numbers in ones", async (t, create) => {
	const e = await open(
		t,
		create,
		`h("div",null,h(DFL.SliderField,{value:1,min:0.1,max:2.5,onChange(){}}),h(DFL.SliderField,{value:1,min:0,max:9,onChange(){}}))`,
	);
	assert.deepEqual(
		e.all("input").map(node => node.step),
		["0.01", "1"],
	);
	fine(e);
});

withBoth(test, "a slider with one choice only stays there", async (t, create) => {
	const e = await open(
		t,
		create,
		`const all=["Only"],[value,set]=R.useState(0);return h("div",null,
			h(DFL.SliderField,{label:"Look",value,min:0,max:all.length-1,notchCount:all.length,notchTicksVisible:true,notchLabels:all.map((label,i)=>({notchIndex:i,label,value:i})),
				onChange:v=>{window.said.push(String(all[v]));set(v)}}),
			h(DFL.SliderField,{value:9,min:5,max:5,onChange(){}}),h(DFL.SliderField,{value:9,min:5,max:2,onChange(){}}))`,
	);
	const all = e.all("input");
	assert.deepEqual(
		all.map(node => [node.min, node.max]),
		[
			["0", "0"],
			["5", "5"],
			["5", "5"],
		],
	);
	type(e, all[0], "50");
	assert.ok(!heard(e).includes("undefined"), "The plugin never hears of a choice it does not have");
	fine(e);
});

withBoth(test, "limits and values may come as words, as from a settings file", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.SliderField,{label:"Speed",min:"10",max:"500",value:"200",step:"10",resetValue:"100",showValue:true,onChange:v=>window.said.push(v)})`,
	);
	const slider = e.find("input");
	assert.deepEqual([slider.min, slider.max, slider.step, slider.value], ["10", "500", "10", "200"]);
	e.click(button(e, "Reset to 100"));
	assert.deepEqual(heard(e), [100]);
	fine(e);
});

const SLOW = `const [value,set]=R.useState(10);window.answer=set;return h(DFL.SliderField,{label:"Power",min:0,max:20,value,notchCount:3,
	notchLabels:[{notchIndex:0,label:"None"},{notchIndex:1,label:"Half"},{notchIndex:2,label:"Full"}],onChange:v=>window.said.push(v)})`;

withBoth(test, "there and back before a slow plugin has answered: it hears both", async (t, create) => {
	const e = await open(t, create, SLOW);
	const slider = e.find("input"),
		word = text => e.all(".fy-decky-mark").find(node => node.textContent === text);
	e.click(word("Full"));
	e.click(word("Half"));
	assert.deepEqual(heard(e), [20, 10]);
	e.act(() => e.realm.answer(20));
	e.act(() => e.realm.answer(10));
	e.click(word("Half"));
	assert.deepEqual(heard(e), [20, 10], "Nothing new is not told");
	type(e, slider, "18");
	if (slider.value === "18") {
		type(e, slider, "10"); // React has put the old value back by itself.
		assert.deepEqual(heard(e), [20, 10, 18, 10]);
	}
	fine(e);
});

withBoth(test, "the way back stays inside the slider", async (t, create) => {
	const e = await open(
		t,
		create,
		`const [value,set]=R.useState(10);return h(DFL.SliderField,{label:"W",min:0,max:100,value,resetValue:200,onChange:v=>{window.said.push(v);set(v)}})`,
	);
	const back = button(e, "Reset to 100");
	e.click(back);
	assert.deepEqual([heard(e), back.style.visibility], [[100], "hidden"]);
	fine(e);
});

withBoth(test, "with very many notches every word stands at its own place", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.SliderField,{label:"W",min:0,max:100,value:0,notchCount:101,notchTicksVisible:true,
			notchLabels:[{notchIndex:0,label:"none"},{notchIndex:50,label:"half"},{notchIndex:100,label:"all"}],onChange:v=>window.said.push(v)})`,
	);
	const words = e.all(".fy-decky-mark");
	assert.deepEqual(
		words.map(node => node.textContent),
		["none", "half", "all"],
	);
	assert.equal(e.all(".fy-decky-tick").length, 0, "So many lines would be one bar");
	e.click(words[1]);
	assert.deepEqual(heard(e), [50]);
	fine(e);
});

withBoth(test, "a typed fraction arrives as it was typed", async (t, create) => {
	const e = await open(
		t,
		create,
		`const [value,set]=R.useState(0);return h(DFL.SliderField,{label:"W",min:0,max:1,step:0.1,value,editableValue:true,onChange:v=>{window.said.push(v);set(v)}})`,
	);
	type(e, e.find("input[type=number]"), "0.3");
	e.press(e.find("input[type=number]"), "Enter");
	assert.deepEqual(heard(e), [0.3]);
	fine(e);
});

/* ---------- choice lists ---------- */

const GROUPS = `rgOptions:[{label:"None",data:0},{label:"Warm",options:[{label:"Red",data:1},{label:"Orange",data:2}]},{label:"Cold",options:[{label:"Sea",options:[{label:"Blue",data:3}]}]}]`;

withBoth(test, "a choice list shows its groups, and what is in them can be chosen", async (t, create) => {
	const e = await open(
		t,
		create,
		`const [now,set]=R.useState(2);return h(DFL.DropdownItem,{label:"Colour",${GROUPS},selectedOption:now,onChange:o=>{window.said.push(o);set(o.data)}})`,
	);
	assert.deepEqual(
		e.all("optgroup").map(node => [node.label, ...[...node.children].map(one => one.textContent)]),
		[
			["Warm", "Red", "Orange"],
			["Cold – Sea", "Blue"],
		],
	);
	const select = e.find("select");
	assert.equal(select.selectedOptions[0].textContent, "Orange");
	choose(e, 3);
	assert.deepEqual(heard(e), [{ label: "Blue", data: 3 }]);
	assert.equal(select.selectedOptions[0].textContent, "Blue");
	fine(e);
});

withBoth(test, "before anything is chosen, a list says what it is for", async (t, create) => {
	const e = await open(
		t,
		create,
		`const [now,set]=R.useState(null);return h("div",null,
			h(DFL.Dropdown,{strDefaultLabel:"Select a list",menuLabel:"Lists",rgOptions:[{label:"One",data:1}],selectedOption:now,onChange:o=>set(o.data)}),
			h(DFL.Dropdown,{rgOptions:[{label:"One",data:1}],onChange(){}}),h(DFL.Dropdown,{rgOptions:[],onChange(){}}),h(DFL.Dropdown,{strDefaultLabel:"A font",onChange(){}}))`,
	);
	assert.equal(e.all("select")[3].getAttribute("aria-label"), "A font");
	const shown = () => e.all("select").slice(0, 3).map(node => node.selectedOptions[0]?.textContent);
	assert.deepEqual(shown(), ["Select a list", "Choose…", "Nothing to choose from"]);
	assert.equal(e.find("select").getAttribute("aria-label"), "Lists");
	assert.equal(e.all("select")[1].hasAttribute("aria-label"), false);
	assert.equal(e.find("option").disabled, true);
	choose(e, 1);
	assert.equal(shown()[0], "One");
	assert.equal(e.all("select")[0].options.length, 1, "The words are gone once there is a choice");
	fine(e);
});

withBoth(test, "a plugin may draw what the button of a list shows", async (t, create) => {
	const e = await open(
		t,
		create,
		`h("div",null,
			h(DFL.Dropdown,{rgOptions:[{label:"One",data:1}],selectedOption:1,renderButtonValue:label=>h("b",null,"Now: ",label),onChange(){}}),
			h(DFL.Dropdown,{rgOptions:[{label:h("span",null,h("i",null,"Drawn")," label"),data:{}},{label:h("svg"),data:"spare"},{label:7,data:{}}],onChange(){}}))`,
	);
	assert.equal(e.find("b").textContent, "Now: One");
	assert.equal(e.all(".fy-decky-arrow").length, 1, "It still looks like a list");
	assert.equal(e.all("select")[0].selectedOptions[0].textContent, "One");
	assert.deepEqual(
		[...e.all("select")[1].options].map(node => node.textContent),
		["Choose…", "Drawn label", "spare", "7"],
	);
	fine(e);
});

withBoth(test, "a plugin hears that its list is about to open, and may fill it then", async (t, create) => {
	const e = await open(
		t,
		create,
		`const [all,set]=R.useState([]);return h(DFL.Dropdown,{rgOptions:all,onMenuWillOpen:show=>{window.said.push("will "+typeof show);set([{label:"New",data:1}]);show()},onMenuOpened:()=>window.said.push("opened"),onChange(){}})`,
	);
	e.act(() => e.find("select").dispatchEvent(new e.realm.MouseEvent("mousedown", { bubbles: true, cancelable: true })));
	assert.deepEqual(heard(e), ["will function", "opened"]);
	assert.equal(e.find("select").options.length, 2);
	assert.equal(e.press(e.find("select"), "Enter").defaultPrevented, false, "The list still opens by itself");
	assert.equal(heard(e).length, 4);
	fine(e);
});

/* ---------- text fields ---------- */

withBoth(test, "a text field can be emptied with one press", async (t, create) => {
	const e = await open(
		t,
		create,
		`const [value,set]=R.useState("abc");return h("div",null,
			h(DFL.TextField,{label:"Name",bShowClearAction:true,value,onChange:event=>{window.said.push(event.target.value);set(event.target.value)}}),
			h(DFL.TextField,{label:"Other",bShowClearAction:true}))`,
	);
	const [name, other] = e.all("input");
	same(e.find("label").control, name);
	assert.equal(e.all("button").length, 1, "Nothing to clear in the second one yet");
	e.click(button(e, "Clear"));
	assert.deepEqual(heard(e), [""]);
	assert.equal(name.value, "");
	same(e.page.activeElement, name);
	assert.equal(e.all("button").length, 0);
	type(e, other, "x");
	e.click(button(e, "Clear"));
	assert.equal(other.value, "");
	fine(e);
});

withBoth(test, "a text field may have the focus from the start, once", async (t, create) => {
	const e = await open(
		t,
		create,
		`const [n,set]=R.useState(0);window.again=()=>set(n+1);return h("div",null,h("button",null,"Drawn "+n),h(DFL.TextField,{focusOnMount:true}))`,
	);
	same(e.page.activeElement, e.find("input"));
	e.act(() => e.find("button").focus());
	e.act(() => e.realm.again());
	same(e.page.activeElement, e.find("button"));
	fine(e);
});

withBoth(test, "a text field says in words what does not fit, once it is left", async (t, create) => {
	const e = await open(
		t,
		create,
		`h("div",null,h(DFL.TextField,{mustBeNumeric:true,rangeMin:1,rangeMax:10}),h(DFL.TextField,{mustBeURL:true}),h(DFL.TextField,{mustBeEmail:true}))`,
	);
	const inputs = e.all("input"),
		words = () => e.all("[role=alert]").map(node => node.textContent);
	const leave = (index, text) => {
		e.act(() => inputs[index].focus());
		type(e, inputs[index], text);
		e.act(() => inputs[index].blur());
	};
	leave(0, "abc");
	assert.deepEqual(words(), ["Only a number fits here"]);
	assert.equal(inputs[0].getAttribute("aria-invalid"), "true");
	type(e, inputs[0], "11");
	assert.deepEqual(words(), ["A number from 1 to 10"]);
	type(e, inputs[0], "2");
	assert.deepEqual(words(), []);
	leave(1, "no address");
	leave(2, "nobody");
	assert.deepEqual(words(), ["This is not a web address", "This is not an e-mail address"]);
	leave(1, "example.com/list");
	leave(2, "nobody@example.com");
	assert.deepEqual(words(), []);
	assert.deepEqual(
		inputs.map(node => node.inputMode ?? node.getAttribute("inputmode")),
		["decimal", "url", "email"],
	);
	fine(e);
});

/* ---------- rows ---------- */

withBoth(test, "a row is laid out as the plugin says", async (t, create) => {
	const e = await open(
		t,
		create,
		`h("div",null,
			h(DFL.Field,{label:"a",bottomSeparator:"thick",indentLevel:2,padding:"none",childrenLayout:"below"},h("i")),
			h(DFL.Field,{label:"b",bottomSeparator:"none",inlineWrap:"keep-inline",childrenContainerWidth:"fixed",tooltip:"More"},h("i")),
			h(DFL.ToggleField,{label:"c",className:"mine",icon:h("u"),checked:true}),
			h(DFL.Field,{label:"d",focusable:true}),
			h(DFL.Field,{label:"e",bottomSeparator:"made up",childrenContainerWidth:"unknown",indentLevel:NaN,somethingNew:{}},h("i")))`,
	);
	const [a, b, c, d, last] = e.all(".fy-decky-field");
	assert.equal(a.style.borderBottomWidth, "3px");
	assert.equal(a.style.marginLeft, "40px");
	assert.equal(a.style.marginTop, "0px");
	assert.equal(a.querySelector("i").parentElement.style.flexBasis, "100%");
	assert.equal(b.style.borderBottomWidth, "");
	assert.equal(b.style.flexWrap, "nowrap");
	assert.ok(b.querySelector("i").parentElement !== b);
	assert.equal(b.title, "More");
	assert.ok(c.classList.contains("mine") && c.querySelector("span u"));
	assert.equal(d.tabIndex, 0);
	same(last.querySelector("i").parentElement, last);
	assert.equal(last.style.marginLeft, "");
	fine(e);
});

withBoth(test, "a button below its words fills the row, and one that takes no focus is passed over", async (t, create) => {
	const e = await open(
		t,
		create,
		`h("div",null,h(DFL.ButtonItem,{layout:"below",label:"All saves",onClick(){}},"Delete"),h(DFL.ButtonItem,{layout:"below",icon:h("u"),onClick(){}},"Only"),h(DFL.DialogButton,{focusable:false},"Pointer"))`,
	);
	const [one, two, three] = e.all("button");
	assert.equal(one.style.width, "100%");
	assert.equal(two.style.width, "100%");
	assert.ok(two.querySelector("u"));
	assert.equal(three.tabIndex, -1);
	fine(e);
});

withBoth(test, "a part takes the plugin's class while it, or something in it, has the focus", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.Focusable,{id:"box",className:"own",focusClassName:"at",focusWithinClassName:"in",onActivate(){},onFocus:()=>window.said.push("focus")},h("button",null,"one"),h("button",null,"two"))`,
	);
	const box = e.find("#box"),
		[one, two] = e.all("button"),
		classes = () => ["at", "in"].filter(name => box.classList.contains(name)).join();
	assert.equal(classes(), "");
	e.act(() => box.focus());
	assert.equal(classes(), "at,in");
	e.act(() => one.focus());
	e.act(() => two.focus());
	assert.equal(classes(), "in");
	e.act(() => two.blur());
	assert.equal(classes(), "");
	assert.equal(heard(e).length, 3);
	fine(e);
});

withBoth(test, "a class for the focus that comes later makes nothing anew", async (t, create) => {
	const e = await open(
		t,
		create,
		`const [on,set]=R.useState(false);window.on=set;return h(DFL.Focusable,{focusWithinClassName:on?"in":undefined},h("input"))`,
	);
	const field = e.find("input");
	field.value = "typed";
	e.act(() => e.realm.on(true));
	same(e.find("input"), field);
	e.act(() => field.focus());
	assert.ok(field.parentElement.classList.contains("in"));
	fine(e);
});

withBoth(test, "several parts in a row stay side by side", async (t, create) => {
	const e = await open(
		t,
		create,
		`h("div",null,h(DFL.Field,{label:"a",childrenContainerWidth:"max"},h("i"),h("i")),h(DFL.Field,{label:"b",childrenContainerWidth:"max"},h("u"),false))`,
	);
	assert.equal(e.find("i").parentElement.style.display, "flex");
	assert.equal(e.find("u").parentElement.style.display, "grid", "One alone fills the room");
	fine(e);
});

withBoth(test, "a section that is still at work shows it beside its title", async (t, create) => {
	const e = await open(t, create, `h(DFL.PanelSection,{title:"Games",spinner:true},"Text")`);
	assert.ok(e.find("h2 [role=status]"));
	fine(e);
});

withBoth(test, "the plain boxes take the plugin's class, and every control of Decky's list is there", async (t, create) => {
	const e = await open(
		t,
		create,
		`window.absent=["ButtonItem","Button","Carousel","ControlsList","DialogCheckbox","DialogHeader","DialogSubHeader","DialogFooter","DialogLabel","DialogBodyText","DialogBody","DialogControlsSection","DialogControlsSectionHeader","DialogButtonPrimary","DialogButtonSecondary","DialogButton","Dropdown","DropdownItem","ErrorBoundary","Field","Focusable","FocusRing","Marquee","Menu","MenuGroup","MenuItem","MenuSeparator","ConfirmModal","ModalRoot","SimpleModal","ModalPosition","PanelSection","PanelSectionRow","ProgressBar","ProgressBarItem","ProgressBarWithInfo","ScrollPanel","ScrollPanelGroup","SidebarNavigation","SliderField","Spinner","SteamSpinner","Tabs","TextField","Toggle","ToggleField"].filter(name=>!(name in DFL)),
		h(DFL.PanelSectionRow,{className:"mine"},h(DFL.FocusRing,null,"in the ring"))`,
	);
	assert.deepEqual([...e.realm.absent], []);
	assert.equal(e.find(".fy-decky-row.mine").textContent, "in the ring");
	fine(e);
});

withBoth(test, "wrong values never stop a plugin", async (t, create) => {
	const e = await open(
		t,
		create,
		`h("div",null,
			h(DFL.SliderField,{value:"x",min:null,max:"y",step:-1,notchCount:1e9,notchLabels:[null,{label:"a"},{notchIndex:-4,label:{}}],resetValue:"z",validValues:"odd",showValue:true,editableValue:true}),
			h(DFL.SliderField,{value:3,min:5,max:5,notchCount:3,notchTicksVisible:true,notchLabels:"none"}),
			h(DFL.Dropdown,{rgOptions:[null,"text",{},{label:"G",options:null},{options:[]}],selectedOption:{}}),
			h(DFL.Dropdown,{rgOptions:"none"}),h(DFL.Dropdown,{}),
			h(DFL.TextField,{rangeMin:"a",mustBeNumeric:"yes",bShowClearAction:1,value:5,onChange(){}}),"end")`,
	);
	assert.match(e.text(), /end$/);
	assert.deepEqual(e.failures, []);
});
