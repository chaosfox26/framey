"use strict";
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { page } = require("./ui-fixture");
const { registerAs, TOK } = require("./harness");

const ITEMS = [
	{ id: "play", label: "Play" },
	{ id: "hide", label: "Hide", sub: "Only on this list" },
	{ id: "off", label: "Not now", disabled: true },
	{ id: "gone", label: "Remove", danger: true },
];
/* jsdom measures nothing. This gives the window its size and every button its place, so that there is room for a card. */
const measured = (window, top) => {
	window.Element.prototype.getBoundingClientRect = function () {
		const row = this.getAttribute("role") === "button",
			[y, height, width] = row ? [top, 64, 200] : [0, 520, 560];
		return { left: row ? 26 : 0, top: y, width, height, right: (row ? 26 : 0) + width, bottom: y + height };
	};
};
/* One plugin that opens the same menu from a button and from a row. */
const make = async (t, options) => {
	const got = [];
	const menu = more =>
		p.api.ui.menu({ title: "This game", items: ITEMS, ...options, ...more }).then(
			answer => got.push(answer),
			error => got.push(error),
		);
	const p = await page(t, (box, api) =>
		box.append(
			api.ui.button({ label: "More", onclick: () => menu() }),
			api.ui.list({ items: [{ id: 1, label: "Game one" }], onselect: () => void menu() }),
		),
	);
	const answers = async () => {
		await p.pause();
		return got;
	};
	const opened = async (from = "More") => {
		p.find(from).focus();
		await p.press(from);
		await p.arrive();
		return p.screen();
	};
	const rows = () => p.all("[role='menuitem']");
	return { ...p, menu, got, answers, opened, rows };
};

test("a menu opens at a button, and gives the id of what was pressed", async t => {
	const p = await make(t);
	const screen = await p.opened();
	assert.equal(screen.getAttribute("aria-label"), "This game");
	assert.ok(screen.querySelector("[role='menu']"));
	assert.deepEqual(p.rows().map(x => x.getAttribute("aria-label")), ["Play", "Hide", "Not now", "Remove"]);
	assert.match(p.rows()[1].textContent, /Only on this list/);
	assert.equal(p.document.activeElement, p.rows()[0]);
	await p.press("Remove");
	assert.deepEqual(await p.answers(), ["gone"]);
	assert.equal(p.screen(), null);
	assert.equal(p.document.activeElement, p.find("More"));
});

test("it opens at a row of a list too, and the focus comes back to that row", async t => {
	const p = await make(t, { items: ["Play", "Hide"] });
	await p.opened("Game one");
	await p.press("Hide");
	assert.deepEqual(await p.answers(), ["Hide"], "a plain word is its own id");
	assert.equal(p.document.activeElement, p.find("Game one"));
});

test("it is a card under the button, above it when there is no room, and the whole page when it is too long", async t => {
	const p = await make(t);
	const place = async top => {
		measured(p.window, top);
		const { style, dataset } = await p.opened();
		const now = [style.top, style.left, style.width, style.height, "fyAt" in dataset];
		await p.key("Escape");
		return now;
	};
	assert.deepEqual(await place(60), ["132px", "26px", "340px", "362px", true]);
	assert.deepEqual(await place(450), ["80px", "26px", "340px", "362px", true]);
	assert.deepEqual(await place(200), ["150px", "212px", "340px", "362px", true], "over the button, but its name can be read");
	const long = await make(t, { items: ["a", "b", "c", "d", "e", "f", "g"] });
	measured(long.window, 90);
	assert.equal("fyAt" in (await long.opened()).dataset, false);
});

test("Back, Escape and a press beside it give nothing", async t => {
	const p = await make(t);
	measured(p.window, 90);
	for (const leave of [() => p.press("Back"), () => p.key("Escape")]) {
		await p.opened();
		await leave();
		assert.equal(p.screen(), null);
	}
	await p.opened();
	p.later(499);
	await p.point(p.box());
	assert.ok(p.screen(), "the second half of a double press does not close it");
	p.later(1);
	await p.point(p.box());
	assert.equal(p.screen(), null);
	assert.deepEqual(await p.answers(), [null, null, null]);
	await p.point(p.box());
	assert.equal(p.got.length, 3);
});

test("a second press does nothing, while the menu still loads and when it is open", async t => {
	const p = await make(t);
	const row = p.find("Game one");
	row.focus();
	await p.press(row);
	await p.press(row);
	await p.arrive();
	assert.equal(p.all(".fy-ly").length, 1);
	assert.deepEqual(await p.answers(), [null], "only the second press has its answer");
	p.menu();
	await p.answers();
	assert.equal(p.all(".fy-ly").length, 1);
	await p.point(p.rows()[0]);
	assert.ok(p.screen(), "nothing is picked in the first half second");
	p.later(500);
	await p.point(p.rows()[0]);
	assert.deepEqual(await p.answers(), [null, null, "play"]);
	await p.opened();
	assert.ok(p.screen(), "it opens again afterwards");
});

test("a row that is off cannot be picked", async t => {
	const p = await make(t);
	await p.opened();
	await p.press("Not now");
	assert.ok(p.screen());
	assert.deepEqual(await p.answers(), []);
});

test("leaving the page or turning the plugin off gives nothing, and a new menu can open", async t => {
	const p = await make(t);
	await p.opened();
	p.open();
	assert.deepEqual(await p.answers(), [null]);
	await p.opened();
	p.window.__S.K.dispose("maker");
	assert.deepEqual(await p.answers(), [null, null]);
	assert.equal(p.document.querySelector(".fy-ly"), null);
});

test("a plugin that is being tried in Make your own can open its menu and ask its question there", async t => {
	const p = await make(t);
	const core = p.window.Framey._k(TOK);
	const other = registerAs(p.window.Framey, { id: "other", name: "Other", short: "Other", render: box => box.append("Its page") });
	p.window.Framey.open("other");
	assert.ok(other);
	p.menu();
	await p.arrive();
	assert.match((await p.answers()).pop().message, /not on the screen/, "somebody else's page is no place for it");
	core.guestShown = "maker";
	p.menu();
	const sure = p.api.ui.ask({ title: "Sure?" });
	await p.arrive();
	const screens = [...p.document.querySelectorAll(".fy-ly")];
	assert.deepEqual(screens.map(x => x.getAttribute("aria-label")), ["This game", "Sure?"]);
	screens.reverse().forEach(x => x.querySelector("[aria-label='Back']").click());
	assert.equal(await sure, false);
	assert.deepEqual(await p.answers(), [null]);
});

test("wrong use is said in words, and opens nothing", async t => {
	const p = await make(t);
	const said = async more => {
		p.menu(more);
		await p.arrive();
		return (await p.answers()).pop().message;
	};
	assert.match(await said({ items: undefined }), /^menu: items needs a list, such as /);
	assert.match(await said({ items: [] }), /^menu: items needs at least one thing to choose\.$/);
	assert.match(await said({ items: ["a", "a"] }), /^menu: two items have the id a\. Give each its own\.$/);
	p.window.Framey.toggle();
	assert.match(await said(), /^menu: your page is not on the screen\. Open the menu while it is\.$/);
	assert.equal(p.document.querySelector(".fy-ly"), null);
});

test("a menu that was opened with Enter takes the next Enter at once", async t => {
	const p = await make(t);
	await p.opened();
	await p.key("Enter");
	assert.deepEqual(await p.answers(), ["play"]);
});
