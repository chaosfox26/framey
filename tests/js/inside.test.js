"use strict";
/* fy-inside.js in a made-up Steam page: Valve's own menus, and the React parts around an element. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const { ROOT, makeDom } = require("./harness");
/* React is a test tool that lies beside jsdom, the same version as Steam's. */
const tools = name =>
	require(process.env.FRAMEY_JSDOM ? require.resolve(name, { paths: [process.env.FRAMEY_JSDOM] }) : name);

const NAMES = { SETTINGS_STORE: "settingsStore", VALVE_FLAG: "bIsValveEmail" };
const SOURCE = fs
	.readFileSync(path.join(ROOT, "fy-inside.js"), "utf8")
	.trim()
	.replace(/;$/, "")
	.replace(/@(\w+)@/g, (all, name) => NAMES[name] || all);
/* Steam keeps the store like this: a getter on the class, and a new object when a setting changes. */
const steam = (t, email = false) => {
	const env = makeDom();
	t.after(() => env.window.close());
	const w = env.window;
	w.eval(
		`window.settingsStore = new (class { m_Settings = { bIsValveEmail: ${email}, other: 7 }; get settings() { return this.m_Settings; } })()`,
	);
	env.ask = want => {
		const { ok, ...rest } = JSON.parse(w.eval(`JSON.stringify((${SOURCE})(${JSON.stringify(want)}))`));
		assert.equal(ok, true, "fy_steam_page.py takes only an answer with ok");
		return rest;
	};
	return env;
};
const fiber = (window, name, props, up, element) => {
	const type = typeof name === "string" ? window.eval(`(function ${name}(){})`) : name;
	return {
		type,
		memoizedProps: props,
		return: up,
		stateNode: element || null,
		memoizedState: { memoizedState: 5, next: null },
	};
};

test("looking changes nothing in Steam's page", t => {
	const { window, ask } = steam(t);
	const before = Object.getOwnPropertyNames(window).length;
	assert.deepEqual(ask({}), { valve: false, react: false });
	assert.equal(Object.getOwnPropertyNames(window).length, before);
	assert.deepEqual(Object.getOwnPropertyNames(window.settingsStore), ["m_Settings"]);
});
test("Valve's menus stay on when Steam replaces its settings, and go away without a trace", t => {
	const { window, ask } = steam(t);
	const store = window.settingsStore;
	assert.equal(ask({ valve: true }).valve, true);
	assert.equal(store.settings.bIsValveEmail, true);
	assert.equal(store.settings.other, 7);
	store.m_Settings = { bIsValveEmail: false, other: 8 };
	assert.equal(store.settings.bIsValveEmail, true);
	assert.equal(store.settings.other, 8);
	assert.equal(store.settings, store.settings, "one object as long as Steam keeps one");
	assert.equal(ask({ valve: false }).valve, false);
	assert.equal(store.settings.bIsValveEmail, false);
	assert.deepEqual(Object.getOwnPropertyNames(store), ["m_Settings"]);
});
test("off gives back what Steam itself said", t => {
	const { window, ask } = steam(t, true);
	ask({ valve: true });
	ask({ valve: false });
	assert.equal(window.settingsStore.settings.bIsValveEmail, true);
});
test("the menus go away at once, also when Steam has replaced its settings meanwhile", t => {
	const { window, ask } = steam(t);
	const store = window.settingsStore;
	ask({ valve: true });
	/* Steam draws again when a setting changes, and only then. So the settings it has now must be seen to change. */
	const heard = [];
	const now = { bIsValveEmail: false };
	store.m_Settings = new window.Proxy(now, {
		set: (to, key, value) => {
			if (to[key] !== value) heard.push(value);
			to[key] = value;
			return true;
		},
	});
	ask({ valve: false });
	assert.deepEqual(heard, [true, false]);
	assert.equal(now.bIsValveEmail, false);
});
test("settings that do not name the choice for an ordinary account get it, and lose it again", t => {
	const { window, ask } = steam(t);
	const store = window.settingsStore;
	store.m_Settings = { other: 7 };
	assert.equal(ask({ valve: true }).valve, true);
	assert.equal(store.settings.bIsValveEmail, true);
	ask({ valve: false });
	assert.deepEqual(Object.keys(store.m_Settings), ["other"]);
});
test("turning off what is not on says nothing, also where Steam has no such setting", t => {
	const { window, ask } = steam(t);
	delete window.settingsStore;
	assert.deepEqual(ask({ valve: false, react: false }), { valve: false, react: false });
});
test("a Steam without this setting is left alone, and it is said", t => {
	const { window, ask } = steam(t);
	delete window.settingsStore;
	const reply = ask({ valve: true });
	assert.equal(reply.valve, false);
	assert.match(reply.missing, /Steam/);
});
test("a Steam that keeps the settings on the store itself does not lose them", t => {
	const { window, ask } = steam(t);
	window.eval("window.settingsStore = { settings: { bIsValveEmail: false, other: 7 } }");
	const reply = ask({ valve: true });
	assert.equal(reply.valve, false);
	assert.match(reply.missing, /in another way/);
	ask({ valve: false });
	assert.equal(window.settingsStore.settings.other, 7);
});
test("FrameyReact names the parts around an element, nearest first", t => {
	const { window, ask } = steam(t);
	const { document } = window;
	document.body.innerHTML = "<div id=root><p id=clock>12:00</p></div>";
	const [root, clock] = [document.getElementById("root"), document.getElementById("clock")];
	const page = fiber(window, "HomePage", { title: "Home" }, null);
	const memo = fiber(window, { type: window.eval("(function Clock(){})") }, { time: "12:00" }, page);
	const tag = { type: "p", memoizedProps: { id: "clock" }, return: memo, stateNode: clock };
	page.child = memo;
	memo.child = tag;
	page.return = { type: null, child: page, return: null };
	root["__reactContainer$x1"] = page.return;
	clock["__reactFiber$x1"] = tag;
	assert.equal(ask({ react: true }).react, true);
	const react = window.FrameyReact;
	assert.deepEqual(
		[...react.of(clock)].map(x => x.name),
		["Clock", "HomePage"],
	);
	assert.equal(react.of("#clock")[0].props.time, "12:00");
	assert.deepEqual([...react.of("#clock")[0].state], [5]);
	assert.equal(react.of("#clock")[0].element, clock);
	assert.deepEqual(
		[...react.find("home")].map(x => x.name),
		["HomePage"],
	);
	assert.deepEqual([...react.of("#nothing")], []);
	assert.equal(ask({ react: false }).react, false);
	assert.equal(window.FrameyReact, undefined);
});
/* As in Steam: the shared page draws into a window that has no root of its own. */
test("with real React: find reaches every part from a window that Steam only draws into", async t => {
	const { window, ask } = steam(t);
	const { document } = window;
	Object.assign(globalThis, { window, document, IS_REACT_ACT_ENVIRONMENT: true });
	t.after(() => ["window", "document", "IS_REACT_ACT_ENVIRONMENT"].forEach(name => delete globalThis[name]));
	const { act, createElement: h } = tools("react");
	const { createPortal } = tools("react-dom");
	const { createRoot } = tools("react-dom/client");
	const Clock = ({ time }) => h("p", { id: "clock" }, time);
	const Shelf = () => h("i", null, "shelf");
	const Steam = () => h("div", null, h(Shelf), createPortal(h(Clock, { time: "12:00" }), document.body));
	const holder = document.createElement("div"); /* In Steam's shared page, so not to be found in this one. */
	const root = createRoot(holder);
	await act(async () => root.render(h(Steam)));
	t.after(() => act(async () => root.unmount()));
	ask({ react: true });
	const react = window.FrameyReact;
	assert.deepEqual(
		[...react.of("#clock")].map(x => x.name),
		["Clock", "Steam"],
	);
	assert.deepEqual(
		[...react.find("shelf")].map(x => x.name),
		["Shelf"],
	);
	assert.equal(react.find("Clock")[0].element.id, "clock");
});
