"use strict";
// The small file Framey writes around an imported plugin's page, as the importer really writes it.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { execFileSync } = require("node:child_process");

const wrapper = execFileSync(
	process.env.FRAMEY_PYTHON || "python3",
	[
		"-B",
		"-c",
		"import sys; sys.path.insert(0, sys.argv[1])\n" +
			"from decky_runtime import importer\n" +
			"report = dict(name='Example', frontend_format='esm', module_graph={}, has_backend=False)\n" +
			"sys.stdout.write(importer.wrapper.main_source({'dist/index.js': b'export default 1'}, report, {}))",
		path.resolve(__dirname, "../.."),
	],
	{ encoding: "utf8" },
);

function open() {
	const pages = [];
	let plugin, cleanup;
	const Framey = {
		register(value) {
			plugin = value;
			return {
				cleanup: fn => (cleanup = fn),
				compat: {
					mount: container =>
						new Promise(resolve => {
							const page = { container, closed: 0, ready: () => resolve({ dispose: () => page.closed++ }) };
							pages.push(page);
						}),
				},
			};
		},
	};
	new Function("Framey", wrapper)(Framey);
	return { pages, plugin, cleanup: () => cleanup() };
}
const settle = () => new Promise(setImmediate);

test("leaving a plugin's tab closes its page once, and coming back opens a new one", async () => {
	const { pages, plugin, cleanup } = open();
	plugin.render("first");
	pages[0].ready();
	await settle();
	const { leave } = plugin; // Framey calls it by itself, without the plugin in front.
	leave();
	assert.equal(pages[0].closed, 1);
	leave();
	assert.equal(pages[0].closed, 1);
	plugin.render("second");
	pages[1].ready();
	await settle();
	assert.equal(pages[1].closed, 0);
	cleanup();
	assert.deepEqual(
		pages.map(page => page.closed),
		[1, 1],
	);
});

test("a page that is still loading when the person leaves is closed as soon as it is there", async () => {
	const { pages, plugin } = open();
	plugin.render("first");
	plugin.leave();
	pages[0].ready();
	await settle();
	assert.equal(pages[0].closed, 1);
});
