"use strict";
// The layout module: which of Steam's parts are there, and which are renamed, doubled, missing or only late.
// Steam's page is made up here; tests/test_decky_steam_page.py asks the same in a real browser.
const test = require("node:test"),
	assert = require("node:assert/strict"),
	fs = require("node:fs"),
	path = require("node:path");
const { JSDOM } = require(
	process.env.FRAMEY_JSDOM ? require.resolve("jsdom", { paths: [process.env.FRAMEY_JSDOM] }) : "jsdom",
);
const folder = path.resolve(__dirname, "../../inside_steam");
const createFrameyLayout = new Function(
	fs.readFileSync(path.join(folder, "layout.js"), "utf8") + "\nreturn createFrameyLayout;",
)();
const TABLE = JSON.parse(fs.readFileSync(path.join(folder, "layout-table.json"), "utf8"));

const GAME = "/library/app/:appid";
const react = () => ({ version: "19", createElement: (type, props) => ({ type, props: props || {} }), useState() {}, isValidElement: x => !!x?.props, Component: class {} });
const drawing = () => ({
	createRoot: new Function("e", "t", "return t.onUncaughtError"),
});
const page = () => ({ createPortal() {}, flushSync() {} });
const jsx = () => ({ jsx() {}, jsxs() {}, Fragment: Symbol.for("react.fragment") });
/* Steam's packer hands parts out through a small function of exactly this form. */
const handedOut = make => new Function("e", "var t;return ()=>(t||(e((t={exports:{}}).exports,t,t.exports),e=null),t.exports)")((_, m) => {
	m.exports = make();
});

function steam({ files = {}, started = true, window: main = true, routes = [GAME, "/library/home", "/settings"], late = [] } = {}) {
	const names = { a: { t: handedOut(jsx) }, b: { eo: handedOut(react), x: handedOut(page), n: 5 }, library: { ct: handedOut(drawing) }, ...files };
	const links = Object.keys(names)
		.filter(n => n !== "library" && !late.includes(n))
		.map(n => `<link rel="modulepreload" href="/${n}.js?contenthash=1">`)
		.join("");
	const dom = new JSDOM(
		`<!doctype html><head>${links}<script type="module" src="/library.js?contenthash=2"></script>${late.map(n => `<link rel="modulepreload" href="/${n}.js?contenthash=1">`).join("")}</head><body><div id="root"></div></body>`,
		{ url: "https://steamloopback.host/index.html" },
	);
	const w = dom.window,
		asked = [],
		ears = new Set();
	const way = {
		location: { pathname: "/library/home" },
		listen(fn) {
			ears.add(fn);
			return () => ears.delete(fn);
		},
		turn(pathname) {
			way.location = { pathname };
			for (const fn of [...ears]) fn(way.location, "PUSH");
		},
	};
	const draw = list => {
		const props = { children: list.map(p => ({ props: { path: p } })) };
		const top = { tag: 3, memoizedProps: null, child: { memoizedProps: props } };
		top.child.return = top;
		w.document.getElementById("root")["__reactContainer$x"] = { stateNode: { current: top } };
	};
	if (started) {
		w.SteamClient = { Apps: {} };
		w.appStore = { allApps: [], GetAppOverviewByAppID() {} };
		w.SteamUIStore = { WindowStore: {} };
		if (main) w.SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance = { BrowserWindow: { document: w.document }, m_history: way };
		if (main) draw(routes);
	}
	const layout = createFrameyLayout({
		window: w,
		table: TABLE,
		importFile: async url => {
			asked.push(url);
			return names[/\/(\w+)\.js/.exec(url)[1]];
		},
		wait: fn => {
			pending.push(fn);
			return () => pending.splice(pending.indexOf(fn) >>> 0, 1);
		},
	});
	const pending = [];
	return { w, layout, asked, way, ears, draw, names, pending };
}
const answer = async (s, name) => (await s.layout.find(name)).answer;

test("everything in its place is found, and rooms may open", async () => {
	const s = steam();
	for (const name of ["react", "page-part", "drawing", "jsx", "client", "games", "main-window", "router"])
		assert.equal(await answer(s, name), "found", name);
	assert.deepEqual(await s.layout.needs("rooms"), { answer: "found", missing: [] });
	assert.equal((await s.layout.find("react")).value.version, "19");
});

test("a renamed part is not found, and what needs it is off while the rest stays", async () => {
	const s = steam({ files: { b: { eo: handedOut(() => ({ ...react(), createElement: undefined, makeElement() {} })), x: handedOut(page) } } });
	assert.equal(await answer(s, "react"), "not found");
	assert.deepEqual(await s.layout.needs("rooms"), { answer: "not found", missing: ["react"] });
	assert.equal(await answer(s, "games"), "found");
	s.w.appStore = undefined;
	s.layout.recheck();
	assert.equal(await answer(s, "games"), "not found");
});

test("a part whose insides were renamed is not found either", async () => {
	const s = steam();
	delete s.w.appStore.GetAppOverviewByAppID;
	assert.equal(await answer(s, "games"), "not found");
});

test("two that match: Framey does not guess", async () => {
	const s = steam({ files: { c: { t: handedOut(react) } } });
	assert.equal(await answer(s, "react"), "not sure");
	assert.deepEqual(await s.layout.needs("rooms"), { answer: "not sure", missing: ["react"] });
	const same = steam({ files: { c: null } });
	same.names.c = { again: same.names.b.eo };
	assert.equal(await answer(same, "react"), "found", "the same part under two names is one part");
});

test("a missing part is told apart from one that is only late", async () => {
	const early = steam({ started: false, files: { b: {} } });
	assert.equal(await answer(early, "react"), "not loaded yet");
	assert.equal(await answer(early, "games"), "not loaded yet");
	assert.equal(await answer(early, "router"), "not loaded yet");
	const none = steam({ files: { b: {} } });
	assert.equal(await answer(none, "react"), "not found");
	const shut = steam({ window: false });
	assert.equal(await answer(shut, "router"), "not loaded yet", "Steam has not opened its window");
	const changed = steam({ routes: ["/settings", "/a", "/b"] });
	assert.equal(await answer(changed, "router"), "not found");
});

test("two routers are not one", async () => {
	const s = steam();
	const top = s.w.document.getElementById("root")["__reactContainer$x"].stateNode.current;
	const twin = { memoizedProps: { children: [GAME, "/x", "/y"].map(p => ({ props: { path: p } })) }, return: top };
	top.child.sibling = twin;
	assert.equal(await answer(s, "router"), "not sure");
});

test("a part that fails its test is not used", async () => {
	const s = steam({ files: { library: { ct: handedOut(() => ({ createRoot: () => "something else" })) } } });
	assert.equal(await answer(s, "drawing"), "not found");
	const hollow = steam({ files: { b: { eo: handedOut(() => ({ ...react(), isValidElement: () => false })), x: handedOut(page) } } });
	assert.equal(await answer(hollow, "react"), "not found");
});

test("only files that ran before Steam's main file are asked for, by their exact address", async () => {
	const s = steam({ files: { later: { t: handedOut(react) } }, late: ["later"] });
	assert.equal(await answer(s, "react"), "found");
	assert.ok(s.asked.every(u => u.startsWith("https://steamloopback.host/") && u.includes("?contenthash=")));
	assert.ok(!s.asked.some(u => u.includes("later")), s.asked.join());
	await s.layout.needs("rooms");
	assert.equal(s.asked.length, 3, "each file is asked for once");
});

test("a part that belongs to a page is waited for until that page has been open, without polling", async () => {
	const table = structuredClone(TABLE);
	table.parts.details = { what: "made up", kind: "global", path: "madeUp", has: { go: "function" }, when: "page:" + GAME };
	const s = steam();
	const layout = createFrameyLayout({ window: s.w, table, importFile: async () => ({}), wait: fn => (s.pending.push(fn), () => {}) });
	assert.equal((await layout.find("details")).answer, "not loaded yet");
	let said = null;
	layout.whenLoaded("details").then(x => (said = x.answer));
	const settle = async () => { for (let n = 0; n < 20; n++) await null; await new Promise(r => setTimeout(r, 0)); };
	await settle();
	assert.equal(s.pending.length, 0, "nothing runs while the page is not open");
	s.way.turn("/library/app/7");
	await settle();
	assert.equal(said, null, "Steam gets a moment to load the file");
	assert.equal(s.pending.length, 1);
	s.w.madeUp = { go() {} };
	s.pending.shift()();
	await settle();
	assert.equal(said, "found");
	assert.equal(s.ears.size, 0, "no listener stays in Steam");
	delete s.w.madeUp;
	layout.recheck();
	assert.equal((await layout.find("details")).answer, "not found", "the page was open, so now it is really gone");
});

test("who can end the wait also has a part looked for again that is not there yet", async () => {
	const s = steam({ routes: ["/settings", "/a", "/b"] }); // Its window is there, and not all is drawn in it.
	const settle = async () => { for (let n = 0; n < 20; n++) await null; await new Promise(r => setTimeout(r, 0)); };
	let said = null, quit = null;
	const wait = () => s.layout.whenLoaded("router", end => (quit = end)).then(x => (said = x.answer));
	wait();
	await settle();
	assert.equal(said, null);
	s.draw([GAME, "/library/home"]);
	s.pending.shift()();
	await settle();
	assert.equal(said, "found");
	s.layout.forget("router");
	s.draw(["/settings"]);
	said = null;
	wait();
	for (let n = 0; n < 9 && !said; n++) { await settle(); s.pending.shift()?.(); }
	assert.equal(said, "not found", "not for ever");
	said = null;
	wait();
	await settle();
	assert.equal(s.ears.size, 1);
	quit();
	await settle();
	assert.equal(said, "not loaded yet");
	assert.deepEqual([s.ears.size, s.pending.length], [0, 0]);
});

test("a Steam in which each search takes too long is not searched for ever", async () => {
	const s = steam();
	const root = s.w.document.getElementById("root")["__reactContainer$x"].stateNode.current;
	for (let n = 0; n < 2500; n++) root.child = { memoizedProps: {}, return: root, sibling: root.child };
	let clock = 0, looks = 0, said = null;
	s.w.performance.now = () => (clock += 500);
	const settle = async () => { for (let n = 0; n < 20; n++) await null; await new Promise(r => setTimeout(r, 0)); };
	const wait = () => { said = null; s.layout.whenLoaded("router", () => {}).then(x => (said = x.answer)); };
	const go = async () => { looks = 0; for (await settle(); s.pending.length; await settle()) { looks++; s.pending.shift()(); } };
	wait();
	await go();
	assert.deepEqual([said, looks, s.ears.size], ["not loaded yet", 4, 0], "after the last look it is said, and nobody listens");
	/* Before Steam's window is there, it goes on: that is what is waited for. */
	const { WindowStore } = s.w.SteamUIStore;
	s.w.SteamUIStore.WindowStore = {};
	wait();
	await go();
	assert.equal(said, null);
	s.w.SteamUIStore.WindowStore = WindowStore;
	s.w.performance.now = () => 0;
	s.layout.again();
	await go();
	assert.equal(said, "found");
});

test("a page whose address has to fit exactly is not open at a longer one", () => {
	const s = steam();
	s.way.turn("/a/b");
	assert.deepEqual([s.layout.isAt("/a"), s.layout.isAt("/a", true), s.layout.isAt("/a/:x", true)], [true, false, true]);
});

test("place says which page is open, and nothing when it cannot be read", async () => {
	const s = steam();
	assert.equal(s.layout.place(), "/library/home");
	s.way.turn("/library/app/7");
	assert.equal(s.layout.place(), "/library/app/7");
	s.way.location = null;
	assert.equal(s.layout.place(), null);
});

test("turning pages is told, and dispose takes every listener out of Steam", async () => {
	const s = steam(), seen = [];
	const stop = s.layout.onTurn(p => seen.push(p));
	s.layout.onTurn(() => { throw new Error("made up"); });
	s.way.turn("/settings");
	assert.deepEqual(seen, ["/settings"]);
	stop();
	s.way.turn("/library/home");
	assert.deepEqual(seen, ["/settings"]);
	assert.equal(s.ears.size, 1);
	s.layout.dispose();
	assert.equal(s.ears.size, 0);
	assert.equal(await answer(s, "react"), "not found", "a closed layout knows nothing");
});

test("nothing it meets can make it fail: a getter that throws, a file that cannot be read", async () => {
	const s = steam();
	Object.defineProperty(s.w, "appStore", { get() { throw new Error("made up"); } });
	assert.equal(await answer(s, "games"), "not found");
	const broken = createFrameyLayout({ window: s.w, table: TABLE, importFile: async () => { throw new Error("made up"); }, wait: () => () => {} });
	assert.equal((await broken.find("react")).answer, "not found");
	assert.equal((await broken.find("no such part")).answer, "not found");
});

test("now answers at once for a part with a name in the page, and tells a window that is late from one that changed", () => {
	const s = steam();
	assert.equal(s.layout.now("games").answer, "found");
	assert.equal(s.layout.now("main-window").value.m_history, s.way);
	assert.equal(s.layout.now("react").answer, "not found", "a part that a file hands out needs find()");
	assert.equal(s.layout.now("no such part").answer, "not found");
	delete s.w.appStore.GetAppOverviewByAppID;
	assert.equal(s.layout.now("games").answer, "not found");
	s.w.SteamUIStore.WindowStore = {};
	assert.equal(s.layout.now("main-window").answer, "not loaded yet");
	s.w.SteamUIStore.WindowStore = { GamepadUIMainWindowInstance: { BrowserWindow: {} } };
	assert.equal(s.layout.now("main-window").answer, "not found");
	Object.defineProperty(s.w, "appStore", { get() { throw new Error("made up"); } });
	assert.equal(s.layout.now("games").value, undefined);
	s.layout.dispose();
	assert.equal(s.layout.now("main-window").answer, "not found");
});

test("every feature names parts of the table", () => {
	for (const [name, parts] of Object.entries(TABLE.features)) for (const part of parts) assert.ok(TABLE.parts[part], name + ": " + part);
	for (const [name, part] of Object.entries(TABLE.parts)) assert.ok(part.what && /^(start|window|page:\/.+)$/.test(part.when), name);
});
