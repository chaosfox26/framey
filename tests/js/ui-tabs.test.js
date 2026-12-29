"use strict";
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { page } = require("./ui-fixture");

const make = async (t, options, extra) => {
	const drawn = [],
		told = [];
	let e;
	const item = id => ({
		id,
		label: "Tab " + id,
		render(box) {
			drawn.push(id);
			box.append("Inside " + id);
		},
	});
	const p = await page(t, (box, api) => {
		const own = typeof options === "function" ? options(api) : options;
		e = api.ui.tabs({ label: "Parts", items: ["a", "b", "c"].map(item), onchange: v => told.push(v), ...own });
		box.append(e, ...(extra ? extra(api) : []));
	});
	const inside = () => e.querySelector("[role='tabpanel']");
	return { ...p, e, item, inside, drawn, told };
};

test("only the chosen tab is drawn, and a choice changes it", async t => {
	const p = await make(t);
	assert.equal(p.e.querySelector("[role='tablist']").getAttribute("aria-label"), "Parts");
	assert.equal(p.find("Tab a").getAttribute("aria-selected"), "true");
	assert.equal(p.inside().textContent, "Inside a");
	assert.equal(p.inside().getAttribute("aria-label"), "Tab a");
	await p.press("Tab b");
	assert.equal(p.inside().textContent, "Inside b");
	assert.equal(p.find("Tab a").getAttribute("aria-selected"), "false");
	assert.deepEqual([p.drawn, p.told, p.e.value], [["a", "b"], ["b"], "b"]);
	await p.press("Tab b");
	assert.deepEqual([p.drawn, p.told], [["a", "b"], ["b"]], "the same tab again changes nothing");
});

test("arrows move along the tabs, Enter opens one, down goes into it", async t => {
	const p = await make(t, api => ({
		items: [
			{ id: "a", label: "A", render: box => box.append(api.ui.button({ label: "In A" })) },
			{ id: "b", label: "B", disabled: true, render() {} },
			{ id: "c", label: "C", render() {} },
		],
	}));
	p.find("A").focus();
	await p.key("ArrowRight");
	assert.equal(p.document.activeElement, p.find("C"), "over the one that is off");
	assert.equal(p.e.value, "a");
	await p.key("Enter");
	assert.equal(p.e.value, "c");
	assert.equal(p.document.activeElement, p.find("C"));
	await p.key("ArrowLeft");
	await p.key("Enter");
	await p.key("ArrowDown");
	assert.equal(p.document.activeElement, p.find("In A"));
	await p.key("ArrowUp");
	assert.equal(p.document.activeElement, p.find("A"));

});

test("a tab that fails says so in its own place; the others work", async t => {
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

test("a slow tab that was left writes nothing into the one that is open", async t => {
	let finish;
	const p = await make(t, {
		items: [
			{ id: "slow", label: "Slow", render: box => new Promise((_, no) => (finish = no)).then(() => box.append("old")) },
			{ id: "now", label: "Now", render: box => box.append("Here") },
		],
	});
	await p.press("Now");
	finish(new Error("late"));
	await p.settle();
	assert.equal(p.inside().textContent, "Here");
});

test("a plugin chooses a tab without being told of it; an unknown one keeps the choice", async t => {
	const p = await make(t, { value: "b" });
	assert.equal(p.inside().textContent, "Inside b");
	p.e.value = "c";
	assert.equal(p.inside().textContent, "Inside c");
	p.e.value = "nothing";
	assert.equal(p.e.value, "c");
	assert.deepEqual(p.told, []);
	p.e.items = [p.item("x")];
	assert.equal(p.inside().textContent, "Inside x");
	assert.equal(p.find("Tab a"), undefined);
});

test("wrong use is said", async t => {
	const p = await make(t, {}, api => [
		api.ui.tabs({ label: "None", items: [] }),
		api.ui.tabs({ label: "Odd", items: [{ id: 1, label: "One", render: "text" }] }),
	]);
	assert.match(p.box().textContent, /tabs "None": items needs at least one tab, such as/);
	assert.match(p.box().textContent, /tabs "Odd": the tab "One" needs render\(box\), a function\./);
});
