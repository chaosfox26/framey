"use strict";
// What plugins put into their menus: a line between items, their own parts, and items with onClick.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { RENDERERS, openPlugin, panel } = require("./decky-renderers.cjs");

/* Only with Framey's renderer. Menus look at what was drawn at once, and React may draw it a moment later. */
const withFramey = (title, run) => test(title, t => run(t, RENDERERS["Framey's renderer"]));

/* A page with one button that opens `menu`. What happens is written into window.log. */
const opens = (menu, before = "") =>
	panel(
		`h(DFL.DialogButton,{onClick:e=>{window.menu=DFL.showContextMenu(${menu},e.currentTarget)}},"Open")`,
		`window.log=[];const say=(...words)=>window.log.push(words.join(" "));${before}`,
	);
const open = async (t, create, menu, before) => {
	const e = await openPlugin(t, create, opens(menu, before));
	e.click(e.find("button"));
	return e;
};
const log = e => [...e.realm.log];
const items = e => e.all("[role=menuitem]").map(item => item.textContent);
const quiet = e => {
	assert.deepEqual(e.host.status().unsupported, []);
	assert.equal(e.host.status().panel, "mounted");
	assert.deepEqual(e.warnings, []);
};

withFramey("the line as plugins write it stands between the items", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.Menu,{label:"Page"},h(DFL.MenuItem,null,"One"),
			h("div",{className:DFL.gamepadContextMenuClasses.ContextMenuSeparator}),h(DFL.MenuItem,null,"Two"))`,
	);
	const line = e.find(".fy-decky-menu > .fy-decky-ContextMenuSeparator");
	assert.equal(line.previousElementSibling.textContent, "One");
	assert.equal(line.nextElementSibling.textContent, "Two");
	assert.equal(e.press(e.page.activeElement, "ArrowDown").defaultPrevented, true);
	assert.equal(e.page.activeElement.textContent, "Two", "The arrow keys pass over the line");
	quiet(e);
});

withFramey("Decky's own line is the same line, and says what it is", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.Menu,{label:"Page"},h(DFL.MenuItem,null,"One"),h(DFL.MenuSeparator),h(DFL.MenuItem,null,"Two"))`,
	);
	assert.equal(e.find("[role=separator]").className, "fy-decky-ContextMenuSeparator");
	quiet(e);
});

withFramey("an item with onClick, with onSelected, or with both, is called once each", async (t, create) => {
	const menu = `h(DFL.Menu,{label:"Do"},h(DFL.MenuItem,{onClick:e=>say("click",e.type)},"Click"),
		h(DFL.MenuItem,{onSelected:()=>say("selected")},"Selected"),
		h(DFL.MenuItem,{onClick:()=>say("both, click"),onSelected:()=>say("both, selected")},"Both"),
		h(DFL.MenuItem,{disabled:true,onClick:()=>say("never")},"Off"))`;
	const e = await openPlugin(t, create, opens(menu));
	for (const at of [0, 1, 2, 3]) {
		e.click(e.find("main button"));
		e.click(e.all("[role=menuitem]")[at]);
	}
	assert.deepEqual(log(e), ["click click", "selected", "both, click", "both, selected"]);
	quiet(e);
});

withFramey("a plugin's own part may draw the menu, its items and what is between them", async (t, create) => {
	const e = await open(
		t,
		create,
		"h(Actions)",
		`const Extra=()=>{const [n,set]=R.useState(1);window.more=()=>set(x=>x+1);
			return h(R.Fragment,null,h("b",null,"count "+n),h(DFL.MenuItem,{onClick:()=>say("extra "+n)},"Extra"))};
		const Actions=()=>h(DFL.Menu,{label:"Actions",onCancel:()=>say("cancelled")},null,false,h(Extra),
			h(DFL.MenuGroup,{label:"Group"},h(Extra)));`,
	);
	assert.equal(e.find("[role=menu]").getAttribute("aria-label"), "Actions");
	assert.deepEqual(items(e), ["Extra", "Extra", "Cancel"]);
	e.act(() => e.realm.more());
	assert.match(e.find("[role=menu]").textContent, /count 2/);
	e.click(e.all("[role=menuitem]")[2]);
	assert.deepEqual(log(e), ["cancelled"]);
	assert.equal(e.find("[role=menu]"), null);
	quiet(e);
});

withFramey("a plugin's own part can close the menu through the handle", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.Menu,{label:"Do"},h("button",{onClick:()=>{say("own");window.menu.Hide()}},"Own"))`,
	);
	e.click(e.find("[role=menu] button"));
	assert.deepEqual(log(e), ["own"]);
	assert.equal(e.find("[role=menu]"), null);
	quiet(e);
});

withFramey("a menu without a name, and items with names for buttons, open as well", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.Menu,{label:""},h(DFL.MenuItem,{selected:true,tone:"destructive",onOKActionDescription:"Take",
			actionDescriptionMap:{},onMouseEnter:()=>say("over")},"One"))`,
	);
	assert.equal(e.find("[role=menu]").getAttribute("aria-label"), "Menu");
	assert.equal(e.find(".fy-decky-menu-label"), null);
	assert.equal(e.find("[role=menuitem]").getAttribute("aria-current"), "true");
	quiet(e);
});

withFramey("a handler that is never called is listed, and the menu opens all the same", async (t, create) => {
	const e = await open(
		t,
		create,
		`h(DFL.Menu,{label:"Do"},h(DFL.MenuItem,{onMoveRight(){},onSecondaryButton(){}},"One"))`,
	);
	assert.deepEqual(items(e), ["One", "Cancel"]);
	assert.deepEqual(e.host.status().unsupported, ["menus.MenuItem.onMoveRight", "menus.MenuItem.onSecondaryButton"]);
});

withFramey("a part that draws no menu is refused, and leaves nothing open", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`h(DFL.DialogButton,{onClick:()=>{try{DFL.showContextMenu(h(()=>"no menu"))}catch(error){window.said=error.message}}},"Open")`,
		),
	);
	e.click(e.find("button"));
	assert.match(e.realm.said, /unsupported menus\.element/);
	assert.equal(e.find("[data-framey-menu-root]"), null);
	assert.equal(e.host.status().menus.openCount, 0);
	assert.equal(e.host.status().panel, "mounted");
});
