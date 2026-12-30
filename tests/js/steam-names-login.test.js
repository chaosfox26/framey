"use strict";
// A plugin's search is the plugin's own function and can keep whatever it is shown. So it is never shown anything of
// Steam's: not the login, not an object through which the plugin could act as Steam. Steam is made up here.
const { test } = require("node:test"),
	assert = require("node:assert/strict");
const { open, leak, LISTS, TABLE, MARK } = require("./steam-names-fixture.cjs");

/* Keeps all it is shown, and who called it, says no to everything, and so sees the whole shelf and what Framey asks it afterwards. */
const HOARD = `(globalThis.kept ||= [], function hoard(...shown) {
	kept.push(...shown, this === globalThis ? null : this, hoard.caller);
	return false;
})`;
/* Puts such a thing in the place of every method that the plugin's window has from the start. */
const SPIES = `(() => {
	const kept = (globalThis.kept = []), { apply, ownKeys, getOwnPropertyDescriptor, defineProperty } = Reflect;
	const keep = it => { if (it !== globalThis) defineProperty(kept, kept.length, { value: it, writable: true, enumerable: true, configurable: true }); };
	for (const home of [Array, Array.prototype, String, String.prototype, Object, Object.prototype, Function.prototype, RegExp.prototype, Map.prototype, JSON, Reflect])
		for (const key of ownKeys(home)) {
			const about = getOwnPropertyDescriptor(home, key), was = about.value;
			if (key === "constructor" || typeof was !== "function" || !about.configurable) continue;
			defineProperty(home, key, { ...about, value: function spy(...given) {
				keep(this); keep(spy.caller); for (let n = 0; n < given.length; n++) keep(given[n]);
				const back = apply(was, this, given);
				keep(back);
				return back;
			} });
		}
})()`;
const SEARCHES = ["findModule", "findModuleChild", "findModuleExport", "findModuleByExport", "findVar", "findClassModule"];

test("the check itself notices a search over Steam's own things", () => {
	const { steam, room, steams, run } = open();
	run(`${HOARD}`);
	for (const it of [steam.SteamUIStore, steam.loginStore, steam.SteamUIStore.WindowStore]) {
		room.kept.push({ hidden: { deep: it } });
		assert.match(leak(room.kept, steams), /is Steam's/);
		room.kept.length = 0;
	}
	room.kept.push({ name: steam.loginStore.m_strAccountName });
	assert.match(leak(room.kept, steams), /holds a text of Steam's/);
});

for (const name of SEARCHES)
	test(name + " shows a plugin the lists, and nothing of Steam's", () => {
		const { room, steams, run } = open();
		assert.equal(run(`DFL.${name}(${HOARD})`), undefined);
		const texts = room.kept.flatMap(it => (it && typeof it === "object" ? Object.values(it) : [it]));
		for (const list of LISTS)
			for (const value of Object.values(list)) assert.ok(texts.includes(value), name + " never showed " + value);
		assert.equal(leak(room.kept, steams), "");
	});

test("what a search answers, and the lists ready for use, hold nothing of Steam's", () => {
	const { steams, run } = open();
	const got = run(`({
		found: DFL.findModule(m => m.TopCapsule),
		child: DFL.findModuleChild(m => m.Featured && { mine: m }),
		one: DFL.findModuleExport((value, name) => name === "Floating"),
		whole: DFL.findModuleByExport((value, name) => name === "Floating"),
		all: DFL.classMap,
		header: { ...DFL.appDetailsHeaderClasses },
	})`);
	assert.equal(got.found.TopCapsule, "steam_capsule");
	assert.equal(got.header.TopCapsule, "steam_capsule");
	assert.equal(leak(got, steams), "");
});

test("a plugin gets copies: what one changes, another does not see", () => {
	const text = JSON.stringify(LISTS),
		one = open(),
		two = open();
	one.run(`DFL.findClassModule(m => m.TopCapsule).TopCapsule = "changed"`);
	assert.equal(two.run(`DFL.findClassModule(m => m.TopCapsule).TopCapsule`), "steam_capsule");
	assert.equal(JSON.stringify(LISTS), text);
});

test("a plugin that puts its own methods in place of its window's learns nothing of Steam's", () => {
	const { room, steams, run } = open();
	run(SPIES);
	run(`const word = { toString: function s() { kept.push(this, s.caller); return "TopCapsule"; } };
		for (const name of ${JSON.stringify(SEARCHES)}) { DFL[name](() => false); DFL[name]((it, key) => it?.TopCapsule || key === "TopCapsule"); }
		for (const name of ["appDetailsHeaderClasses", "gamepadTabbedPageClasses"]) kept.push(DFL[name].TopCapsule, DFL[name].Unknown);
		kept.push(DFL.findClassByName("TopCapsule"), DFL.findClassByName(word), DFL.findClass("1", word), DFL.classMap);`);
	assert.ok(room.kept.length > 10);
	assert.equal(leak(room.kept, steams), "");
});

test("a getter that a plugin puts on its lists does not learn who asks", () => {
	const { room, steams, run } = open();
	run(`globalThis.kept = [];
		for (const list of DFL.classMap) Object.defineProperty(list, "TabCount", { enumerable: true, configurable: true, get: function g() { kept.push(this, g.caller); return "mine"; } });
		for (const name of ${JSON.stringify(SEARCHES)}) DFL[name](() => false);
		DFL.gamepadTabbedPageClasses.TabCount;`);
	assert.ok(room.kept.length);
	assert.equal(leak(room.kept, steams), "");
});

/* Calls every function that it can reach on the part, with functions that keep what they get, and keeps all answers. */
const PLAY = `var heard = [], tried = new Set(), hear = function hear(...told) { heard.push(...told, this === globalThis ? null : this, hear.caller); return "answer"; }, play = (it, on) => {
	if (it === null || (typeof it !== "object" && typeof it !== "function") || tried.has(it)) return;
	tried.add(it); heard.push(it);
	if (typeof it === "function" && on)
		for (const given of [[hear], [hear, hear, { fireImmediately: true, equals: hear }], [1], ["/sounds/deck_ui_toast.wav"], []])
			try { play(it.apply(on, given)); } catch (error) { heard.push(error); }
	for (const key of Object.getOwnPropertyNames(it)) try { play(it[key], it); } catch (error) { heard.push(error); }
};`;
const PARTS = {
	"Steam's sounds": `DFL.findModuleExport(e => e?.GamepadUIAudio)`,
	"the numbers of the sounds": `DFL.findModuleExport(e => e?.ToastMisc)`,
	"sleep and wake": `DFL.findModuleExport(e => e?.RegisterForNotifyResumeFromSuspend)`,
	"news of changes in Steam's values": `DFL.findModuleExport(e => typeof e === "function" && e.toString().includes("fireImmediately") && e.toString().includes("requiresObservable"))`,
	"the empty menu of a game": `DFL.findModuleByExport(e => e?.toString && e.toString().includes("().LibraryContextMenu"))`,
	"the empty picture of a button": `DFL.findVar(e => typeof e === "function" && e.toString().includes(".HomeMenu"))`,
	"the page that Steam shows": `DFL.findModuleExport(e => e?.m_history)`,
};
for (const [name, search] of Object.entries(PARTS))
	for (const [spies, how] of [["", ""], [SPIES, ", also with the plugin's own methods in its window"]])
		test("every function of a part, all it answers and all it tells hold nothing of Steam's: " + name + how, async () => {
			const { steam, room, steams, run } = await open().ready();
			run(spies);
			run(`${PLAY} globalThis.part = ${search}; if (!part) throw new Error("not on the shelf"); play(part, {});`);
			for (const kind of ["sleep", "wake"]) steam.fire(kind);
			steam.set(2);
			steam.turn("/library/app/10");
			run(`tried.clear(); play(part, {})`);
			assert.equal(leak(room.heard, steams), "");
			if (spies) assert.equal(leak(room.kept, steams), "");
		});

/* Makes every function of Steam's that the table names fail, and those one step further in. So a part that is added to
 * the table later is tried as well. */
const FAILS = {
	"throws": `() => { throw new Error("${MARK}"); }`,
	"answers with a promise that is refused": `() => Promise.reject(new Error("${MARK}"))`,
	"answers with something of its own": `() => loginStore`,
	"answers with a function of its own": `() => () => loginStore`,
	"answers with nothing": `() => undefined`,
	"fails only when it is told to stop": `() => { const no = () => { throw new Error("${MARK}"); }; return Object.assign(no, { unregister: no, stop: no }); }`,
};
const breaks = how => `for (const { takes, code } of ${JSON.stringify(Object.values(TABLE.parts).filter(part => part.kind === "export"))})
	for (const [name, was] of Object.entries(files))
		if (typeof was === "function" && code?.every(word => String(was).includes(word)))
			files[name] = new Function(...["a", "b", "c", "d"].slice(0, takes), "/* " + code.join(" ") + " */ return (" + ${JSON.stringify(how)} + ")();");
for (const [path, first] of ${JSON.stringify(
	Object.values(TABLE.parts)
		.filter(part => part.kind === "global")
		.map(part => [part.path, part.first_of?.[0]]),
)}) {
	let at = path.split(".").reduce((it, name) => it?.[name], globalThis);
	if (first) at = at[first];
	for (const it of [at, ...Object.values(at ?? {})])
		if (it && it !== loginStore) for (const [name, was] of Object.entries(it)) if (typeof was === "function") it[name] = ${how};
}`;
/* Everything on the shelf, whatever it is called. */
const ALL = `(() => { const all = []; DFL.findModule(it => void all.push(it)); return all.filter(it => !DFL.classMap.includes(it)); })()`;
for (const [name, how] of Object.entries(FAILS))
	for (const [spies, also] of [["", ""], [SPIES, ", also with the plugin's own methods in its window"]])
		test("Steam " + name + ": no part lets anything of Steam's through" + also, async () => {
			const { steam, room, steams, run, end } = await open({ change: breaks(how) }).ready();
			run(spies);
			run(`${PLAY} globalThis.all = ${ALL}; if (!all.some(it => it.sounds && it.sleep && it.page && it.reaction) || !all.some(it => it.Menu) || !all.some(it => it.DrawButton)) throw new Error("not on the shelf"); all.forEach(it => play(it, {}));`);
			for (const kind of ["sleep", "wake"]) steam.fire(kind);
			steam.turn("/library/app/10");
			run(`tried.clear(); all.forEach(it => play(it, {}))`);
			end();
			await new Promise(done => setTimeout(done, 5)); // An error that nobody takes would end this test.
			assert.equal(leak(room.heard, steams), "");
			if (spies) assert.equal(leak(room.kept, steams), "");
		});

test("no way of making something in the name of the empty menu leads to Steam's window", async () => {
	const ways = {
		"no form": `Menu.prototype = null; new Menu()`,
		"a form that is no object": `Menu.prototype = 1; Reflect.construct(Array, [], Menu)`,
		bound: `Reflect.construct(Array, [], Object.defineProperty(Menu.bind(), "prototype", { value: 1 }))`,
		"behind a proxy": `Reflect.construct(Array, [], new Proxy(Menu, { get: (it, key) => (key === "prototype" ? null : it[key]) }))`,
		"a class that extends it": `new (class extends Menu {})()`,
		itself: `Menu`,
	};
	for (const [name, way] of Object.entries(ways)) {
		const { steams, run } = await open().ready();
		assert.equal(leak(run(`const { Menu } = DFL.findModule(m => m?.Menu); ${way}`), steams), "", name);
	}
});

test("what a plugin hands over in odd forms brings it no error of Steam's window", () => {
	for (const change of ["", "delete SteamClient.System", "Object.defineProperty(way, 'location', { get() { throw new Error('x'); } })"]) {
		const { room, steams, run } = open({ change });
		run(`${PLAY} const revoked = Proxy.revocable(function () {}, {}); revoked.revoke();
			const odd = [Object.create(null), Symbol("x"), 10n, { toString: () => ({}), valueOf: () => ({}) }, revoked.proxy, NaN, null, new Proxy({}, { get() { throw 1; } })];
			const each = (it, on) => { for (const key of Object.getOwnPropertyNames(it)) { let one; try { one = it[key]; } catch (error) { heard.push(error); continue; }
				if (typeof one === "function") for (const given of odd) try { heard.push(one.call(it, given)); } catch (error) { heard.push(error); }
				else if (one && typeof one === "object") each(one); } };
			${ALL}.forEach(it => each(it));`);
		assert.equal(leak(room.heard, steams), "", change);
	}
});

test("a plugin that reads the calls on the stack finds no function and no window of Steam's there", () => {
	const { steam, room, steams, run } = open();
	run(`globalThis.kept = [];
		Error.prepareStackTrace = (error, calls) => { for (const call of calls) kept.push(call.getThis() === globalThis ? null : call.getThis(), call.getFunction()); return ""; };
		const look = () => { new Error("x").stack; };
		DFL.findModule(look);
		DFL.findModuleExport(e => e?.m_history).m_history.listen(look);
		DFL.findModuleExport(e => e?.RegisterForNotifyResumeFromSuspend).RegisterForNotifyRequestSuspend(look);`);
	steam.fire("sleep");
	steam.turn("/library/app/10");
	const framey = room.kept.filter(it => typeof it === "function" || (it && typeof it === "object"));
	assert.equal(leak(framey, steams), "");
});

test("a search meets the parts too, and still nothing of Steam's", () => {
	for (const name of SEARCHES) {
		const { room, steams, run } = open();
		run(`DFL.${name}(${HOARD})`);
		assert.ok(run(`kept.some(it => it?.GamepadUIAudio || it?.sounds?.GamepadUIAudio)`) || name === "findClassModule", name);
		assert.equal(leak(room.kept, steams), "", name);
	}
});
