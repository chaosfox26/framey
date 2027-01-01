"use strict";
// Changes to Steam's functions, for several plugins at once: each goes alone, in any order, and leaves nothing.
const test = require("node:test"),
	assert = require("node:assert/strict"),
	fs = require("node:fs"),
	path = require("node:path");
const folder = path.resolve(__dirname, "../../inside_steam");
const load = new Function(
	'"use strict";\n' + ["find-parts", "mistakes", "careful", "patch-list", "change-part", "page-entry", "own-pages", "page-changes"].map(name => fs.readFileSync(path.join(folder, name + ".js"), "utf8")).join("\n") +
		"\nreturn { frameyFindParts, createFrameyMistakes, createFrameyPatchList, createFrameyPageChanges };",
);
const { frameyFindParts, createFrameyMistakes, createFrameyPatchList, createFrameyPageChanges } = load();

function made() {
	const failures = [];
	/* No screen here: the parts of a page are tested in a real browser, in tests/test_decky_rooms_pages.py. */
	const React = { Component: class {}, createElement: (type, props) => ({ type, props }), createContext: () => ({}) };
	return { failures, list: createFrameyPatchList({ React, mistakes: createFrameyMistakes({ React }), failed: (id, error) => failures.push(id + ": " + error.message) }) };
}
const steam = () => ({ name: "Steam", say(word) { return [this.name, word]; } });

test("three plugins on one function go in every order, and the last gives Steam its own back", () => {
	for (const order of ["abc", "acb", "bac", "bca", "cab", "cba"]) {
		const { list } = made(),
			it = steam(),
			own = it.say;
		for (const id of "abc") list.of(id).after(it, "say", (args, out) => [...out, id]);
		assert.deepEqual(it.say("x"), ["Steam", "x", "a", "b", "c"]);
		let left = "abc";
		for (const id of order) {
			list.off(id);
			left = left.replace(id, "");
			assert.deepEqual(it.say("x"), ["Steam", "x", ...left], order + " without " + id);
		}
		assert.equal(it.say, own);
	}
});

test("a function that an object only inherits is gone from it again", () => {
	class Thing { say() { return "own"; } }
	const { list } = made(), it = new Thing();
	list.of("a").after(it, "say", () => "changed");
	assert.equal(it.say(), "changed");
	list.off("a");
	assert.equal(it.say(), "own");
	assert.equal(Object.hasOwn(it, "say"), false);
});

test("before, after and replace do what plugins know from Decky", () => {
	const { list } = made(), it = steam(), a = list.of("a");
	a.before(it, "say", args => { args[0] += "!"; });
	assert.deepEqual(it.say("x"), ["Steam", "x!"]);
	const after = a.after(it, "say", function (args, out) { assert.equal(this, it); out.push(1); });
	assert.deepEqual(it.say("x"), ["Steam", "x!", 1], "an answer of nothing keeps Steam's");
	after.unpatch();
	assert.equal(after.hasUnpatched, true);
	const replace = a.replace(it, "say", args => (args[0] === "mine" ? "replaced" : a.callOriginal));
	assert.equal(it.say("mine"), "replaced");
	assert.deepEqual(it.say("x"), ["Steam", "x!"]);
	replace.unpatch();
	const nothing = a.replace(it, "say", () => undefined);
	assert.equal(it.say("x"), undefined, "nothing is an answer too");
	nothing.unpatch();
	a.after(it, "say", () => "once", { singleShot: true });
	assert.equal(it.say("x"), "once");
	assert.deepEqual(it.say("x"), ["Steam", "x!"]);
});

test("one that fails is left out, and the others and Steam go on", () => {
	for (const kind of ["before", "after", "replace"]) {
		const { list, failures } = made(), it = steam();
		list.of("a").after(it, "say", (args, out) => [...out, "a"]);
		list.of("bad")[kind](it, "say", () => { throw new Error("made up"); });
		list.of("c").after(it, "say", (args, out) => [...out, "c"]);
		assert.deepEqual(it.say("x"), ["Steam", "x", "a", "c"]);
		assert.deepEqual(failures, ["bad: made up"]);
	}
	const { list, failures } = made(), it = { say() { throw new Error("Steam's own"); } };
	list.of("a").after(it, "say", () => "never");
	assert.throws(() => it.say(), /Steam's own/);
	assert.deepEqual(failures, [], "an error of Steam's is nobody else's");
});

test("a plugin that goes while its function runs", () => {
	const { list } = made(), it = steam();
	list.of("a").after(it, "say", (args, out) => { list.off("b"); return [...out, "a"]; });
	list.of("b").after(it, "say", (args, out) => [...out, "b"]);
	assert.deepEqual(it.say("x"), ["Steam", "x", "a"]);
	assert.deepEqual(it.say("x"), ["Steam", "x", "a"]);
});

test("what cannot be changed is said, and harms nothing", () => {
	const { list, failures } = made(), a = list.of("a");
	const frozen = Object.freeze(steam());
	for (const [it, name] of [[frozen, "say"], [{ n: 5 }, "n"], [{}, "nothing"], [null, "say"], [undefined, "say"]]) {
		const patch = a.after(it, name, () => "changed");
		assert.equal(patch.hasUnpatched, true);
		patch.unpatch();
	}
	assert.deepEqual(frozen.say("x"), ["Steam", "x"]);
	assert.deepEqual(failures, []);
	list.off("a");
	const it = steam();
	assert.equal(a.after(it, "say", () => "late").hasUnpatched, true, "a plugin that is off changes nothing any more");
	assert.deepEqual(it.say("x"), ["Steam", "x"]);
});

test("somebody else's change on top of ours stays when ours goes", () => {
	const { list } = made(), it = steam();
	list.of("a").after(it, "say", (args, out) => [...out, "a"]);
	const ours = it.say;
	it.say = function (...args) { return [...ours.apply(this, args), "other"]; };
	assert.deepEqual(it.say("x"), ["Steam", "x", "a", "other"]);
	list.off("a");
	assert.deepEqual(it.say("x"), ["Steam", "x", "other"]);
});

test("a thousand drawings do not pile up", () => {
	const { list } = made(), a = list.of("a"), it = steam();
	let calls = 0;
	for (let n = 0; n < 1000; n++) list.run("a", "page", () => void a.after(it, "say", () => void calls++));
	it.say("x");
	assert.equal(calls, 1, "the newest one only");
	assert.ok(list.count("a")[0] <= 256, "the list is swept: " + list.count("a"));
	list.off("a");
	assert.deepEqual(list.count("a"), [0, 0]);
});

test("two changes in one drawing are both kept", () => {
	const { list } = made(), a = list.of("a"), it = steam();
	for (let n = 0; n < 3; n++)
		list.run("a", "page", () => {
			a.after(it, "say", (args, out) => [...out, 1]);
			a.after(it, "say", (args, out) => [...out, 2]);
		});
	assert.deepEqual(it.say("x"), ["Steam", "x", 1, 2]);
});

test("a remembering part of Steam's own gets its inside back", () => {
	const { list } = made(), inside = () => "own", memo = { $$typeof: Symbol.for("react.memo"), type: inside, compare: null };
	list.of("a").after(memo, "type", () => "changed");
	list.of("b").after(memo, "type", (args, out) => out + " twice");
	/* What the part of Framey's that stands around it would draw. */
	const seen = (without = []) => {
		const { props } = memo.type({});
		return props.inside({ ...props, without: new Set(without) });
	};
	assert.equal(seen(), "changed twice");
	assert.equal(seen(["a"]), "own twice", "a plugin whose mistake broke this piece is left out");
	list.off("a");
	assert.equal(seen(), "own twice");
	list.off("b");
	assert.equal(memo.type, inside);
});

test("searching ends, also in a circle, and finds from the outside inwards", () => {
	const leaf = { props: { mark: 2 } }, tree = { props: { children: [null, "text", { props: { mark: 1, children: leaf } }] } };
	tree.props.self = tree;
	leaf.props.children = tree;
	assert.equal(frameyFindParts.inDrawing(tree, x => x?.props?.mark).props.mark, 1);
	assert.equal(frameyFindParts.inDrawing(tree, x => x?.props?.mark === 2), leaf);
	assert.equal(frameyFindParts.inDrawing(tree, x => x?.nothing), undefined);
	assert.equal(frameyFindParts.inTree({ a: { b: { mark: 3 } } }, x => x.mark, { walkable: ["a"] }), undefined);
	assert.equal(frameyFindParts.inTree({ a: { b: { mark: 3 } } }, x => x.mark).mark, 3);
	assert.equal(frameyFindParts.inTree(undefined, () => true), undefined);
});

test("Steam's list of pages has its own entry again when it is looked for anew, and at the end", async () => {
	const PAGE = "/library/app/:appid", el = (type, props) => ({ $$typeof: 1, type, props, key: null });
	const React = { Component: class {}, isValidElement: x => x?.$$typeof === 1, createElement: el, createContext: () => ({}),
		cloneElement: (it, props) => ({ ...it, props: { ...it.props, ...props } }) };
	const own = el("Route", { path: PAGE, children: el("Game", { renderFunc: () => "Steam's page" }) }), list = [el("Route", { path: "/home" }), own];
	let turned = null, later = null, asked = 0;
	const window = { setTimeout: fn => ((later = fn), 1), clearTimeout() {} };
	const layout = { whenLoaded: async () => ({ answer: "found", value: list }), makerOf: () => ({ type: () => null }), besides: it => [it], now: () => ({ value: null }),
		onTurn: fn => ((turned = fn), () => (turned = null)), isAt: path => path === PAGE, forget() {} };
	const patches = createFrameyPatchList({ React, mistakes: createFrameyMistakes({ React }), failed() {} });
	const pages = createFrameyPageChanges({ window, React, layout, patches, failed() {}, noted() {} });
	const rest = () => new Promise(end => setTimeout(end));
	pages.add("a", PAGE, props => props);
	await rest();
	assert.notEqual(list[1], own);
	const entry = list[1], page = () => entry.props.children.props.renderFunc().props.shown;
	turned();
	later(); // Nothing was drawn through ours in time.
	assert.equal(list[1], own, "nobody listens for Steam's list now, so it is Steam's");
	let again = 0; // The page is drawn after all, while the list is still being looked for.
	page().add(() => again++);
	await rest();
	assert.notEqual(list[1], own);
	assert.equal(again, 1, "a page that was drawn without the plugins meanwhile is drawn again");
	pages.add("b", PAGE, props => { asked++; return props; });
	assert.equal(asked, 1, "one that comes later is asked too");
	pages.off("b")();
	pages.off("a")();
	assert.equal(list[1], own);
	pages.add("a", PAGE, props => props);
	await rest();
	assert.notEqual(list[1], own);
	pages.dispose();
	assert.equal(list[1], own);
});

test("an answer of null hides a part, and the text of a changed function stays Steam's", () => {
	const { list } = made(), it = steam(), text = it.say.toString(), a = list.of("a");
	a.after(it, "say", () => null);
	assert.equal(it.say("x"), null);
	assert.equal(it.say.toString(), text);
});

test("a plugin that calls the function it kept from before its change gets what was there then", () => {
	const { list } = made(),
		bare = { say(word) { return ["Steam", word]; } }, own = bare.say;
	list.of("a").after(bare, "say", (args, out) => [...out, "a"]);
	const was = bare.say;
	list.of("b").replace(bare, "say", args => ["b", ...was(args[0] + "!")]);
	assert.deepEqual(bare.say("x"), ["b", "Steam", "x!", "a"]);
	list.off("a");
	assert.deepEqual(bare.say("x"), ["b", "Steam", "x!"]);
	list.off("b");
	assert.equal(bare.say, own);
});

test("a change that asks another object of the same kind gets that one's whole answer", () => {
	class Thing { constructor(name) { this.name = name; } say() { return this.name; } }
	const { list } = made(), other = new Thing("other"), one = new Thing("one");
	list.of("a").after(Thing.prototype, "say", function (args, out) { return this === one ? out + "+" + other.say() : out + "!"; });
	assert.equal(one.say(), "one+other!");
});

/* Steam's lists of pages, with plugin "a" on. `draw` hands a list to Steam's part that draws one of its entries. */
async function listed() {
	const PAGE = "/library/app/:appid", el = (type, props) => ({ $$typeof: 1, type, props, key: null }), own = () => "Steam's page";
	const React = { Component: class {}, isValidElement: x => x?.$$typeof === 1, createElement: el, createContext: () => ({}),
		cloneElement: (it, props) => ({ ...it, props: { ...it.props, ...props } }) };
	const fresh = () => [el("Route", { path: "/home" }), el("Route", { path: PAGE, children: el("Game", { renderFunc: own }) })];
	let now = fresh();
	const part = { type: () => el("Switch", { children: now }) };
	const layout = { whenLoaded: async () => ({ answer: "found", value: now }), makerOf: () => part, besides: list => [list], now: () => ({ value: null }), onTurn: () => () => {}, isAt: () => true, forget() {} };
	const pages = createFrameyPageChanges({ window: { setTimeout: () => 1, clearTimeout() {} }, React, layout,
		patches: createFrameyPatchList({ React, mistakes: createFrameyMistakes({ React }), failed() {} }), failed() {}, noted() {} });
	pages.add("a", PAGE, props => props);
	await new Promise(end => setTimeout(end));
	return { pages, fresh, steams: list => list[1].props.children.props.renderFunc === own, draw: list => ((now = list), part.type({}), list) };
}

test("two lists that Steam keeps and draws in turn are remembered once each", async t => {
	const Real = WeakRef;
	let remembered = 0;
	t.after(() => (globalThis.WeakRef = Real));
	globalThis.WeakRef = class extends Real { constructor(it) { super(it); remembered++; } };
	const { pages, fresh, steams, draw } = await listed(), one = fresh(), two = fresh();
	remembered = 0;
	const drawn = times => { for (let n = 0; n < times; n++) for (const list of [one, two]) assert.equal(steams(draw(list)), false); };
	drawn(1);
	assert.equal(remembered, 4, "each list once for the changed pages, and once for a plugin's own pages");
	drawn(200);
	assert.equal(remembered, 4);
	pages.off("a");
	assert.deepEqual([one, two].map(steams), [true, true]);
});

test("a copy of Steam's list with our entry in it gets Steam's own back too", async () => {
	const { pages, fresh, steams, draw } = await listed(), list = draw(fresh()), copy = draw([...list]);
	assert.deepEqual([list, copy].map(steams), [false, false]);
	pages.off("a");
	assert.deepEqual([list, copy].map(steams), [true, true]);
});

/* What never stops is ended by the browser, and then no `finally` runs. Node ends a script of its own in the same way. */
const vm = require("node:vm");
const cut = work => assert.throws(() => vm.runInContext("work()", vm.createContext({ work }), { timeout: 50 }), { code: "ERR_SCRIPT_EXECUTION_TIMEOUT" });
const stuck = () => { for (;;); };

test("after one that never stopped, the changes of the others go on, below it and above it", () => {
	for (const where of ["change", "page"]) {
		const { list, failures } = made(), it = { say: word => ["Steam", word] }, own = it.say;
		let stop = false;
		list.of("b").after(it, "say", (args, out) => [...out, "b"]);
		list.of("a").after(it, "say", (args, out) => { if (stop) stuck(); return [...out, "a"]; });
		const kept = it.say;
		list.of("c").replace(it, "say", args => [...kept(...args), "c"]);
		assert.deepEqual(it.say("x"), ["Steam", "x", "b", "a", "c"]);
		stop = true;
		cut(() => (where === "change" ? it.say("x") : list.run("a", "page", stuck)));
		list.off("a");
		for (let n = 0; n < 3; n++) assert.deepEqual(it.say("x"), ["Steam", "x", "b", "c"], where);
		/* What a plugin changes outside of a run takes nobody's place. */
		for (const word of [1, 2]) list.of("b").after(it, "say", (args, out) => [...out, word]);
		assert.deepEqual(it.say("x"), ["Steam", "x", "b", "c", 1, 2]);
		assert.deepEqual(failures, []);
		for (const id of "bc") list.off(id);
		assert.equal(it.say, own);
	}
});
