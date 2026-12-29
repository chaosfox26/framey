"use strict";
// Each page part may be missing or broken. The others must still work, and the page must say what is wrong.
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { makeDom, PAGE_PARTS, SETTINGS_PARTS, readLoaderConstants } = require("./harness");
const settle = async () => {
	for (let i = 0; i < 10; i++) await new Promise(r => setImmediate(r));
};
const BASE = ["fy-api.js", "fy-ui.js", "fy-pages.js", "fy-strings-en.js"];
const FILES = [...PAGE_PARTS, "fy-modules.js", ...SETTINGS_PARTS, "fy-settings.js"];
const REPLIES = {
	list: [{ id: "a", name: "Alpha", version: "1.0.0", enabled: true, compat: { badge: "ok" } }],
	store: [],
	state_get: { order: [], sort: "custom", hidden: [], frozen: {}, prefs: { channel: "stable" }, safe: false },
	status: { settings_state: "corrupt" },
	loader: { commit: "1234567", kept: false },
	autocheck_status: { enabled: false, last: 0 },
	maint_prefs: {},
	maint_get: { records: {} },
};
const without = async (missing, route) => {
	const env = makeDom({
		before(w) {
			w.FY_RUNTIME = { version: "1.0.0", lang: "en", trusted_input: "off", panel_layout: "compact" };
			w.fyCall = raw => {
				const c = JSON.parse(raw);
				if (c.id) Promise.resolve(REPLIES[c.method] ?? {}).then(v => w.Framey._reply(c.gen, c.id, v));
			};
		},
	});
	[...BASE, ...FILES].filter(f => f !== missing).forEach(f => env.loadOnly(f));
	const box = env.document.createElement("div");
	env.document.body.append(box);
	const entry = env.window.Framey.pages && env.window.Framey.pages[route];
	if (entry) entry.render(box);
	await settle();
	return { env, box, entry };
};

test("the panel loads the parts in the order the pages need", () => {
	const { PANEL_JS, MANIFEST } = readLoaderConstants(["PANEL_JS", "MANIFEST"]);
	const at = FILES.map(f => PANEL_JS.indexOf(f));
	assert.ok(at.every(i => i > 0));
	assert.deepEqual(at, [...at].sort((a, b) => a - b));
	FILES.forEach(f => assert.ok(MANIFEST.includes(f), f));
});
for (const file of ["fy-page-results.js", "fy-versions.js", "fy-upstream.js"].concat(SETTINGS_PARTS, "fy-settings.js"))
	test("Plugin tools still list plugins without " + file, async () => {
		const c = await without(file, "modules");
		if (file === "fy-page-results.js") assert.equal(c.entry, undefined);
		else assert.match(c.box.textContent, /Alpha/);
		c.env.window.close();
	});
for (const file of ["fy-modules.js", "fy-page-results.js", "fy-versions.js", "fy-upstream.js", "fy-plugin-actions.js"].concat(SETTINGS_PARTS))
	test("Settings still open without " + file, async () => {
		const c = await without(file, "settings");
		assert.doesNotMatch(c.box.textContent, /Failed/);
		assert.ok(c.box.querySelector('[role="button"]'));
		c.env.window.close();
	});
test("each Settings group opens when its part is missing, and says so", async () => {
	for (const [file, id] of [
		["fy-settings-updates.js", "updates"],
		["fy-settings-decky.js", "decky"],
	]) {
		const c = await without(file, "settings");
		const K = c.env.window.__S.K;
		K.singleWindow = () => true;
		const panel = c.env.document.createElement("div");
		panel.className = "fy-panel";
		const box = c.env.document.createElement("div");
		panel.append(box);
		c.env.document.body.append(panel);
		K.windowPages.find(p => p.id === "#settings:" + id).render(box);
		await settle();
		assert.match(box.textContent, /Unavailable/, file);
		c.env.window.close();
	}
});
