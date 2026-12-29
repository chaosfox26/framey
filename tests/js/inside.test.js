"use strict";
/* fy-inside.js in a made-up Steam page: Valve's own menus, and the React parts around an element. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const { ROOT, makeDom } = require("./harness");

const SOURCE = fs.readFileSync(path.join(ROOT, "fy-inside.js"), "utf8").trim().replace(/;$/, "");
/* Steam keeps the store like this: a getter on the class, and a new object when a setting changes. */
const steam = (t, email = false) => {
	const env = makeDom();
	t.after(() => env.window.close());
	const w = env.window;
	w.eval(
		`window.settingsStore = new (class { m_Settings = { bIsValveEmail: ${email}, other: 7 }; get settings() { return this.m_Settings; } })()`,
	);
	env.ask = want => JSON.parse(w.eval(`JSON.stringify((${SOURCE})(${JSON.stringify(want)}))`));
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
	root["__reactContainer$x1"] = { type: null, child: page, return: null };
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
