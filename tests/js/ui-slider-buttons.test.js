"use strict";
/* The minus and plus beside every shared slider: easy targets for a pointer that shakes. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { makeDom } = require("./harness");

const boot = (t, options = {}, strict = false) => {
	const env = makeDom({
		loadFiles: ["fy-ui.js"],
		before(window) {
			if (strict) window.FY_RUNTIME = { trusted_input: "require" };
		},
	});
	t.after(() => env.window.close());
	const heard = { input: [], change: [] };
	const slider = env.plugin("demo").ui.slider({
		label: "Speed",
		min: 0,
		max: 10,
		step: 2,
		value: 4,
		oninput: value => heard.input.push(value),
		onchange: value => heard.change.push(value),
		...options,
	});
	env.document.body.append(slider);
	const [less, more] = slider.querySelectorAll(".fy-st");
	const point = (control, type) =>
		control.dispatchEvent(new env.window.MouseEvent(type, { bubbles: true, cancelable: true, button: 0 }));
	return { ...env, heard, slider, less, more, point };
};

test("one press is one step and one saved change", t => {
	const { heard, slider, less, more } = boot(t);
	more.click();
	assert.equal(slider.value, 6);
	less.click();
	less.click();
	assert.equal(slider.value, 2);
	assert.deepEqual(heard, { input: [6, 4, 2], change: [6, 4, 2] });
});

test("the ends are marked and do nothing", t => {
	const { heard, slider, less, more } = boot(t, { value: 10 });
	assert.ok(more.hasAttribute("data-end"));
	assert.ok(!less.hasAttribute("data-end"));
	more.click();
	assert.equal(slider.value, 10);
	assert.deepEqual(heard, { input: [], change: [] });
	slider.value = 0;
	assert.ok(less.hasAttribute("data-end"));
	assert.ok(!more.hasAttribute("data-end"));
});

test("holding keeps going and saves once on letting go", t => {
	const { clock, heard, slider, more, point } = boot(t, { max: 100, step: 1, value: 0 });
	point(more, "pointerdown");
	clock.tick(449);
	assert.equal(slider.value, 0);
	clock.tick(1 + 90 * 4);
	assert.equal(slider.value, 5);
	assert.deepEqual(heard.change, []);
	point(more, "pointerup");
	more.click();
	clock.tick(5000);
	assert.equal(slider.value, 5);
	assert.deepEqual(heard.change, [5]);
});

test("a pointer that slides off stops the count", t => {
	const { clock, heard, slider, more, point } = boot(t, { max: 100, step: 1, value: 0 });
	point(more, "pointerdown");
	clock.tick(450);
	point(more, "pointerleave");
	clock.tick(5000);
	assert.equal(slider.value, 1);
	assert.deepEqual(heard.change, [1]);
});

test("a disabled, removed or disposed slider ignores its buttons, even mid-hold", t => {
	const off = boot(t, { disabled: true });
	off.more.click();
	assert.equal(off.slider.value, 4);
	const gone = boot(t, { max: 100, step: 1, value: 0 });
	gone.point(gone.more, "pointerdown");
	gone.clock.tick(450);
	gone.window.__S.K.dispose("demo");
	gone.clock.tick(5000);
	assert.equal(gone.slider.value, 1);
	assert.deepEqual(gone.heard.change, []);
});

test("a scripted press is refused when real presses are required", t => {
	const { clock, slider, more, point } = boot(t, {}, true);
	more.click();
	point(more, "pointerdown");
	clock.tick(5000);
	assert.equal(slider.value, 4);
});

test("the buttons are not extra stops for the keyboard or a screen reader", t => {
	const { less, more } = boot(t);
	for (const control of [less, more]) {
		assert.equal(control.getAttribute("aria-hidden"), "true");
		assert.equal(control.hasAttribute("tabindex"), false);
	}
});
