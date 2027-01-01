"use strict";
/* Pictures, and an area that scrolls: fy-ui-look.js */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { page } = require("./ui-fixture");

const make = async (t, name, options) => {
	let e;
	const p = await page(t, (box, api) => box.append((e = api.ui[name](options))));
	const happens = async (what, img = e.querySelector("img")) => {
		img.dispatchEvent(new p.window.Event(what));
		await p.settle();
	};
	return { ...p, e, happens };
};

test("a picture says that it comes, and is there with its name", async t => {
	const p = await make(t, "picture", { label: "Cover", src: "data:image/png,a", height: 90 });
	assert.ok(p.e.querySelector("[role='status']"));
	assert.equal(p.e.firstChild.style.height, "90px");
	await p.happens("load");
	assert.equal(p.e.querySelector("[role='status']"), null);
	assert.equal(p.e.querySelector("img").alt, "Cover");
	p.e.src = "data:image/png,b";
	assert.equal(p.e.querySelector("img").getAttribute("src"), "data:image/png,b");
	assert.equal(p.e.firstChild.style.height, "90px", "the page does not jump");
});

test("a picture that does not come says so and can be asked for again", async t => {
	let asked = 0;
	const p = await make(t, "picture", {
		label: "Cover",
		src: () => (++asked === 1 ? Promise.reject(new Error("offline")) : Promise.resolve("data:image/png,b")),
	});
	assert.match(p.e.textContent, /Cover.*The picture did not load\./);
	await p.press("Try again");
	assert.equal(asked, 2);
	await p.happens("error");
	assert.match(p.e.textContent, /did not load/);
});

test("an answer that comes late does not take the place of a newer picture", async t => {
	let give;
	const p = await make(t, "picture", { label: "Cover", src: () => new Promise(done => (give = done)) });
	p.e.src = "data:image/png,new";
	give("data:image/png,old");
	await p.settle();
	assert.equal(p.e.querySelector("img").getAttribute("src"), "data:image/png,new");
});

test("pictures are gone through page by page, and picked", async t => {
	const told = [];
	const items = Array.from({ length: 12 }, (_, i) => ({ id: i, label: "Game " + i, src: "data:image/png," + i }));
	const p = await make(t, "pictures", { label: "Games", items, value: 1, onselect: id => told.push(id) });
	const names = () => p.all("[role='option']").map(e => e.getAttribute("aria-label"));
	assert.equal(p.e.querySelector("[role='listbox']").getAttribute("aria-label"), "Games");
	const first = names();
	assert.ok(first.length > 1 && first.length < 12);
	assert.equal(p.find("Game 1").getAttribute("aria-selected"), "true");
	assert.equal(p.all("img").length, first.length, "only those on the screen are fetched");
	await p.press("Next page");
	assert.equal(names()[0], "Game " + first.length);
	await p.press(names()[0]);
	assert.deepEqual(told, [first.length]);
	assert.equal(p.e.value, first.length);
	p.e.value = 0;
	assert.deepEqual(names(), first, "the chosen one is brought into sight");
	const img = p.find("Game 0").querySelector("img");
	img.dispatchEvent(new p.window.Event("error"));
	assert.match(p.find("Game 0").textContent, /Game 0/, "without its picture it still has its name");
	p.e.items = [];
	assert.equal(names().length, 0);
});

test("an area that scrolls is moved with the arrows, and they lead out at its end", async t => {
	const p = await make(t, "scroll", { label: "Notes", height: 150, render: box => box.append("Many words") });
	const area = p.e.querySelector("[role='region']");
	assert.equal(area.getAttribute("aria-label"), "Notes");
	assert.equal(area.style.maxHeight, "150px");
	assert.equal(area.tabIndex, 0);
	let top = 0;
	Object.defineProperties(area, {
		scrollHeight: { value: 200 },
		clientHeight: { value: 150 },
		scrollTop: { get: () => top, set: x => (top = Math.max(0, Math.min(50, x))) },
	});
	assert.equal((await p.key("ArrowDown", area)).defaultPrevented, true);
	assert.equal(top, 50);
	assert.equal((await p.key("ArrowDown", area)).defaultPrevented, false, "at the end the arrow leads on");
	await p.key("Home", area);
	assert.equal(top, 0);
	assert.equal((await p.key("ArrowUp", area)).defaultPrevented, false);
	const plain = await make(t, "scroll", { label: "Log", text: "Line one\nLine two" });
	assert.match(plain.e.textContent, /Line one\nLine two/);
	plain.e.text = "Line three";
	assert.equal(plain.e.querySelector("[role='region']").textContent, "Line three");
});
