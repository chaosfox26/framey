"use strict";
// The window must still load when any one of its scripts is missing or damaged.
// The list of scripts comes from the loader, so a new script is covered at once.
require("./guard");
const assert = require("node:assert");
const path = require("node:path");
const { execFileSync } = require("node:child_process");
const { test } = require("node:test");
const { JSDOM } = require(
	process.env.FRAMEY_JSDOM ? require.resolve("jsdom", { paths: [process.env.FRAMEY_JSDOM] }) : "jsdom",
);

const DUMP = path.join(__dirname, "../fixtures/j/broken_panel_dump.py");
const { "": whole, ...damaged } = JSON.parse(
	execFileSync(process.env.FRAMEY_PYTHON || "python3", [DUMP], { encoding: "utf8", maxBuffer: 1 << 28 }),
);
// inject.js is the page's own start: without it there is no window to keep.
delete damaged["inject.js"];

const load = script => {
	const { window } = new JSDOM("<!doctype html><body></body>", {
		url: "https://steamloopback.host/",
		runScripts: "outside-only",
		pretendToBeVisual: true,
	});
	window.IntersectionObserver = class {
		observe() {}
		unobserve() {}
		disconnect() {}
	};
	const errors = [];
	window.console.error = message => errors.push(String(message));
	window.fyCall = (() => {}).bind(null);
	try {
		const core = window.eval(script);
		return { errors, core: typeof core };
	} finally {
		window.close();
	}
};

test("the undamaged window loads without errors", () => {
	assert.deepEqual(load(whole), { errors: [], core: "object" });
});

for (const [name, scripts] of Object.entries(damaged)) {
	for (const [kind, script] of Object.entries(scripts)) {
		test(`the window loads with ${name} damaged: ${kind}`, () => {
			assert.equal(load(script).core, "object");
		});
	}
}
