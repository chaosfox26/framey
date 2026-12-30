"use strict";
// One source for the shared Store. The separately installed Decky runtime must borrow it, never carry a copy that can drift.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const { ROOT, makeDom, readLoaderConstants } = require("./harness");
const optionalStore = require("./optional-store-fixture.cjs");

const SHARED = ["fy-store-data.js", "fy-store-job.js", "fy-store-view.js", "fy-store-panel.js", "fy-store-window.js", "fy-catalog.js"];
const { FILES, SOURCE } = require("./decky-frontend.cjs");
const read = file => fs.readFileSync(path.join(ROOT, file), "utf8");
const lines = source =>
	source
		.split(/\r?\n/)
		.map(line => line.trim())
		.filter(line => line.length > 3 && !/^[/*]/.test(line));
const RUN = 8;
const runs = source => {
	const all = lines(source);
	return new Set(all.slice(0, 1 - RUN).map((_, at) => all.slice(at, at + RUN).join("\n")));
};
const copied = (one, other) => {
	const known = runs(one);
	return [...runs(other)].filter(run => known.has(run));
};

test("the check itself notices a copied piece of code", () => {
	const piece = read("fy-store-data.js").split("\n").slice(60, 90).join("\n");
	assert.ok(copied(read("fy-store-data.js"), SOURCE + "\n" + piece).length > 0);
});

test("the Decky Store has no copy of the shared Store", () => {
	for (const file of SHARED)
		for (const own of FILES) assert.deepEqual(copied(read(file), read(own)), [], file + " is repeated in " + own);
	assert.match(SOURCE, /context\.storeView\.open\(/);
	assert.match(read("fy-decky-store.js"), /storeView: privateApi\.storeView/);
});

test("each Store file has one job and stays small", () => {
	for (const file of [...SHARED, "fy-decky-store.js", ...FILES])
		assert.ok(read(file).split("\n").length <= 1000, file + " is over 1000 lines");
	for (const word of ["document.", "createElement", "kit"])
		assert.ok(!read("fy-store-data.js").includes(word), "store data must not draw: " + word);
});

test("the panel loads the shared Store before the pages that use it", () => {
	const { PANEL_JS: order } = readLoaderConstants(["PANEL_JS"]);
	const wanted = ["fy-modules.js", ...SHARED, "fy-decky-store.js"];
	assert.deepEqual(
		order.filter(file => wanted.includes(file)),
		wanted,
	);
});

test("a Decky runtime made for another Framey says so instead of breaking", () => {
	const factory = new Function("const FRAMEY_DECKY_HELD = {};\n" + SOURCE + "\nreturn createFrameyDeckyStore;")();
	const context = { kit: {}, alive: () => true, generation: 1 };
	assert.throws(() => factory(context), /Update Framey/);
	assert.throws(() => factory({ ...context, storeView: { version: 2 } }), /Update Framey/);
});

test("with any one Store file missing, Framey still starts and both Stores say something true", async () => {
	const files = [...SHARED, "fy-decky-store.js"];
	for (const missing of files)
		for (const layout of ["compact", "window"]) {
			const env = makeDom({
				without: [missing],
				before(w) {
					w.FY_RUNTIME = { panel_layout: layout, panel_navigation: "launcher", trusted_input: "off", lang: "en" };
					w.fyCall = raw => {
						const call = JSON.parse(raw);
						const reply = {
							decky_runtime_status: optionalStore.status,
							catalog_sources: { source: { id: "stable" } },
							catalog_list: { rows: [{ id: "one", name: "Example one" }], total: 1 },
						}[call.method];
						if (call.id) Promise.resolve(reply || {}).then(value => w.Framey._reply(call.gen, call.id, value));
					};
				},
				loadFiles: ["fy-api.js", "fy-ui.js", "fy-pages.js", "fy-strings-en.js", "fy-modules.js", "fy-catalog.js"],
			});
			optionalStore.install(env);
			for (const name of ["store", "decky_store"]) {
				const page = env.window.Framey.pages[name];
				if (!page) {
					assert.ok({ store: "fy-catalog.js", decky_store: "fy-decky-store.js" }[name] === missing);
					continue;
				}
				const box = env.document.createElement("div");
				env.document.body.append(box);
				page.render(box);
				for (let n = 0; n < 20; n++) await new Promise(resolve => setImmediate(resolve));
				/* The panel shows one step at a time, so its Search field stands for a list that works. */
				const works = /Example one/.test(box.textContent) || !!box.querySelector("input");
				assert.ok(works || /Update/.test(box.textContent), [missing, layout, name, box.textContent].join(" | "));
				page.leave();
			}
			env.window.close();
		}
});
