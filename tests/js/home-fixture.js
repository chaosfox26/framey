"use strict";
/* A Framey window with made-up answers, for the tests of its pages. */
const assert = require("node:assert/strict");
const { byPerson, makeDom } = require("./harness");

const PAGES = [
	"fy-strings-en.js",
	"fy-pictures.js",
	"fy-fit.js",
	"fy-home-kit.js",
	"fy-home-plugins.js",
	"fy-home-store.js",
	"fy-home-file.js",
	"fy-news.js",
	"fy-home-settings.js",
	"fy-home-devices.js",
	"fy-guest.js",
	"fy-home-own.js",
	"fy-home-dev.js",
	"fy-home.js",
];
const settle = async () => {
	for (let i = 0; i < 12; i++) await new Promise(resolve => setImmediate(resolve));
};
const plugin = (id, name, more = {}) => ({
	id,
	name,
	version: "1.0.0",
	enabled: true,
	compat: { state: "ok" },
	...more,
});
const prefs = { autocheck: false, notify_loader: false, notify_plugins: false };

/* A window with made-up answers. A method whose answer is null stays waiting, so a test can look meanwhile. */
const open = async (t, answers = {}, { without = [], more = [], memory, session, trusted, person } = {}) => {
	let hand = {};
	const env = makeDom({
		loadFiles: ["fy-api.js"],
		before(window) {
			if (person) watchPresses((hand = { window }));
			window.FY_RUNTIME = {
				version: "1.1.0",
				panel_navigation: "launcher",
				panel_layout: "window",
				trusted_input: trusted,
			};
			Object.entries(memory || {}).forEach(([key, value]) => window.localStorage.setItem(key, value));
			Object.entries(session || {}).forEach(([key, value]) => window.sessionStorage.setItem(key, value));
		},
	});
	if (person) Object.defineProperty(env, "real", { get: () => hand.real, set: on => (hand.real = on) });
	t.after(() => env.window.close());
	/* Turning a plugin on or off shows in the list, as it does in the real service. */
	const turn = on => id => {
		if (Array.isArray(replies.list)) replies.list = replies.list.map(x => (x.id === id ? { ...x, enabled: on } : x));
		return { ok: true };
	};
	const replies = {
		enable: turn(true),
		disable: turn(false),
		list: [plugin("clock", "Night Clock"), plugin("lamp", "Desk Lamp", { enabled: false })],
		state_get: { order: ["clock", "lamp"], hidden: [], prefs },
		status: { settings_state: "ok" },
		decky_runtime_status: { enabled: false },
		loader: { kept: false },
		catalog_list: { rows: [], origin: "network" },
		...answers,
	};
	env.replies = replies;
	env.onCall(raw => {
		const call = JSON.parse(raw);
		env.calls.push(call);
		if (!call.id) return;
		const reply = replies[call.method];
		if (reply === null) return;
		setImmediate(async () => {
			const value = typeof reply === "function" ? reply(call.arg) : (reply ?? {});
			env.answer(call, value instanceof Promise ? await value : value);
		});
	});
	env.window.Framey.pages = {};
	[...more, ...PAGES].filter(file => !without.includes(file)).forEach(env.load);
	/* The made-up browser works out every style again at each change of focus. These tests do not look at styles. */
	env.document.querySelectorAll("style").forEach(sheet => sheet.remove());
	env.box = () => env.document.querySelector(".fyh");
	env.said = () => env.box().textContent;
	env.find = (name, role = "button") =>
		[...env.box().querySelectorAll('[role="' + role + '"]')].find(e =>
			name instanceof RegExp ? name.test(e.getAttribute("aria-label")) : e.getAttribute("aria-label") === name,
		);
	env.press = async (name, role) => {
		const control = env.find(name, role);
		assert.ok(control, "there is a " + (role || "button") + " called " + name + " in: " + env.said());
		control.click();
		await settle();
	};
	env.window.Framey.open("#home");
	await settle();
	return env;
};
/* What the next window finds: the place, or everything when the service loads the window again in the same page. */
const kept = env => ({ fyHome: env.window.localStorage.getItem("fyHome") });

/* Time goes by: the timers and the clock on the wall. */
const later = (env, ms) => {
	const { Date } = env.window,
		then = Date.now() + ms;
	Date.now = () => then;
	env.clock.tick(ms);
};

const RAIN = { id: "rain", name: "Rain Window", version: "1.0.0", eligible: true, compat: { state: "ok" } };
const installRain = async (t, answer, more = {}) => {
	const env = await open(t, { catalog_list: { rows: [RAIN], origin: "network" }, catalog_install: answer, ...more });
	await env.press("Store");
	await env.press(/^Rain Window/);
	await env.press("Install");
	await env.press("Install");
	return env;
};

/* A press by a person. The made-up browser cannot make one, so what listens is told that it was one. */
const watchPresses = env => {
	const target = env.window.EventTarget.prototype,
		{ addEventListener } = target;
	target.addEventListener = function (type, run, options) {
		const heard = event => {
			/* On the event itself, as the browser does it: Framey asks the browser, not the object it is given. */
			if (env.real) byPerson(event);
			return run(event);
		};
		return addEventListener.call(this, type, typeof run === "function" ? heard : run, options);
	};
};

module.exports = { watchPresses, settle, plugin, prefs, open, kept, later, installRain };
