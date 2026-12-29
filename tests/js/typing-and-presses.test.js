"use strict";
/* A pointer that presses twice, and people who write with an input method (Japanese, Korean, Chinese). Found by the
   reviewer in a real browser; tests/browser/management-window.spec.mjs checks the same with real presses and letters. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { boot, settle, FILES } = require("./window-fixture");

const plugins = Array.from({ length: 12 }, (_, i) => ({ id: "p" + i, name: "Plugin " + i, version: "1.0", enabled: true }));
const replies = {
	list: plugins,
	store: [],
	state_get: { sort: "custom", order: [], hidden: [], frozen: {}, prefs: {} },
	status: { settings_state: "ok" },
	maint_get: { records: {} },
	maint_prefs: {},
	uninstall: { ok: true },
	report_draft: { repository: "https://github.com/example/framey", title: "Example", body: "Short.", diagnostics: "", notice: "" },
};
const open = async (t, route = "#modules", more = {}) => {
	const w = boot({ ...replies, ...more }, ["fy-report.js", ...FILES]);
	t.after(w.close);
	await w.open(route);
	const { performance } = w.env.window;
	let now = 1000;
	performance.now = () => now;
	/* What the browser sends for a mouse or the headset's pointer. */
	const point = async e => {
		e.dispatchEvent(new w.env.window.MouseEvent("click", { bubbles: true, cancelable: true, detail: 1 }));
		await settle();
	};
	return { ...w, point, later: ms => (now += ms) };
};

test("the second half of a double press does not answer the question that the first half opened", async t => {
	const w = await open(t);
	await w.click("Plugin 0");
	await w.click("Remove");
	w.later(500);
	await w.point(await w.find("Remove and delete data"));
	const red = w.filled()[0];
	assert.ok(red, w.text());
	await w.point(red);
	assert.equal(w.sent("uninstall").length, 0);
	w.later(499);
	await w.point(red);
	assert.equal(w.sent("uninstall").length, 0);
	w.later(1);
	await w.point(red);
	assert.deepEqual(w.sent("uninstall")[0].arg, { id: "p0", purge: true });
});

test("the keyboard can answer at once, because the focus is on Cancel first", async t => {
	const w = await open(t);
	await w.click("Plugin 0");
	await w.click("Remove");
	await w.click("Remove and delete data");
	assert.equal(w.d.activeElement.getAttribute("aria-label"), "Cancel");
	const red = w.filled()[0];
	red.dispatchEvent(new w.env.window.KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
	await settle();
	assert.equal(w.sent("uninstall").length, 1);
});

/* How often this field was taken out of the page, or lost the focus. */
const watch = (w, field) => {
	const lost = [];
	field.addEventListener("blur", () => lost.push("focus"));
	const observer = new w.env.window.MutationObserver(records =>
		records.forEach(r => [...r.removedNodes].some(e => e.contains(field)) && lost.push("place")),
	);
	observer.observe(w.d.body, { childList: true, subtree: true });
	return lost;
};
const write = async (w, field, value, { composing = false, at = value.length } = {}) => {
	field.value = value;
	field.setSelectionRange(at, at);
	field.dispatchEvent(new w.env.window.InputEvent("input", { bubbles: true, isComposing: composing }));
	await settle();
};

test("the search field stays where it is while someone types, also with an input method", async t => {
	const w = await open(t);
	const field = await w.find("Search your plugins");
	field.focus();
	const lost = watch(w, field);
	let moved = 0;
	const select = field.setSelectionRange;
	for (const value of ["P", "Pl", "Plugin 1", "Plugin 11"]) await write(w, field, value);
	assert.equal(w.d.querySelectorAll(".fyp-row").length, 1, w.text());
	field.setSelectionRange = (...a) => (moved++, select.apply(field, a));
	const own = value => {
		field.value = value;
		field.dispatchEvent(new w.env.window.InputEvent("input", { bubbles: true, isComposing: true }));
		return settle();
	};
	for (const value of ["に", "にほ", "にほん"]) await own(value);
	assert.deepEqual(lost, []);
	assert.equal(moved, 0, "moving the caret ends an unfinished word");
	assert.equal(field.value, "にほん");
	assert.match(w.text(), /にほん/, "it says that nothing matches");
	await own("");
	assert.ok(w.control("Plugin 0"));
	assert.deepEqual(lost, []);
});

const report = async (t, body, layout) => {
	const w = await open(t, "#settings:support", { report_draft: { ...replies.report_draft, body } });
	if (layout) {
		/* Half of an emoji is drawn narrower than the whole one, so a half can still fit where the whole one does not. */
		const wide = c => (c.codePointAt(0) > 0xffff ? 26 : /[\uD800-\uDFFF]/.test(c) ? 10 : c.codePointAt(0) > 0x1100 ? 20 : 10);
		const proto = w.env.window.HTMLTextAreaElement.prototype;
		Object.defineProperty(proto, "clientHeight", { configurable: true, get() { return parseInt(this.style.height, 10) - 6; } });
		Object.defineProperty(proto, "scrollHeight", {
			configurable: true,
			get() {
				let lines = 1,
					x = 0;
				for (const c of this.value) {
					if (c === "\n") [lines, x] = [lines + 1, 0];
					else if ((x += wide(c)) > 480) [lines, x] = [lines + 1, wide(c)];
				}
				return lines * 28 + 20;
			},
		});
	}
	w.K.report({});
	await settle();
	const dialog = w.d.querySelector('[role="dialog"]');
	const press = async name => {
		[...dialog.querySelectorAll("button")].find(b => b.textContent === name).click();
		await settle();
	};
	const boxes = key => [...dialog.querySelectorAll('[data-report-page="' + key + '"] textarea')];
	return { ...w, dialog, press, boxes };
};

test("a report shows every letter, however wide the letters are", async t => {
	for (const body of ["読み込みに失敗しました。".repeat(90), "불러오지 못했습니다. ".repeat(90), "The game stopped. ".repeat(90), "a\n".repeat(90), "😀".repeat(600), "𠮷".repeat(600)]) {
		const w = await report(t, body, true);
		const boxes = w.boxes("details");
		assert.ok(boxes.length > 1);
		assert.equal(boxes.map(e => e.value).join(""), body);
		for (const e of boxes) assert.ok(e.scrollHeight <= e.clientHeight, e.scrollHeight + " > " + e.clientHeight);
		assert.equal(w.dialog.querySelectorAll("textarea[tabindex='-1']").length, 0, "nothing used for measuring is left");
	}
});

test("a report's text box stays where it is while someone types, and unfinished words are not cut up", async t => {
	const w = await report(t, "Short.");
	await w.press("Next");
	const [box] = w.boxes("details");
	box.focus();
	const lost = watch(w, box);
	for (const value of ["Short. A", "Short. Ab"]) await write(w, box, value);
	for (const value of ["Short. Abに", "Short. Abにほん"]) await write(w, box, value, { composing: true });
	box.dispatchEvent(new w.env.window.CompositionEvent("compositionend", { bubbles: true, data: "にほん" }));
	await settle();
	assert.deepEqual(lost, []);
	assert.equal(w.d.activeElement, box);
	await w.press("Next");
	assert.ok(w.dialog.textContent.includes("Review your changes before opening or copying the draft."));
	await w.press("Previous");
	assert.equal(w.boxes("details")[0].value, "Short. Abにほん");
});

test("Back at the top of a question only closes the question, as Cancel does", async t => {
	const w = await open(t, "#settings:updates", { loader: { commit: "1234567", kept: true }, autocheck_status: {} });
	await w.click("Keep this version");
	assert.match(w.text(), /You cannot go back to that one any more/);
	const back = [...w.panel().querySelectorAll('.fy-panel-header [aria-label="Back"]')][0];
	back.click();
	await settle();
	assert.equal(w.K.tab(), "#settings:updates");
	assert.ok(w.control("Check for updates"), w.text());
	assert.equal(w.sent("loader_done").length, 0);
});
