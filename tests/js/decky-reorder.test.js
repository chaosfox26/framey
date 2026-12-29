"use strict";
// ReorderableList from @decky/ui, in a real host.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { withBoth, openPlugin, panel } = require("./decky-renderers.cjs");

const list = (more = "", entries = "window.entries") =>
	panel(
		`h(DFL.ReorderableList,{entries:${entries},onSave:saved=>window.saved.push(saved)${more}})`,
		`window.saved=[];window.entries=[{label:"C",data:{id:3},position:9},{label:"A",data:{id:1},position:4},{label:"B",data:{id:2},position:5}]`,
	);
const labels = e => e.all("[role=listitem]").map(row => row.querySelector("span").textContent);
const button = (e, row, by) => e.all("[role=listitem]")[row].querySelector(`[data-framey-move="${by}"]`);

withBoth(test, "entries stand by position, and a move is shown and saved", async (t, create) => {
	const e = await openPlugin(t, create, list());
	assert.deepEqual(labels(e), ["A", "B", "C"]);
	e.click(button(e, 0, 1));
	assert.deepEqual(labels(e), ["B", "A", "C"]);
	const saved = e.realm.saved.at(-1);
	assert.deepEqual(
		saved.map(entry => [entry.label, entry.data.id, entry.position]),
		[
			["B", 2, 4],
			["A", 1, 5],
			["C", 3, 9],
		],
	);
	assert.deepEqual(
		Array.from(e.realm.entries, entry => entry.position),
		[9, 4, 5],
		"The plugin's own entries stay as they were",
	);
	assert.deepEqual(e.warnings, []);
});

withBoth(test, "the focus stays with the entry that moves, up to the end of the list", async (t, create) => {
	const e = await openPlugin(t, create, list());
	button(e, 0, 1).focus();
	e.click(e.page.activeElement);
	assert.equal(e.page.activeElement, button(e, 1, 1));
	e.click(e.page.activeElement);
	assert.deepEqual(labels(e), ["B", "C", "A"]);
	assert.equal(button(e, 2, 1).disabled, true);
	assert.equal(e.page.activeElement, button(e, 2, -1), "At the end only the other way is left");
	assert.equal(button(e, 0, -1).disabled, true);
});

withBoth(test, "each entry shows the plugin's own control, and a locked list has no buttons", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		list(`,disableReordering:true,interactables:({entry})=>h("i",null,"#"+entry.data.id)`),
	);
	assert.deepEqual(
		e.all("i").map(node => node.textContent),
		["#1", "#2", "#3"],
	);
	assert.equal(e.find("button"), null);
	assert.deepEqual(e.warnings, []);
});

withBoth(test, "new entries from the plugin replace the shown order", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [entries,set]=R.useState([{label:"A",position:0},{label:"B",position:1}]);window.set=set;return h(DFL.ReorderableList,{entries})`,
		),
	);
	e.click(button(e, 0, 1));
	assert.deepEqual(labels(e), ["B", "A"]);
	e.act(() => e.realm.set([{ label: "X", position: 0 }]));
	assert.deepEqual(labels(e), ["X"]);
});

/* A control with a memory of its own: it keeps the name it was first drawn with. */
const REMEMBERS = `const Own=({entry})=>{const [first]=R.useState(entry.label);return h("i",null,first+"="+entry.label)}`;
const own = e => e.all("i").map(node => node.textContent);

withBoth(test, "an entry takes its own control along, also after the plugin gives the list back", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [list,set]=R.useState([{label:"A",position:0},{label:"B",position:1},{label:"C",position:2}]);window.set=set;window.list=list;return h(DFL.ReorderableList,{entries:list,onSave:set,interactables:Own})`,
			REMEMBERS,
		),
	);
	e.click(button(e, 0, 1));
	assert.deepEqual(own(e), ["B=B", "A=A", "C=C"]);
	e.click(button(e, 1, 1));
	assert.deepEqual(own(e), ["B=B", "C=C", "A=A"]);
	e.act(() => e.realm.set(Array.from(e.realm.list).filter(entry => entry.label !== "C")));
	assert.deepEqual(own(e), ["B=B", "A=A"], "one entry taken out by the plugin");
	assert.deepEqual(e.warnings, []);
});

withBoth(test, "entries made anew at every drawing keep their controls", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [n,set]=R.useState(0);window.set=set;return h(DFL.ReorderableList,{entries:[1,2].map(id=>({label:h("b",null,"n"+n),data:{id},position:id})),interactables:Own})`,
			`let made=0;const Own=({entry})=>{const [mine]=R.useState(()=>++made);return h("i",null,entry.data.id+":"+mine)}`,
		),
	);
	const before = own(e);
	e.act(() => e.realm.set(1));
	assert.equal(e.find("b").textContent, "n1");
	assert.deepEqual(own(e), before);
});

withBoth(test, "two entries with the same name and the same data stay two", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`h(DFL.ReorderableList,{entries:[{label:"A",data:1,position:0},{label:"A",data:1,position:1},{label:"B",data:1,position:2}],interactables:Own})`,
			REMEMBERS,
		),
	);
	e.click(button(e, 2, -1));
	assert.deepEqual(own(e), ["A=A", "B=B", "A=A"]);
	assert.deepEqual(e.warnings, []);
});

withBoth(test, "a move stays when the page makes its list anew and only saves it", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [n,set]=R.useState(0);window.set=set;return h(DFL.ReorderableList,{entries:["A","B","C"].map((label,position)=>({label,position,data:{n}})),onSave:saved=>window.saved.push(saved),interactables:({entry})=>h("i",null,entry.data.n)})`,
			"window.saved=[]",
		),
	);
	e.click(button(e, 0, 1));
	assert.deepEqual(labels(e), ["B", "A", "C"]);
	e.act(() => e.realm.set(7));
	assert.deepEqual(labels(e), ["B", "A", "C"]);
	assert.deepEqual(own(e), ["7", "7", "7"], "what the plugin changed inside is shown");
	e.click(button(e, 1, 1));
	assert.deepEqual(labels(e), ["B", "C", "A"]);
	assert.deepEqual(
		e.realm.saved.at(-1).map(entry => [entry.label, entry.position]),
		[
			["B", 0],
			["C", 1],
			["A", 2],
		],
	);
});

withBoth(test, "the plugin can put the order from before a move back", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [list,set]=R.useState(START);window.back=()=>set(START);return h(DFL.ReorderableList,{entries:list,onSave:set})`,
			`const START=[{label:"A",position:0},{label:"B",position:1}]`,
		),
	);
	e.click(button(e, 0, 1));
	assert.deepEqual(labels(e), ["B", "A"]);
	e.act(() => e.realm.back());
	assert.deepEqual(labels(e), ["A", "B"]);
});

withBoth(test, "entries nothing can tell apart follow the plugin and are not moved twice", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [ids,set]=R.useState([1,2,3]);return h(DFL.ReorderableList,{entries:ids.map((id,position)=>({label:h("b",null,"n"+id),data:{id},position})),onSave:saved=>set(saved.map(entry=>entry.data.id))})`,
		),
	);
	const names = () => e.all("b").map(node => node.textContent);
	e.click(button(e, 0, 1));
	assert.deepEqual(names(), ["n2", "n1", "n3"]);
	e.click(button(e, 1, 1));
	assert.deepEqual(names(), ["n2", "n3", "n1"]);
});

for (const [what, props] of [
	["locks the list", "entries:START,disableReordering:busy"],
	["empties the list", "entries:busy?[]:START"],
	["shortens the list", "entries:busy?START.slice(0,1):START"],
])
	withBoth(test, `a plugin that ${what} while it saves keeps its page`, async (t, create) => {
		const e = await openPlugin(
			t,
			create,
			panel(
				`const [busy,set]=R.useState(false);return h("div",null,h(DFL.ReorderableList,{${props},onSave:()=>set(true)}),h("b",null,"page"))`,
				`const START=[{label:"A",position:0},{label:"B",position:1}]`,
			),
		);
		e.click(button(e, 0, 1));
		assert.equal(e.find("b")?.textContent, "page");
		assert.equal(e.host.status().panel, "mounted");
		assert.deepEqual(e.warnings, []);
	});
