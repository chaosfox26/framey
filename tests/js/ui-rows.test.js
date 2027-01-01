"use strict";
/* What a page is laid out with: a row, a titled part, a text that moves and the line of hints. fy-ui-rows.js */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { page } = require("./ui-fixture");

const make = async (t, name, options) => {
	let e;
	const p = await page(t, (box, api) => box.append((e = api.ui[name](typeof options === "function" ? options(api) : options))));
	return { ...p, e, words: () => e.textContent };
};

test("a row says its name and a line under it, and holds what stands at its end", async t => {
	let pressed = 0;
	const p = await make(t, "row", api => ({
		label: "Night Clock",
		note: "Runs",
		icon: "clock",
		end: [api.ui.button({ label: "Stop", onclick: () => pressed++ }), api.ui.toggle({ label: "Loud" })],
	}));
	const row = p.e.querySelector("[role='group']");
	assert.equal(row.getAttribute("aria-label"), "Night Clock, Runs");
	assert.ok(row.querySelector("svg"));
	assert.equal(p.all("[role='switch']").length, 1);
	await p.press("Stop");
	assert.equal(pressed, 1);
	p.e.label = "Clock";
	p.e.note = "";
	assert.equal(row.getAttribute("aria-label"), "Clock");
	assert.doesNotMatch(p.words(), /Runs/);
	assert.ok(p.find("Stop"), "what stands at the end stays as it is");
	p.e.end = "12 MB";
	assert.match(p.words(), /12 MB/);
	assert.equal(p.find("Stop"), undefined);
});

test("a row that can be pressed is one button, and what is at its end another", async t => {
	const told = [];
	const p = await make(t, "row", api => ({
		label: "Covers",
		note: "Nine",
		onclick: () => told.push("row"),
		end: api.ui.button({ label: "Remove", onclick: () => told.push("end") }),
	}));
	await p.press("Covers, Nine");
	await p.press("Remove");
	assert.deepEqual(told, ["row", "end"]);
	p.e.disabled = true;
	await p.press("Covers, Nine");
	assert.deepEqual(told, ["row", "end"]);
	assert.equal(p.find("Covers, Nine").getAttribute("aria-disabled"), "true");
});

test("a part has a title, and a fault in it stays in it and can be tried again", async t => {
	let works = false,
		drawn = 0;
	const p = await page(t, (box, api) =>
		box.append(
			api.ui.button({ label: "Beside it" }),
			api.ui.part({
				label: "Sound",
				note: "For all games",
				render: inside => {
					drawn++;
					if (!works) throw new Error("no sound card");
					inside.append(api.ui.button({ label: "Louder" }));
				},
			}),
		),
	);
	const part = p.all("[role='region']")[0];
	assert.equal(part.getAttribute("aria-label"), "Sound");
	assert.match(part.textContent, /Sound.*For all games.*This part did not work\./);
	assert.ok(p.find("Beside it"));
	works = true;
	await p.press("Try again");
	assert.equal(drawn, 2);
	assert.ok(p.find("Louder"));
	assert.doesNotMatch(part.textContent, /did not work/);
});

test("a part that is told so says that it is busy, and draws anew only for another render", async t => {
	let drawn = 0;
	const p = await make(t, "part", { label: "Games", render: () => void drawn++ });
	p.e.busy = true;
	assert.ok(p.e.querySelector("[aria-busy='true']"));
	p.e.busy = false;
	p.e.label = "All games";
	assert.equal(drawn, 1);
	assert.equal(p.e.querySelector("[aria-busy='true']"), null);
	assert.equal(p.e.querySelector("[role='region']").getAttribute("aria-label"), "All games");
	p.e.render = inside => inside.append("Forty");
	assert.match(p.words(), /Forty/);
	const late = await make(t, "part", { label: "Late", render: () => Promise.reject(new Error("gone")) });
	await late.settle();
	assert.match(late.words(), /did not work/, "a promise that fails counts too");
	const empty = await make(t, "part", { label: "Nothing" });
	assert.match(empty.words(), /part "Nothing": needs render\(box\), a function/);
});

test("a moving text is read as a whole, and is marked only when it does not fit", async t => {
	const p = await make(t, "ticker", { label: "A very long name of a very long song" });
	const e = p.e.querySelector(".fy-tk");
	assert.equal(e.textContent, "A very long name of a very long song");
	assert.equal(e.hasAttribute("data-long"), false);
	Object.defineProperty(e, "clientWidth", { value: 100 });
	Object.defineProperty(e.firstChild, "offsetWidth", { value: 260 });
	p.e.label = "Another long name";
	assert.equal(e.hasAttribute("data-long"), true);
	assert.equal(e.style.getPropertyValue("--fy-far"), "-160px");
	assert.equal(e.tabIndex, 0, "alone, the keys must reach it");
});

test("hints say what a button does, and do it", async t => {
	const told = [];
	const p = await make(t, "hints", {
		items: [
			{ button: "x", key: "Delete", label: "Remove", onpress: () => told.push("remove") },
			{ button: "a", label: "Choose" },
		],
	});
	assert.equal(p.all("[role='button']").length, 1, "what only says something cannot be pressed");
	assert.match(p.words(), /X.*Remove.*A.*Choose/);
	await p.press("Remove");
	await p.key("Delete", p.document.body);
	const steam = button => {
		const event = new p.window.CustomEvent("vgp_onbuttondown", { bubbles: true, detail: { button } });
		p.document.body.dispatchEvent(event);
	};
	steam(3);
	assert.deepEqual(told, ["remove", "remove"], "the same press, told a second time by Steam");
	p.later(1000);
	steam(3);
	steam(4);
	assert.deepEqual(told, ["remove", "remove", "remove"]);
	const field = p.document.createElement("input");
	p.box().append(field);
	await p.key("Delete", field);
	assert.equal(told.length, 3, "a key that is typed is no press");
	p.window.Framey.toggle();
	await p.key("Delete", p.document.body);
	steam(3);
	assert.equal(told.length, 3, "a closed window hears nothing");
	p.window.Framey.toggle();
	p.box().replaceChildren();
	await p.key("Delete", p.document.body);
	assert.equal(told.length, 3, "what is not on the page hears nothing");
	const wrong = await make(t, "hints", { items: [{ button: "q", label: "Quit" }] });
	assert.match(wrong.words(), /button can be/);
});

test("a control takes a line under it, which can change", async t => {
	const p = await page(t, (box, api) =>
		box.append(
			...["toggle", "slider", "dropdown", "check", "text", "color", "order"].map(name =>
				Object.assign(api.ui[name]({ label: name, ...(["dropdown", "order"].includes(name) && { items: ["a"] }), note: "Why " + name }), {
					id: name,
				}),
			),
		),
	);
	for (const name of ["toggle", "slider", "dropdown", "check", "text", "color", "order"]) {
		const e = p.box().querySelector("#" + name);
		assert.match(e.textContent, new RegExp("Why " + name));
		e.note = "Because";
		assert.match(e.textContent, /Because/);
		assert.doesNotMatch(e.textContent, /Why/);
		assert.equal((e.matches("[aria-description]") ? e : e.querySelector("[aria-description]")).getAttribute("aria-description"), "Because");
		e.note = "";
		assert.doesNotMatch(e.textContent, /Because/);
	}
	assert.equal(p.said.filter(x => /does not know/.test(x)).length, 0);
});
