"use strict";
// What a person reads above an imported plugin's page, with a stand-in for the page itself.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { JSDOM } = require(path.join(process.env.FRAMEY_JSDOM || "", "node_modules/jsdom"));
const { createFrameyDeckyProvider } = require("../../decky_runtime/client.js");

test("the line above a plugin says it is starting, why it was refused, and then the usual text", async t => {
	let shown;
	for (const name of [
		"ViewRuntime",
		"DeckyNavigation",
		"DeckyMenus",
		"DeckySidebar",
		"DeckyModules",
		"DeckyAssets",
		"DeckyHost",
	])
		globalThis["createFramey" + name] = () => {};
	globalThis.createFrameyDeckyHost = (api, options) => {
		shown = options;
		return { load: async () => options.onStatus({ panel: "mounted", unsupported: [] }), status() {}, dispose() {} };
	};
	t.after(() => Object.keys(globalThis).forEach(key => key.startsWith("createFramey") && delete globalThis[key]));
	const container = new JSDOM("<main></main>").window.document.querySelector("main");
	const { mount } = createFrameyDeckyProvider().attach({
		api: { id: "example" },
		alive: () => true,
		current: () => true,
		request: async () => ({}),
		cleanupRequest() {},
		lost() {},
	});
	const descriptor = { v: 1, apiVersion: 2, name: "Example", source: "", format: "esm" };
	await mount(container, descriptor);
	const line = () => container.firstChild.textContent;
	assert.match(line(), /^Experimental compatibility/);
	shown.onBackend("starting", "");
	assert.equal(line(), "This plugin is starting. That can take a few seconds.");
	shown.onStatus({ panel: "mounted", unsupported: ["layout.overflow"] });
	assert.match(line(), /is starting/);
	shown.onBackend("failed", "There is no room to start this plugin yet.");
	assert.equal(line(), "There is no room to start this plugin yet.");
	shown.onBackend("ready", "");
	assert.match(line(), /Scroll to see all controls/);
	const old = shown;
	await mount(container, descriptor);
	old.onBackend("starting", "");
	assert.match(line(), /^Experimental compatibility/);
});
