"use strict";
// Tabs from @decky/ui, and the look-ups a plugin with tabs makes, in a real host.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { withBoth, openPlugin, panel } = require("./decky-renderers.cjs");

/* Three tabs; the middle one has a count. `more` is added to the control's properties. */
const three = (more = "") =>
	panel(
		`const [tab,set]=R.useState("a");const [n,add]=R.useState(1);window.grow=()=>add(x=>x+1);
		return h(DFL.Tabs,{activeTab:tab,onShowTab:id=>{window.shown.push(id);set(id)},tabs:[
			{id:"a",title:"First",content:h("button",null,"in first")},
			{id:"b",title:"Second",content:h("p",null,h("button",{disabled:true},"off"),h("button",null,"in second")),
				renderTabAddon:()=>h("span",{className:DFL.findModule(m=>m.TabCount&&m.TabTitle).TabCount},n)},
			{id:"c",title:"Third",content:"in third"}]${more}})`,
		"window.shown=[]",
	);
const titles = e => e.all("[role=tab]");
const selected = e => titles(e).findIndex(tab => tab.getAttribute("aria-selected") === "true");
const pageText = e => e.find("[role=tabpanel]").textContent;

withBoth(test, "a pressed title shows its page, and only that page", async (t, create) => {
	const e = await openPlugin(t, create, three());
	assert.equal(pageText(e), "in first");
	e.click(titles(e)[1]);
	assert.equal(selected(e), 1);
	assert.equal(pageText(e), "offin second");
	e.click(titles(e)[1]);
	assert.deepEqual([...e.realm.shown], ["b"], "Pressing the open tab again asks for nothing");
	assert.deepEqual(e.host.status().unsupported, []);
	assert.deepEqual(e.warnings, []);
});

withBoth(test, "the arrow keys walk along the titles, round the ends, and take the focus along", async (t, create) => {
	const e = await openPlugin(t, create, three(",autoFocusContents:true"));
	titles(e)[0].focus();
	for (const [key, at] of [
		["ArrowRight", 1],
		["ArrowRight", 2],
		["ArrowRight", 0],
		["ArrowLeft", 2],
		["Home", 0],
		["End", 2],
	]) {
		assert.equal(e.press(e.page.activeElement, key).defaultPrevented, true);
		assert.equal(selected(e), at, key);
		assert.equal(e.page.activeElement, titles(e)[at], key);
	}
	assert.equal(e.press(titles(e)[2], "x").defaultPrevented, false);
	assert.deepEqual(titles(e).map(tab => tab.tabIndex), [-1, -1, 0]);
});

withBoth(test, "autoFocusContents puts the focus on the first thing in the page that can be used", async (t, create) => {
	const e = await openPlugin(t, create, three(",autoFocusContents:true"));
	assert.equal(e.page.activeElement.textContent, "in first");
	e.click(titles(e)[1]);
	assert.equal(e.page.activeElement.textContent, "in second");
	const plain = await openPlugin(t, create, three());
	plain.click(titles(plain)[1]);
	assert.equal(plain.page.activeElement.textContent === "in second", false);
});

withBoth(test, "the count beside a title follows the plugin", async (t, create) => {
	const e = await openPlugin(t, create, three());
	assert.equal(titles(e)[1].textContent, "Second1");
	e.act(() => e.realm.grow());
	assert.equal(titles(e)[1].textContent, "Second2");
	assert.equal(e.find(".fy-decky-tab-count").textContent, "2");
	assert.equal(e.all(".fy-decky-tab-title").length, 3);
});

withBoth(test, "tabs without an open one, with an unknown one, or without any still draw", async (t, create) => {
	const list = `tabs:[null,{id:"a",title:"A",content:"one"},{id:"b",title:"B",content:"two"}]`;
	const free = await openPlugin(t, create, panel(`h(DFL.Tabs,{${list}})`));
	free.click(titles(free)[1]);
	assert.equal(pageText(free), "two");
	const unknown = await openPlugin(t, create, panel(`h(DFL.Tabs,{activeTab:"gone",${list}})`));
	assert.equal(pageText(unknown), "one");
	const none = await openPlugin(t, create, panel(`h("p",null,h(DFL.Tabs,{activeTab:"a",tabs:[]}),"rest")`));
	assert.equal(none.host.status().panel, "mounted");
});

withBoth(test, "the buttons in a tab's footer work on its page and its title, and only while it is open", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [tab,set]=R.useState("a");return h(DFL.Tabs,{activeTab:tab,onShowTab:set,tabs:[
				{id:"a",title:"Covers",content:h("button",{id:"cover"},"Cover"),footer:{onSecondaryButton:()=>window.said.push("filter"),
					onSecondaryActionDescription:"Filter",onOKActionDescription:"Take"}},
				{id:"b",title:"Own",content:h("button",{id:"own"},"Mine")}]})`,
			"window.said=[]",
		),
	);
	const named = node => e.page.frameyButtons.named(node).map(each => each.number + " " + each.label);
	assert.deepEqual(named(e.find("#cover")), ["3 Filter"]);
	assert.deepEqual(named(titles(e)[0]), ["3 Filter"]);
	assert.equal(e.press(e.find("#cover"), "x").defaultPrevented, true);
	assert.deepEqual([...e.realm.said], ["filter"]);
	e.click(titles(e)[1]);
	assert.deepEqual(named(e.find("#own")), []);
	e.press(e.find("#own"), "m"); // The same button again at once would still be meant for the tab before.
	assert.equal(e.press(e.find("#own"), "x").defaultPrevented, false);
	assert.deepEqual([...e.realm.said], ["filter"]);
	assert.deepEqual(e.host.status().unsupported, []);
});
