"use strict";
/* A screen of the maker's own on top of the page (fy-ui-screen.js), menus inside menus, and what a slider learned
   (fy-ui-slide.js). */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { page } = require("./ui-fixture");

const asks = async (t, options) => {
	const answers = [];
	const p = await page(t, (box, api) => {
		box.append(
			api.ui.button({
				label: "Open",
				onclick: () => {
					api.ui.screen(options(api)).then(
						x => answers.push(x),
						error => answers.push(error.message),
					);
				},
			}),
		);
	});
	p.find("Open").focus();
	await p.press("Open");
	await p.arrive();
	return { ...p, answers };
};

test("a screen holds what the maker draws, and answers with what it is closed with", async t => {
	const p = await asks(t, api => ({
		title: "New alarm",
		render: (box, close) => box.append(api.ui.button({ label: "At seven", onclick: () => close(7) })),
	}));
	assert.equal(p.screen().getAttribute("aria-label"), "New alarm");
	assert.equal(p.document.activeElement, p.find("At seven"));
	await p.press("At seven");
	assert.equal(p.screen(), null);
	assert.deepEqual(p.answers, [7]);
	assert.equal(p.document.activeElement, p.find("Open"));
});

test("leaving a screen is null, and a fault in it leaves the way back", async t => {
	const p = await asks(t, () => ({
		title: "Broken",
		render: () => {
			throw new Error("oh");
		},
	}));
	assert.match(p.screen().textContent, /This part did not work\./);
	await p.press("Back");
	assert.deepEqual(p.answers, [null]);
	const wrong = await asks(t, () => ({ title: "Empty" }));
	await wrong.pause();
	assert.match(wrong.answers[0], /screen: .*render\(box, close\), a function/);
});

test("a thing in a menu may open more things, and Back leads one step back", async t => {
	const answers = [];
	const p = await page(t, (box, api) => {
		const items = [{ id: "sort", label: "Sort", items: ["By name", "By age"] }, "Leave"];
		box.append(
			api.ui.button({ label: "Menu", onclick: () => void api.ui.menu({ title: "Cat", items }).then(x => answers.push(x)) }),
		);
	});
	await p.press("Menu");
	await p.arrive();
	await p.press("Sort");
	assert.equal(p.screen().getAttribute("aria-label"), "Sort");
	await p.press("Back");
	assert.equal(p.screen().getAttribute("aria-label"), "Cat");
	assert.deepEqual(answers, []);
	await p.press("Sort");
	await p.press("By age");
	assert.equal(p.screen(), null);
	assert.deepEqual(answers, ["By age"]);
});

const slider = async (t, options) => {
	let e;
	const told = [];
	const p = await page(t, (box, api) =>
		box.append((e = api.ui.slider({ label: "Loud", min: 0, max: 100, value: 20, onchange: v => told.push(v), ...options }))),
	);
	return { ...p, e, told };
};

test("a slider shows its marks and goes to one that is pressed", async t => {
	const p = await slider(t, { marks: [{ value: 0, label: "Quiet" }, 50, { value: 100, label: "Loud" }] });
	const marks = [...p.e.querySelectorAll(".fy-mk")];
	assert.deepEqual(marks.map(m => [m.style.left, m.textContent]), [["0%", "Quiet"], ["50%", ""], ["100%", "Loud"]]);
	await p.point(marks[2]);
	assert.deepEqual([p.e.value, p.told], [100, [100]]);
	assert.equal(p.e.getAttribute("aria-valuetext"), "100, Loud");
});

test("a slider goes back to its usual value", async t => {
	const p = await slider(t, { reset: 50 });
	const back = p.e.querySelector("[data-reset]");
	await p.point(back);
	assert.deepEqual([p.e.value, p.told], [50, [50]]);
	assert.equal(back.hasAttribute("data-end"), true, "there is nothing to go back to now");
	await p.point(back);
	assert.deepEqual(p.told, [50]);
	p.e.value = 60;
	await p.settle();
	assert.equal(back.hasAttribute("data-end"), false);
	await p.key("Backspace", p.e);
	assert.deepEqual(p.told, [50, 50]);
});

test("the exact value can be typed", async t => {
	const p = await slider(t, { exact: true, reset: 50, step: 5 });
	await p.key("Enter", p.e);
	await p.arrive();
	await p.arrive(); // The field on it is a file of its own.
	const field = p.screen().querySelector("input");
	assert.equal(field.value, "20");
	field.value = "33";
	field.dispatchEvent(new p.window.Event("input", { bubbles: true }));
	await p.press("Done");
	assert.equal(p.screen(), null);
	assert.deepEqual([p.e.value, p.told], [35, [35]]);
	await p.key("Enter", p.e);
	await p.arrive();
	await p.press("Back to 50");
	assert.deepEqual(p.told, [35, 50]);
});

test("a slider without any of it is what it was, and fetches nothing", async t => {
	const p = await slider(t, {});
	assert.equal(p.env.sent("asset").length, 0);
	await p.key("Enter", p.e);
	assert.equal(p.screen(), null);
});
