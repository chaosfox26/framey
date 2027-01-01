"use strict";
// The panel and a page of the plugin's own in Steam can be open both. Each has its own door for the controller's buttons.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { makeDom } = require("./harness");
const { createFrameyDeckyButtons } = require("../../decky_runtime/compat/decky-buttons.js");

/* As much of React as a control needs here: it is drawn once, and drawn again by calling `draw` again. */
const React = {
	createElement: () => null,
	useRef: value => ({ current: value }),
	useMemo: make => make(),
	useLayoutEffect: fn => React.after.push(fn),
	after: [],
};
const setUp = t => {
	const { window, document } = makeDom({ loadFiles: [], fakeTimers: false });
	t.after(() => window.close());
	const said = [],
		buttons = createFrameyDeckyButtons({ React, realm: window, menus: null, openMenu() {}, onError: error => said.push(error) });
	const page = name => {
		const frame = document.body.appendChild(document.createElement("iframe")),
			doc = frame.contentDocument;
		doc.body.innerHTML = '<button id="part">Part</button>';
		buttons.open(doc);
		const part = doc.getElementById("part"),
			draw = () => {
				buttons.useControl({ onSecondaryButton: () => said.push(name), onSecondaryActionDescription: name })(part);
				React.after.splice(0).forEach(fn => fn());
			};
		draw();
		/* In a browser each page keeps what has its focus. jsdom has one focus for all of them. */
		Object.defineProperty(doc, "activeElement", { value: part });
		return { doc, draw, frame, door: doc.frameyButtons };
	};
	return { said, page };
};

test("a press through a page's door is for that page, also after another one was opened", t => {
	const { said, page } = setUp(t),
		panel = page("panel"),
		steam = page("steam");
	assert.equal(panel.door.press(3), true);
	assert.deepEqual(said.splice(0), ["panel"]);
	steam.door.press(3);
	assert.deepEqual(said.splice(0), ["steam"]);
	steam.frame.remove();
	assert.equal(panel.door.press(3), true, "the page in Steam is gone");
	assert.deepEqual(said, ["panel"]);
});

test("whoever shows the names of one page still hears of it when another one opens, and not of the other", t => {
	const { page } = setUp(t),
		panel = page("panel");
	let times = 0;
	const stop = panel.door.watch(() => times++),
		steam = page("steam");
	assert.equal(times, 0);
	steam.draw();
	assert.equal(times, 0, "another page's part");
	panel.draw();
	assert.equal(times, 1);
	stop();
	panel.draw();
	assert.equal(times, 1);
});
