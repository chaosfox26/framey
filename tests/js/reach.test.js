"use strict";
/* Nothing the older window could do may get lost. This lists every page it could reach and every call it could make to
   the service, and presses its way through the window we have now, from the first screen, to find each one again.
   It does not look at the words on the older pages, only at what pressing them leads to. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const { makeDom, ROOT, readLoaderConstants } = require("./harness");

/* Every page of the older window: the presses that lead there from Framey's first screen, and the calls to the service
   that pressing that page's own controls must be able to make. */
const PAGES = {
	/* controls-screens.js presses every control of these pages, so here it is enough that it names each call. */
	"#home": {
		way: [],
		calls:
			"list state_get status check enable disable uninstall update retry versions_back versions_list mod_freeze reload_one mod_quiet mod_name batch_plan batch_apply catalog_list catalog_install prefs_set loader loader_check loader_update decky_runtime_status decky_runtime_enable",
	},
	"#modules": {
		way: ["Settings", "Advanced", "Next page", "Plugin tools"],
		calls:
			"list store state_get status maint_get maint_prefs mod_order mod_sort mod_hide mod_quiet mod_freeze enable disable uninstall reload_one check update finish retry rollback repair notes ver_list ver_install companion_fetch batch_plan batch_apply maint_refresh install add",
	},
	"#discover": {
		way: ["Store", "Search", "More filters"],
		calls: "catalog_list catalog_details catalog_install catalog_sources",
	},
	"#decky-store": { way: ["Settings", "Decky plugins", "Decky Store"], calls: "decky_runtime_status" },
	"#settings:updates": {
		way: ["Settings", "Updates", "Versions and notes"],
		calls: "loader_check loader_update loader_done loader_roll notes ver_list ver_install",
	},
	"#settings:decky": {
		way: ["Settings", "Decky plugins", "Decky support package"],
		calls: "decky_runtime_status decky_runtime_enable decky_runtime_remove",
	},
	"#settings:worker": { way: ["Settings", "Advanced", "Next page", "Memory"], calls: "prefs_set" },
	"#settings:maintenance": { way: ["Settings", "Advanced", "Next page", "Upkeep checks"], calls: "maint_prefs" },
	"#settings:preferences": { way: ["Settings", "Advanced", "Next page", "Next page", "More settings"], calls: "prefs_set autocheck_status" },
	"#settings:support": { way: ["Settings", "Help", "Status"], calls: "status panel_status report_draft reload" },
	clock: { way: ["Plugins", "Night Clock"], calls: "" },
};
/* The newer pages, which the older window did not have: each press on the way, and the calls it must have led to. */
const MAKERS = "Add-on dev? Check here";
const WALKS = {
	"add a plugin from a file or a link": { way: ["Settings", "Advanced", "Add a plugin", "From a file"], calls: "file_places" },
	"turn remote access on": { way: ["Settings", "Advanced", "Next page", "Remote access", "Turn on", "Turn on"], calls: "remote_state remote_on" },
	"see the languages": { way: ["Settings", "Language"], calls: "language_list" },
	"read what Framey wrote down": {
		way: ["Settings", "Help", "Logs", "Framey"],
		calls: "log_list log_read",
	},
	"start without plugins": { way: ["Settings", "Advanced", "Start without plugins", "Turn on"], calls: "start_plain" },
	"turn developer mode off": { way: ["Settings", "Advanced", "Developer mode", "Turn off"], calls: "dev_mode" },
	"open the developer tools": { way: ["Settings", "Advanced", "Developer tools", "Run diagnostics"], calls: "dev_status diag" },
	"try an example and leave it": {
		way: [MAKERS, "A lamp", "Try it", "Back"],
		calls: "try_cards own_list try_start try_stop",
	},
	"make a plugin": { way: [MAKERS, "A lamp", "Try it", "Make a plugin", "Make it"], calls: "own_make own_start" },
	"work on a plugin": {
		way: [MAKERS, "My lamp", "Try it", "Change it", "Reload when I save", "Show the log", "Back", "Start fresh"],
		calls: "own_start own_watch own_log own_fresh",
	},
	"see the line with a mistake": { way: [MAKERS, "Broken lamp", "Try it"], calls: "own_start own_line" },
	"move a plugin to the others": { way: [MAKERS, "My lamp", "Try it", "It's ready", "Move it"], calls: "own_ready" },
	"read how a plugin gets into the Store": {
		way: [MAKERS, "My lamp", "Try it", "It's ready", "Get it into the Store"],
		calls: "own_guide",
	},
	"read about the Store on the page for makers": { way: [MAKERS, "Get it into the Store"], calls: "own_guide" },
	"take a device at home back from a plugin": {
		way: ["Plugins", "Desk Lamp", "Devices at home", "Remove Desk light"],
		calls: "home_list home_forget",
	},
	"remove a plugin": { way: [MAKERS, "My lamp", "Change it", "Remove", "Remove"], calls: "own_remove" },
};
/* Calls no control of these pages makes. Each is made by the part named here, which has tests of its own. */
const ELSEWHERE = {
	"a plugin, through its API": "fetch files_list resource steam_read open_url target_add target_remove log catalog_assess catalog_import headset_listen",
	"the window itself": "panel panel_launch panel_mode window_page fail asset locale toggle badge note_read",
	"the settings file when it is damaged": "settings_repair",
	"a report": "report_link report_open",
	"Developer tools, in dev-window.test.js": "dev_set devtools_info inspect_look inspect_set",
	"an install that is running": "catalog_job catalog_cancel",
	"the tile of a plugin": "picture",
	"the dot on the tile, in home-news.test.js": "update_news",
	"a plugin that asks for a device at home, in home-devices.test.js": "home_ask home_search home_look home_answer",
	"a plugin that asks for a file or folder, in home-choose.spec.mjs": "choose_look choose_take choose_leave",
	"administrator rights of plugins, in home-rights.test.js": "admin_off admin_on admin_state",
	"a moment after one's own plugin is on the screen, in home-own.test.js": "headset_play",
	"work in the background, in home-background.test.js": "mod_background",
	"the news about remote access, in home-remote.test.js": "remote_seen",
	"a plugin's own code in Steam's windows, in home-question.test.js": "decky_scripts",
	"a chosen file or a link, in home-file.test.js": "file_look file_install",
	"Decky plugins": "decky_code_issue decky_code_touch decky_code_revoke decky_runtime_frontend",
};
const { PANEL_JS } = readLoaderConstants(["PANEL_JS"]);
const words = text => text.split(/\s+/).filter(Boolean);

const settle = async () => {
	for (let i = 0; i < 10; i++) await new Promise(done => setImmediate(done));
};
const COMMIT = "a".repeat(40);
const plugin = (id, name, more = {}) => ({
	id,
	name,
	version: "1.0.0",
	enabled: true,
	compat: { state: "ok", badge: "ok" },
	commit: COMMIT,
	repo: "made-up/" + id,
	...more,
});
const versions = {
	versions: [
		{ tag: "v9.0.0", version: "9.0.0", commit: COMMIT, published: "2026-10-01", eligible: true },
		{ tag: "v0.9.0", version: "0.9.0", commit: COMMIT, published: "2026-01-01", eligible: true, downgrade: true },
	],
	releases: [{ tag: "v0.9.0", version: "0.9.0", commit: COMMIT, published: "2026-01-01" }],
	page: 1,
	more: false,
};
const rain = {
	id: "rain",
	name: "Rain Window",
	version: "2.0.0",
	eligible: true,
	identity: "made-up",
	description: "It rains outside the window.",
	compat: { state: "ok" },
	compatibility: { status: "compatible", basis: "declared_requirements", reason: "Fits." },
	source: { repository: "https://github.com/made-up/rain", commit: COMMIT },
	permissions: ["network"],
	tags: ["weather"],
};
const candidate = { tag: "v9.0.0", commit: COMMIT, published: "2026-10-01" };
const prefs = {
	autocheck: true,
	notify_loader: true,
	notify_plugins: true,
	workers_max: 2,
	channel: "stable",
	dev: { enabled: true },
};
const lamp = (id, name) => ({ id, name, path: "~/framey/plugins/TEST/" + id });
/* What the service does when it starts something in the test room: its page arrives, and then the answer. */
const running = (env, id) => {
	env.window.__S.K.bind(id, id + "-token", { name: "My lamp" }).register({ render: box => box.append("The lamp is on") });
	return { id, name: "My lamp" };
};
const ANSWERS = {
	list: [
		plugin("clock", "Night Clock", { companions: [{ name: "Helper", state: "missing" }] }),
		plugin("lamp", "Desk Lamp", { enabled: false, home: { lamp: { label: "your lamp" } } }),
		plugin("tide", "Tide Table", { held: true }),
		plugin("moon", "Moon Phase", { pending: "waiting" }),
	],
	home_list: { devices: [{ key: "lamp", name: "Desk light", address: "192.168.1.40", label: "your lamp" }] },
	home_forget: { ok: true },
	store: [{ id: "extra", name: "Extra Plugin", version: "1.0.0" }],
	state_get: { order: ["clock", "lamp", "tide", "moon"], sort: "custom", hidden: [], frozen: {}, prefs, safe: false },
	status: { settings_state: "ok" },
	autocheck_status: { enabled: true, last: 0 },
	check: { checked: { clock: { state: "update", latest: "9.0.0" } } },
	batch_plan: { items: [{ id: "clock", name: "Night Clock", from: "1.0.0", to: "9.0.0", eligible: true }] },
	maint_prefs: { "maint.enabled_background": true, "maint.window_days": 365 },
	maint_get: { records: {} },
	loader: { commit: "1234567", kept: true },
	remote_state: { state: "off", can: true },
	remote_on: { state: "on", can: true },
	loader_check: {
		loader: { state: "update", latest: "9.0.0", notes: "Made-up notes", candidate },
		candidate,
		installed: { version: "1.0.0" },
	},
	loader_done: { ok: true },
	loader_update: { ok: true },
	loader_roll: { ok: true },
	notes: { notes: "Made-up notes", body: "Made-up notes" },
	ver_list: versions,
	decky_runtime_status: { enabled: true, installed: true, phase: "ready", version: "1.0.0" },
	decky_runtime_enable: arg => ({ enabled: arg.enabled, installed: true }),
	panel_status: { mode: "window", layout: "window", placements: { window: true }, active: true, available: true },
	catalog_list: { rows: [rain], total: 1, origin: "network" },
	catalog_details: { entry: rain, origin: "network" },
	catalog_sources: { source: { id: "stable" } },
	catalog_install: { error: "Made-up fault" },
	report_draft: { title: "Made-up", body: "Made-up", token: "made-up" },
	try_cards: { cards: [{ id: "lamp", title: "A lamp", make: "My lamp", says: "Turns on.", icon: "plugin", code: {} }] },
	try_start: (_, env) => running(env, "framey-example"),
	own_list: { plugins: [lamp("my-lamp", "My lamp"), lamp("broken-lamp", "Broken lamp")] },
	own_make: { ok: true, ...lamp("my-lamp", "My lamp") },
	own_start: (id, env) =>
		id === "my-lamp" ? running(env, "test-my-lamp") : { error: "Made-up mistake", file: "main.js", line: 7 },
	own_fresh: (_, env) => running(env, "test-my-lamp"),
	own_log: { text: "Made-up line" },
	/* The service brings the page with this answer, and with nothing but the private object. */
	log_list: (_, env) => {
		const family = JSON.parse(fs.readFileSync(path.join(ROOT, "fy_frontend.py"), "utf8").match(/\nFAMILY = (".*")\n/)[1]),
			page = fs.readFileSync(path.join(ROOT, "fy-home-logs.js"), "utf8");
		env.window.eval("(" + family.replace("%s", () => page) + ")").call(env.window.__S.K);
		return { logs: [{ id: "", name: "Framey" }] };
	},
	log_read: { about: "Framey", parts: [] },
	own_line: { text: "made up" },
};
const open = () => {
	const env = makeDom({
		/* Developer mode is on in these answers, so its files are here too. */
		loadFiles: [...PANEL_JS.filter(file => file !== "inject.js"), "fy-dev-window.js", "fy-dev.js"],
		before(window) {
			window.FY_RUNTIME = {
				version: "1.0.0",
				api: 1,
				lang: "en",
				platform: "linux-aarch64",
				trusted_input: "off",
				panel_navigation: "launcher",
				panel_layout: "window",
			};
		},
	});
	env.onCall(raw => {
		const call = JSON.parse(raw);
		env.calls.push(call);
		if (!call.id) return;
		const answer = ANSWERS[call.method];
		/* A copy each time, as the service sends: a page may write on what it was given. */
		const copy = JSON.parse(JSON.stringify(typeof answer === "function" ? answer(call.arg, env) : (answer ?? {})));
		setImmediate(() => env.answer(call, copy));
	});
	/* The made-up browser works out every style again at each change of focus. These tests do not look at styles. */
	env.document.querySelectorAll("style").forEach(sheet => sheet.remove());
	env.plugin("clock", { name: "Night Clock" });
	env.content = env.document.querySelector('.fy-panel>[role="tabpanel"]');
	return env;
};
const name = e => (e.getAttribute("aria-label") || e.textContent || "").trim();
const usable = e => !e.hidden && !e.disabled && e.getAttribute("aria-disabled") !== "true";
const controls = env =>
	[...env.content.querySelectorAll('[role="button"],[role="switch"],[role="option"],[role="slider"],button,select,input')]
		.concat([...env.document.querySelectorAll('.fy-panel [aria-label="Page navigation"] [role="button"]')])
		.filter(usable);
const press = async (env, step) => {
	const e = controls(env).filter(x => name(x) === step.name && x.tagName === step.tag)[step.at || 0];
	if (!e) return false;
	if (step.value !== undefined) {
		e.value = step.value;
		e.dispatchEvent(new env.window.Event("input", { bubbles: true }));
		e.dispatchEvent(new env.window.Event("change", { bubbles: true }));
	} else if (e.getAttribute("role") === "slider")
		["keydown", "keyup"].forEach(type =>
			e.dispatchEvent(new env.window.KeyboardEvent(type, { key: "ArrowLeft", bubbles: true, cancelable: true })),
		);
	else e.click();
	await settle();
	return true;
};
/* Everything that can be done on the screen that shows: press, choose, or type a made-up address. */
const steps = env =>
	controls(env).flatMap(e => {
		const step = { name: name(e), tag: e.tagName, on: e.getAttribute("aria-checked") };
		/* These only show or search a text that is there already, and make no calls. */
		if (/^(Find a detail|Detail|Details|Search .*)$/.test(step.name)) return [];
		if (e.tagName === "SELECT") return [...e.options].slice(0, 20).map(o => ({ ...step, value: o.value }));
		if (e.tagName === "INPUT" && !["checkbox", "range"].includes(e.type))
			return [{ ...step, value: e.type === "number" ? "90" : "https://github.com/made-up/plugin" }];
		return /^(Close|Back)$/.test(step.name) ? [] : [step];
	});
const start = async (env, route) => {
	env.window.localStorage.clear();
	env.window.sessionStorage.clear();
	env.window.__S.K.closePanel();
	env.window.Framey.open(route);
	await settle();
};
const MOST = 1500;
const alike = text => text.replace(/Night Clock|Desk Lamp|Tide Table|Moon Phase|\d+/g, "·");
const named = step => [step.name, step.value ?? ""].join("=");
/* Presses its way through one page until every wanted call was made. Gives what is left. It goes on from the screen
   that shows for as long as something there is new, and only then opens the page again for what it passed by. */
const explore = async (env, route, wanted) => {
	const left = new Set(wanted),
		pressed = new Set(),
		times = new Map(),
		passed = [];
	/* The way to the screen that shows: each screen on it, and what was pressed there. */
	let way = [],
		heard = env.calls.length,
		turns = 0;
	const look = () => {
		const chosen = way.length && way.at(-1).step.value !== undefined ? way.at(-1).step : null,
			all = steps(env),
			screen = [...new Set(all.map(step => alike(step.name) + (step.on ?? ""))), chosen ? named(chosen) : "", alike(env.content.textContent.slice(0, 30))].sort().join("|");
		/* Back on a screen it came through: the way there is the short one. */
		const before = way.findIndex(x => x.screen === screen);
		if (before >= 0) way = way.slice(0, before);
		/* What was chosen or typed only counts once something is pressed, so then only presses follow, and first the
		   button behind the choice. */
		const after = chosen ? all.findLastIndex(step => step.name === chosen.name) + 1 : 0;
		const fresh = [...all.slice(after), ...all.slice(0, after)].filter(
			step => !(chosen && step.value !== undefined) && !pressed.has(screen + named(step)),
		);
		/* What was pressed least anywhere comes first, so every part of the page has its turn early. */
		if (!chosen) fresh.sort((a, b) => (times.get(named(a)) || 0) - (times.get(named(b)) || 0));
		return { screen, fresh };
	};
	const go = async ({ screen, step }) => {
		pressed.add(screen + named(step));
		times.set(named(step), (times.get(named(step)) || 0) + 1);
		const there = await press(env, step);
		if (there) way = [...way, { screen, step }];
		return there;
	};
	await start(env, route);
	while (left.size && turns++ < MOST) {
		const { screen, fresh } = env.window.__S.K.tab() === route ? look() : { fresh: [] };
		if (fresh.length) {
			if (fresh.length > 1) passed.push(way);
			await go({ screen, step: fresh[0] });
		} else {
			if (!passed.length) break;
			/* The nearest screen first: it is quick to open again and leads to the most. */
			const to = passed.sort((a, b) => a.length - b.length).shift();
			await start(env, route);
			way = [];
			for (const part of to) if (!(await go(part))) break;
		}
		env.calls.slice(heard).forEach(call => left.delete(call.method));
		heard = env.calls.length;
	}
	return { left: [...left], turns };
};

const walk = async (env, way) => {
	for (const label of way) {
		const e = controls(env).find(x => name(x).split(",")[0] === label);
		assert.ok(e, label + " is on the screen: " + controls(env).map(name).join(" / "));
		e.click();
		await settle();
	}
};

for (const [route, { way, calls }] of Object.entries(PAGES))
	test("from the first screen a person can reach " + route + " and all it can do", async t => {
		const env = open();
		t.after(() => env.window.close());
		await start(env, "#home");
		await walk(env, way);
		assert.equal(env.window.__S.K.tab(), route);
		assert.doesNotMatch(env.content.textContent, /is not available|did not load/);
		if (route === "#home") {
			const source = fs.readFileSync(path.join(__dirname, "controls-screens.js"), "utf8");
			return words(calls).forEach(call => assert.match(source, new RegExp("\\b" + call + "\\b"), call));
		}
		const { left, turns } = await explore(env, route, words(calls));
		t.diagnostic(turns + " screens");
		assert.deepEqual(left, [], "no control of " + route + " makes these calls any more");
	});

for (const [what, { way, calls }] of Object.entries(WALKS))
	test("from the first screen a person can " + what, async t => {
		const env = open();
		t.after(() => env.window.close());
		await start(env, "#home");
		const before = env.calls.length;
		await walk(env, way);
		const made = new Set(env.calls.slice(before).map(call => call.method));
		assert.deepEqual(words(calls).filter(call => !made.has(call)), [], "these calls were not made");
	});

test("every call the window can make is in the lists above", () => {
	const known = new Set(
		[...[...Object.values(PAGES), ...Object.values(WALKS)].map(page => page.calls), ...Object.values(ELSEWHERE), "loader_check settings_repair"].flatMap(words),
	);
	for (const file of [...PANEL_JS, "fy-dev.js"]) {
		const source = fs.readFileSync(path.join(ROOT, file), "utf8");
		for (const [, method] of source.matchAll(/\b(?:call|post|sendCoreCall)\(\s*"([a-z_]+)"/g))
			assert.ok(known.has(method) || method === "_core", file + " calls " + method);
	}
});
