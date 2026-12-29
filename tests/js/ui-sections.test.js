"use strict";
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { page } = require("./ui-fixture");

const make = async (t, options, { small, extra } = {}) => {
	const drawn = [],
		told = [];
	let e;
	const item = id => ({
		id,
		label: "Part " + id,
		render(box) {
			drawn.push(id);
			box.append("Inside " + id);
		},
	});
	const p = await page(
		t,
		(box, api) => {
			if (small) box.closest(".fy-panel").dataset.fyLayout = "compact";
			const own = typeof options === "function" ? options(api, item) : options;
			e = api.ui.sections({ label: "Settings", items: ["a", "b", "c"].map(item), onchange: v => told.push(v), ...own });
			box.append(e, ...(extra ? extra(api) : []));
		},
	);
	const inside = () => e.querySelector("[role='tabpanel']");
	const names = () => [...e.querySelectorAll("[role='tab']")].map(x => x.getAttribute("aria-label"));
	return { ...p, e, item, inside, names, drawn, told };
};

test("names on one side, the open one's content on the other, and a press changes it", async t => {
	const p = await make(t);
	const list = p.e.querySelector("[role='tablist']");
	assert.equal(list.getAttribute("aria-label"), "Settings");
	assert.equal(list.getAttribute("aria-orientation"), "vertical");
	assert.deepEqual(p.names(), ["Part a", "Part b", "Part c"]);
	assert.equal(p.find("Part a").getAttribute("aria-selected"), "true");
	assert.equal(p.inside().textContent, "Inside a");
	p.find("Part b").focus();
	await p.press("Part b");
	assert.equal(p.inside().textContent, "Inside b");
	assert.equal(p.inside().getAttribute("aria-label"), "Part b");
	assert.equal(p.document.activeElement, p.find("Part b"), "the focus stays on the name");
	await p.press("Part b");
	assert.deepEqual([p.drawn, p.told, p.e.value], [["a", "b"], ["b"], "b"], "the same one again changes nothing");
});

test("up and down go along the names, right goes in, left comes back", async t => {
	const p = await make(t, api => ({
		items: [
			{ id: "a", label: "A", render: box => box.append(api.ui.button({ label: "In A" }), api.ui.slider({ label: "Loud" })) },
			{ id: "b", label: "B", disabled: true, render() {} },
			{ id: "c", label: "C", render() {} },
		],
	}));
	p.find("A").focus();
	await p.key("ArrowDown");
	assert.equal(p.document.activeElement, p.find("C"), "over the one that is off");
	assert.equal(p.e.value, "a");
	await p.key("Enter");
	assert.equal(p.e.value, "c");
	await p.key("ArrowRight");
	assert.equal(p.document.activeElement, p.find("C"), "nothing to go to in there");
	await p.key("ArrowUp");
	await p.key("Enter");
	await p.key("ArrowRight");
	assert.equal(p.document.activeElement, p.find("In A"));
	await p.key("ArrowLeft");
	assert.equal(p.document.activeElement, p.find("A"));
	const slider = p.e.querySelector("[role='slider']");
	slider.focus();
	await p.key("ArrowLeft");
	assert.equal(p.document.activeElement, slider, "a slider keeps left and right for itself");
});

test("more than six names turn in pages, and the open one is on the page that is shown", async t => {
	const ids = [1, 2, 3, 4, 5, 6, 7, 8];
	const p = await make(t, (api, item) => ({ items: ids.map(item), value: 7 }));
	assert.deepEqual(p.names(), ["Part 6", "Part 7", "Part 8"]);
	assert.equal(p.inside().textContent, "Inside 7");
	p.find("Previous page").focus();
	await p.press("Previous page");
	assert.deepEqual(p.names(), [1, 2, 3, 4, 5].map(x => "Part " + x));
	assert.equal(p.document.activeElement, p.find("Part 1"), "the arrow that was pressed is gone");
	assert.deepEqual([p.e.value, p.drawn], [7, [7]], "turning the page opens nothing");
	await p.press("Part 2");
	assert.equal(p.inside().textContent, "Inside 2");
});

test("a small window has one line with the open name, which opens all names", async t => {
	const p = await make(t, {}, { small: true });
	assert.equal(p.e.querySelector("[role='tablist']"), null);
	assert.equal(p.inside().textContent, "Inside a");
	const line = () => p.all("[role='button']").find(x => /^Settings, /.test(x.getAttribute("aria-label")));
	assert.equal(line().getAttribute("aria-label"), "Settings, Part a");
	line().focus();
	await p.press(line());
	assert.equal(p.screen().getAttribute("aria-label"), "Settings");
	await p.press("Part c");
	assert.equal(p.screen(), null);
	assert.equal(p.inside().textContent, "Inside c");
	assert.equal(line().getAttribute("aria-label"), "Settings, Part c");
	assert.equal(p.document.activeElement, line());
	await p.press(line());
	await p.press("Part c");
	assert.deepEqual([p.told, p.drawn], [["c"], ["a", "c"]], "the same one again changes nothing");
	await p.press(line());
	await p.key("Escape");
	assert.equal(p.screen(), null);
	assert.equal(p.e.value, "c");
});

test("a section that fails says so in its own place; the others work", async t => {
	const bad = () => {
		throw new Error("private detail");
	};
	const p = await make(t, {
		items: [
			{ id: "bad", label: "Bad", render: bad },
			{ id: "late", label: "Late", render: async () => bad() },
			{ id: "good", label: "Good", render: box => box.append("Fine") },
		],
	});
	assert.equal(p.inside().textContent, "This part did not work.");
	await p.press("Late");
	assert.equal(p.inside().textContent, "This part did not work.");
	await p.press("Good");
	assert.equal(p.inside().textContent, "Fine");
	assert.doesNotMatch(p.box().textContent, /private/);
});

test("a plugin opens a section without being told of it; an unknown one keeps the choice", async t => {
	const p = await make(t, { value: "b" });
	p.e.value = "c";
	assert.equal(p.inside().textContent, "Inside c");
	assert.equal(p.find("Part c").getAttribute("aria-selected"), "true");
	p.e.value = "nothing";
	assert.equal(p.e.value, "c");
	assert.deepEqual(p.told, []);
	p.e.items = [p.item("x")];
	assert.deepEqual([p.inside().textContent, p.names()], ["Inside x", ["Part x"]]);
});

test("wrong use is said", async t => {
	const p = await make(t, {}, {
		extra: api => [
			api.ui.sections({ label: "None", items: [] }),
			api.ui.sections({ label: "Odd", items: [{ id: 1, label: "One" }] }),
		],
	});
	assert.match(p.box().textContent, /sections "None": items needs at least one section, such as/);
	assert.match(p.box().textContent, /sections "Odd": the section "One" needs render\(box\), a function\./);
	assert.equal(p.inside().textContent, "Inside a");
});

test("the Tab key reaches the open name only, also after a press and after the plugin chose another", async t => {
	const p = await make(t);
	const reached = () => [...p.e.querySelectorAll("[role='tab'][tabindex='0']")].map(x => x.getAttribute("aria-label"));
	assert.deepEqual(reached(), ["Part a"]);
	await p.press("Part b");
	assert.deepEqual(reached(), ["Part b"]);
	p.e.value = "c";
	assert.deepEqual(reached(), ["Part c"]);
});
