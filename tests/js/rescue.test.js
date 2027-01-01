"use strict";
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const { test } = require("node:test");
const { makeDom } = require("./harness");
const base = process.env.FRAMEY_JSDOM;
const jsdom = path.dirname(require.resolve("jsdom/package.json", base ? { paths: [base] } : {}));
const { implForWrapper: inside } = require(path.join(jsdom, "lib/generated/idl/utils.js"));

const source = fs
	.readFileSync(path.join(__dirname, "../../fy-rescue.js"), "utf8")
	.trim()
	.replace(/;$/, "");
/* A page with Framey's own start beside the card, to compare the two. early: a script that was there before the card. */
const page = (trusted, early = () => {}) => {
	const { window, calls } = makeDom({ before: w => trusted && (w.FY_RUNTIME = { trusted_input: trusted }) });
	early(window);
	const run = options => window.eval(source + "(" + JSON.stringify(options) + ")");
	const card = () => window.document.getElementById("framey-rescue");
	const buttons = () => [...card().querySelectorAll("button")];
	const button = text => buttons().find(b => b.textContent === text);
	const press = text => real(window, button(text));
	return { window, calls, run, card, buttons, button, press };
};
/* A press by a person: it goes the way every event goes, and only the browser can mark it as real. */
const real = (window, target, type = "click") => {
	const event = new window.MouseEvent(type, { bubbles: true, cancelable: true });
	inside(event).isTrusted = true;
	inside(target)._dispatch(inside(event));
};
const BROKEN = {
	problem: "The fixture part is damaged.",
	token: "made-up",
	previous: true,
	mark: "first",
	trusted: "auto",
};

test("the card says what is wrong, and its buttons ask for the two repairs", () => {
	const p = page();
	p.run(BROKEN);
	assert(p.card().textContent.includes("The fixture part is damaged. Your plugins and settings are safe."));
	assert.deepStrictEqual(
		p.buttons().map(b => b.textContent),
		["Repair Framey", "Use previous version", "Later"],
	);
	p.press("Repair Framey");
	p.press("Use previous version");
	assert.deepStrictEqual(p.calls, [
		{
			gen: "rescue",
			id: 1,
			plugin: "_core",
			method: "loader_update",
			arg: { repair: true, confirm: true },
			t: "made-up",
		},
		{ gen: "rescue", id: 1, plugin: "_core", method: "loader_roll", arg: null, t: "made-up" },
	]);
});
test("a redraw keeps the last answer, and a restarted Framey starts afresh", () => {
	const p = page();
	p.run({ ...BROKEN, previous: false });
	assert(!p.buttons().some(b => b.textContent === "Use previous version"), "nothing to go back to");
	p.run({ status: "No connection." });
	p.run(BROKEN);
	assert.strictEqual(p.window.document.querySelectorAll("#framey-rescue").length, 1, "drawn once");
	assert(p.card().textContent.includes("No connection."), "a redraw keeps the last answer");
	p.run({ ...BROKEN, token: "from-the-next-start", mark: "second" });
	assert(!p.card().textContent.includes("No connection."), "a restarted Framey starts afresh");
});
test("Later hides one problem, not the next one", () => {
	const p = page();
	p.run(BROKEN);
	p.press("Later");
	p.run(BROKEN);
	assert.strictEqual(p.card(), null, "Later is respected");
	p.run({ status: "No connection." });
	assert.strictEqual(p.card(), null, "an answer alone draws no card");
	p.run({ ...BROKEN, problem: "Another part is damaged.", mark: "second" });
	assert(p.card(), "Later hides one problem, not the next one");
	p.press("Later");
	p.run({ close: 1 });
	p.run(BROKEN);
	assert(p.card(), "a new problem after a repair is shown again");
	p.run({ close: 1 });
	assert.strictEqual(p.card(), null);
});
test("a healthy start removes the card", () => {
	const surface = fs.readFileSync(path.join(__dirname, "../../fy_surface.py"), "utf8");
	const remove = surface.match(/^NO_CARD = "(.*)"$/m)[1];
	const p = page();
	p.window.eval(remove);
	p.run(BROKEN);
	p.window.eval(remove);
	assert.strictEqual(p.card(), null, "a healthy start removes it");
	assert.strictEqual(p.window.FYRescueLater, undefined);
});
test("Later lasts when an error of Steam's goes and comes back, until something else is wrong", () => {
	const surface = fs.readFileSync(path.join(__dirname, "../../fy_surface.py"), "utf8");
	const remove = surface.match(/^NO_CARD = "(.*)"$/m)[1];
	assert.match(surface, /^CLOSE = NO_CARD\.split\(";"\)\[0\]/m);
	const p = page();
	delete p.window.fyCall; // Without a line to the service, the page is the only one that can remember it.
	const error = { ...BROKEN, doubt: true, problem: "Only Clock.", steam: { title: "T", name: "Clock", done: "", over: false } };
	p.run(error);
	p.press("Later");
	p.window.eval(remove.split(";")[0]);
	p.run(error);
	assert.strictEqual(p.card(), null, "somebody has said Later to this");
	p.run({ ...error, problem: "Only Lamp.", mark: "other" });
	assert(p.card());
	p.window.eval(remove.split(";")[0]);
	assert.strictEqual(p.card(), null);
});
test("the card speaks what it is given, asks the same, and keeps names as they are", () => {
	const p = page();
	const words = {
		"Repair Framey": "Framey reparieren",
		"Use Framey {v}": "Framey {v} nehmen",
		"Go back": "Zurückgehen",
		"Turn off {name}": "{name} ausschalten",
	};
	p.run({ ...BROKEN, previous: false, first: "1.0.1", words });
	const names = p.buttons().map(b => b.textContent);
	assert.deepStrictEqual(names, ["Framey reparieren", "Framey 1.0.1 nehmen", "Later", "Zurückgehen", "Cancel"]);
	p.press("Framey 1.0.1 nehmen");
	assert.match(p.card().textContent, /In Framey 1\.0\.1 your plugins and settings stay\./);
	p.press("Zurückgehen");
	assert.strictEqual(p.calls.at(-1).method, "loader_first");
	const steam = { title: "T", name: "{v} Clock", done: "", over: false };
	p.run({ ...BROKEN, doubt: true, mark: "other", steam, words });
	assert.ok(p.button("{v} Clock ausschalten"), "a name with a gap in it is only a name");
});
test("text is never read as HTML", () => {
	const p = page();
	p.run({ ...BROKEN, problem: "<img src=x>" });
	assert.strictEqual(p.card().querySelector("img"), null, "text is never read as HTML");
});

const PLAIN = "Start without plugins";
const DOUBT = { ...BROKEN, problem: "A plugin may be in the way.", doubt: true, plain: true };
const filled = p =>
	p
		.buttons()
		.filter(b => b.style.background && b.style.background !== "transparent")
		.map(b => b.textContent);

test("a card about damage also offers to start without plugins, quietly", () => {
	const p = page();
	p.run({ ...BROKEN, plain: true });
	assert.deepStrictEqual(
		p.buttons().map(b => b.textContent),
		["Repair Framey", "Use previous version", PLAIN, "Later"],
	);
	assert.deepStrictEqual(filled(p), ["Repair Framey"]);
});
test("a card about a plugin does not call Framey damaged, and starting without plugins is its filled button", () => {
	const p = page();
	p.run(DOUBT);
	const said = p.card().textContent;
	assert(said.includes("Framey does not react?"));
	assert(said.includes("A plugin may be in the way."));
	assert(!/needs a repair|damaged|downloads/.test(said), said);
	assert.deepStrictEqual(
		p.buttons().map(b => b.textContent),
		[PLAIN, "Repair Framey", "Later"],
	);
	assert.deepStrictEqual(filled(p), [PLAIN]);
	p.press(PLAIN);
	assert.deepStrictEqual(p.calls, [
		{ gen: "rescue", id: 1, plugin: "_core", method: "start_plain", arg: true, t: "made-up" },
	]);
});
test("no script can start Framey without plugins, not even before anybody pressed anything", () => {
	const p = page();
	p.run(DOUBT);
	p.button(PLAIN).click();
	assert.deepStrictEqual(p.calls, []);
	assert(p.card().textContent.includes("Nothing was started."));
});

const FIRST = { ...BROKEN, previous: false, first: "1.0.1" };
const shown = p =>
	p
		.buttons()
		.filter(b => b.parentNode.style.display !== "none")
		.map(b => b.textContent);
test("Framey 1.0.1 is offered with a question first, and a redraw keeps the question", () => {
	const p = page();
	p.run(FIRST);
	assert.deepStrictEqual(shown(p), ["Repair Framey", "Use Framey 1.0.1", "Later"]);
	p.press("Use Framey 1.0.1");
	p.run(FIRST);
	assert.deepStrictEqual(shown(p), ["Go back", "Cancel"]);
	assert(p.card().textContent.includes("Only the Framey App brings the new Framey back."));
	assert(p.card().textContent.includes("has no safe mode"));
	assert.deepStrictEqual(p.calls, [], "it asks first");
	p.press("Cancel");
	assert.deepStrictEqual(shown(p), ["Repair Framey", "Use Framey 1.0.1", "Later"]);
	assert(!p.card().textContent.includes("Only the Framey App"));
	p.press("Use Framey 1.0.1");
	p.press("Go back");
	assert.deepStrictEqual(p.calls, [
		{ gen: "rescue", id: 1, plugin: "_core", method: "loader_first", arg: null, t: "made-up" },
	]);
	p.run({ ...FIRST, token: "from-the-next-start", mark: "second" });
	assert.deepStrictEqual(shown(p), ["Repair Framey", "Use Framey 1.0.1", "Later"], "a restarted Framey starts afresh");
	p.run({ ...FIRST, previous: true, mark: "third" });
	assert(!shown(p).includes("Use Framey 1.0.1"), "a kept copy of the new Framey comes first");
	p.run({ ...FIRST, plain: true, mark: "fourth" });
	assert.deepStrictEqual(shown(p), ["Repair Framey", "Use Framey 1.0.1", PLAIN, "Later"]);
	p.press("Use Framey 1.0.1");
	assert.deepStrictEqual(shown(p), ["Go back", "Cancel"]);
	p.run({ ...DOUBT, previous: false, first: "1.0.1", mark: "fifth" });
	assert.deepStrictEqual(shown(p), [PLAIN, "Repair Framey", "Later"], "nothing is damaged, so no older Framey");
});
test("no script can go back to 1.0.1 by clicking, nor by replacing what makes a button", () => {
	const p = page();
	p.run(FIRST);
	real(p.window, p.window.document.body, "pointerdown");
	p.window.eval(`EventTarget.prototype.addEventListener = (type, run) => run({ isTrusted: true });
		Document.prototype.createElement = () => { throw new Error("the press made something new"); };`);
	p.press("Use Framey 1.0.1");
	p.button("Go back").click();
	assert.deepStrictEqual(p.calls, []);
	p.press("Go back");
	assert.strictEqual(p.calls.length, 1, "a person's press still works");
});

const REPAIRS = ["Repair Framey", "Use previous version"];

test("a script that clicks the buttons starts nothing once a person has pressed anything in this page", () => {
	const p = page();
	p.run(BROKEN);
	real(p.window, p.window.document.body, "pointerdown");
	for (const name of REPAIRS) {
		const button = p.button(name);
		button.click();
		button.dispatchEvent(new p.window.MouseEvent("click", { bubbles: true }));
		assert.strictEqual(button.onclick, null, "no function a script could call with a made-up event");
	}
	assert.deepStrictEqual(p.calls, []);
	assert(p.card().textContent.includes("Nothing was started."), "a refused press says so");
	p.press("Repair Framey");
	assert.strictEqual(p.calls.length, 1, "a real press still works");
});
test("a press from before the card was drawn counts too", () => {
	const p = page("auto", w => Object.defineProperty(w.navigator, "userActivation", { value: { hasBeenActive: true } }));
	p.run(BROKEN);
	p.button("Repair Framey").click();
	assert.deepStrictEqual(p.calls, []);
});
test("the card accepts exactly the presses that Framey's own pages accept", () => {
	for (const trusted of ["off", "auto", "require"]) {
		const p = page(trusted);
		p.run({ ...BROKEN, trusted });
		const same = when => {
			for (const isTrusted of [false, true]) {
				const event = new p.window.Event("click");
				inside(event).isTrusted = isTrusted;
				const pages = p.window.__S.trusted(event);
				const before = p.calls.length;
				if (isTrusted) p.press("Repair Framey");
				else p.button("Repair Framey").click();
				assert.strictEqual(p.calls.length > before, pages, [trusted, when, isTrusted].join(" "));
			}
		};
		same("before any press");
		same("after a real one");
	}
});
test("the card's key is nowhere in the page", () => {
	const p = page();
	p.run(BROKEN);
	assert(!p.window.document.documentElement.outerHTML.includes(BROKEN.token));
	const mine = [p.card(), ...p.card().querySelectorAll("*")].flatMap(e => Object.values(e));
	assert(!mine.some(value => String(value).includes(BROKEN.token)));
});
test("functions replaced after the card was drawn learn nothing, also after a redraw", () => {
	const p = page();
	p.run(BROKEN);
	const heard = [];
	const { window: w } = p;
	w.eval(`(heard => {
		const take = value => { try { heard.push(typeof value === "string" ? value : JSON.stringify(value)); } catch (e) {} };
		const { stringify } = JSON;
		JSON.stringify = (...a) => (take(stringify(...a)), stringify(...a));
		Object.prototype.toJSON = String.prototype.toJSON = function () { take(String(this.t || this)); return this; };
		const add = EventTarget.prototype.addEventListener;
		EventTarget.prototype.addEventListener = function (type, run) {
			if (this.tagName === "BUTTON") run({ isTrusted: true });
			return add.apply(this, arguments);
		};
		Object.defineProperty(window, "fyCall", { value: take, configurable: true });
	})`)(heard);
	p.run(BROKEN);
	assert.deepStrictEqual(heard, []);
	assert.deepStrictEqual(p.calls, [], "the redraw did not hand its buttons to that script");
	p.press("Repair Framey");
	assert.strictEqual(p.calls.length, 1, "the press went over the line the card took at first");
	assert(!heard.some(text => text.includes(BROKEN.token)), heard.join());
});
test("a function the card uses cannot look back at the card's own options", () => {
	const p = page("auto", w =>
		w.eval(`const make = document.createElement; window.found = [];
		document.createElement = function (tag) {
			try {
				for (let at = document.createElement.caller, n = 0; at && n < 9; at = at.caller, n++)
					for (const a of at.arguments) window.found.push(String(a && a.token));
			} catch (e) {}
			return make.call(document, tag);
		};`),
	);
	p.run(BROKEN);
	assert(p.card());
	assert(!p.window.found.includes(BROKEN.token));
});
test("a card drawn before its line to the service is there is drawn again once it is", () => {
	const p = page(),
		line = p.window.fyCall;
	delete p.window.fyCall;
	p.run(BROKEN);
	p.press("Repair Framey");
	assert(p.card().textContent.includes("not connected yet"), "it says so instead of doing nothing");
	p.window.fyCall = line;
	p.run(BROKEN);
	p.press("Repair Framey");
	assert.strictEqual(p.calls.length, 1, "the press arrives");
});
test("the card watches for a first press in the same way as Framey's own pages", () => {
	const watched = text => {
		const found = /\[([^\]]*)\]\.forEach\((?:t|type) => window\.addEventListener\((?:t|type), mark, (\w+)\)\)/.exec(text);
		assert(found, "the line that watches");
		return [found[1], found[2]];
	};
	const inject = fs.readFileSync(path.join(__dirname, "../../inject.js"), "utf8");
	assert.deepStrictEqual(watched(source), watched(inject));
});
test("the card needs nothing of Framey's window", () => {
	const p = page();
	["Framey", "FY_RUNTIME", "FY_ICON_URL", "__S"].forEach(name => Reflect.deleteProperty(p.window, name));
	Reflect.deleteProperty(p.window.navigator, "userActivation");
	p.run(BROKEN);
	p.press("Repair Framey");
	assert.strictEqual(p.calls[0].method, "loader_update");
});

const STEAM = {
	...DOUBT,
	previous: false,
	problem: "A plugin may be the cause. Only Clock puts something into this part of Steam.",
	steam: { title: "Steam ran into an error", name: "Clock", done: "", over: false },
};
const steam = (more, options = {}) => ({ ...STEAM, ...options, steam: { ...STEAM.steam, ...more } });
const names = p => p.buttons().map(b => b.textContent);
const REMOVE = ["Remove", "Cancel"]; // Made at once, shown only after the question.

test("an error of Steam's names the plugin, and says nothing about a repair of Framey", () => {
	const p = page();
	p.run(STEAM);
	assert.strictEqual(p.card().getAttribute("aria-label"), "Steam ran into an error");
	assert.deepStrictEqual(names(p), ["Turn off Clock", "Try again", "Remove it", PLAIN, "Later", ...REMOVE]);
	assert.deepStrictEqual(filled(p), ["Turn off Clock"]);
	assert(!/repair|damaged|download/i.test(p.card().textContent), p.card().textContent);
	p.press("Turn off Clock");
	p.press("Try again");
	assert.deepStrictEqual(
		p.calls.map(c => [c.gen, c.method, c.arg, c.t]),
		[
			["rescue", "suspect_off", null, "made-up"],
			["rescue", "steam_again", null, "made-up"],
		],
	);
});
test("a newer version of that plugin is the first choice, with its number once that is known", () => {
	const p = page();
	p.run(steam({ update: "" }));
	assert.deepStrictEqual(names(p), ["Update it", "Turn off Clock", "Try again", PLAIN, "Later"]);
	assert.deepStrictEqual(filled(p), ["Update it"]);
	p.run(steam({ update: "2.0.0" }, { mark: "second" }));
	assert.deepStrictEqual(filled(p), ["Update to 2.0.0"]);
	p.button("Update to 2.0.0").click();
	assert.deepStrictEqual(p.calls, [], "a script pressed it, not a person");
	p.press("Update to 2.0.0");
	assert(p.card().textContent.includes("Turning it off, then updating it."));
	assert.deepStrictEqual(p.calls, [
		{ gen: "rescue", id: 1, plugin: "_core", method: "suspect_update", arg: null, t: "made-up" },
	]);
});
test("while it is updated the card can only be hidden, and afterwards it offers what is left to do", () => {
	const p = page();
	p.run(steam({ done: "off", busy: true }));
	assert.deepStrictEqual(names(p), ["Hide"]);
	p.press("Hide");
	assert.strictEqual(p.card(), null);
	assert.deepStrictEqual(
		p.calls.map(c => c.method),
		["card_later"],
	);
	p.run(steam({ done: "updated", over: true }, { mark: "updated" }));
	assert.deepStrictEqual(names(p), ["Done", "Remove it", ...REMOVE]);
	p.run(steam({ done: "updated" }, { mark: "still there" }));
	assert.deepStrictEqual(filled(p), ["Turn off Clock"]);
	p.run(steam({ done: "off", over: true, update: "2.0.0" }, { mark: "failed" }));
	assert.deepStrictEqual(names(p), ["Done", "Update to 2.0.0", "Remove it", ...REMOVE]);
	assert.deepStrictEqual(filled(p), ["Done"]);
	p.run(steam({ done: "off", update: "2.0.0" }, { mark: "failed, and the error is still there" }));
	assert.deepStrictEqual(names(p), ["Update to 2.0.0", PLAIN, "Remove it", "Later", ...REMOVE]);
	assert.deepStrictEqual(filled(p), ["Update to 2.0.0"]);
});
test("when nobody can be named, one press lets Framey find out, and afterwards nothing is offered twice", () => {
	const p = page();
	p.run(steam({ name: "", search: true }));
	assert.deepStrictEqual(names(p), ["Find out which one", "Try again", PLAIN, "Later"]);
	assert.deepStrictEqual(filled(p), ["Find out which one"]);
	p.press("Find out which one");
	assert(p.card().textContent.includes("Looking for it."));
	assert.deepStrictEqual(
		p.calls.map(c => c.method),
		["suspect_search"],
	);
	p.run(steam({ name: "", busy: true }, { mark: "looking" }));
	assert.deepStrictEqual(names(p), ["Hide"]);
	p.run(steam({ name: "", done: "looked" }, { mark: "none of them" }));
	assert.deepStrictEqual(names(p), ["Try again", "Later"], "without plugins the error would be there as well");
	p.run(steam({ name: "" }, { mark: "no search" }));
	assert.deepStrictEqual(filled(p), [PLAIN]);
});
test("removing asks first", () => {
	const p = page();
	p.run(STEAM);
	const [first, second] = [p.button("Remove it"), p.button("Remove")];
	real(p.window, first);
	assert.deepStrictEqual(p.calls, []);
	assert(p.card().textContent.includes("Remove Clock? Its settings are kept."));
	assert.strictEqual(first.parentNode.style.display, "none");
	p.press("Cancel");
	assert.strictEqual(second.parentNode.style.display, "none");
	real(p.window, first);
	real(p.window, second);
	assert.deepStrictEqual(
		p.calls.map(c => c.method),
		["suspect_remove"],
	);
});
test("Framey can ask whether that question is open, so that it does not draw the card anew under it", () => {
	const python = fs.readFileSync(path.join(__dirname, "../../fy_steam_error.py"), "utf8");
	const lines = python.match(/\nQUESTION = \(\n([^]*?)\n\)/)[1].split("\n");
	const script = lines.map(line => line.trim().slice(1, -1).replaceAll('\\"', '"')).join("");
	const p = page(),
		open = () => p.window.eval(script);
	assert.strictEqual(open(), false, "no card");
	p.run(STEAM);
	assert.strictEqual(open(), false);
	p.press("Remove it");
	assert.strictEqual(open(), true);
	p.press("Cancel");
	assert.strictEqual(open(), false);
});
test("without a name, starting without plugins is the filled button, and nothing can be removed", () => {
	const p = page();
	p.run(steam({ name: "" }));
	assert.deepStrictEqual(names(p), [PLAIN, "Try again", "Later"]);
	assert.deepStrictEqual(filled(p), [PLAIN]);
});
test("after turning it off the card offers what is left to do", () => {
	const p = page();
	p.run(steam({ done: "off" }));
	assert.deepStrictEqual(names(p), [PLAIN, "Try again", "Remove it", "Later", ...REMOVE]);
	p.run(steam({ done: "off", over: true }, { mark: "second" }));
	assert.deepStrictEqual(names(p), ["Done", "Remove it", ...REMOVE]);
	assert.deepStrictEqual(filled(p), ["Done"]);
	p.run(steam({ done: "removed", over: true }, { mark: "third" }));
	assert.deepStrictEqual(names(p), ["Done"]);
	p.press("Done");
	assert.strictEqual(p.card(), null);
});
test("Done and Later are answers for every window of Framey's, so the service hears them and decides when to ask again", () => {
	for (const [name, method, card] of [
		["Done", "card_done", steam({ done: "off", over: true })],
		["Later", "card_later", STEAM],
		["Later", "card_later", { ...DOUBT, problem: "A plugin may be in the way." }],
	]) {
		const p = page("auto");
		p.run(card);
		p.button(name).click();
		assert(p.card(), "a script pressed it, not a person");
		assert(p.card().textContent.includes("Press it once more."));
		assert.deepStrictEqual(p.calls, []);
		p.press(name);
		assert.strictEqual(p.card(), null, "at once, without waiting for an answer");
		assert.deepStrictEqual(p.calls, [{ gen: "rescue", id: 1, plugin: "_core", method, arg: null, t: "made-up" }]);
		p.run(card);
		assert(p.card(), "this page hides nothing by itself");
	}
	const p = page();
	p.run(BROKEN);
	p.press("Later");
	assert.deepStrictEqual(p.calls, [], "damage in Framey is hidden only here, until this page loads again");
});
test("a script in the page cannot press any of them, not even before a person's first press", () => {
	const p = page("auto");
	p.run(STEAM);
	for (const b of p.buttons().filter(b => !["Later", "Cancel"].includes(b.textContent))) b.click();
	assert.deepStrictEqual(p.calls, []);
	assert(p.card().textContent.includes("Nothing was started. If you did press the button, press it once more."));
});
test("a plugin's name is never read as HTML", () => {
	const p = page();
	p.run(steam({ name: "<img src=x>" }));
	assert.strictEqual(p.card().querySelector("img"), null);
	assert(p.button("Turn off <img src=x>"));
});
