"use strict";
/* A plugin's page on the screen, with the controls that load when they are asked for. serve() plays the service. */
const { makeDom, registerAs } = require("./harness");

const settle = async () => {
	for (let i = 0; i < 12; i++) await Promise.resolve();
};
const page = async (t, render, { serve = true, id = "maker", calls = "Maker" } = {}) => {
	const env = makeDom({ loadFiles: ["fy-api.js", "fy-ui.js", "fy-pages.js", "fy-strings-en.js", "fy-page-kit.js"] }),
		{ window, document } = env;
	let now = 1000;
	window.performance.now = () => now;
	const said = [];
	window.console = { ...console, warn: (...a) => said.push(a.join(" ")), error: (...a) => said.push(a.join(" ")) };
	const served = new Set();
	/* Answers what the page asked for. broken: these files do not arrive. */
	const arrive = async (broken = []) => {
		await settle();
		for (const call of env.sent("asset")) {
			if (served.has(call.id)) continue;
			served.add(call.id);
			if (broken.includes(call.arg.name)) window.Framey._reply(call.gen, call.id, { error: "missing" });
			else env.serve(call.arg.name);
		}
		await settle();
	};
	/* An answer that nobody was asked for comes a moment later, by the page's own clock. */
	const pause = async () => {
		await settle();
		env.clock.tick(250);
		await settle();
	};
	const api = registerAs(window.Framey, { id, name: calls, short: calls, render }, { name: "Maker" });
	const open = () => window.Framey.open(id);
	open();
	if (serve) await arrive();
	const box = () => document.querySelector('.fy-panel [role="tabpanel"]');
	const all = selector => [...box().querySelectorAll(selector)];
	const called = e => e.getAttribute("aria-label") || e.textContent;
	const find = name => all("[role='button'],[role='option'],[role='tab'],[role='checkbox'],[role='menuitem'],input,textarea").find(e => called(e) === name);
	const press = async name => {
		const e = typeof name === "string" ? find(name) : name;
		if (!e) throw new Error("nothing is called " + name + " in: " + box().textContent);
		e.click();
		await settle();
	};
	const point = async e => {
		e.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true, detail: 1 }));
		await settle();
	};
	const key = async (name, e = document.activeElement) => {
		const event = new window.KeyboardEvent("keydown", { key: name, bubbles: true, cancelable: true });
		e.dispatchEvent(event);
		await settle();
		return event;
	};
	t.after(() => window.close());
	return {
		env, window, document, api, arrive, open, box, all, find, press, point, key, said, settle, pause,
		later: ms => (now += ms),
		screen: () => box().querySelector(".fy-ly"),
	};
};
module.exports = { page, settle };
