"use strict";
/* What plugins already get keeps its shape: the controls of api.ui, and what Framey 1.0 gave (el, button and the class
   fy-r). The fixture was written by the code before new controls were added. Change it only together with a note to
   plugin makers: their pages may style or read these elements. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const fs = require("node:fs");
const path = require("node:path");
const { makeDom } = require("./harness");

const FIXTURE = path.join(__dirname, "..", "fixtures", "ui-kept.json");
const look = () => {
	const env = makeDom({ loadFiles: ["fy-api.js", "fy-ui.js"] }),
		{ ui } = env.plugin("kept"),
		{ Framey, document } = env.window;
	const items = [
		{ id: "a", label: "First", sub: "More words" },
		{ id: 2, label: "Second", disabled: true },
	];
	const html = {
		button: ui.button({ label: "Go", css: "margin-top:5px" }),
		"button, main": ui.button({ label: "Go", primary: true, disabled: true }),
		"toggle, off": ui.toggle({ label: "Dark" }),
		"toggle, on": ui.toggle({ label: "Dark", value: true, disabled: true }),
		slider: ui.slider({ label: "Size", min: 0, max: 10, step: 0.5, value: 2.5, format: v => v + " cm" }),
		"list, one": ui.list({ items, selected: "a" }),
		"list, many": ui.list({ items, selected: ["a"], multi: true }),
		"list, empty": ui.list({ empty: "Nothing" }),
		group: ui.group(ui.button({ label: "One" }), ui.toggle({ label: "Two" }), "words"),
		"Framey.el": Framey.el("color:red", "Words"),
		"Framey.button": Framey.button("Press", "margin:2px", () => {}),
	};
	for (const name of Object.keys(html)) html[name] = html[name].outerHTML;
	const members = e => Object.getOwnPropertyNames(e).filter(x => !x.startsWith("_"));
	return {
		html,
		members: {
			button: members(ui.button({ label: "" })),
			toggle: members(ui.toggle({ label: "" })),
			slider: members(ui.slider({ label: "" })),
			list: members(ui.list({})),
		},
		rules: document.querySelector("#fy-ui-style").textContent.match(/[^{}]+\{[^{}]*\}/g),
		range: [...document.querySelectorAll("style")]
			.flatMap(e => e.textContent.match(/[^{}]+\{[^{}]*\}/g) || [])
			.map(x => x.trim())
			.filter(x => x.startsWith(".fy-r{") || x.startsWith(".fy-r::")),
	};
};

if (process.env.FRAMEY_WRITE_KEPT) fs.writeFileSync(FIXTURE, JSON.stringify(look(), null, "\t") + "\n");
const kept = JSON.parse(fs.readFileSync(FIXTURE, "utf8"));

test("the controls plugins have today are drawn the same, element for element", () => {
	assert.deepEqual(look().html, kept.html);
});
test("they keep what a plugin can read and set on them", () => {
	const now = look().members;
	for (const [name, list] of Object.entries(kept.members))
		for (const member of list) assert.ok(now[name].includes(member), name + "." + member);
});
test("every rule of their look is still there, in the same order", () => {
	const now = look();
	assert.deepEqual(
		now.rules.filter(rule => kept.rules.includes(rule)),
		kept.rules,
	);
	assert.deepEqual(now.range, kept.range);
	assert.ok(kept.range.length >= 2, "the plain range input of 1.0");
});
test("nothing is taken away from api.ui", () => {
	const { ui } = makeDom({ loadFiles: ["fy-api.js", "fy-ui.js"] }).plugin("kept");
	for (const name of ["button", "toggle", "slider", "list", "group", "focus"]) assert.equal(typeof ui[name], "function");
});
