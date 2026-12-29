"use strict";
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { page } = require("./ui-fixture");

const make = async (t, options, extra) => {
	const typed = [],
		told = [];
	let e;
	const p = await page(t, (box, api) => {
		e = api.ui.text({ label: "Name", oninput: v => typed.push(v), onchange: v => told.push(v), ...options });
		box.append(e, ...(extra ? extra(api) : []));
	});
	const field = () => e.querySelector("input,textarea");
	const type = words => {
		field().focus();
		field().value = words;
		field().dispatchEvent(new p.window.Event("input", { bubbles: true }));
	};
	const says = () => e.querySelector("[aria-live]").textContent;
	return { ...p, e, field, type, says, typed, told };
};

test("a named field; typing is told at once, the finished text on Enter or on leaving, once", async t => {
	const p = await make(t, { value: "Ann", placeholder: "Your name" }, api => [api.ui.button({ label: "Next" })]);
	assert.equal(p.field().getAttribute("aria-label"), "Name");
	assert.equal(p.field().placeholder, "Your name");
	assert.match(p.e.textContent, /Name/);
	p.type("Bo");
	p.type("Bob");
	assert.deepEqual([p.typed, p.told, p.e.value], [["Bo", "Bob"], [], "Bob"]);
	await p.key("Enter", p.field());
	assert.deepEqual(p.told, ["Bob"]);
	p.find("Next").focus();
	assert.deepEqual(p.told, ["Bob"], "not again without a change");
	p.type("Cy");
	p.find("Next").focus();
	assert.deepEqual(p.told, ["Bob", "Cy"]);
});

test("Enter that ends a word in another writing system does not finish the field", async t => {
	const p = await make(t);
	p.type("にほん");
	p.field().dispatchEvent(new p.window.KeyboardEvent("keydown", { key: "Enter", isComposing: true, bubbles: true }));
	assert.deepEqual(p.told, []);
});

test("check says in words what is wrong, holds the text back, and lets go once it is right", async t => {
	const p = await make(t, { check: v => (v.length < 3 ? "Use at least 3 letters." : "") });
	p.type("ab");
	assert.equal(p.says(), "", "not while a person is still typing");
	await p.key("Enter", p.field());
	assert.equal(p.says(), "Use at least 3 letters.");
	assert.equal(p.field().getAttribute("aria-invalid"), "true");
	assert.equal(p.field().value, "ab", "nothing typed is lost");
	assert.deepEqual(p.told, []);
	p.type("abc");
	assert.equal(p.says(), "");
	assert.equal(p.field().getAttribute("aria-invalid"), "false");
	await p.key("Enter", p.field());
	assert.deepEqual(p.told, ["abc"]);
});

test("a check that fails itself lets nothing through and says so", async t => {
	const p = await make(t, {
		check() {
			throw new Error("private detail");
		},
	});
	p.type("x");
	await p.key("Enter", p.field());
	assert.equal(p.says(), "This could not be checked.");
	assert.deepEqual(p.told, []);
});

test("numbers arrive as numbers, within their limits, and an empty field is null", async t => {
	const p = await make(t, { kind: "number", value: 5, min: 1, max: 10 });
	const enter = async words => {
		p.type(words);
		await p.key("Enter", p.field());
	};
	assert.equal(p.field().value, "5");
	assert.equal(p.field().inputMode || p.field().getAttribute("inputmode"), "decimal");
	await enter("2,5");
	await enter("abc");
	assert.equal(p.says(), "Type a number.");
	await enter("11");
	assert.equal(p.says(), "Type a number from 1 to 10.");
	assert.equal(p.e.value, 2.5, "the last right number");
	await enter("");
	assert.deepEqual(p.told, [2.5, null]);
	assert.deepEqual(p.typed, [2.5, null]);
});

test("the limit is said when it is reached", async t => {
	const p = await make(t, { max: 5 });
	assert.equal(p.field().maxLength, 5);
	p.type("abcde");
	assert.equal(p.says(), "No more than 5 letters fit.");
	p.type("abc");
	assert.equal(p.says(), "");
});

test("several lines: Enter is a new line, leaving finishes it", async t => {
	const p = await make(t, { lines: 4 }, api => [api.ui.button({ label: "Next" })]);
	assert.equal(p.field().tagName, "TEXTAREA");
	p.type("one\ntwo");
	assert.equal((await p.key("Enter", p.field())).defaultPrevented, false);
	assert.deepEqual(p.told, []);
	p.find("Next").focus();
	assert.deepEqual(p.told, ["one\ntwo"]);
});

test("password hides its letters; an unknown kind is wrong use", async t => {
	const p = await make(t, { kind: "password" }, api => [api.ui.text({ label: "Odd", kind: "date" })]);
	assert.equal(p.field().type, "password");
	assert.match(p.box().textContent, /text "Odd": kind can be "text", "number" or "password"\./);
});

test("a plugin sets the value or turns it off without being told of it; the same value leaves the cursor", async t => {
	const p = await make(t, { value: "abc" });
	p.field().focus();
	p.field().setSelectionRange(1, 1);
	p.e.value = "abc";
	assert.equal(p.field().selectionStart, 1);
	p.e.value = "new";
	assert.equal(p.field().value, "new");
	p.field().blur();
	p.e.disabled = true;
	assert.equal(p.field().disabled, true);
	p.e.disabled = false;
	assert.equal(p.field().disabled, false);
	assert.deepEqual([p.typed, p.told], [[], []]);
	p.e.value = null;
	assert.equal(p.field().value, "");
});

test("api.ui.focus reaches the field, and a field of a plugin that is turned off is quiet", async t => {
	const p = await make(t);
	p.api.ui.focus(p.e);
	const field = p.field();
	assert.equal(p.document.activeElement, field);
	p.window.__S.K.dispose("maker");
	field.value = "late";
	field.dispatchEvent(new p.window.Event("input", { bubbles: true }));
	field.dispatchEvent(new p.window.Event("blur"));
	assert.deepEqual([p.typed, p.told], [[], []]);
});

test("what was typed arrives, whatever the plugin sets while a person types", async t => {
	let e;
	const cases = {
		"the same value in oninput": { oninput: v => (e.value = v) },
		"another one in oninput": { oninput: v => (e.value = v.toUpperCase()) },
		"the label in oninput": { oninput: v => (e.label = v.length + " letters") },
		"the placeholder in oninput": { oninput: () => (e.placeholder = "More") },
		"the most letters in oninput": { oninput: v => (e.max = 20 + v.length) },
	};
	for (const [name, own] of Object.entries(cases)) {
		const p = await make(t, { value: "Ann", ...own });
		e = p.e;
		p.type("Bo");
		p.type("Bob");
		assert.equal(p.document.activeElement, p.field(), name);
		await p.key("Enter", p.field());
		assert.deepEqual(p.told, [name.startsWith("another") ? "BOB" : "Bob"], name);
	}
	const p = await make(t, { value: "Ann" });
	p.type("Bob");
	p.e.value = "Ann"; // As a plugin does that shows what is saved, every second.
	assert.equal(p.field().value, "Bob");
	assert.equal(p.e.value, "Bob");
	p.e.disabled = true;
	assert.deepEqual(p.told, ["Bob"], "also when the field is turned off meanwhile");
});

test("text that is still wrong stays in the field when its label changes", async t => {
	const p = await make(t, { check: v => (v.length < 3 ? "Use at least 3 letters." : "") });
	p.type("ab");
	await p.key("Enter", p.field());
	p.e.label = "Your name";
	assert.equal(p.field().value, "ab");
	assert.match(p.e.textContent, /Your name/);
	assert.equal(p.field().getAttribute("aria-label"), "Your name");
	p.type("abc");
	await p.key("Enter", p.field());
	assert.deepEqual(p.told, ["abc"]);
});

test("a plugin can empty the field once the text has arrived", async t => {
	let e;
	const sent = [];
	const p = await make(t, { onchange: v => (sent.push(v), (e.value = "")) });
	e = p.e;
	for (const words of ["Hello", "Hello"]) {
		p.type(words);
		await p.key("Enter", p.field());
		assert.equal(p.field().value, "");
	}
	assert.deepEqual(sent, ["Hello", "Hello"]);
});

test("Escape leads away from the field, and what was typed goes along", async t => {
	const p = await make(t, { value: "Ann" });
	p.type("Bob");
	await p.key("Escape", p.field());
	assert.deepEqual(p.told, ["Bob"]);
});
