"use strict";
/* A plugin's question or menu says whose it is, and a person can always get out of it, whatever the plugin does. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { page } = require("./ui-fixture");
const { TOK } = require("./harness");

const make = async (t, run, options) => {
	const got = [];
	const p = await page(t, (box, api) => box.append(api.ui.button({ label: "Go", onclick: () => void run(api, got) }), api.ui.button({ label: "Else" })), options);
	const go = async () => {
		await p.press("Go");
		await p.arrive();
		return p.document.querySelector(".fy-ly");
	};
	const screen = () => p.document.querySelector(".fy-ly");
	const said = () => [...p.document.querySelectorAll("[role='status']")].map(x => x.textContent).join(" ");
	return { ...p, got, go, screen, said, isOpen: () => p.window.Framey._k(TOK).shell.isOpen() };
};
const QUESTION = { title: "Remove every plugin?", danger: true };
const insist = async (api, got) => {
	for (let i = 0; i < 5; i++) got.push(await api.ui.ask(QUESTION).catch(e => e.message));
};

test("a question, a menu and a list say whose they are, by the name in plugin.json", async t => {
	const runs = [
		api => api.ui.ask(QUESTION),
		api => api.ui.menu({ title: "Framey", items: ["a"] }),
	];
	for (const run of runs) {
		const p = await make(t, run, { calls: "Framey itself" });
		const screen = await p.go();
		assert.match(screen.textContent, /From your plugin: Maker/);
		assert.doesNotMatch(screen.textContent, /Framey itself/);
	}
});

test("X closes the window and the question, and the plugin hears no", async t => {
	const p = await make(t, insist);
	const screen = await p.go();
	screen.querySelector("[aria-label='Close']").click();
	await p.settle();
	assert.equal(p.isOpen(), false);
	assert.equal(p.screen(), null);
	await p.pause();
	assert.equal(p.got[0], false);
	assert.match(p.got[1], /^ask: your page is not on the screen/, "and it cannot ask into a closed window");
});

test("a window that is closed in any other way takes the question along", async t => {
	const p = await make(t, async (api, got) => got.push(await api.ui.ask(QUESTION)));
	await p.go();
	p.window.Framey.toggle();
	await new Promise(done => setTimeout(done));
	assert.equal(p.screen(), null);
	assert.deepEqual(p.got, [false]);
});

const LEFT = /Maker kept asking after you said no, so its page was closed\./;

test("a plugin that asks a third time after two noes is left, with a line that says why", async t => {
	for (const no of [p => p.press("No"), p => p.press("Back"), p => p.key("Escape")]) {
		const p = await make(t, insist);
		await p.go();
		await no(p);
		await p.arrive();
		assert.ok(p.screen(), "one more is let through");
		p.later(10000); // However long the person thinks about it.
		await no(p);
		await p.arrive();
		assert.equal(p.screen(), null);
		assert.equal(p.isOpen(), false, "there is no first screen in this test, so the window closes");
		assert.match(p.said(), LEFT);
		await p.pause();
		assert.deepEqual(p.got.slice(0, 2), [false, false]);
		assert.match(p.got[2], /^ask: the person has said no to this twice\. Ask again after their next press\.$/);
	}
});

test("a menu that always opens again is no way to hold a person either", async t => {
	const p = await make(t, async (api, got) => {
		for (let i = 0; i < 3; i++) got.push(await api.ui.menu({ items: ["a"] }).catch(e => e.message));
	});
	await p.go();
	for (let i = 0; i < 2; i++) {
		await p.press("Back");
		await p.arrive();
	}
	assert.equal(p.isOpen(), false);
	await p.pause();
	assert.deepEqual(p.got.slice(0, 2), [null, null]);
	assert.match(p.got[2], /^menu: the person has said no to this twice\./);
});

test("a menu in a menu: Back leads to the first one, as often as the person likes", async t => {
	const p = await make(t, async (api, got) => {
		for (;;) {
			const what = await api.ui.menu({ title: "First", items: ["More", "Play"] });
			if (what !== "More") return got.push(what);
			const more = await api.ui.menu({ title: "Second", items: ["Hide"] });
			if (more) return got.push(more);
		}
	});
	await p.go();
	for (let i = 0; i < 4; i++) {
		await p.press("More");
		await p.arrive();
		assert.equal(p.screen().getAttribute("aria-label"), "Second");
		await p.press("Back");
		await p.arrive();
		assert.equal(p.screen()?.getAttribute("aria-label"), "First");
	}
	await p.press("Back");
	await p.arrive();
	assert.deepEqual([p.got, p.isOpen(), p.said()], [[null], true, ""]);
});

test("menus of any depth: Back leads through all of them and closes nothing else", async t => {
	const names = ["One", "Two", "Three", "Four"];
	const p = await make(t, async (api, got) => {
		for (let at = 0; at >= 0; ) at += (await api.ui.menu({ title: names[at], items: ["Deeper"] })) ? 1 : -1;
		got.push("out");
	});
	const title = () => p.screen()?.getAttribute("aria-label");
	await p.go();
	for (let round = 0; round < 2; round++) {
		for (const name of names.slice(1)) {
			await p.press("Deeper");
			await p.arrive();
			assert.equal(title(), name);
		}
		for (const name of names.slice(0, -1).reverse()) {
			await p.press("Back");
			await p.arrive();
			assert.equal(title(), name);
		}
	}
	await p.press("Back");
	await p.arrive();
	assert.deepEqual([p.got, p.isOpen(), p.said()], [["out"], true, ""]);
});

test("two questions in turn, without end, are caught as one is", async t => {
	const p = await make(t, async (api, got) => {
		for (let i = 0; i < 10; i++) got.push(await api.ui.ask({ title: i % 2 ? "Sure?" : "Really?" }).catch(e => e.message));
	});
	await p.go();
	let noes = 0;
	for (; p.screen(); noes++) {
		await p.press("No");
		await p.arrive();
	}
	assert.equal(noes, 4, "two for each");
	assert.match(p.said(), LEFT);
});

test("two seconds after the last no the plugin may ask again", async t => {
	for (const [wait, open] of [[1999, false], [2000, true]]) {
		const p = await make(t, async (api, got) => {
			got.push(await api.ui.ask(QUESTION), await api.ui.ask(QUESTION));
			got.ask = () => void api.ui.ask(QUESTION).catch(() => {});
		});
		await p.go();
		await p.press("No");
		await p.arrive();
		await p.press("No");
		await p.settle();
		p.later(wait);
		p.got.ask();
		await p.arrive();
		assert.equal(!!p.screen(), open, wait + " ms");
		assert.equal(p.isOpen(), open);
	}
});

test("a menu that is gone listens to nothing any more", async t => {
	const p = await make(t, api => api.ui.menu({ items: ["a"] }));
	const heard = new Set(),
		{ document } = p,
		{ addEventListener, removeEventListener } = document;
	document.addEventListener = function (name, run, ...rest) {
		heard.add(run);
		return addEventListener.call(this, name, run, ...rest);
	};
	document.removeEventListener = function (name, run, ...rest) {
		heard.delete(run);
		return removeEventListener.call(this, name, run, ...rest);
	};
	p.window.Element.prototype.getBoundingClientRect = () => ({ top: 0, left: 0, right: 800, bottom: 700, width: 800, height: 700 });
	assert.ok("fyAt" in (await p.go()).dataset, "a card, so that a press beside it counts");
	assert.equal(heard.size, 1);
	await p.press("a");
	assert.equal(heard.size, 0);
});

test("another question after a no is no fault of the plugin", async t => {
	const p = await make(t, async (api, got) => {
		if (await api.ui.ask({ title: "Save the changes?", no: "Do not save" })) return got.push("saved");
		got.push((await api.ui.ask({ title: "Throw them away?" })) ? "thrown away" : "kept");
	});
	for (const [answer, end] of [["Yes", "thrown away"], ["No", "kept"]]) {
		await p.go();
		await p.press("Do not save");
		await p.arrive();
		assert.equal(p.screen()?.getAttribute("aria-label"), "Throw them away?");
		await p.press(answer);
		await p.arrive();
		assert.equal(p.got.pop(), end);
	}
	assert.deepEqual([p.isOpen(), p.said()], [true, ""]);
});

test("after a press it may ask again, and after a yes too", async t => {
	const p = await make(t, async (api, got) => got.push(await api.ui.ask(QUESTION)));
	for (let i = 0; i < 3; i++) {
		assert.ok(await p.go());
		await p.press("No");
	}
	const q = await make(t, async (api, got) => got.push(await api.ui.ask(QUESTION), await api.ui.ask({ title: "Really?" })));
	await q.go();
	await q.press("Yes");
	await q.arrive();
	assert.equal(q.screen().getAttribute("aria-label"), "Really?");
	assert.deepEqual([p.got, p.isOpen()], [[false, false, false], true]);
});

test("a plugin that never stops asking does not hold up the window", async t => {
	let asked = 0;
	const p = await make(t, async api => {
		while (asked < 1000) {
			asked++;
			await api.ui.ask(QUESTION).catch(() => {});
		}
	});
	const screen = await p.go();
	screen.querySelector("[aria-label='Close']").click();
	for (let i = 0; i < 20; i++) await p.settle();
	assert.ok(asked < 5, asked + " times at once");
	asked = 1000;
});

test("on a full page X closes that page too", async t => {
	let e;
	const p = await make(t, () => {});
	p.api.pages.register({ id: "big", title: "Big", mode: "full", render: box => box.append((e = p.api.ui.button({ label: "Here" }))) });
	p.api.pages.open("big");
	await p.settle();
	e.focus();
	const answer = p.api.ui.ask(QUESTION);
	await p.arrive();
	p.screen().querySelector("[aria-label='Close']").click();
	assert.equal(await answer, false);
	assert.equal(e.isConnected, false);
	assert.equal(p.isOpen(), false);
});
