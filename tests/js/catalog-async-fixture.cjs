"use strict";
// A store page with replies that arrive when the test says so.
const assert = require("assert");
const { makeDom } = require("./harness");
const optionalStore = require("./optional-store-fixture.cjs");
const catalogDriver = require("./catalog-fixture-driver.test");

const FILES = ["fy-api.js", "fy-ui.js", "fy-pages.js", "fy-strings-en.js", "fy-modules.js", "fy-catalog.js"];
const DEFER = Symbol("deferred reply");
const settle = async () => {
	for (let i = 0; i < 8; i++) await new Promise(resolve => setImmediate(resolve));
};
const item = (id = "alpha", extra = {}) =>
	Object.assign(
		{
			id,
			name: id === "alpha" ? "Alpha utility" : "Beta utility",
			version: "1.0.0",
			description: "A generic catalog test utility.",
			category: "Utilities",
			author: "Example author",
			source: { repository: "https://example.com/" + id, commit: "0123456789abcdef", path: "" },
			identity: "review-" + id,
			channel: "stable",
			installed: false,
			eligible: true,
			compat: { state: "ok", badge: "ok", msg: "Compatible" },
		},
		extra,
	);
const listing = (...rows) => ({
	rows,
	total: rows.length,
	offset: 0,
	limit: 50,
	categories: ["Utilities", "Games"],
	source: { id: "stable", label: "Stable", url: "https://example.com/catalog.json" },
	origin: "downloaded",
	stale: false,
	checked_at: 1790000000,
	downloaded_at: 1790000000,
});

const nativeSourceState = (source = listing().source, customURL = "") => ({
	source,
	sources: [
		listing().source,
		{ id: "testing", label: "Testing", url: "https://example.com/testing.json" },
		{ id: "custom", label: "Custom", url: customURL },
	],
	decky_sources: [
		{ id: "decky_stable", label: "Decky Store", url: "https://example.com/decky-stable.json" },
		{ id: "decky_testing", label: "Decky Store Testing", url: "https://example.com/decky-testing.json" },
	],
	custom_url: customURL,
});

const boot = (overrides = {}) => {
	const calls = [];
	const rejected = new Map();
	const pagehide = { added: [], removed: [], live: new Set(), baseline: null };
	const replies = Object.assign(
		{
			decky_runtime_status: optionalStore.status,
			state_get: { order: [], hidden: [], prefs: {}, frozen: {}, safe: false },
			catalog_list: listing(item(), item("beta")),
			catalog_details: arg => ({ entry: item(arg.id), source: listing().source, origin: "downloaded", stale: false }),
			catalog_sources: nativeSourceState(),
			catalog_install: { ok: "alpha", version: "1.0.0" },
		},
		overrides,
	);
	const env = makeDom({
		before(w) {
			const add = w.addEventListener.bind(w);
			const remove = w.removeEventListener.bind(w);
			w.addEventListener = (name, listener, options) => {
				if (name === "pagehide") {
					pagehide.added.push(listener);
					pagehide.live.add(listener);
				}
				return add(name, listener, options);
			};
			w.removeEventListener = (name, listener, options) => {
				if (name === "pagehide") {
					pagehide.removed.push(listener);
					pagehide.live.delete(listener);
				}
				return remove(name, listener, options);
			};
			w.FY_RUNTIME = {
				panel_layout: "compact",
				version: "1.1.0",
				api: 1,
				platform: "linux-aarch64",
				lang: "en",
				trusted_input: "off",
			};
			w.fyCall = raw => {
				const call = JSON.parse(raw);
				calls.push(call);
				if (!call.id) return;
				const reply = replies[call.method];
				const result = typeof reply === "function" ? reply(call.arg, call) : reply;
				if (result === DEFER) return;
				Promise.resolve(result === undefined ? { error: "unhandled " + call.method } : result).then(value =>
					w.Framey._reply(call.gen, call.id, value),
				);
			};
		},
		loadFiles: FILES.slice(0, -1),
	});
	const FY = env.window.Framey;
	const K = env.window.__S.K;
	const realCall = K.call;
	K.call = (method, arg) => {
		if (rejected.has(method)) {
			const error = rejected.get(method);
			rejected.delete(method);
			return Promise.reject(error);
		}
		return realCall(method, arg);
	};
	pagehide.baseline = new Set(pagehide.live);
	env.load("fy-catalog.js");
	optionalStore.install(env);
	const panel = env.document.querySelector('[role="region"][aria-label="Framey"]');
	const box = () => panel.querySelector('[role="tabpanel"]').firstElementChild;
	const driver = catalogDriver(env, box);
	const controls = driver.controls;
	const find = (label, index = 0) => {
		const hits = controls().filter(node => (node.getAttribute("aria-label") || node.textContent) === label);
		assert.ok(
			hits[index],
			"missing control " +
				label +
				"; controls: " +
				controls()
					.map(node => node.getAttribute("aria-label") || node.textContent)
					.join(" | "),
		);
		return driver.label(label) || hits[index];
	};
	const sent = method => calls.filter(call => call.method === method);
	return {
		env,
		FY,
		K,
		w: env.window,
		d: env.document,
		replies,
		box: () => driver.proxy(box()),
		calls,
		sent,
		find,
		pagehide,
		last: method => sent(method).at(-1),
		text: driver.text,
		body: () => env.document.body.textContent,
		has: label => controls().some(node => (node.getAttribute("aria-label") || node.textContent) === label),
		rejectNext: (method, error) => rejected.set(method, error),
		open: async () => {
			FY.open("#discover");
			await settle();
		},
		away: async () => {
			FY.open("#settings");
			await settle();
		},
		click: async (label, index = 0) => {
			find(label, index).click();
			await settle();
		},
		answer: async (call, value) => {
			env.answer(call, value);
			await settle();
		},
		progress: async value => {
			env.event("_core", "progress", value);
			await settle();
		},
	};
};

const tests = [];
const t = (name, run) => tests.push([name, run]);
const details = (entry, extra = {}) =>
	Object.assign({ entry, source: listing().source, origin: "downloaded", stale: false }, extra);
const search = async (c, value) => {
	const input = c.box().querySelector('input[aria-label="Search modules"]');
	assert.ok(input, "search input exists");
	input.value = value;
	input.dispatchEvent(new c.w.Event("input", { bubbles: true }));
	await c.click("Search");
};
const select = async (c, label, value) => {
	const control = c.box().querySelector('select[aria-label="' + label + '"]');
	assert.ok(control, label + " filter exists");
	control.value = value;
	control.dispatchEvent(new c.w.Event("change", { bubbles: true }));
	await settle();
};
const startInstall = async c => {
	await c.click("Details: Alpha utility");
	await c.click("Install Alpha utility");
	await c.click("Install");
};
const edit = async (c, label, value) => {
	const input = c.box().querySelector('input[aria-label="' + label + '"]');
	assert.ok(input, label + " input exists");
	input.value = value;
	input.dispatchEvent(new c.w.Event("input", { bubbles: true }));
	await settle();
};
const DECKY_SOURCES = [
	{ id: "stable", label: "Stable", url: "https://example.com/framey-stable.json" },
	{ id: "testing", label: "Testing", url: "https://example.com/framey-testing.json" },
	{ id: "custom", label: "Custom", url: "" },
	{ id: "decky_stable", label: "Decky stable", url: "https://example.com/decky-stable.json" },
	{ id: "decky_testing", label: "Decky testing", url: "https://example.com/decky-testing.json" },
];
const deckySource = id => DECKY_SOURCES.find(source => source.id === id);
const deckyEntry = (id = "decky-1", extra = {}) =>
	Object.assign(
		{
			id,
			name: id === "decky-1" ? "Decky alpha utility" : "Decky beta utility",
			version: "2.0.0",
			description: "A generic Decky catalog test utility.",
			category: "Utilities",
			tags: [],
			source: { repository: "", url: "https://example.com/decky-stable.json" },
			format: "decky",
			kind: "decky",
			read_only: true,
			eligible: false,
			installed: false,
			version_count: 2,
			identity: (id === "decky-1" ? "1" : "2").repeat(64),
			architecture: "unknown",
			compat: { state: "incompatible", badge: "port", msg: "Decky package format requires a Framey port" },
			versions: [
				{
					name: "2.0.0",
					hash: "a".repeat(64),
					created: "2026-10-01T00:00:00Z",
					downloads: 100,
					updates: "Generic current version",
					identity: "c".repeat(64),
				},
				{
					name: "1.0.0",
					hash: "b".repeat(64),
					created: "2026-09-01T00:00:00Z",
					downloads: 200,
					updates: "Generic older version",
					identity: "d".repeat(64),
				},
			],
		},
		extra,
	);
const deckyListing = source => {
	const rows = [deckyEntry(), deckyEntry("decky-2")].map(({ versions, ...entry }) =>
		Object.assign(entry, { source: { repository: "", url: deckySource(source).url } }),
	);
	return Object.assign(listing(...rows), { source: deckySource(source) });
};
const deckyDetails = (entry, source = "decky_stable") => ({
	entry: Object.assign({}, entry, { source: { repository: "", url: deckySource(source).url } }),
	source: deckySource(source),
	origin: "downloaded",
	stale: false,
});
const deckyAssessment = (id = "decky-1", extra = {}) =>
	Object.assign(
		{
			id,
			format: "decky",
			read_only: true,
			version: "2.0.0",
			hash: "a".repeat(64),
			assessment: {
				state: "port_required",
				label: "Needs a Framey port",
				architecture: "unknown",
				root_required: null,
				native_binaries: [],
				has_frontend: true,
				has_backend: true,
				flags: [],
				dependencies: [],
				reasons: [],
				warnings: [],
				verified_sha256: true,
				bytes: 1024,
				files: 3,
				not_executed: true,
			},
		},
		extra,
	);
const deckyBoot = (overrides = {}) => {
	const c = boot(
		Object.assign(
			{
				catalog_sources: arg => ({
					source: deckySource(arg.source || "stable"),
					sources: DECKY_SOURCES.filter(source => !source.id.startsWith("decky_")),
					decky_sources: DECKY_SOURCES.filter(source => source.id.startsWith("decky_")),
					custom_url: "",
				}),
				catalog_list: arg =>
					arg.source.startsWith("decky_") ? deckyListing(arg.source) : listing(item(), item("beta")),
				catalog_details: arg =>
					arg.source.startsWith("decky_") ? deckyDetails(deckyEntry(arg.id), arg.source) : details(item(arg.id)),
				catalog_assess: DEFER,
			},
			overrides,
		),
	);
	c.openNative = c.open;
	c.open = async () => {
		c.FY.open("#decky-store");
		await settle();
	};
	return c;
};
const selectDeckyVersion = async (c, name) => {
	const control = c.box().querySelector('select[aria-label="Version"]');
	assert.ok(control, "Decky version selector exists");
	const option = [...control.options].find(option => option.textContent.includes(name));
	assert.ok(option, "Decky version " + name + " is available");
	await select(c, "Version", option.value);
};
const selectedDeckyVersion = c => {
	const control = c.box().querySelector('select[aria-label="Version"]');
	assert.ok(control, "Decky version selector exists");
	return control.selectedOptions[0].textContent;
};
const startInspection = async c => {
	await c.click("Details: Decky alpha utility");
	await c.click("Inspect compatibility");
};

const run = async () => {
	let fail = 0;
	for (const [name, test] of tests) {
		try {
			await test();
			console.log("ok   " + name);
		} catch (error) {
			fail++;
			console.log("FAIL " + name + "\n" + (error.stack || error));
		}
	}
	console.log(tests.length - fail + " passed, " + fail + " failed, " + tests.length + " total");
	process.exit(fail ? 1 : 0);
};

module.exports = {
	assert, DEFER, settle, item, listing, nativeSourceState, boot, t, details, search, select, startInstall, edit,
	deckySource, deckyEntry, deckyListing, deckyDetails, deckyAssessment, deckyBoot, selectDeckyVersion,
	selectedDeckyVersion, startInspection, run,
};
