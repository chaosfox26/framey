"use strict";
// The last parts for the searches of Decky plugins: news of changes in Steam's values, and two that are empty, so that a
// plugin which cannot do without them starts all the same. The plugins' ways of asking are made-up twins of those in the
// store (read on 29 December 2026).
const { test } = require("node:test"),
	assert = require("node:assert/strict");
const { open: openRoom, TABLE } = require("./steam-names-fixture.cjs");

const open = options => openRoom(options).ready();
const REACTION = [
	`DFL.findModuleExport(e => { if (typeof e == "function" && e.length === 3 && e.toString().includes("fireImmediately") && e.toString().includes("requiresObservable")) return e; })`,
	`DFL.findModuleExport(e => e.toString?.().includes("fireImmediately") && e.toString?.().includes("requiresObservable"))`,
];
const MENU = [
	`DFL.fakeRenderComponent(DFL.findModuleChild(m => { if (typeof m !== "object") return; for (const prop in m) {
		if (m[prop]?.toString() && m[prop].toString().includes("().LibraryContextMenu"))
			return Object.values(m).find(s => s?.toString().includes("createElement") && s?.toString().includes("navigator:")); } })).type`,
	`DFL.fakeRenderComponent(Object.values(DFL.findModuleByExport(e => e?.toString && e.toString().includes("().LibraryContextMenu"))).find(s => s?.toString().includes("navigator:"))).type`,
	`DFL.findVar(v => v?.prototype?.AddToNewCollection && v?.prototype?.AddToFavorites && v?.prototype?.BuildManageSubmenu)`,
	`DFL.findModuleChild(m => { for (const p in m) if (m[p]?.prototype?.AddToFavorites) return m[p].prototype; }).constructor`,
];
const GLYPH = `DFL.findVar(v => { if (typeof v !== "function") return false; const src = v.toString(); return [".HomeMenu", "button:", "className:", ".className"].every(str => src.includes(str)); })`;

/* ---------- news of changes ---------- */

test("a plugin hears when a value of Steam's changes, until it stops", async () => {
	for (const search of REACTION) {
		const { steam, run, missed } = await open();
		run(`globalThis.told = []; globalThis.stop = ${search}(() => value, (now, before) => told.push([now, before].join()));`);
		steam.set(2);
		steam.set(2);
		steam.set(3);
		run(`stop(); stop();`);
		steam.set(4);
		assert.deepEqual([...run(`told`)], ["2,1", "3,2"]);
		assert.equal(steam.count(), 0);
		assert.deepEqual(missed, []);
	}
});

test("it can hear the first value at once, compare by itself and wait a moment; nothing else reaches Steam", async () => {
	const { steam, run } = await open();
	run(`globalThis.told = []; const watch = ${REACTION[0]};
		watch(() => value, now => told.push("a" + now), { fireImmediately: true, delay: 50, equals: (one, other) => one % 2 === other % 2, name: "mine", scheduler: () => {}, onError: () => {}, signal: {} });
		watch(() => value, now => told.push("b" + now), { delay: "soon", fireImmediately: 1 });
		watch(() => value, now => told.push("c" + now), null);`);
	assert.deepEqual([...run(`told`)], ["a1"]);
	steam.set(3);
	steam.set(4);
	assert.deepEqual([...run(`told`)], ["a1", "b3", "c3", "a4", "b4", "c4"]);
	run(`${REACTION[0]}(() => value, () => {}, { fireImmediately: true, delay: 50, equals: Object.is, name: "mine", onError() {} })`);
	assert.deepEqual(Object.keys(steam.asked).sort(), ["delay", "equals", "fireImmediately"]);
	assert.equal(steam.asked.delay, 50);
	assert.equal(run(`Object`).prototype.isPrototypeOf(steam.asked), false);
});

test("a plugin can stop it from inside, also before it was handed the way to stop", async () => {
	const { steam, run } = await open();
	run(`globalThis.told = []; const watch = ${REACTION[0]};
		watch(() => value, (now, before, it) => { told.push(now); it.dispose(); }, { fireImmediately: true });
		watch(() => value, (now, before, it) => { told.push(now); it.dispose(); });`);
	for (const value of [2, 3]) steam.set(value);
	assert.deepEqual([...run(`told`)], [1, 2]);
	assert.equal(steam.count(), 0);
});

test("mistakes of the plugin's stay with it, and what is no function watches nothing", async () => {
	const { steam, run, failures } = await open();
	run(`const watch = ${REACTION[0]};
		watch(() => value, () => { throw new Error("mine"); }); watch(() => { if (value > 1) throw new Error("mine too"); }, () => {});
		watch()(); watch(() => value)(); watch(null, () => {})();`);
	steam.set(2);
	assert.deepEqual(failures.sort(), ["mine", "mine too"]);
	assert.equal(steam.count(), 2);
});

test("when Steam does not take it, the plugin goes on and the report says so", async () => {
	for (const does of [`throw new Error("made up")`, `return Promise.reject(new Error("made up"))`, `return undefined`]) {
		const change = `files = { r: function (look, tell, options) { /* fireImmediately requiresObservable */ ${does}; } }`;
		const { run, refused } = await open({ change });
		assert.equal(run(`${REACTION[0]}(() => value, () => {})()`), undefined);
		assert.deepEqual(refused, ["news of changes in Steam's values: Steam did not take the listener"], does);
	}
	await new Promise(done => setTimeout(done, 5)); // An error that nobody takes would end this test.
});

test("a comparison of the plugin's that fails is the plugin's mistake, under its own words", async () => {
	const { steam, run, failures } = await open();
	run(`${REACTION[0]}(() => value, () => {}, { equals() { throw new Error("mine"); } })`);
	steam.set(2);
	assert.deepEqual(failures, ["mine"]);
});

test("one listener that Steam cannot end does not keep the others", async () => {
	const { steam, run, end } = await open({
		change: `const real = reaction; let first = true; files = { r: function (look, tell, options) { /* fireImmediately requiresObservable */
			const stop = real(look, tell, options); if (!first) return stop; first = false; return () => { throw new Error("made up"); }; } }`,
	});
	run(`const watch = ${REACTION[0]}; for (let n = 0; n < 3; n++) watch(() => value, () => {});`);
	end();
	assert.equal(steam.count(), 1);
});

/* Runs a plugin's function again only when something changes that was read while it ran, as Steam's own does. */
const FOLLOWS = `var now = null, runs = 0;
	class Box { constructor(is) { this.is = is; this.who = new Set(); } get() { if (now) this.who.add(now); return this.is; } set(is) { this.is = is; for (const fn of [...this.who]) fn(); } }
	var name = new Box("one"), other = new Box(1);
	var appStore = { GetAppOverviewByAppID: () => ({ get display_name() { return name.get(); }, get size() { return other.get(); } }) };
	files = { r: function (look, tell, options) { /* fireImmediately requiresObservable */
		let old;
		const run = () => { const was = now; now = again; try { runs++; return look({}); } finally { now = was; } };
		const again = () => { const was = old; old = run(); if (was !== old) tell(old, was, {}); };
		old = run();
		return () => { for (const box of [name, other]) box.who.delete(again); };
	} };`;
test("what a plugin reads through Framey's views is what it hears of, and nothing else", async () => {
	const { steam, run } = await open({ change: FOLLOWS });
	run(`globalThis.told = []; globalThis.stop = ${REACTION[0]}(() => appStore.GetAppOverviewByAppID(1).display_name, (now, before) => told.push(before + ">" + now));`);
	steam.name.set("two");
	steam.other.set(5);
	steam.name.set("three");
	assert.deepEqual([...run(`told`)], ["one>two", "two>three"]);
	assert.equal(steam.runs, 3);
	run(`stop()`);
	assert.equal(steam.name.who.size, 0);
});

test("a function that fails to read is no change: the plugin is told only when it can read again", async () => {
	for (const options of [`undefined`, `{ equals: () => false }`]) {
		const { steam, run, failures } = await open();
		run(`globalThis.told = []; ${REACTION[0]}(() => { if (value === 2 || value === 3) throw new Error("mine"); return value; }, (now, before) => told.push(before + ">" + now), ${options});`);
		for (const value of [2, 3, 4]) steam.set(value);
		assert.deepEqual([...run(`told`)], ["1>4"], options);
		assert.equal(failures.length, 2);
	}
});

test("a function that only ever fails is ended, and the report says so; one that works now and then goes on", async () => {
	for (const [look, tell] of [
		[`() => { if (value > 1) throw new Error("mine"); }`, `() => {}`],
		[`() => value`, `() => { throw new Error("mine"); }`],
	]) {
		const { steam, run, refused, failures } = await open();
		run(`${REACTION[0]}(${look}, ${tell});`);
		for (let n = 2; n < 200; n++) steam.set(n);
		assert.equal(steam.count(), 0);
		assert.equal(failures.length, 50);
		assert.deepEqual(refused, ["news of changes in Steam's values: a listener that only failed was ended"]);
	}
	const { steam, run, refused } = await open();
	run(`${REACTION[0]}(() => { if (value % 40) throw new Error("mine"); return value; }, () => {});`);
	for (let n = 2; n < 400; n++) steam.set(n);
	assert.equal(steam.count(), 1);
	assert.deepEqual(refused, []);
});

test("a plugin can end it with a signal; what Framey does not pass on stands in the report", async () => {
	const { steam, run, refused } = await open();
	run(`globalThis.told = []; const listeners = [], signal = { aborted: false, addEventListener: (kind, fn) => listeners.push([kind, fn]) };
		${REACTION[0]}(() => value, now => told.push(now), { signal });
		globalThis.abort = () => { signal.aborted = true; for (const [kind, fn] of listeners) if (kind === "abort") fn({ type: kind }); };
		${REACTION[0]}(() => value, now => told.push("never"), { signal: { aborted: true }, fireImmediately: true })();`);
	steam.set(2);
	run(`abort()`);
	steam.set(3);
	assert.deepEqual([...run(`told`)], [2]);
	assert.equal(steam.count(), 0);
	assert.deepEqual(refused, []);
	run(`for (let n = 0; n < 2; n++) ${REACTION[0]}(() => value, () => {}, { name: "mine", onError() {}, scheduler: undefined, compareStructural: true })`);
	assert.deepEqual([...new Set(refused)], [
		"news of changes in Steam's values: the option onError",
		"news of changes in Steam's values: the option compareStructural",
	]);
});

test("when the room ends, nothing is watched any more, and nothing can begin again", async () => {
	const { steam, run, end } = await open();
	run(`globalThis.told = []; globalThis.watch = ${REACTION[0]}; for (let n = 0; n < 3; n++) watch(() => value, now => told.push(now));`);
	assert.equal(steam.count(), 3);
	end();
	assert.equal(steam.count(), 0);
	run(`watch(() => value, now => told.push(now), { fireImmediately: true })()`);
	steam.set(2);
	assert.deepEqual([...run(`told`)], []);
	assert.equal(steam.count(), 0);
});

test("a Steam in which it was renamed, or is there twice, has none", async () => {
	for (const change of [
		`files = { r: (look, tell, options) => {} }`,
		`files.other = function (a, b, c) { return "fireImmediately requiresObservable"; }`,
	]) {
		const { run, missed } = await open({ change });
		assert.equal(run(REACTION[0]), undefined, change);
		assert.deepEqual(missed, ["Steam: news of changes in Steam's values [fireImmediately]"]);
	}
});

/* ---------- what is empty ---------- */

test("a plugin that changes the menu of a game starts, and its report says that the menu is missing", async () => {
	for (const search of MENU) {
		const { steams, run, missed } = await open();
		run(`globalThis.Menu = ${search}; globalThis.before = Menu.prototype.render;
			Menu.prototype.render = function () { return before.call(this); }; Menu.prototype.shouldComponentUpdate = () => true;`);
		assert.equal(run(`typeof Menu.prototype.render + (Menu.prototype instanceof Object) + new Menu().render()`), "functiontruenull");
		assert.ok(missed.length > 0);
		assert.ok(missed.every(it => it === "Steam: the menu of a game [LibraryContextMenu]"), String(missed));
		assert.ok(!steams.has(run(`Menu`)));
	}
});

test("each plugin has a menu of its own", async () => {
	const one = await open(),
		other = await open();
	one.run(`${MENU[2]}.prototype.render = () => "mine"`);
	assert.equal(other.run(`new (${MENU[2]})().render()`), null);
});

test("the picture of a button is empty, and the report says so", async () => {
	const { run, missed } = await open();
	assert.equal(run(`${GLYPH}({}).type({ button: 11 })`), null);
	assert.deepEqual(missed, ["Steam: the pictures of buttons [HomeMenu]"]);
});

test("trying out a part of the plugin's own gives what it draws, and undefined when it cannot be tried", async () => {
	const { run, missed } = await open();
	assert.equal(run(`DFL.fakeRenderComponent(props => ({ type: "p", props })).type`), "p");
	assert.equal(run(`DFL.fakeRenderComponent(() => { throw new Error("needs React"); })`), undefined);
	assert.equal(run(`DFL.fakeRenderComponent(undefined)`), undefined);
	run(`DFL.applyHookStubs(); DFL.removeHookStubs();`);
	assert.deepEqual(missed, ["DFL.fakeRenderComponent", "DFL.fakeRenderComponent"]);
});

test("after the end a search finds none of this", async () => {
	const { run, end } = await open();
	end();
	for (const search of [REACTION[0], MENU[2], GLYPH]) assert.equal(run(search), undefined);
	assert.ok(TABLE);
});
