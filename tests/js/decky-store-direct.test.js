"use strict";
/* Another page of Framey opens the Decky Store straight on one plugin, for example when its update is ready. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { makeDom, TOK } = require("./harness");
const { status } = require("./optional-store-fixture.cjs");

const settle = async () => {
	for (let n = 0; n < 6; n++) await new Promise(resolve => setImmediate(resolve));
};

test("the Decky Store opens on the wanted plugin once, and Back leads home in Framey's own window", async t => {
	const env = makeDom({ loadFiles: ["fy-api.js", "fy-ui.js", "fy-pages.js", "fy-strings-en.js", "fy-modules.js", "fy-catalog.js"] });
	t.after(() => env.window.close());
	const framey = env.window.Framey,
		core = framey._k(TOK),
		opened = [],
		given = [];
	core.call = async name => (name === "decky_runtime_status" ? status : {});
	core.singleWindow = () => true;
	core.optionalRuntime = { store: async context => (given.push(context), { dispose() {} }) };
	framey.open = route => opened.push(route);
	const show = async () => {
		const box = env.document.body.appendChild(env.document.createElement("div"));
		framey.pages.decky_store.render(box);
		await settle();
		return given.at(-1);
	};
	core.openInDeckyStore("decky-31", "decky_testing");
	const first = await show();
	assert.deepEqual(
		{ ...first.item },
		{ id: "decky-31", name: "decky-31", _catalogSource: "decky_testing", _catalogURL: "" },
	);
	first.leave();
	assert.deepEqual(opened, ["#decky-store", "#home"]);
	assert.equal((await show()).item, null, "asked for once, so the next time shows the list");
});
