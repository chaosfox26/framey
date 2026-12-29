"use strict";
/* The controls that load when they are asked for: what a plugin has at once, and how one fails alone. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { page } = require("./ui-fixture");

const games = { label: "Game", items: ["Chess", "Go", "Checkers"].map(x => ({ id: x.toLowerCase(), label: x })) };

test("a page without the newer controls fetches nothing", async t => {
	const p = await page(t, (box, api) => box.append(api.ui.button({ label: "A" }), api.ui.list({ items: [] })));
	assert.equal(p.env.sent("asset").length, 0);
});

test("the control is there at once, keeps what it is told, and its files are fetched only once", async t => {
	let first;
	const p = await page(
		t,
		(box, api) => {
			first = api.ui.dropdown({ ...games, value: "go" });
			box.append(first, api.ui.dropdown(games));
			first.value = "chess";
			first.disabled = true;
		},
		{ serve: false },
	);
	assert.match(first.textContent, /Game/);
	assert.equal(first.value, "chess");
	assert.equal(first.dataset.fy, "maker");
	assert.equal(first.getAttribute("aria-busy"), "true");
	await p.settle();
	assert.deepEqual(p.env.sent("asset").map(c => c.arg.name).sort(), ["base", "choose", "layer"]);
	await p.arrive();
	assert.equal(first.getAttribute("aria-busy"), null);
	assert.match(first.textContent, /Chess/);
	assert.equal(first.querySelector("[role='button']").getAttribute("aria-disabled"), "true");
	const later = p.api.ui.dropdown(games);
	assert.ok(later.querySelector("[role='button']"), "once the files are there, a control is whole at once");
	assert.equal(p.env.sent("asset").length, 3);
});

test("a file that does not arrive spoils only its own control, and can be tried again", async t => {
	const p = await page(t, (box, api) => box.append(api.ui.button({ label: "Mine" }), api.ui.dropdown(games)), {
		serve: false,
	});
	await p.arrive(["choose"]);
	assert.match(p.box().textContent, /This control did not load\./);
	assert.ok(p.find("Mine"));
	await p.press("Try again");
	await p.arrive();
	assert.ok(p.find("Game, Choose"), p.box().textContent);
	assert.doesNotMatch(p.box().textContent, /did not load/);
});

test("a request that fails altogether can be tried again too", async t => {
	let fail = true;
	const p = await page(
		t,
		(box, api) => {
			const { K } = box.ownerDocument.defaultView.__S,
				call = K.call;
			K.call = (method, arg) => (method === "asset" && fail ? Promise.reject(new Error("timeout")) : call(method, arg));
			box.append(api.ui.dropdown(games));
		},
		{ serve: false },
	);
	await p.settle();
	assert.match(p.box().textContent, /This control did not load\./);
	fail = false;
	await p.press("Try again");
	await p.arrive();
	assert.ok(p.find("Game, Choose"), p.box().textContent);
});

test("wrong use is said in the control's own place, and mended by the right value", async t => {
	const p = await page(t, (box, api) => {
		box.append(
			api.ui.button({ label: "Mine" }),
			api.ui.dropdown({ label: "No list" }),
			api.ui.dropdown({ label: "Twice", items: [{ id: 1, label: "a" }, { id: 1, label: "b" }] }),
			api.ui.dropdown({ ...games, onChange() {} }),
		);
	});
	const notes = p.all("[role='note']");
	assert.equal(notes.length, 2);
	assert.match(notes[0].textContent, /^dropdown "No list": items needs a list, such as \[\{id: "a", label: "First"\}\]\.$/);
	assert.match(notes[1].textContent, /^dropdown "Twice": two items have the id 1\. Give each its own\.$/);
	assert.ok(p.find("Mine") && p.find("Game, Choose"));
	assert.match(p.said.join("\n"), /maker: dropdown does not know "onChange"\. Did you mean "onchange"\?/);
	const broken = notes[0].parentNode;
	broken.items = ["One", "Two"];
	assert.ok(p.find("No list, Choose"), "plain words work as items");
});

test("a plugin that is turned off while a file is on its way gets no control", async t => {
	let e;
	const p = await page(t, (box, api) => box.append((e = api.ui.dropdown(games))), { serve: false });
	p.window.__S.K.dispose("maker");
	await p.arrive();
	assert.equal(e.querySelector("[role='button']"), null);
});
