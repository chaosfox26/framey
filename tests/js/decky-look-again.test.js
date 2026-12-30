"use strict";
// Holds a note: a listed plugin that has to be read again before Framey offers more of Steam to plugins.
// The other way into Steam, the rooms in its page, is held by tests/test_decky_look_again.py.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { JSDOM } = require(path.join(process.env.FRAMEY_JSDOM || "", "node_modules/jsdom"));
const { createFrameyDeckyProvider } = require("../../decky_runtime/client.js");
const { createFrameyDeckyNotice } = require("../../decky_runtime/compat/decky-notice.js");
globalThis.FRAMEY_DECKY_ROOMS = false; // Put before it by runtime.py.
const { packages } = require("../../decky_runtime/compat/reviewed.json");
const { RENDERERS, openPlugin, panel } = require("./decky-renderers.cjs");

const NAME = "Quick Launch";
const listed = Object.values(packages).some(entry => entry.name === NAME);

/* What Framey's own client gives the page of a plugin, without the parts that draw. */
async function given(t) {
	let options;
	for (const name of ["ViewRuntime", "DeckyNavigation", "DeckyMenus", "DeckySidebar"])
		globalThis["createFramey" + name] = () => {};
	globalThis.createFrameyDeckyNotice = createFrameyDeckyNotice;
	globalThis.createFrameyDeckyHost = (api, all) => {
		options = all;
		return { load: async () => {}, status() {}, dispose() {} };
	};
	t.after(() => Object.keys(globalThis).forEach(key => key.startsWith("createFramey") && delete globalThis[key]));
	const client = createFrameyDeckyProvider().attach({
		api: { id: "example" },
		alive: () => true,
		current: () => true,
		request: async () => ({}),
		cleanupRequest() {},
		lost() {},
	});
	const container = new JSDOM("<main></main>").window.document.querySelector("main");
	await client.mount(container, { v: 1, apiVersion: 2, name: "Example", source: "", format: "esm" });
	return Object.fromEntries(Object.entries(options).filter(([key]) => !/^(create|on)[A-Z]/.test(key)));
}
const ASKS = `window.said = "answered";
	try { window.SteamClient.Apps.AddShortcut("Example", "/made-up", "", ""); } catch { window.said = "refused"; }`;
const answer = async (t, options) =>
	(await openPlugin(t, RENDERERS["Framey's renderer"], panel(`h("p", null, "Example")`, ASKS), options)).realm.said;

test("this check notices when Framey answers a plugin that asks for a new shortcut", async t => {
	assert.equal(await answer(t, { steamClient: { Apps: { AddShortcut() {} } } }), "answered");
});

test(NAME + " is read again before plugins may add shortcuts", { skip: !listed && "it is not on the list" }, async t => {
	assert.equal(
		await answer(t, await given(t)),
		"refused",
		"Plugins can add shortcuts now. Look at " + NAME + " again first.",
	);
});
