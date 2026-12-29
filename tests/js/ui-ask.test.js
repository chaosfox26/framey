"use strict";
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { page } = require("./ui-fixture");
const { registerAs } = require("./harness");

const make = async (t, options, { pages } = {}) => {
	const got = [];
	const ask = more =>
		p.api.ui.ask({ title: "Remove the list?", text: "It cannot be undone.", ...options, ...more }).then(
			answer => got.push(answer),
			error => got.push(error),
		);
	const p = await page(t, (box, api) => box.append(api.ui.button({ label: "Remove", onclick: () => ask() }), "Under"));
	if (pages) p.api.pages.register(pages);
	const answer = async () => {
		await p.pause();
		return got[got.length - 1];
	};
	const opened = async () => {
		await p.press("Remove");
		await p.arrive();
		return p.screen();
	};
	return { ...p, ask, got, answer, opened };
};

test("a question covers the page, and yes is true", async t => {
	const p = await make(t);
	p.find("Remove").focus();
	const screen = await p.opened();
	assert.equal(screen.getAttribute("role"), "alertdialog");
	assert.equal(screen.getAttribute("aria-label"), "Remove the list?");
	assert.match(screen.textContent, /It cannot be undone\./);
	assert.equal(p.document.activeElement, p.find("Yes"));
	assert.ok(p.find("Remove").closest("[inert]"), "what lies under it takes no press");
	await p.press("Yes");
	assert.equal(await p.answer(), true);
	assert.equal(p.screen(), null);
	assert.equal(p.document.activeElement, p.find("Remove"));
});

test("no, Back and Escape are false", async t => {
	const p = await make(t, { yes: "Remove it", no: "Keep it" });
	for (const leave of [() => p.press("Keep it"), () => p.press("Back"), () => p.key("Escape")]) {
		await p.opened();
		assert.ok(p.find("Remove it"));
		await leave();
		assert.equal(await p.answer(), false);
	}
	assert.equal(p.got.length, 3);
});

test("a red answer is not the one with the focus, and no answer is taken in the first half second", async t => {
	const p = await make(t, { danger: true });
	await p.opened();
	assert.equal(p.document.activeElement, p.find("No"));
	p.later(499);
	await p.point(p.find("Yes"));
	assert.ok(p.screen());
	p.later(1);
	await p.point(p.find("Yes"));
	assert.equal(await p.answer(), true);
});

test("leaving the page or turning the plugin off answers no", async t => {
	const p = await make(t);
	await p.opened();
	p.open();
	assert.equal(await p.answer(), false);
	await p.opened();
	p.window.__S.K.dispose("maker");
	assert.equal(await p.answer(), false);
	assert.equal(p.got.length, 2);
});

test("a question away from the plugin's own page is refused in words, never answered yes", async t => {
	const p = await make(t);
	p.window.Framey.toggle();
	p.ask();
	await p.arrive();
	const error = await p.answer();
	assert.match(error.message, /^ask: your page is not on the screen\. Ask while it is open\.$/);
	assert.equal(p.document.querySelector(".fy-ly"), null);
});

test("it needs a title, and a file that does not load is an error too", async t => {
	const p = await make(t, { title: "" });
	p.ask();
	await p.arrive(["ask"]);
	assert.match((await p.answer()).message, /did not load/);
	p.ask();
	await p.arrive();
	assert.match((await p.answer()).message, /^ask: title needs the question, in a few words\.$/);
});

test("on a full page the question is asked there", async t => {
	let e;
	const p = await make(t, {}, { pages: { id: "big", title: "Big", mode: "full", render: box => box.append((e = p.api.ui.button({ label: "Here" }))) } });
	p.api.pages.open("big");
	await p.settle();
	e.focus();
	p.ask();
	await p.arrive();
	const screen = p.document.querySelector(".fy-ly");
	assert.equal(screen.parentNode, e.closest('[role="dialog"]'));
	[...screen.querySelectorAll("[role='button']")].find(x => x.textContent === "Yes").click();
	assert.equal(await p.answer(), true);
});

test("not while another plugin's page or full page is on the screen", async t => {
	const p = await make(t);
	const other = registerAs(p.window.Framey, { id: "other", name: "Other", short: "Other", render: box => box.append("Its page") });
	p.window.Framey.open("other");
	p.ask();
	await p.arrive();
	assert.match((await p.answer()).message, /not on the screen/);
	p.window.Framey.open("maker");
	other.pages.register({ id: "big", title: "Big", mode: "full", render: box => box.append("Its full page") });
	other.pages.open("big");
	p.ask();
	await p.arrive();
	assert.match((await p.answer()).message, /not on the screen/);
	assert.equal(p.document.querySelector(".fy-ly"), null);
});

test("words stay words, however long, and an answer without any gets the usual one", async t => {
	const p = await make(t, { title: "<b>Sure?</b>", text: "<img src=x>" + "a".repeat(3000), yes: " ", no: "<i>No</i>", danger: true });
	const screen = await p.opened();
	assert.equal(screen.querySelector("b,img,i"), null);
	assert.match(screen.textContent, /<b>Sure\?<\/b>/);
	assert.ok(screen.textContent.includes("<img src=x>aaa"));
	assert.ok(screen.textContent.length < 2200);
	assert.ok(p.find("<i>No</i>"));
	assert.ok(p.find("Yes").classList.contains("fy-ak-no"), "yes is red");
});

test("a space or Enter meant for a field is no answer to a question that opens under it", async t => {
	const p = await make(t);
	const screen = await p.opened();
	for (const name of [" ", "Enter"]) await p.key(name);
	assert.equal(p.screen(), screen);
	p.later(500);
	await p.key("Enter");
	assert.equal(await p.answer(), true);
	for (const way of ["Back", "Close"]) {
		await p.opened();
		p.find(way).focus();
		await p.key("Enter");
		assert.equal(p.screen(), null, way + " works at once");
	}
});

test("an answer longer than forty letters ends in dots", async t => {
	const p = await make(t, { yes: "b".repeat(40), no: "a".repeat(41) });
	await p.opened();
	assert.ok(p.find("b".repeat(40)));
	assert.ok(p.find("a".repeat(39) + "…"));
});
