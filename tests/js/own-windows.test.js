"use strict";
// Steam's windows by names that people know, and what a plugin made for Framey does with them. All windows are made up.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const { createFrameySteamWindows } = require("../../inside_steam/steam-windows.js");
const { createFrameyWindowStyles } = require("../../inside_steam/window-styles.js");

const KEY = "valve.steam.gamepadui.";
function made(title, more = {}) {
	const styles = [];
	const win = vm.runInContext("globalThis", vm.createContext({ said: [], ...more })); // As code inside it sees it.
	win.document = {
		title,
		head: { append: it => styles.push(it) },
		querySelectorAll: () => [],
		createElement: () => {
			const it = { setAttribute() {}, remove: () => styles.splice(styles.indexOf(it), 1) };
			return it;
		},
	};
	win.styles = () => styles.map(it => it.textContent);
	return win;
}
/* Steam's page with these windows: { key: title }. `opens` makes one more, as Steam does, and `closes` takes one away. */
function steam(...keys) {
	const ears = new Set(),
		all = [],
		timers = [];
	const page = made("SharedJSContext", { setTimeout: fn => timers.push(fn) });
	page.g_PopupManager = {
		GetPopups: () => all.values(),
		AddPopupCreatedCallback(fn) {
			ears.add(fn);
			return { Unregister: () => ears.delete(fn) };
		},
	};
	const opens = (key, title = "SteamVR - " + KEY + key + " (0)") => {
		const popup = { window: made(title), params: { strVROverlayKey: KEY + key } };
		all.push(popup);
		for (const fn of [...ears]) fn(popup);
		return popup.window;
	};
	const closes = win => {
		win.closed = true;
		all.splice(all.findIndex(it => it.window === win), 1);
	};
	for (const key of keys) opens(key);
	const main = opens("main", "SteamVR");
	const windows = createFrameySteamWindows({ window: page, layout: { mainWindow: () => main } });
	return { page, main, windows, opens, closes, ears, timers, all };
}

test("Steam's windows have names that people know, with one entry for each name", () => {
	const { windows, page, opens } = steam("bar", "barpopup.1", "barpopup.2", "keyboard", "frame.menu.3", "appoverlay.620.77");
	const open = () => windows.list().filter(it => it.open).map(it => it.name);
	assert.deepEqual(open(), ["main", "bar", "side-menu", "menu", "keyboard", "game", "shared"]);
	assert.deepEqual(
		windows.list().find(it => it.name === "volume"),
		{ name: "volume", open: false },
		"one that is closed is named too",
	);
	assert.equal(windows.named("side-menu").length, 2);
	assert.equal(windows.named("shared")[0], page);
	opens("loginqrcode");
	assert.equal(open().length, 7, "the window for the login is not offered");
	opens("newthing.2");
	assert.deepEqual(open().at(-1), "newthing", "one that Framey does not know has Steam's own word");
	assert.equal(windows.known("newthing"), true);
	assert.equal(windows.known("nothing"), false);
});

test("the names that plugins for Decky know lead to the same windows", () => {
	const { windows, main, opens } = steam("bar", "barpopup.1");
	const menu = opens("mainmenu");
	const card = windows.named("side-menu")[0];
	for (const [old, there] of Object.entries({
		SP: [main],
		"Steam Big Picture Mode": [main],
		bigpicture: [main],
		SteamVR: [main],
		QuickAccess: [card],
		QuickAccess_uid2: [card],
		MainMenu_uid2: [menu],
		bigpictureoverlay: [card, menu],
		SteamLibraryWindow: [],
		constructor: [],
		["__proto__"]: [],
	}))
		assert.deepEqual(new Set(windows.named(old)), new Set(there), old);
	assert.equal(windows.named(KEY + "barpopup.1")[0], card, "one of several by Steam's own key");
	assert.equal(windows.named(KEY + "barpopup.2").length, 0);
});

test("a page from the web and Framey's own window have no name, whatever key they carry", () => {
	const { windows, page, all } = steam();
	const web = {};
	Object.defineProperty(web, "document", {
		get() {
			throw new Error("another origin");
		},
	});
	all.push({ window: web, params: { strVROverlayKey: KEY + "bar" } });
	const own = made("Framey");
	page.__frameyPanelHost = { popup: own };
	all.push({ window: own, params: { strVROverlayKey: KEY + "keyboard" } });
	assert.deepEqual([windows.named("bar"), windows.named("keyboard")], [[], []]);
});

test("a style for a window that is closed waits only when it is asked to", () => {
	const it = steam();
	const styles = createFrameyWindowStyles({ window: it.page, windows: it.windows });
	assert.throws(() => styles.add("a", "keyboard", "i{}"), /no window/, "as Decky does");
	const name = styles.add("a", "keyboard", "i{}", true);
	assert.throws(() => styles.add("a", "nothing", "i{}", true), /no window/);
	const first = it.opens("keyboard");
	assert.deepEqual(first.styles(), ["i{}"], "at once, without waiting for a title");
	it.closes(first);
	assert.deepEqual(it.opens("keyboard").styles(), ["i{}"]);
	styles.remove("a", "keyboard", name);
	assert.equal(it.ears.size, 0, "nobody listens any more");
});

/* A plugin with the service behind it, which says `answer` and then runs the code as window-scripts.js does. */
function plugin(it, answer = () => null) {
	const { createFrameyOwnWindows } = require("../../inside_steam/own-windows.js");
	const styles = createFrameyWindowStyles({ window: it.page, windows: it.windows }),
		asked = [],
		stages = {};
	const mistakes = [];
	const own = createFrameyOwnWindows({
		id: "a",
		failed: error => mistakes.push(error),
		window: it.page,
		windows: it.windows,
		styles,
		allowed: () => it.allowed !== false,
		whenClosing: (stage, fn) => (stages[stage] = fn),
		onNo: fn => (it.no = fn),
		async execute(tab, wait, code) {
			asked.push(tab);
			const no = answer();
			if (no) return { success: false, ...no };
			await it.before?.();
			const win = it.windows.named(tab)[0];
			if (!win) return { success: false, result: "Steam has no window with this title now" };
			try {
				const running = win.eval(code);
				if (it.late) return { success: false, result: "It took longer than 30 seconds" };
				const result = await running;
				return it.cut ? await new Promise(() => {}) : { success: true, result };
			} catch (error) {
				return { success: false, result: String(error) };
			}
		},
	});
	return { ...own, asked, stages, mistakes };
}

test("code runs in a window and its answer comes back whole", async () => {
	const it = steam("bar"),
		{ api } = plugin(it);
	const say = async (...what) => {
		const { remove, ...said } = await api.run(...what);
		assert.equal(typeof remove, "function");
		return said;
	};
	assert.deepEqual(await say("bar", "said.push(1); document.title"), {
		ok: true,
		open: true,
		value: "SteamVR - " + KEY + "bar (0)",
	});
	assert.deepEqual((await say("main", (a, b) => ({ sum: a + b.n, list: [a] }), 2, { n: 3 })).value, { sum: 5, list: [2] });
	assert.deepEqual((await say("main", async () => "later")).value, "later");
	assert.deepEqual((await say("main", "// a remark at the end\n7 // here")).value, 7);
	assert.equal((await say("main", () => {})).value, null);
	assert.deepEqual(await say("bar", () => null.x), {
		ok: false,
		code: "failed",
		error: "TypeError: Cannot read properties of null (reading 'x')",
	});
	assert.equal((await say("nothing", "1")).code, "no_window");
	assert.equal((await say("bar", 7)).code, "bad_code");
	const loop = {};
	loop.loop = loop;
	assert.equal((await say("bar", () => 1, loop)).code, "bad_code");
	assert.equal(await say("nothing", "1").then(x => /called "nothing"/.test(x.error)), true);
});

test("two calls at once wait for each other", async () => {
	const it = steam(),
		{ api } = plugin(it);
	let go;
	it.main.wait = new Promise(done => (go = done));
	const first = api.run("main", "wait.then(() => { said.push('first'); })"),
		second = api.run("main", "said.push('second'); 2");
	await new Promise(setImmediate);
	assert.deepEqual([...it.main.said], []);
	go();
	assert.deepEqual([(await first).value, (await second).value], [null, 2]);
	assert.deepEqual([...it.main.said], ["first", "second"]);
});

test("a function that the code gives back is its way back, and the code comes again with the window", async () => {
	const it = steam("barpopup.1", "barpopup.2"),
		own = plugin(it);
	const code = "said.push('in'); () => said.push('out')";
	const said = await own.api.run("side-menu", code);
	assert.deepEqual([said.ok, said.value], [true, null]);
	const [one, two] = it.windows.named("side-menu");
	assert.deepEqual([[...one.said], [...two.said]], [["in"], ["in"]], "in each of them");
	it.closes(one);
	const next = it.opens("barpopup.1");
	await new Promise(setImmediate);
	assert.deepEqual([...next.said], ["in"]);
	for (const fn of it.timers.splice(0)) fn(); // The second look at a new window must not run it twice.
	await new Promise(setImmediate);
	assert.deepEqual([...next.said], ["in"]);
	said.remove();
	said.remove();
	assert.deepEqual([[...next.said], [...two.said]], [["in", "out"], ["in", "out"]]);
	it.opens("barpopup.3");
	await new Promise(setImmediate);
	assert.equal(it.ears.size, 0);
	assert.equal(own.asked.length, 3);
});

test("code for a closed window waits for it, once if it has no way back", async () => {
	const it = steam(),
		own = plugin(it);
	const said = await own.api.run("keyboard", "said.push('in')");
	assert.deepEqual([said.ok, said.open], [true, false]);
	const first = it.opens("keyboard");
	await new Promise(setImmediate);
	assert.deepEqual([...first.said], ["in"]);
	it.closes(first);
	const second = it.opens("keyboard");
	await new Promise(setImmediate);
	assert.deepEqual([...second.said], []);
	assert.equal(it.ears.size, 0);
});

test("without a yes nothing waits, and the answer says why", async () => {
	for (const code of ["asked", "not_allowed"]) {
		const it = steam(),
			own = plugin(it, () => ({ code, result: "words" }));
		const { remove, ...said } = await own.api.run("keyboard", "1");
		remove();
		assert.deepEqual(said, { ok: false, code, error: "words" });
		assert.equal(it.ears.size, 0);
	}
});

test("all of it goes: with the plugin, with its changes, and when the yes is taken back", async () => {
	const ways = {
		goodbye: (it, own) => (own.stages.undo(), own.back()),
		undo: async (it, own) => (own.stages.undo(), await null),
		no: it => it.no(),
	};
	for (const [how, go] of Object.entries(ways)) {
		const it = steam("bar"),
			own = plugin(it);
		await own.api.style("bar", "i{}");
		await own.api.style("keyboard", "u{}");
		const bar = it.windows.named("bar")[0];
		await own.api.run("bar", "() => { throw new Error('made up'); }");
		await own.api.run("bar", "() => said.push('out')");
		await go(it, own);
		assert.deepEqual([...bar.said], ["out"], how);
		assert.deepEqual(bar.styles(), how === "no" ? ["i{}"] : [], how + ": styles have the other yes");
		assert.equal(it.ears.size, how === "no" ? 1 : 0, how);
		if (how === "no") continue;
		assert.equal((await own.api.style("bar", "i{}")).code, "not_now");
		assert.equal((await own.api.run("bar", "1")).code, "not_now");
	}
});

test("after a freeze its styles go and none of its code runs", async () => {
	const it = steam("bar"),
		own = plugin(it);
	await own.api.style("bar", "i{}");
	await own.api.run("bar", "() => said.push('out')");
	const bar = it.windows.named("bar")[0];
	own.stages.undo(); // As room.js does it, all in one go while the page is halted.
	own.forget();
	await new Promise(setImmediate);
	assert.deepEqual([[...bar.said], bar.styles(), it.ears.size], [[], [], 0]);
});

test("a plugin that goes while its code is still running gets its way back called all the same", async () => {
	const it = steam(),
		own = plugin(it);
	let go;
	it.main.wait = new Promise(done => (go = done));
	own.api.run("main", "wait.then(() => () => said.push('out'))");
	await new Promise(setImmediate);
	it.cut = true; // A room that is closed hears no answer any more.
	own.stages.undo();
	await new Promise(setImmediate);
	go();
	await new Promise(setImmediate);
	assert.deepEqual([...it.main.said], ["out"]);
	assert.equal(it.ears.size, 0);
});

test("a window that opens while the code still runs elsewhere gets it too", async () => {
	const it = steam("barpopup.1"),
		own = plugin(it);
	let go;
	const [first] = it.windows.named("side-menu"),
		code = "said.push('in'); (globalThis.wait ?? Promise.resolve()).then(() => () => said.push('out'))";
	first.wait = new Promise(done => (go = done));
	const said = own.api.run("side-menu", code);
	await new Promise(setImmediate);
	const second = it.opens("barpopup.2");
	go();
	assert.equal((await said).ok, true);
	await new Promise(setImmediate);
	assert.deepEqual([...second.said], ["in"]);
	/* And two at once, while it waits for the next. */
	const more = [it.opens("barpopup.3"), it.opens("barpopup.4")];
	await new Promise(setImmediate);
	assert.deepEqual(more.map(win => [...win.said]), [["in"], ["in"]]);
	(await said).remove();
	assert.deepEqual([...second.said], ["in", "out"]);
});

test("code that took too long is taken back when it comes after all, and hurts no later code", async () => {
	const it = steam(),
		own = plugin(it);
	let go;
	it.main.wait = new Promise(done => (go = done));
	it.late = true;
	assert.equal((await own.api.run("main", "wait.then(() => () => said.push('out'))")).code, "failed");
	it.late = false;
	go();
	await new Promise(setImmediate);
	assert.deepEqual([...it.main.said], ["out"]);
	const next = await plugin(it).api.run("main", "() => said.push('second')");
	assert.deepEqual([...it.main.said], ["out"]);
	next.remove();
	assert.deepEqual([...it.main.said], ["out", "second"]);
});

test("a style says what is wrong with it", async () => {
	const it = steam("bar"),
		{ api } = plugin(it);
	assert.deepEqual(await api.windows(), it.windows.list());
	assert.equal((await api.style("nothing", "i{}")).code, "no_window");
	assert.equal((await api.style("bar", "x".repeat(300000))).code, "too_large");
	assert.equal((await api.style("bar", 7)).code, "bad_style");
	const look = await api.style("bar", "i{}");
	assert.deepEqual([look.ok, look.open], [true, true]);
	look.remove();
	look.remove();
	assert.deepEqual(it.windows.named("bar")[0].styles(), []);
});

/* Between the moment in which Steam opens a window and the plugin's code in it, the service is asked. */
const passing = it => {
	const steps = [];
	it.before = () => new Promise(go => steps.push(go));
	return async () => {
		steps.shift()?.();
		await new Promise(setImmediate);
	};
};

test("a window that closes before the code comes, or while it runs, is no mistake, and the next one gets it", async () => {
	const it = steam(),
		own = plugin(it);
	const said = await own.api.run("menu", "said.push('in'); (globalThis.wait ?? Promise.resolve()).then(() => () => said.push('out'))");
	assert.deepEqual([said.ok, said.open], [true, false]);
	const go = passing(it);
	for (const more of [1, 2, 3, 4]) {
		const quick = it.opens("frame.menu." + more);
		await new Promise(setImmediate);
		it.closes(quick);
		await go();
	}
	const slow = it.opens("frame.menu.5");
	slow.wait = new Promise((_, no) => (slow.end = no));
	await new Promise(setImmediate);
	await go();
	it.closes(slow);
	slow.end(new Error("the window is gone"));
	await new Promise(setImmediate);
	assert.deepEqual([own.mistakes.length, it.ears.size], [0, 1]);
	const stays = it.opens("frame.menu.6");
	await new Promise(setImmediate);
	await go();
	assert.deepEqual([...stays.said], ["in"]);
	said.remove();
	assert.deepEqual([[...stays.said], it.ears.size], [["in", "out"], 0]);
});

test("code for a window that closes in that moment waits for the next one", async () => {
	const it = steam("keyboard"),
		own = plugin(it),
		go = passing(it);
	const asked = own.api.run("keyboard", "said.push('in'); () => said.push('out')");
	await new Promise(setImmediate);
	it.closes(it.windows.named("keyboard")[0]);
	await go();
	const said = await asked;
	assert.deepEqual([said.ok, said.open, said.value], [true, false, null]);
	const next = it.opens("keyboard");
	await new Promise(setImmediate);
	await go();
	assert.deepEqual([...next.said], ["in"]);
	said.remove();
	assert.deepEqual([...next.said], ["in", "out"]);
});

test("code that fails in one of two windows can be taken back in the other", async () => {
	const it = steam("barpopup.1", "barpopup.2"),
		own = plugin(it);
	const [one, two] = it.windows.named("side-menu");
	one.broken = true;
	const said = await own.api.run("side-menu", "if (globalThis.broken) throw Error('made up'); () => said.push('out')");
	assert.deepEqual([said.ok, said.code], [false, "failed"]);
	said.remove();
	assert.deepEqual([[...one.said], [...two.said], it.ears.size], [[], ["out"], 0]);
});

test("what is given may be nothing, and an odd promise stops no later code", async () => {
	const it = steam("bar"),
		{ api } = plugin(it);
	assert.equal((await api.run("bar", (a, b) => [a === undefined, b], undefined, 3)).ok, true);
	assert.deepEqual((await api.run("bar", (a, b) => [a === undefined, b], undefined, 3)).value, [true, 3]);
	const odd = await api.run("keyboard", "({ then(tell) { tell(1); } })");
	assert.equal(odd.ok, true);
	it.opens("keyboard");
	await new Promise(setImmediate);
	assert.equal((await api.run("bar", "7")).value, 7);
});
