"use strict";
// One font everywhere: the window, the notes at its foot and the word at the button on Steam's bar.
const assert = require("node:assert/strict");
const { readdirSync, readFileSync } = require("node:fs");
const { join, resolve } = require("node:path");
const { test } = require("node:test");
const { makeDom } = require("./harness");

const ROOT = resolve(__dirname, "../..");
const NAMED = /"[^"\n]*(?:Motiva|Noto)[^"\n]*"|system-ui|sans-serif/;
const LIST = /FONT = '([^']+)'/;
// inject.js holds the list for the window. The other two run on their own: one in Steam's bar, one when Framey is damaged.
const HOLDERS = ["inject.js", "bar.js", "fy-rescue.js"];
const source = name => readFileSync(join(ROOT, name), "utf8");
const drawn = readdirSync(ROOT).filter(name => name.endsWith(".js"));

test("the list of fonts is written once for the window, and the two that stand alone hold the same", () => {
	const lists = HOLDERS.map(name => (LIST.exec(source(name)) || [])[1]);
	assert.match(String(lists[0]), /sans-serif$/);
	assert.deepEqual(lists, Array(3).fill(lists[0]));
});
test("no other line of the window names a font", () => {
	const named = drawn.flatMap(name =>
		source(name)
			.split(/\r?\n/)
			.filter(line => NAMED.test(line) && !line.includes("monospace") && !(HOLDERS.includes(name) && LIST.test(line)))
			.map(line => name + ": " + line.trim().slice(0, 60)),
	);
	assert.deepEqual(named, []);
});
test("a font that only Steam's own pages have is not asked for, or its bar would look unlike the window", () => {
	for (const name of drawn) assert.ok(!source(name).includes("Motiva Sans"), name);
});
test("a note, and the word at the button, are drawn in that font", async t => {
	const list = (LIST.exec(source("inject.js")) || [])[1];
	const { window, plugin } = makeDom({ loadFiles: ["fy-api.js"] });
	t.after(() => window.close());
	const drawnIn = words => {
		/* Its own style or a style sheet: what counts is what the page draws with. The innermost box that holds the words. */
		const all = [...window.document.querySelectorAll("div")].filter(x => x.textContent.includes(words)),
			inner = all.filter(x => !all.some(y => y !== x && x.contains(y)));
		return inner.map(x => window.getComputedStyle(x).fontFamily.replace(/, /g, ","));
	};
	window.Framey.toast("Clock was removed");
	assert.deepEqual(drawnIn("Clock was removed"), [list]);
	plugin("clock").notify({ title: "It is noon" });
	assert.deepEqual(drawnIn("It is noon"), [list]);
	const bar = makeDom({
		before(page) {
			page.FY_ICON_URL = "icon.svg";
			page.document.body.innerHTML = "<div><img></div>";
		},
		loadFiles: ["bar.js"],
	});
	t.after(() => bar.window.close());
	assert.ok(bar.window.document.getElementById("fy-bar-style").textContent.includes("14px/18px " + list));
});
