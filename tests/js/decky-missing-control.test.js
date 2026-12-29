"use strict";
// One control Framey does not have must not take the rest of a plugin's page with it.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { withBoth, openPlugin, panel } = require("./decky-renderers.cjs");

const SAYS = "This part is not available here";
const BUTTON = `h(DFL.DialogButton,{onClick:()=>{window.pressed=(window.pressed||0)+1}},"Known")`;

withBoth(test, "an unknown control leaves the known button beside it working", async (t, create) => {
	const e = await openPlugin(t, create, panel(`h("div",null,h(DFL.HoloDeck,{speed:1}),${BUTTON})`));
	assert.equal(e.text(), SAYS + "Known");
	e.click(e.find("button"));
	assert.equal(e.realm.pressed, 1);
	assert.deepEqual(e.host.status().unsupported, ["DFL.HoloDeck"]);
	assert.equal(e.host.status().panel, "mounted");
	assert.deepEqual(e.warnings, []);
});

withBoth(test, "what stands inside an unknown control is still drawn and works", async (t, create) => {
	const e = await openPlugin(t, create, panel(`h(DFL.HoloDeck,{ref:R.useRef(null)},h("i",null,"one"),${BUTTON})`));
	assert.equal(e.text(), SAYS + "oneKnown");
	e.click(e.find("button"));
	assert.equal(e.realm.pressed, 1);
});

withBoth(test, "drawn twice and again, it keeps its place and is named once", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(
			`const [n,set]=R.useState(0);window.again=()=>set(x=>x+1);return h("div",null,h(DFL.HoloDeck,null,h("input",{key:"i"})),h(DFL.HoloDeck,null,String(n)))`,
		),
	);
	const input = e.find("input");
	e.act(() => e.realm.again());
	assert.equal(e.find("input"), input, "Its children are not drawn anew");
	assert.equal(e.text(), SAYS + SAYS + "1");
	assert.deepEqual(e.host.status().unsupported, ["DFL.HoloDeck"]);
});

withBoth(test, "children that are no page parts are left out", async (t, create) => {
	const e = await openPlugin(t, create, panel(`h("div",null,h(DFL.HoloDeck,null,()=>"never"),${BUTTON})`));
	assert.equal(e.text(), SAYS + "Known");
});

withBoth(test, "a value read from an unknown name is undefined and is listed", async (t, create) => {
	const e = await openPlugin(t, create, panel(`String(DFL.HoloKind.LARGE)`));
	assert.equal(e.text(), "undefined");
	assert.deepEqual(e.host.status().unsupported, ["DFL.HoloKind.LARGE"]);
});

withBoth(test, "an unknown function still fails with its name", async (t, create) => {
	const e = await openPlugin(
		t,
		create,
		panel(`window.said`, `try{DFL.beamUp()}catch(error){window.said=error.message}`),
	);
	assert.match(e.text(), /unsupported DFL\.beamUp/);
	assert.deepEqual(e.host.status().unsupported, ["DFL.beamUp"]);
});

withBoth(test, "the same holds for a plugin of several files", async (t, create) => {
	const root = "http://127.0.0.1:4567/g/" + "a".repeat(64) + "/";
	const lease = { root, entry: root + "dist/index.js", token: "a".repeat(64), ttl: 600 };
	const source = panel(`h(DFL.HoloDeck,null,${BUTTON})`);
	const e = await openPlugin(t, create, source, {
		moduleGraph: true,
		createModules: () => ({
			acquire: async () => lease,
			import: async realm => ({ default: realm.eval(source) }),
			dispose() {},
			status: () => ({}),
		}),
	});
	assert.equal(e.text(), SAYS + "Known");
	e.click(e.find("button"));
	assert.equal(e.realm.pressed, 1);
	assert.deepEqual(e.host.status().unsupported, ["DFL.HoloDeck"]);
});

withBoth(test, "a stand-in called as a plain function, with nothing, does not fail", async (t, create) => {
	const e = await openPlugin(t, create, panel(`h("div",null,DFL.HoloDeck(),${BUTTON})`));
	assert.equal(e.text(), SAYS + "Known");
	assert.deepEqual(e.host.status().unsupported, ["DFL.HoloDeck"]);
});
