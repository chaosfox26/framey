"use strict";
// The real Framey window with made-up replies. Tests press only controls a person can see on the current page.
const assert = require("node:assert/strict");
const { makeDom } = require("./harness");
const FILES = ["fy-api.js", "fy-ui.js", "fy-pages.js", "fy-strings-en.js", "fy-modules.js", "fy-settings.js"];
const settle = async () => {
	for (let i = 0; i < 12; i++) await new Promise(r => setImmediate(r));
};
const boot = (replies, files = FILES, without = [], runtime = {}) => {
	const calls = [];
	const env = makeDom({
		before(w) {
			w.FY_RUNTIME = {
				version: "1.0.0",
				api: 1,
				lang: "en",
				platform: "linux-aarch64",
				trusted_input: "off",
				panel_navigation: "launcher",
				panel_layout: "window",
				...runtime,
			};
			w.fyCall = raw => {
				const c = JSON.parse(raw);
				calls.push(c);
				if (!c.id) return;
				const value = c.method in replies ? replies[c.method] : { error: "unhandled " + c.method };
				Promise.resolve()
					.then(() => (typeof value === "function" ? value(c.arg) : value))
					.then(
						v => w.Framey._reply(c.gen, c.id, v === undefined ? null : JSON.parse(JSON.stringify(v))),
						e => w.Framey._reply(c.gen, c.id, { error: e.message }),
					);
			};
		},
		loadFiles: files,
		without,
	});
	const d = env.document,
		FY = env.window.Framey;
	const panel = () => d.querySelector(".fy-panel");
	const box = () => panel().querySelector('[role="tabpanel"]');
	const shown = e => {
		for (let at = e; at && at !== panel(); at = at.parentElement) if (at.hidden || at.style.display === "none") return false;
		return true;
	};
	const controls = () =>
		[...panel().querySelectorAll('[role="button"],[role="switch"],[role="slider"],input,button,textarea')].filter(shown);
	const name = e => e.getAttribute("aria-label") || e.textContent;
	const control = label => {
		const all = controls();
		return all.find(e => name(e) === label) || all.find(e => name(e).startsWith(label + ", "));
	};
	/* Turns pages until the control shows, as a person would. */
	const find = async label => {
		for (let at = 0; at < 60; at++) {
			const e = control(label);
			if (e) return e;
			const next = control("Next page");
			if (!next || next.getAttribute("aria-disabled") === "true") break;
			next.click();
			await settle();
		}
		assert.fail('no "' + label + '" among: ' + controls().map(name).join(" | "));
	};
	const click = async label => {
		(await find(label)).click();
		await settle();
	};
	return {
		env,
		d,
		FY,
		K: env.window.__S.K,
		calls,
		replies,
		panel,
		box,
		control,
		controls,
		find,
		click,
		sent: method => calls.filter(c => c.method === method),
		text: () => box().textContent,
		title: () => panel().querySelector(".fy-panel-header>div:not([role])").textContent,
		filled: () => [...box().querySelectorAll(".fyp-go,.fyp-stop")],
		toasts: () =>
			[...d.querySelectorAll('[role="status"],[role="alert"]')]
				.filter(e => !panel().contains(e))
				.map(e => e.textContent)
				.join(" | "),
		async open(route) {
			FY.open(route);
			await settle();
		},
		async type(label, value) {
			const e = await find(label);
			e.value = value;
			e.dispatchEvent(new env.window.Event("input", { bubbles: true }));
			await settle();
		},
		/* Everything on every page of this screen. */
		async all() {
			let text = box().querySelector(".fyp-body").textContent;
			for (let at = 0; at < 60; at++) {
				const next = control("Next page");
				if (!next || next.getAttribute("aria-disabled") === "true") break;
				next.click();
				await settle();
				text += box().querySelector(".fyp-body").textContent;
			}
			return text;
		},
		close: () => env.window.close(),
	};
};
module.exports = { boot, settle, FILES };
