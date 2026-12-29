"use strict";
/* A plugin that sets its values again and again, every second for example, must not take a control out of a hand. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { page } = require("./ui-fixture");

const NAMES = ["Ann", "Bob", "Cy", "Di"];
const make = async (t, kind, options) => {
	const told = [];
	let e;
	const p = await page(t, (box, api) =>
		box.append((e = api.ui[kind]({ label: "Who", items: [...NAMES], onchange: v => told.push(v), ...options }))),
	);
	const opened = async () => {
		await p.press(p.all("[role='button']")[0]);
		return p.screen();
	};
	return { ...p, e, told, opened };
};
const again = e => {
	e.items = NAMES.map(x => x);
	e.label = "Who";
	e.disabled = false;
};

test("an open dropdown stays, shows the new value, and still takes a choice", async t => {
	const p = await make(t, "dropdown", { value: "Bob", placeholder: "Nobody" });
	const screen = await p.opened();
	p.find("Cy").focus();
	p.e.value = "Bob";
	again(p.e);
	p.e.placeholder = "Nobody";
	assert.equal(p.screen(), screen);
	assert.equal(p.document.activeElement, p.find("Cy"));
	p.e.value = "Di";
	assert.equal(p.screen(), screen, "also when the value is another one");
	assert.equal(p.find("Di").getAttribute("aria-selected"), "true");
	assert.equal(p.find("Bob").getAttribute("aria-selected"), "false");
	await p.press("Cy");
	assert.deepEqual([p.told, p.e.value], [["Cy"], "Cy"]);
	assert.equal(p.all("[role='button']")[0].getAttribute("aria-label"), "Who, Cy");
});

test("a label that changes does not close it; other items do, for the old ones are gone", async t => {
	const p = await make(t, "dropdown");
	await p.opened();
	p.e.label = "Who, at 12:01";
	assert.ok(p.screen());
	assert.match(p.all("[role='button']")[0].getAttribute("aria-label"), /^Who, at 12:01, /);
	p.e.items = ["Eve"];
	assert.equal(p.screen(), null);
	p.e.items.push("Flo");
	p.e.items = p.e.items;
	await p.opened();
	assert.ok(p.find("Flo"), "a list that was changed in place counts as another one");
});

test("an open order stays, also when the plugin puts it in another one", async t => {
	const p = await make(t, "order");
	const screen = await p.opened();
	p.find("Bob down").focus();
	p.e.value = [...NAMES];
	again(p.e);
	assert.equal(p.screen(), screen);
	assert.equal(p.document.activeElement, p.find("Bob down"));
	p.e.value = ["Di", "Bob", "Ann", "Cy"];
	assert.equal(p.screen(), screen);
	const shown = p.all("[role='button']").map(e => e.getAttribute("aria-label")).filter(x => / up$/.test(x));
	assert.deepEqual(shown, ["Di up", "Bob up", "Ann up", "Cy up"], "the open list shows the new order");
	assert.equal(p.document.activeElement, p.find("Bob down"));
	await p.press("Bob down");
	assert.deepEqual([...p.told[0]], ["Di", "Ann", "Bob", "Cy"]);
});

test("an open colour stays; a wrong one is said as before", async t => {
	const items = ["#ff0000", { id: "#00ff00", label: "Green" }];
	const p = await make(t, "color", { items, value: "#ff0000" });
	const screen = await p.opened();
	p.e.value = "#ff0000";
	p.e.items = items.map(x => (typeof x === "string" ? x : { ...x }));
	p.e.value = "#00FF00";
	assert.equal(p.screen(), screen);
	assert.equal(p.find("Green").getAttribute("aria-selected"), "true");
	assert.equal(p.e.value, "#00ff00");
	p.e.value = "red";
	assert.match(p.e.textContent, /"red" is not a colour/);
	assert.equal(p.screen(), null);
});

test("a menu and a question outlive the row they were opened at", async t => {
	let list,
		answer = "none";
	const rows = () => NAMES.map(id => ({ id, label: id }));
	const p = await page(t, (box, api) => {
		list = api.ui.list({ items: rows(), onselect: () => void api.ui.menu({ items: ["Call", "Write"] }).then(x => (answer = x)) });
		box.append(list);
	});
	p.find("Bob").focus();
	await p.press("Bob");
	await p.arrive();
	list.setItems(rows());
	await new Promise(done => setTimeout(done));
	assert.ok(p.screen());
	await p.press("Write");
	assert.equal(answer, "Write");
	assert.equal(p.document.activeElement, p.find("Bob"), "back on the row of that name");
});

test("turning it off closes an open list, and one that is drawn anew keeps the focus", async t => {
	for (const kind of ["dropdown", "order", "color"]) {
		const p = await make(t, kind, kind === "color" ? { items: undefined } : {});
		const button = () => p.all("[role='button']")[0];
		await p.opened();
		p.e.disabled = true;
		assert.equal(p.screen(), null, kind);
		p.e.disabled = false;
		button().focus();
		p.e.items = kind === "color" ? ["#ff0000"] : ["Eve", "Flo"];
		assert.equal(p.document.activeElement, button(), kind);
	}
});

test("tabs and sections that are drawn anew leave no old listener behind", async t => {
	for (const kind of ["tabs", "sections"]) {
		const items = () => ["a", "b"].map(id => ({ id, label: id, render: box => box.append(id) }));
		const p = await make(t, kind, { items: items() });
		let heard = 0;
		const prevented = Object.getOwnPropertyDescriptor(p.window.Event.prototype, "defaultPrevented").get;
		for (let i = 0; i < 5; i++) p.e.items = items();
		const event = new p.window.KeyboardEvent("keydown", { key: "x", bubbles: true, cancelable: true });
		Object.defineProperty(event, "defaultPrevented", { get: () => (heard++, prevented.call(event)) });
		p.e.dispatchEvent(event);
		assert.ok(heard <= 2, kind + ": heard " + heard + " times");
	}
});

test("a plugin that draws its own page anew leaves a question open, and closes the list of a control that is gone", async t => {
	let draw;
	const p = await page(t, (box, api) => {
		draw = () =>
			box.replaceChildren(
				api.ui.button({ label: "Ask" }),
				api.ui.dropdown({ label: "Who", items: [...NAMES], value: "Ann" }),
			);
		draw();
	});
	const later = () => new Promise(done => setImmediate(done));
	p.find("Ask").focus();
	const answer = p.api.ui.ask({ title: "Sure?" });
	await p.arrive();
	draw();
	await later();
	assert.ok(p.screen());
	await p.press("Yes");
	assert.equal(await answer, true);
	assert.equal(p.document.activeElement, p.find("Ask"), "on the new button of that name");
	await p.press("Who, Ann");
	draw();
	await later();
	assert.equal(p.screen(), null);
	assert.equal(p.document.querySelector("[inert]"), null);
});
