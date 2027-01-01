"use strict";
/* fy-move.js by itself: where an arrow leads, what keeps its arrows, and what a press may do. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { makeDom } = require("./harness");

/* Nothing is laid out here, so data-at="left,top,width,height" says where a control is. */
const boot = (t, { trusted = "require", navigation = "launcher" } = {}) => {
	const env = makeDom({
		loadFiles: ["fy-api.js", "fy-ui.js"],
		fakeTimers: true,
		before(w) {
			w.FY_RUNTIME = { panel_navigation: navigation, panel_layout: "window", trusted_input: trusted };
			const at = e => (e.dataset?.at || "").split(",").map(Number);
			w.Element.prototype.getBoundingClientRect = function () {
				const [left = 0, top = 0, width = 0, height = 0] = at(this);
				return { left, top, width, height, right: left + width, bottom: top + height };
			};
			w.Element.prototype.getClientRects = function () {
				return this.dataset?.at || this.getAttribute("aria-modal") ? [1] : [];
			};
		},
	});
	t.after(() => env.window.close());
	const { window: w, document: d } = env,
		core = w.__S.K;
	const add = (kind, text, where, more = {}) => {
		const e = d.createElement(kind);
		if (kind === "button") e.textContent = text;
		e.setAttribute("aria-label", text);
		e.dataset.at = where;
		Object.assign(e, more);
		d.body.append(e);
		return e;
	};
	const key = (name, more = {}) => {
		const ev = new w.KeyboardEvent("keydown", { key: name, bubbles: true, cancelable: true, ...more });
		d.activeElement.dispatchEvent(ev);
		return ev;
	};
	const now = () => d.activeElement.getAttribute("aria-label");
	w.Framey._panel(true);
	return { ...env, w, d, core, move: core.move, add, key, now };
};
const grid = e => {
	e.add("button", "one", "0,0,100,64").focus();
	e.add("button", "two", "120,0,100,64");
	e.add("button", "three", "0,80,100,64");
	e.add("button", "far", "400,200,100,64");
};

test("an arrow goes to the nearest control that way, and stays where there is none", t => {
	const e = boot(t);
	grid(e);
	for (const [arrow, name] of [
		["ArrowRight", "two"],
		["ArrowRight", "two"],
		["ArrowDown", "three"],
		["ArrowUp", "one"],
		["ArrowLeft", "one"],
		["ArrowDown", "three"],
		["ArrowDown", "far"],
	]) {
		e.key(arrow);
		assert.equal(e.now(), name, arrow);
	}
	assert.equal(e.key("ArrowRight", { shiftKey: true }).defaultPrevented, false);
});

test("what is off, hidden or under a question is left out", t => {
	const e = boot(t);
	grid(e);
	e.d.querySelector("[aria-label=two]").setAttribute("aria-disabled", "true");
	e.key("ArrowRight");
	assert.equal(e.now(), "one");
	const question = e.d.createElement("div");
	question.setAttribute("aria-modal", "true");
	const yes = e.add("button", "yes", "0,300,100,64"),
		no = e.add("button", "no", "120,300,100,64");
	question.append(yes, no);
	e.d.body.append(question);
	yes.focus();
	e.key("ArrowUp");
	assert.equal(e.now(), "yes", "the page beneath is out of reach");
	e.key("ArrowRight");
	assert.equal(e.now(), "no");
});

test("a slider, a choice and a text keep their arrows, with a clear way out", t => {
	const e = boot(t);
	e.add("button", "above", "0,0,300,64");
	const range = e.add("input", "range", "0,80,300,64", { type: "range" }),
		text = e.add("input", "text", "0,160,300,64", { type: "text", value: "abc" }),
		choice = e.add("select", "choice", "0,240,300,64"),
		area = e.add("textarea", "area", "0,320,300,64", { value: "two\nlines" });
	e.add("button", "beside", "320,160,100,64");
	e.add("button", "below", "0,400,300,64");
	const keeps = (x, k) => (x.focus(), e.move.keeps(x, k));
	for (const x of [range, choice]) {
		assert.ok(keeps(x, "ArrowLeft") && keeps(x, "ArrowRight"));
		assert.ok(!keeps(x, "ArrowUp") && !keeps(x, "ArrowDown"));
	}
	text.focus();
	text.setSelectionRange(1, 1);
	assert.equal(e.key("ArrowRight").defaultPrevented, false);
	assert.equal(e.now(), "text", "the cursor moves inside the word");
	text.setSelectionRange(3, 3);
	e.key("ArrowRight");
	assert.equal(e.now(), "beside", "at the edge the ring goes on");
	area.focus();
	area.setSelectionRange(4, 4);
	e.key("ArrowDown");
	assert.equal(e.now(), "area");
	area.setSelectionRange(9, 9);
	e.key("ArrowDown");
	assert.equal(e.now(), "below");
});

test("on a plugin's page up and down stay with a number, a slider and a choice; on Framey's own they lead on", t => {
	const e = boot(t);
	const fields = [
			e.add("input", "number", "0,80,300,64", { type: "number", value: "5" }),
			e.add("input", "time", "0,160,300,64", { type: "time" }),
			e.add("input", "range", "0,240,300,64", { type: "range" }),
			e.add("select", "choice", "0,320,300,64"),
		],
		slider = e.add("div", "its own slider", "0,400,300,64", { tabIndex: 0 });
	slider.setAttribute("role", "slider");
	fields.push(slider);
	const text = e.add("input", "text", "0,480,300,64", { type: "text" });
	const up = () => fields.map(x => e.move.keeps(x, "ArrowUp"));
	const none = fields.map(() => false),
		all = fields.map(() => true);
	assert.deepEqual(up(), none);
	e.core.guestShown = "mine";
	assert.deepEqual(up(), all);
	assert.equal(e.move.keeps(text, "ArrowUp"), false);
	slider.className = "fy-c fy-sl";
	assert.equal(e.move.keeps(slider, "ArrowUp"), false, "Framey's own slider never used up and down");
	e.core.guestShown = "fan";
	assert.deepEqual(up(), none, "Fan Control is Framey's own: walking past changes no speed");
});

test("a text that is only there to be read is read to its end, and then lets go", t => {
	const e = boot(t);
	e.add("button", "above", "0,0,300,64");
	const report = e.add("textarea", "report", "0,80,300,64", { value: "many lines", readOnly: true });
	e.add("button", "below", "0,160,300,64");
	let at = 0;
	Object.defineProperties(report, {
		clientHeight: { value: 60 },
		scrollHeight: { value: 100 },
		scrollTop: { get: () => at, set: x => (at = Math.max(0, Math.min(40, x))) },
	});
	report.focus();
	report.setSelectionRange(4, 4);
	const way = [];
	for (const arrow of ["ArrowDown", "ArrowDown", "ArrowDown"]) {
		e.key(arrow);
		way.push(e.now() + " " + at);
	}
	assert.deepEqual(way, ["report 36", "report 40", "below 40"]);
	report.focus();
	at = 0;
	e.key("ArrowUp");
	assert.equal(e.now(), "above");
});

test("whoever uses an arrow itself is left alone, wherever it listens", t => {
	const e = boot(t);
	grid(e);
	const mine = ev => ev.preventDefault();
	e.w.addEventListener("keydown", mine);
	e.key("ArrowRight");
	assert.equal(e.now(), "one", "a listener on the window, joined after Framey's");
	e.w.removeEventListener("keydown", mine);
	e.key("ArrowRight");
	assert.equal(e.now(), "two");
	const game = e.add("canvas", "game", "120,80,100,64", { tabIndex: 0 });
	game.focus();
	assert.equal(e.key("ArrowUp").defaultPrevented, false);
	assert.equal(e.now(), "game");
});

test("on a plugin's page, whoever only reads which arrow it is keeps it; Framey's own controls do not count", t => {
	const e = boot(t);
	grid(e);
	e.core.guestShown = "mine";
	const own = e.w.Framey.button("Own", "", () => {});
	own.setAttribute("aria-label", "own");
	own.dataset.at = "240,0,100,64";
	e.d.body.append(own);
	for (const what of ["key", "code", "keyCode", "which"]) {
		const heard = [],
			read = ev => void heard.push(ev[what]);
		e.d.querySelector("[aria-label=one]").focus();
		e.d.addEventListener("keydown", read);
		e.key("ArrowRight", { code: "ArrowRight", keyCode: 39 });
		assert.equal(e.now(), "one", what);
		assert.equal(heard.length, 1);
		e.d.removeEventListener("keydown", read);
	}
	e.key("ArrowRight");
	assert.equal(e.now(), "two");
	e.key("ArrowRight");
	assert.equal(e.now(), "own");
	e.key("ArrowLeft");
	assert.equal(e.now(), "two", "a button of Framey's hears every key, and the ring goes on from it");
	e.d.addEventListener("keydown", ev => ev.key);
	e.core.guestShown = "";
	e.key("ArrowLeft");
	assert.equal(e.now(), "one", "on Framey's own pages only preventDefault counts");
});

test("a press or a step back of Steam's waits for its key; if none comes it counts by itself", t => {
	const e = boot(t);
	let clicked = 0;
	e.add("button", "one", "0,0,100,64").focus();
	e.d.activeElement.addEventListener("click", () => clicked++);
	const steam = button =>
		e.d.activeElement.dispatchEvent(
			new e.w.CustomEvent("vgp_onbuttondown", { bubbles: true, cancelable: true, detail: { button } }),
		);
	steam(1);
	assert.equal(clicked, 0);
	e.clock.tick(200);
	assert.equal(clicked, 1);
	steam(1);
	assert.equal(clicked, 2, "from now on it is known that they come alone");
});

test("a closed window listens to nothing and asks for nothing", t => {
	const e = boot(t);
	grid(e);
	e.w.Framey._panel(false);
	assert.equal(e.key("ArrowRight").defaultPrevented, false);
	assert.equal(e.now(), "one");
	assert.equal(e.sent("asset").length, 0);
	e.w.Framey._panel(true);
	e.key("ArrowRight");
	assert.equal(e.now(), "two");
	assert.equal(e.sent("asset").filter(c => c.arg.name === "stick").length, 1);
	e.key("ArrowLeft");
	assert.equal(e.sent("asset").length, 1, "asked for once");
});

test("in Steam's own page only what is Framey's moves", t => {
	const e = boot(t, { navigation: "legacy" });
	grid(e);
	assert.equal(e.key("ArrowRight").defaultPrevented, false);
	assert.equal(e.now(), "one");
	e.d.querySelectorAll("[data-at]").forEach(x => (x.dataset.fy = "core"));
	e.key("ArrowRight");
	assert.equal(e.now(), "two");
});

test("the page turns at the edge, not while a key is held, and only by Framey's own buttons", t => {
	const e = boot(t);
	let page = 0;
	const draw = () => {
		e.d.querySelectorAll("[data-at]").forEach(x => x.remove());
		e.add("button", "Leave it", "0,0,64,64");
		for (let i = 0; i < 2; i++) e.add("button", `row ${page}.${i}`, `0,${80 * i + 80},300,64`);
		e.add("button", "Remove " + page, "0,240,300,64", { className: "fyh-stop" });
		const [before, after] = [
			["Previous page", -1, "0,320,64,64"],
			["Next page", 1, "80,320,64,64"],
		].map(([name, by, at]) => {
			const b = e.w.Framey.button("", "", () => turn(by));
			b.setAttribute("aria-label", name);
			b.dataset.at = at;
			b.hidden = page + by < 0 || page + by > 2;
			e.d.body.append(b);
			return b;
		});
		e.move.pager(before, after, turn);
	};
	const turn = by => ((page += by), draw());
	draw();
	/* A script's arrow may turn a page, but nothing it causes may look like a person's press to anybody. */
	const pressed = [];
	["click", "pointerdown"].forEach(type => e.w.addEventListener(type, ev => pressed.push(ev.type), true));
	t.after(() => assert.deepEqual(pressed, []));
	e.d.querySelector("[aria-label='row 0.1']").focus();
	e.key("ArrowRight", { repeat: true });
	assert.equal(e.now(), "row 0.1");
	e.key("ArrowRight");
	assert.equal(e.now(), "row 1.1", "the same height on the next page");
	e.key("ArrowLeft");
	assert.equal(e.now(), "row 0.1");
	e.key("ArrowLeft");
	assert.equal(e.now(), "row 0.1", "there is no page before the first");
	e.d.querySelector("[aria-label='Next page']").focus();
	e.key("ArrowDown");
	assert.equal(e.now(), "row 1.0", "down from the last line begins the next page");
	e.d.querySelector("[aria-label='Leave it']").focus();
	e.key("ArrowUp");
	assert.equal(e.now(), "row 0.1", "up from the first line ends on the page before, and not on the red button");
	e.key("PageDown");
	assert.equal(page, 1);
});

test("Steam's own button events move the ring, but press only what a script may press", t => {
	const e = boot(t);
	grid(e);
	let ran = 0;
	const go = e.w.Framey.button("Go", "", () => ran++);
	go.setAttribute("aria-label", "Go");
	go.dataset.at = "240,0,100,64";
	e.d.body.append(go);
	const steam = button => {
		const ev = new e.w.CustomEvent("vgp_onbuttondown", { bubbles: true, cancelable: true, detail: { button } });
		e.d.activeElement.dispatchEvent(ev);
		return ev.defaultPrevented;
	};
	assert.equal(steam(99), false, "an unknown button changes nothing");
	assert.equal(steam(12), true);
	assert.equal(e.now(), "two");
	let clicked = 0;
	e.d.activeElement.addEventListener("click", () => clicked++);
	steam(1);
	assert.equal(clicked, 1);
	go.focus();
	steam(1);
	assert.equal(ran, 0, "any script could send this event");
});

test("a button that only a Decky plugin's page knows goes through that page's door, once", t => {
	const e = boot(t);
	grid(e);
	const heard = [];
	const steam = (button, is_repeat = false) => {
		const ev = new e.w.CustomEvent("vgp_onbuttondown", { bubbles: true, cancelable: true, detail: { button, is_repeat } });
		e.d.activeElement.dispatchEvent(ev);
		return ev.defaultPrevented;
	};
	assert.equal(steam(3), false, "no such page, nothing happens");
	Object.defineProperty(e.d, "frameyButtons", { value: { press: (...how) => (heard.push(how), how[0] === 3) } });
	assert.equal(steam(3), true);
	assert.equal(steam(3, true), true);
	assert.equal(steam(14), false, "the page had no use for it");
	steam(12);
	assert.deepEqual(heard, [
		[3, false],
		[3, true],
		[14, false],
	]);
	assert.equal(e.now(), "two", "the directions go on as they did");
	e.w.Framey._panel(false);
	steam(3);
	assert.equal(heard.length, 3, "a closed window hears nothing");
});
