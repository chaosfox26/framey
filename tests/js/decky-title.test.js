"use strict";
// The title bar a plugin brings itself: its buttons are often the only way to its settings.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { withBoth, openPlugin } = require("./decky-renderers.cjs");

const plugin = (title, content = `h("p",null,"page")`, before = "") =>
	`(()=>{const R=window.SP_REACT,h=R.createElement;${before};return {titleView:${title},content:h(()=>${content})};})`;
const BUTTON = `h("div",{className:DFL.staticClasses.Title},"Example",h(DFL.DialogButton,{onClick:()=>{window.pressed=(window.pressed||0)+1}},"Settings"))`;

withBoth(test, "its button stands above the page and works", async (t, create) => {
	const e = await openPlugin(t, create, plugin(BUTTON));
	const title = e.find("header");
	assert.equal(title.textContent, "ExampleSettings");
	assert.ok(title.compareDocumentPosition(e.find("main")) & 4, "before the page");
	e.click(title.querySelector("button"));
	assert.equal(e.realm.pressed, 1);
	assert.equal(e.text(), "page");
	assert.deepEqual(e.host.status().unsupported, []);
	assert.deepEqual(e.warnings, []);
});

withBoth(test, "it follows the plugin's own state", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		plugin("h(Title)", undefined, `function Title(){const [n,set]=R.useState(1);window.grow=()=>set(x=>x+1);return h("button",null,n)}`),
	);
	e.act(() => e.realm.grow());
	assert.equal(e.find("header").textContent, "2");
});

withBoth(test, "a title without anything to press is not shown: Framey's own title says it already", async (t, create) => {
	const e = await openPlugin(t, create, plugin(`h("div",null,"Example")`));
	const rule = [...e.page.styleSheets[0].cssRules].find(one => /^header:not\(:has\(/.test(one.selectorText));
	assert.equal(rule.style.display, "none");
	for (const title of ["undefined", "null", "false"]) {
		const none = await openPlugin(t, create, plugin(title));
		assert.equal(none.find("header").childNodes.length, 0);
		assert.equal(none.host.status().panel, "mounted");
	}
});

withBoth(test, "a title that fails, at once or later, never takes the page along", async (t, create) => {
	const broken = await openPlugin(t, create, plugin(`h(()=>{throw new Error("made up")})`));
	assert.equal(broken.host.status().panel, "mounted");
	assert.equal(broken.text(), "page");
	assert.match(broken.host.status().errors.join(), /made up/);
	const later = await openPlugin(
		t,
		create,
		plugin("h(Title)", undefined, `function Title(){const [bad,set]=R.useState(0);window.fail=()=>set(1);if(bad)throw new Error("later");return h("button",null,"ok")}`),
	);
	const thrown = [];
	try {
		later.act(() => later.realm.fail());
	} catch (error) {
		thrown.push(error.message); // React's test tool `act` throws it here instead of telling the root.
	}
	assert.equal(later.host.status().panel, "mounted");
	assert.equal(later.text(), "page");
	assert.equal(later.find("header").textContent, "");
	assert.match([...later.host.status().errors, ...thrown].join(), /later/);
	assert.deepEqual(later.failures, []);
});

withBoth(test, "closing the page also ends the title", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		plugin("h(Title)", undefined, `function Title(){R.useEffect(()=>()=>{window.top.titleEnded=true},[]);return h("button",null,"x")}`),
	);
	const top = e.realm.top;
	e.act(() => e.host.dispose());
	assert.equal(top.titleEnded, true);
});
