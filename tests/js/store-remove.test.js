"use strict";
/* Remove in the Store: the question from Plugins, and afterwards the same place in the Store, in Framey's first window
   and in the larger Store behind "All details". */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { open, plugin, settle } = require("./home-fixture");
const { boot, entry } = require("./catalog-window-fixture.cjs");

const NAMES = ["Rain Window", "Desk Lamp", "Night Clock", "Tide Table", "Wrist Map", "Bird Song"];
const LARGE = ["fy-ui.js", "fy-page-kit.js", "fy-store-data.js", "fy-store-job.js", "fy-store-view.js", "fy-store-window.js", "fy-store-panel.js", "fy-catalog.js"];
const idOf = name => name.toLowerCase().replace(" ", "-");
const RAIN = idOf(NAMES[0]);
/* A service that knows what is installed, and says so in the list and in the Store. */
const service = (here = NAMES, more = {}) => {
	const state = { here: here.map(idOf) };
	const row = name => ({
		id: idOf(name),
		name,
		version: "1.0.0",
		description: "Made up.",
		identity: "a".repeat(64),
		eligible: !state.here.includes(idOf(name)),
		installed: state.here.includes(idOf(name)),
		compat: { state: "ok" },
	});
	return Object.assign(state, {
		answers: {
			list: () => NAMES.filter(name => state.here.includes(idOf(name))).map(name => plugin(idOf(name), name)),
			catalog_sources: { source: { id: "stable" } },
			catalog_list: () => ({ rows: NAMES.map(row), total: NAMES.length, origin: "network" }),
			catalog_details: arg => ({ entry: row(NAMES.find(name => idOf(name) === arg.id)), origin: "network" }),
			uninstall: ({ id }) => {
				state.here = state.here.filter(x => x !== id);
				return { ok: true };
			},
			...more,
		},
	});
};
const rebuilt = env => ({ memory: { ...env.window.localStorage }, session: { ...env.window.sessionStorage } });
const whole = env => env.document.body.textContent;

const inStore = async (t, name = NAMES[0], { state = service(), ...options } = {}) => {
	const env = await open(t, state.answers, options);
	await env.press("Store");
	while (!env.find(new RegExp("^" + name))) await env.press("Next page");
	await env.press(new RegExp("^" + name));
	return Object.assign(env, { state });
};
const removes = env => env.sent("uninstall").map(call => ({ ...call.arg }));

test("two presses remove a plugin from its page in the Store, and there it can be installed again", async t => {
	const env = await inStore(t);
	await env.press("Remove");
	assert.match(env.said(), /Remove this plugin\?/);
	assert.match(env.said(), /Rain Window/);
	assert.ok(env.find("Delete its settings too", "switch"));
	assert.equal(removes(env).length, 0);
	await env.press("Remove");
	assert.deepEqual(removes(env), [{ id: RAIN, purge: false }]);
	assert.match(env.said(), /Rain Window was removed/);
	assert.ok(env.find("Install"), env.said());
	assert.ok(!env.find("Remove"));
});

test("Back then leads to the page of the list where it stands, also in the window that comes next", async t => {
	const env = await inStore(t, "Bird Song");
	await env.press("Remove");
	await env.press("Remove");
	const next = await open(t, env.state.answers, rebuilt(env));
	for (const each of [env, next]) {
		assert.match(each.said(), /Bird Song was removed/);
		assert.ok(each.find("Install"));
		await each.press("Back");
		assert.ok(each.find(/^Bird Song/) && each.find(/^Tide Table/), "the second page: " + each.said());
	}
	const later = await open(t, env.state.answers, rebuilt(next));
	assert.doesNotMatch(whole(later), /was removed/, "it is told once");
});

test("Keep it, Back and the switch stay with the Store, and Remove asks for what the switch says", async t => {
	const env = await inStore(t);
	for (const way of ["Keep it", "Back"]) {
		await env.press("Remove");
		await env.press("Delete its settings too", "switch");
		assert.match(env.said(), /They cannot be brought back/);
		await env.press(way);
		assert.ok(env.find("Manage"), env.said());
	}
	assert.equal(removes(env).length, 0);
	await env.press("Remove");
	await env.press("Delete its settings too", "switch");
	await env.press("Remove");
	assert.deepEqual(removes(env), [{ id: RAIN, purge: true }]);
	assert.ok(env.find("Install"));
});

test("Manage stays the one filled button and the first for the keys, and Remove stands where Keep it will be", async t => {
	const env = await inStore(t);
	const filled = [...env.box().querySelectorAll(".fyh-go,.fyh-stop")].map(e => e.textContent);
	assert.deepEqual(filled, ["Manage"]);
	assert.equal(env.box().querySelector(".fyh-foot .fyh-b").textContent, "Manage");
	assert.equal(env.find("Remove").style.order, "-1");
});

test("the second half of a double press removes nothing", async t => {
	const env = await inStore(t);
	env.load("fy-page-kit.js");
	const at = Math.ceil(env.window.performance.now());
	env.window.performance.now = () => at;
	await env.press("Remove");
	env.find("Remove").dispatchEvent(new env.window.MouseEvent("click", { bubbles: true, cancelable: true, detail: 2 }));
	await settle();
	assert.equal(removes(env).length, 0);
});

test("the key that opened the question does not answer it: it stands on Keep it", async t => {
	const env = await inStore(t);
	env.find("Remove").focus();
	await env.press("Remove");
	assert.match(env.said(), /Remove this plugin\?/);
	assert.equal(env.document.activeElement.textContent, "Keep it");
	env.document.activeElement.click();
	await settle();
	assert.equal(removes(env).length, 0);
});

test("somebody who searched finds the same words again after a removal, also in the next window", async t => {
	const env = await open(t, service().answers);
	const type = async words => {
		const field = env.box().querySelector(".fyh-field");
		field.value = words;
		field.dispatchEvent(new env.window.Event("input"));
		await settle();
	};
	await env.press("Store");
	await env.press("Search");
	await type("bird");
	await env.press(/^Bird Song/);
	await env.press("Remove");
	await env.press("Remove");
	const next = await open(t, env.replies, rebuilt(env));
	for (const each of [env, next]) {
		assert.ok(each.find("Install"), each.said());
		await each.press("Back");
		assert.equal(each.box().querySelector(".fyh-field").value, "bird");
		assert.ok(each.find(/^Bird Song/) && !each.find(/^Tide Table/), each.said());
	}
});

test("only Fan Control's question says that the App has to bring it back", async t => {
	for (const [id, name, says] of [
		["fan", "Fan Control", true],
		[RAIN, NAMES[0], false],
	]) {
		const env = await open(t, { list: [plugin(id, name)] });
		await env.press(new RegExp("^" + name));
		await env.press("More for " + name);
		await env.press(/^Remove/);
		assert.match(env.said(), /Remove this plugin\?/);
		assert.equal(env.said().includes("Only the Framey app on your computer can add it again."), says);
	}
});

test("a plugin that went meanwhile is not asked about: the Store says so and offers Install", async t => {
	const env = await inStore(t);
	env.state.here = [];
	await env.press("Remove");
	assert.match(env.said(), /That plugin is no longer installed/);
	assert.ok(env.find("Install"));
	assert.equal(removes(env).length, 0);
});

test("what could not be done is told with its reason, and leads back to the Store", async t => {
	const BUSY = "Busy: another check or update is running";
	const env = await inStore(t, NAMES[0], { state: service(NAMES, { uninstall: { busy: true, error: BUSY } }) });
	await env.press("Remove");
	await env.press("Remove");
	assert.ok(env.said().includes(BUSY));
	assert.ok(env.find("Try again"));
	await env.press("Back");
	assert.ok(env.find("Manage"));
});

test("what was left behind is told first, and Done leads to the Store, also in the next window", async t => {
	const LEFT = "rain-window was removed, but its data could not be: the made-up disk is full";
	const state = service();
	state.answers.uninstall = ({ id }) => {
		state.here = state.here.filter(x => x !== id);
		return { ok: true, warning: LEFT };
	};
	const env = await inStore(t, NAMES[0], { state });
	await env.press("Remove");
	await env.press("Remove");
	const next = await open(t, state.answers, rebuilt(env));
	for (const each of [env, next]) {
		assert.ok(each.said().includes(LEFT));
		await each.press("Done");
		assert.ok(each.find("Install"), each.said());
		assert.ok(!each.said().includes(LEFT));
	}
});

test("a plugin that is not installed, or is just being installed, has no Remove", async t => {
	const env = await inStore(t, NAMES[0], { state: service([], { catalog_install: null }) });
	assert.ok(!env.find("Remove"));
	await env.press("Install");
	assert.ok(!env.find("Remove"));
});

/* The larger Store. It is another page of the same window. */
const large = async (t, state = service(), options = {}) => {
	const env = await open(t, state.answers, { more: LARGE, ...options });
	env.page = () => env.document.querySelector("[data-catalog-window]");
	env.has = name => [...env.page().querySelectorAll('[role="button"]')].find(e => e.getAttribute("aria-label") === name);
	env.tap = async name => {
		assert.ok(env.has(name), "there is " + name + " in: " + env.page().textContent);
		env.has(name).click();
		await settle();
	};
	return Object.assign(env, { state });
};
const toDetails = async (env, name) => {
	env.window.Framey.open("#discover");
	await settle();
	while (!env.has("Details: " + name)) await env.tap("Next page");
	await env.tap("Details: " + name);
};

test("the larger Store asks the same question, and comes back to the plugin's page there", async t => {
	const env = await large(t);
	await toDetails(env, "Bird Song");
	assert.equal(env.page().querySelectorAll(".fys-go").length, 1);
	await env.tap("Remove Bird Song");
	assert.match(env.said(), /Remove this plugin\?/);
	await env.press("Keep it");
	assert.ok(env.has("Manage Bird Song"));
	await env.tap("Remove Bird Song");
	await env.press("Remove");
	assert.deepEqual(removes(env), [{ id: idOf("Bird Song"), purge: false }]);
	assert.ok(env.has("Install Bird Song"), env.page().textContent);
	assert.match(whole(env), /Bird Song was removed/);
	const next = await large(t, env.state, rebuilt(env));
	next.window.Framey.open("#discover");
	await settle();
	assert.ok(next.has("Install Bird Song"), "the window that comes next opens at the same place");
	await next.tap("Back");
	assert.ok(next.has("Details: Bird Song"), "and Back leads to where it stands in the list");
	next.window.Framey.open("#home");
	await settle();
	next.window.Framey.open("#discover");
	await settle();
	assert.ok(next.has("Search"), "the place is used up");
});

test("opened from the first window, the larger Store still leads back there", async t => {
	const env = await large(t);
	await env.press("Store");
	await env.press(/^Rain Window/);
	await env.press("All details");
	await env.tap("Remove Rain Window");
	await env.press("Remove");
	assert.ok(env.has("Install Rain Window"));
	await env.tap("Back");
	assert.match(env.said(), /Plugins.*Store.*Settings/);
	assert.ok(env.find(/^Rain Window/), "the Store's list, where it began: " + env.said());
});

test("the larger Store says plainly when the plugin went meanwhile, and what was left behind", async t => {
	const LEFT = "desk-lamp was removed, but its data could not be";
	const env = await large(t);
	await toDetails(env, "Rain Window");
	env.state.here = env.state.here.filter(id => id !== RAIN);
	await env.tap("Remove Rain Window");
	assert.match(whole(env), /That plugin is no longer installed/);
	assert.ok(env.has("Install Rain Window"));
	assert.equal(removes(env).length, 0);
	await env.tap("Back");
	await env.tap("Details: Desk Lamp");
	env.replies.uninstall = { ok: true, warning: LEFT };
	await env.tap("Remove Desk Lamp");
	await env.press("Remove");
	assert.ok(env.said().includes(LEFT));
	await env.press("Done");
	assert.ok(env.page().textContent.includes("Desk Lamp"));
});

test("the larger Store's question is not asked much later, when nobody knows why any more", async t => {
	const env = await large(t);
	for (const [ago, asks] of [
		[1000, true],
		[3600000, false],
	]) {
		const waits = JSON.stringify({ id: RAIN, place: {}, asks: true, at: Date.now() - ago });
		env.window.sessionStorage.setItem("fyStoreRemove", waits);
		env.window.Framey.open("#discover");
		await settle();
		env.window.Framey.open("#home");
		await settle();
		assert.equal(/Remove this plugin\?/.test(env.said()), asks, env.said());
	}
});

test("Done works in a window that came without the larger Store", async t => {
	const LEFT = "rain-window was removed, but its data could not be";
	const env = await large(t);
	await toDetails(env, "Rain Window");
	env.replies.uninstall = { ok: true, warning: LEFT };
	await env.tap("Remove Rain Window");
	await env.press("Remove");
	const next = await open(t, env.state.answers, rebuilt(env));
	assert.ok(next.said().includes(LEFT));
	await next.press("Done");
	assert.ok(next.find("Search"), "the Store's list: " + next.said());
});

test("while the larger Store installs a plugin there is no Remove", async t => {
	const env = await large(t, service([], { catalog_install: null }));
	await toDetails(env, "Rain Window");
	assert.ok(!env.has("Remove Rain Window"));
	await env.tap("Install Rain Window");
	await env.tap("Install");
	assert.equal(env.sent("catalog_install").length, 1);
	assert.ok(!env.has("Remove Rain Window"));
});

const deckyStore = async (t, more, layout) => {
	const item = entry("first", {
		format: "decky",
		installed: true,
		installed_version: "1",
		versions: [{ name: "1", identity: "version-one", hash: "b".repeat(64) }],
		...more,
	});
	const store = boot(true, { catalog_details: () => ({ entry: item, origin: "downloaded" }) }, {}, "off", layout);
	t.after(() => store.w.close());
	store.w.FY_RUNTIME.decky_compat = { profile: 1, import: true };
	const opened = [];
	store.w.Framey.open = route => opened.push(route);
	await store.open();
	return Object.assign(store, { opened });
};
test("the Decky Store has Remove too, and is the one that comes back", async t => {
	const store = await deckyStore(t);
	await store.click("Details: Module first");
	assert.ok(store.has("Manage Module first"));
	await store.click("Remove Module first");
	const { removal } = store.w.__S.K.storeView;
	assert.equal(removal.asked(), "first");
	assert.equal(removal.asked(), "", "it is asked once");
	removal.back();
	assert.deepEqual(store.opened, ["#home", "#decky-store"]);
	await store.open();
	assert.ok(store.has("Remove Module first"), "the plugin's page again: " + store.text());
	await store.click("Back");
	await store.open();
	assert.ok(store.has("Details: Module first"), "after Back the place is used up");
});

test("Steam's small panel has no place for the question, so it has no Remove", async t => {
	const store = await deckyStore(t, {}, "compact");
	await store.click("Details: Module first");
	assert.ok(!store.has("Remove Module first"));
});
