"use strict";
// What a plugin and its maker hear when it uses the oldest of Decky's calls.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createFrameyDeckyOldCalls } = require("../../decky_runtime/compat/decky-old-calls.js");

test("callServerMethod answers as a failed call in Decky, and names what to use instead", async () => {
	const missed = [],
		said = [];
	const { callServerMethod } = createFrameyDeckyOldCalls({ missing: x => missed.push(x), warn: x => said.push(x) });
	for (const [name, instead] of [
		["http_request", /Use serverAPI\.fetchNoCors\.$/],
		["execute_in_tab", /Use serverAPI\.executeInTab\.$/],
		["inject_css_into_tab", /injectCssIntoTab/],
		["filepicker_ls", /openFilePicker/],
		["get_setting", /SettingsManager in the plugin's Python/],
		["anything", /a function in the plugin's Python/],
		["constructor", /a function in the plugin's Python/],
		[undefined, /"undefined"/],
	]) {
		const answer = await callServerMethod(name, { made: "up" });
		assert.equal(answer.success, false);
		assert.match(answer.result, instead);
		assert.equal(said.at(-1), answer.result);
	}
	assert.deepEqual([...new Set(missed)], ["serverAPI.callServerMethod"]);
});
