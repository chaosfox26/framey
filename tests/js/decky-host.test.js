"use strict";
// Runs the exact Framey-owned host factory with synthetic in-memory realm/DOM.
// This is not a browser or React runtime and loads only this test's IIFE factory.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const createFrameyDeckyHost = require("./decky-compat-source.cjs").loadHost();
function harness(more = {}, calls = {}) {
	const counts = {
		dismount: 0,
		frameRemoved: 0,
		rootUnmount: 0,
		viewDisposed: 0,
		menuDisposed: 0,
		sidebarDisposed: 0,
		observerDisconnected: 0,
		apiUnregister: 0,
	};
	let unmounting;
	class Target {
		addEventListener() {}
		removeEventListener() {}
	}
	class Observer {
		observe() {}
		disconnect() {
			counts.observerDisconnected++;
		}
	}
	const main = {},
		metrics = { clientHeight: 600, clientWidth: 800, scrollHeight: 600, scrollWidth: 800 };
	const innerDoc = {
		documentElement: { ...metrics, addEventListener() {} },
		addEventListener() {},
		body: {},
		scrollingElement: { ...metrics },
		open() {},
		write() {},
		close() {},
		querySelector(q) {
			assert.equal(q, "main");
			return main;
		},
	};
	const realm = new Target();
	Object.assign(realm, {
		document: innerDoc,
		navigator: { language: "en" },
		EventTarget: Target,
		MutationObserver: Observer,
		Promise,
		URL: {
			createObjectURL() {
				throw new Error("No module URL should be requested");
			},
			revokeObjectURL() {},
		},
		setTimeout() {
			throw new Error("No timers expected in this harness");
		},
		clearTimeout() {},
		setInterval() {
			throw new Error("No intervals expected in this harness");
		},
		clearInterval() {},
		requestAnimationFrame() {
			throw new Error("No animation expected in this harness");
		},
		cancelAnimationFrame() {},
		dismount() {
			counts.dismount++;
		},
	});
	realm.window = realm;
	const context = vm.createContext(realm);
	realm.eval = source => vm.runInContext(source, context, { timeout: 1000 });
	const frame = {
		style: {},
		contentWindow: realm,
		remove() {
			counts.frameRemoved++;
		},
	};
	const ownerWindow = {
		innerHeight: 600,
		getComputedStyle() {
			return { flexGrow: "0", paddingTop: "0", paddingBottom: "0" };
		},
	};
	const ownerDoc = {
		defaultView: ownerWindow,
		documentElement: { lang: "en" },
		createElement(tag) {
			assert.equal(tag, "iframe");
			return frame;
		},
	};
	const container = {
		ownerDocument: ownerDoc,
		parentElement: null,
		clientHeight: 600,
		getBoundingClientRect() {
			return { top: 0 };
		},
		append(value) {
			assert.equal(value, frame);
		},
	};
	const React = {
		createElement: (type, props, ...children) => ({ type, props, children }),
		Component: class {},
		forwardRef: fn => fn,
		createContext: value => ({ value }),
	};
	const view = {
		React,
		ReactDOM: {
			createRoot(node) {
				assert.equal(node, main);
				return {
					render() {},
					unmount() {
						counts.rootUnmount++;
						unmounting();
					},
				};
			},
		},
		dispose() {
			counts.viewDisposed++;
		},
	};
	function shared(suffix) {
		return this.tag + suffix;
	}
	shared.custom = { kind: "own-fixture" };
	shared.render = () => "render-marker";
	const nav = { tag: "B", shared };
	const router = { tag: "A", shared, alias: shared, Navigation: nav };
	function Menu() {}
	function MenuItem() {}
	function SidebarNavigation() {}
	const menu = {
		Menu,
		MenuItem,
		showContextMenu() {},
		closeAll() {},
		status() {
			return { disposed: false };
		},
		dispose() {
			counts.menuDisposed++;
		},
	};
	const sidebar = {
		SidebarNavigation,
		status() {
			return {};
		},
		dispose() {
			counts.sidebarDisposed++;
		},
	};
	const api = {
		call() {
			throw new Error("No backend calls authorized by this harness");
		},
		events: {
			on() {
				throw new Error("No subscriptions expected");
			},
		},
		cleanup(fn) {
			return () => {
				counts.apiUnregister++;
			};
		},
		...calls,
	};
	const host = createFrameyDeckyHost(api, {
		name: "OwnFixture",
		router,
		createViewRuntime: () => view,
		createMenus: () => menu,
		createSidebar: () => sidebar,
		...more,
	});
	const state = { host, realm, container, router, nav, shared, counts, Menu, MenuItem, SidebarNavigation, api };
	unmounting = () => state.onUnmount?.();
	return state;
}
async function loaded() {
	const state = harness();
	await state.host.load("(()=>({content:null,onDismount(){window.dismount();}}))", "iife", state.container);
	assert.equal(state.host.status().panel, "mounted");
	state.modern = state.realm.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit.connect(
		2,
		"OwnFixture",
	);
	return state;
}
test("same callable on distinct provider receivers returns each actual receiver", async () => {
	const s = await loaded();
	try {
		const a = s.modern.routerHook.shared,
			b = s.realm.DFL.Navigation.shared;
		assert.equal(a("!"), "A!");
		assert.equal(b("?"), "B?");
		assert.notEqual(a, b);
	} finally {
		s.host.dispose();
	}
});
test("same receiver callable remains stable across aliases and repeat access with copied properties", async () => {
	const s = await loaded();
	try {
		const first = s.modern.routerHook.shared;
		assert.equal(first, s.modern.routerHook.shared);
		assert.equal(first, s.modern.routerHook.alias);
		assert.equal(first.custom, s.shared.custom);
		assert.equal(first.render, s.shared.render);
		assert.notEqual(first, s.shared);
		assert.equal(first.call({ tag: "wrong" }, "!"), "A!");
	} finally {
		s.host.dispose();
	}
});
test("replacing and restoring a method reuses its original receiver-owned wrapper", async () => {
	const s = await loaded();
	try {
		const a = s.modern.routerHook.shared;
		function replacement(value) {
			return this.tag + " new " + value;
		}
		replacement.custom = 17;
		s.router.shared = replacement;
		const changed = s.modern.routerHook.shared;
		assert.notEqual(changed, a);
		assert.equal(changed("x"), "A new x");
		assert.equal(changed.custom, 17);
		s.router.shared = s.shared;
		assert.equal(s.modern.routerHook.shared, a);
		assert.equal(s.realm.DFL.Navigation.shared("y"), "By");
	} finally {
		s.host.dispose();
	}
});
test("identity-sensitive menu and sidebar functions bypass binding unchanged", async () => {
	const s = await loaded();
	try {
		assert.equal(s.realm.DFL.Menu, s.Menu);
		assert.equal(s.realm.DFL.MenuItem, s.MenuItem);
		assert.equal(s.realm.DFL.SidebarNavigation, s.SidebarNavigation);
		assert.equal(s.realm.DFL.Menu, s.realm.DFL.Menu);
	} finally {
		s.host.dispose();
	}
});
test("disposal remains idempotent with exact lifecycle cleanup and connection rejection", async () => {
	const s = await loaded();
	const before = s.modern.routerHook.shared;
	s.host.dispose();
	s.host.dispose();
	assert.equal(s.host.status().panel, "disposed");
	assert.deepEqual(s.counts, {
		dismount: 1,
		frameRemoved: 1,
		rootUnmount: 1,
		viewDisposed: 1,
		menuDisposed: 1,
		sidebarDisposed: 0,
		observerDisconnected: 1,
		apiUnregister: 1,
	});
	assert.throws(
		() =>
			s.realm.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit.connect(2, "OwnFixture"),
		/disposed/,
	);
	// Preserve current host contract: a retained supplied function is not revoked.
	assert.equal(before(" retained"), "A retained");
	await assert.rejects(s.host.load("(()=>({content:null}))", "iife", s.container), /disposed/);
});
test("provider binding keeps synchronous throws and asynchronous result identity unchanged", async () => {
	const s = await loaded();
	try {
		const originalFailure = new Error("own provider failure");
		s.router.failure = function () {
			assert.equal(this, s.router);
			throw originalFailure;
		};
		assert.throws(
			() => s.modern.routerHook.failure(),
			error => error === originalFailure,
		);
		const result = Promise.resolve("own provider result");
		s.nav.async = function (value) {
			assert.equal(this, s.nav);
			assert.equal(value, 42);
			return result;
		};
		assert.equal(s.realm.DFL.Navigation.async(42), result);
		assert.equal(await result, "own provider result");
	} finally {
		s.host.dispose();
	}
});
test("reverse access order and mutable receiver state remain independent", async () => {
	const s = await loaded();
	try {
		const b = s.realm.DFL.Navigation.shared,
			a = s.modern.routerHook.shared;
		assert.equal(b("!"), "B!");
		assert.equal(a("?"), "A?");
		s.router.tag = "A2";
		s.nav.tag = "B2";
		assert.equal(a("!"), "A2!");
		assert.equal(b("?"), "B2?");
	} finally {
		s.host.dispose();
	}
});
test("a closing page may send its last calls, from onDismount and from React clean-up, and none after", async () => {
	const s = harness(),
		sent = [];
	s.api.call = async (method, { args }) => {
		sent.push([method, ...args]);
		return null;
	};
	await s.host.load(
		"(api=>({content:null,onDismount(){window.dismount();for(let i=1;i<=12;i++)window.save('dismount '+i);}}))",
		"iife",
		s.container,
	);
	const modern = s.realm.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit.connect(
		2,
		"OwnFixture",
	);
	const refused = [];
	s.realm.save = from => modern.call("save", from).catch(error => refused.push(error.message));
	s.onUnmount = () => s.realm.save("clean-up");
	s.host.dispose();
	const all = [...Array.from({ length: 12 }, (_, i) => ["save", "dismount " + (i + 1)]), ["save", "clean-up"]];
	assert.deepEqual(sent, all, "all in order, though only eight are asked at once");
	await new Promise(setImmediate);
	assert.equal(refused.length, 13, "Nobody is left to hear the answers");
	await s.realm.save("too late");
	assert.equal(sent.length, 13);
	assert.equal(s.counts.dismount, 1);
	assert.equal(s.counts.rootUnmount, 1);
});
test("Framey's own sentence goes to the page, and the plugin's Python part hears only of one that was shown", async () => {
	const said = [],
		sent = [],
		heard = new Map();
	let shown;
	const events = { on: (name, fn) => (heard.set(name, fn), () => heard.delete(name)) };
	const s = harness({ onNews: (text, seen) => (said.push(text), (shown = seen)) }, { events });
	s.api.call = async (...what) => void sent.push(what);
	const tell = heard.get("decky.framey.news");
	tell("moved");
	assert.deepEqual([said, sent], [["moved"], []]);
	shown();
	assert.deepEqual(sent, [["framey_news", { heard: true }]]);
	s.host.dispose();
	assert.equal(heard.size, 0);
	tell("too late");
	shown();
	assert.deepEqual([said.length, sent.length], [1, 1]);
});
test("the oldest call answers with what to use instead, and the page goes on", async () => {
	const s = harness();
	await s.host.load("(api=>(window.own=api,{content:null}))", "iife", s.container);
	const answer = await s.realm.own.callServerMethod("http_request", {});
	assert.equal(answer.success, false);
	assert.match(answer.result, /serverAPI\.fetchNoCors/);
	assert.ok(s.host.status().unsupported.includes("serverAPI.callServerMethod"));
});
