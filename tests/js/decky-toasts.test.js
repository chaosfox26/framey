"use strict";
// Independently authored synthetic regressions against the full Framey-owned host.
// Closure seams expose lexical APIs/ownership only; no vendor plugin code is loaded.
const { test } = require("node:test"),
	assert = require("node:assert/strict"),
	vm = require("node:vm");
const { compatSource } = require("./decky-compat-source.cjs");
const { createFrameyViewRuntime } = require("../../decky_runtime/compat/framey-view.js");
const { createFrameyDeckyToasts } = require("../../decky_runtime/compat/decky-toasts.js");
const { withBoth, openPlugin } = require("./decky-renderers.cjs");
const createHarness = (notifyOverride, hostOptions = {}) => {
	const source = compatSource();
	const anchor = "\tunregister = api.cleanup(dispose);";
	if (source.split(anchor).length !== 2) throw Error("Exact current host factory capture anchor missing");
	// Capture only lexical APIs and supply the actual Framey view object. Full own
	// factory executes; no plugin load, vendor source, DOM renderer or browser runs.
	const instrumented = source.replace(
		anchor,
		"\tview = options.__testView;\n\toptions.__capture({modern,legacy});\n" + anchor,
	);
	const context = { module: { exports: {} } };
	vm.runInNewContext(instrumented, context, { timeout: 1000 });
	const view = createFrameyViewRuntime({}),
		messages = [],
		dismissed = [],
		calls = [];
	let boundaries, cleanup;
	const api = {
		call: async (method, args) => {
			calls.push({ method, args });
			return { ok: true };
		},
		events: {
			on() {
				return () => {};
			},
		},
		cleanup(fn) {
			cleanup = fn;
			return () => {};
		},
		notify(message) {
			messages.push(message);
			if (notifyOverride) return notifyOverride(message, messages.length);
			const id = messages.length;
			return {
				id,
				dismiss() {
					dismissed.push(id);
					message.onclose?.("dismiss");
				},
			};
		},
	};
	const host = context.module.exports.createFrameyDeckyHost(api, {
		...hostOptions,
		name: "Owned toast fixture",
		createViewRuntime() {
			throw Error("A browser view must not run");
		},
		__testView: view,
		__capture(x) {
			boundaries = x;
		},
	});
	return {
		...boundaries,
		host,
		messages,
		dismissed,
		calls,
		view,
		h: view.React.createElement,
		api,
		cleanup: () => cleanup(),
	};
};

const settle = () => new Promise(resolve => setImmediate(resolve));
const plain = x => JSON.parse(JSON.stringify(x));
test("source79 Framey-created pairing body reaches its own legacy callback", async () => {
	const e = createHarness();
	let target;
	const body = e.h(
		"a",
		{
			href: "#",
			onClick: async event => {
				event.persist();
				event.preventDefault();
				event.stopPropagation();
				assert.equal(event.currentTarget, event.target);
				await e.legacy.callPluginMethod("trust_device", { device_id: "synthetic-own-device" });
				target = event.target;
				target.outerHTML = "Accepted";
				target.onClick = null;
			},
		},
		"Click to accept",
	);
	assert.equal(e.view.React.isValidElement(body), true);
	e.modern.toaster.toast({ title: "Pairing own fixture", body, duration: 15000 });
	const message = e.messages[0];
	assert.equal(message.body, "Click to accept");
	assert.equal(message.duration, 15000);
	assert.deepEqual(plain(message.actions), [{ id: "decky-action-0", label: "Click to accept" }]);
	await message.onaction("decky-action-0");
	assert.equal(target.outerHTML, "Accepted");
	assert.equal(target.onClick, null);
	assert.deepEqual(plain(e.calls), [
		{ method: "trust_device", args: { args: { device_id: "synthetic-own-device" }, legacy: true } },
	]);
	await message.onaction("decky-action-0");
	assert.equal(e.calls.length, 1);
	e.host.dispose();
});
test("title conversion cannot exceed the owned notification cap through reentry", () => {
	const e = createHarness();
	for (let i = 0; i < 15; i++) e.modern.toaster.toast({ body: "existing" });
	const title = {
		toString() {
			e.modern.toaster.toast({ body: "inner" });
			return "outer";
		},
	};
	assert.throws(() => e.modern.toaster.toast({ title, body: "outer" }), /limit/);
	assert.equal(e.messages.length, 16);
	e.host.dispose();
});
test("duration getter cannot exceed the owned notification cap through reentry", () => {
	const e = createHarness();
	for (let i = 0; i < 15; i++) e.modern.toaster.toast({ body: "existing" });
	let reentered = false;
	const message = {
		body: "outer",
		get duration() {
			if (!reentered) {
				reentered = true;
				e.modern.toaster.toast({ body: "inner" });
			}
			return 5000;
		},
	};
	assert.throws(() => e.modern.toaster.toast(message), /limit/);
	assert.equal(e.messages.length, 16);
	e.host.dispose();
});
test("source63 top-level sidebar click is retained without auto navigation", async () => {
	const e = createHarness(),
		steps = [];
	e.modern.toaster.toast({ title: "Free games", body: "New own deals", onClick: () => steps.push("open-sidebar") });
	assert.deepEqual(steps, []);
	assert.equal(e.messages[0].actions[0].id, "decky-open");
	await e.messages[0].onaction("decky-open");
	await e.messages[0].onaction("decky-open");
	assert.deepEqual(steps, ["open-sidebar"]);
	e.host.dispose();
});
test("source104 legacy duration and failed app identity reach native action", async () => {
	const e = createHarness(),
		opened = [];
	e.legacy.toaster.toast({
		title: "Sync failed",
		body: "Click to see logs",
		duration: 5000,
		onClick: () => opened.push(42),
	});
	assert.equal(e.messages[0].duration, 5000);
	await e.messages[0].onaction("decky-open");
	assert.deepEqual(opened, [42]);
	e.host.dispose();
});
test("one owner combines two body actions and one top action without nesting", async () => {
	const e = createHarness(),
		calls = [];
	e.modern.toaster.toast({
		body: e.h(
			"span",
			null,
			"Choose ",
			e.h("a", { onClick: () => calls.push("a") }, "A"),
			" or ",
			e.h("button", { onClick: () => calls.push("b") }, "B"),
		),
		onClick: () => calls.push("top"),
	});
	assert.equal(e.messages.length, 1);
	assert.equal(e.messages[0].actions.length, 3);
	assert.equal(new Set(e.messages[0].actions.map(a => a.id)).size, 3);
	await e.messages[0].onaction("decky-action-1");
	await e.messages[0].onaction("decky-open");
	assert.deepEqual(calls, ["b"]);
	e.host.dispose();
});
test("a fourth button is left out and reported, and Open stays", () => {
	const e = createHarness(),
		body = e.h("span", null, ...["a", "b", "c"].map(label => e.h("button", { onClick() {} }, label)));
	e.modern.toaster.toast({ body, onClick() {} });
	assert.equal(e.messages[0].body, "abc");
	assert.deepEqual(plain(e.messages[0].actions.map(action => action.label)), ["a", "b", "Open"]);
	assert.equal(e.host.status().unsupported.includes("notifications.body"), true);
	e.host.dispose();
});
test("three body-only actions supported; unknown ID does not consume notification", async () => {
	const e = createHarness(),
		calls = [];
	e.modern.toaster.toast({
		body: ["a", "b", "c"].map(label => e.h("button", { onClick: () => calls.push(label) }, label)),
	});
	assert.equal(e.messages[0].actions.length, 3);
	await e.messages[0].onaction("unknown");
	await e.messages[0].onaction("decky-action-2");
	assert.deepEqual(calls, ["c"]);
	e.host.dispose();
});
test("close reasons invalidate every sibling action", async () => {
	for (const reason of ["timeout", "dismiss", "dropped"]) {
		const e = createHarness();
		let called = 0;
		e.modern.toaster.toast({ body: e.h("a", { onClick: () => called++ }, "A"), onClick: () => called++ });
		e.messages[0].onclose(reason);
		for (const action of e.messages[0].actions) await e.messages[0].onaction(action.id);
		assert.equal(called, 0);
		e.host.dispose();
	}
});
test("host cleanup dismisses all ordinary/action notices and stops stale callbacks", async () => {
	const e = createHarness();
	let called = 0;
	e.modern.toaster.toast({ body: "ordinary" });
	e.modern.toaster.toast({ body: "action", onClick: () => called++ });
	e.cleanup();
	e.host.dispose();
	assert.deepEqual(e.dismissed, [1, 2]);
	await e.messages[1].onaction("decky-open");
	assert.equal(called, 0);
	assert.throws(() => e.modern.toaster.toast({ body: "late" }), /disposed/);
});
test("returned dismiss invalidates action even if transport omits onclose", async () => {
	let closed = 0;
	const e = createHarness(() => ({
		id: 7,
		dismiss() {
			closed++;
		},
	}));
	let called = 0;
	const handle = e.modern.toaster.toast({ body: "x", onClick: () => called++ });
	assert.equal(handle.id, 7);
	handle.dismiss();
	handle.dismiss();
	await e.messages[0].onaction("decky-open");
	assert.equal(called, 0);
	assert.equal(closed, 1);
	e.host.dispose();
});
test("id0 rejects action ownership and does not occupy a pending slot", async () => {
	const e = createHarness(() => ({ id: 0, dismiss() {} }));
	let calls = 0;
	for (let n = 0; n < 40; n++) e.modern.toaster.toast({ body: "x", onClick: () => calls++ });
	await e.messages[0].onaction("decky-open");
	assert.equal(calls, 0);
	e.host.dispose();
});
test("notify failures roll back pending ownership", () => {
	const e = createHarness(() => {
		throw Error("notify failure");
	});
	for (let n = 0; n < 40; n++)
		assert.throws(() => e.modern.toaster.toast({ body: "x", onClick() {} }), /notify failure/);
	e.host.dispose();
});
test("pending notifications bounded at16 and close releases a slot", () => {
	const e = createHarness();
	for (let n = 0; n < 16; n++) e.modern.toaster.toast({ body: "x", onClick() {} });
	assert.throws(() => e.modern.toaster.toast({ body: "extra" }), /limit/);
	e.messages[0].onclose("timeout");
	e.modern.toaster.toast({ body: "replacement" });
	assert.equal(e.messages.length, 17);
	e.host.dispose();
});
test("synchronous close and reentrant disposal while notify returns stay closed", async () => {
	let handleDismissed = 0,
		e;
	e = createHarness(message => {
		message.onclose("dropped");
		e.host.dispose();
		return {
			id: 9,
			dismiss() {
				handleDismissed++;
			},
		};
	});
	let calls = 0;
	e.modern.toaster.toast({ body: "x", onClick: () => calls++ });
	await e.messages[0].onaction("decky-open");
	assert.equal(calls, 0);
	assert.equal(handleDismissed, 1);
});
test("async callback failures are observed exactly once", async () => {
	const e = createHarness();
	e.modern.toaster.toast({
		body: "x",
		onClick: async () => {
			throw Error("own async failure");
		},
	});
	await e.messages[0].onaction("decky-open");
	await settle();
	assert.equal(e.host.status().errors.filter(x => x === "own async failure").length, 1);
	e.host.dispose();
});
test("a body that cannot be shown whole is shown in part and reported; the plugin goes on", () => {
	const cyclic = ["a ring"];
	cyclic.push(cyclic);
	let deep = "too deep";
	const cases = [
		[() => ({ type: "span", props: { children: "forged" } }), ""],
		[() => () => "a function", ""],
		[() => cyclic, "a ring"],
		[h => h("a", { onClick() {} }, h("button", { onClick() {} }, "nested")), "nested"],
		[
			h => {
				for (let i = 0; i < 20; i++) deep = h("span", null, deep);
				return ["Before ", deep];
			},
			"Before ",
		],
		[() => Array(130).fill("x"), "x".repeat(127)],
		[h => h("a", { href: "https://example.invalid" }, "Read more"), "Read more"],
		[h => h("a", { href: "javascript:alert(1)" }, "Script"), "Script"],
		[h => h("span", { onMouseOver() {} }, "hover"), "hover"],
		[h => h("button", { ref: {} }, "ref"), "ref"],
		[h => h("span", { dangerouslySetInnerHTML: { __html: "<b>x</b>" } }), ""],
	];
	for (const [make, words] of cases) {
		const e = createHarness();
		e.modern.toaster.toast({ title: "Title", body: make(e.h) });
		assert.equal(e.messages.length, 1);
		assert.equal(e.messages[0].body, words);
		assert.equal(e.messages[0].actions.length, words === "nested" ? 1 : 0);
		assert.doesNotMatch(JSON.stringify(e.messages), /example\.invalid|javascript|<b>/);
		assert.equal(e.host.status().unsupported.includes("notifications.body"), true);
		e.host.dispose();
	}
});
test("a switched-off button in a message cannot be pressed, and its text stays", () => {
	const e = createHarness(),
		run = () => assert.fail("a switched-off button was run");
	for (const type of ["button", () => null]) {
		e.modern.toaster.toast({ body: ["Working ", e.h(type, { disabled: true, onClick: run }, "Delete all")] });
		const message = e.messages.at(-1);
		assert.equal(message.body, "Working Delete all");
		assert.deepEqual(plain(message.actions), []);
	}
	e.host.dispose();
});
test("nothing in a message can stop the plugin, not even what cannot be read", () => {
	const gone = Proxy.revocable({}, {});
	gone.revoke();
	const e = createHarness();
	const lazy = { ...e.h("span", null, "x") };
	Object.defineProperty(lazy, "props", {
		get() {
			throw Error("cannot be read");
		},
	});
	for (const body of [lazy, gone.proxy, ["Before ", lazy]]) {
		e.modern.toaster.toast({ title: "Title", body });
		assert.equal(e.messages.at(-1).title, "Title");
	}
	assert.equal(e.messages.at(-1).body, "Before ");
	e.modern.toaster.toast({ title: Object.create(null), body: "text" });
	assert.deepEqual([e.messages.at(-1).title, e.messages.at(-1).body], ["", "text"]);
	e.modern.toaster.toast({ body: "not ready", onClick: false });
	assert.deepEqual(plain(e.messages.at(-1).actions), []);
	assert.deepEqual(
		plain(e.host.status().unsupported).filter(name => name.startsWith("notifications.")).sort(),
		["notifications.body", "notifications.onClick", "notifications.title"],
	);
	e.host.dispose();
});
test("code is not shown as text, and neighbours do not run together", () => {
	const e = createHarness(),
		h = e.h,
		Row = () => null;
	for (const [body, words] of [
		[h("div", null, h("style", null, ".x{color:red}"), h("script", null, "run()"), "Saved"), "Saved"],
		[h("tr", null, h("td", null, 1), h("td", null, 2), h("td", null, 3)), "1\n2\n3"],
		[[h(Row, null, "Level ", 1), h(Row, null, "2 left")], "Level 1 2 left"],
		[["Level ", h(Row, null, h(Row, null, "12")), " left"], "Level 12 left"],
	]) {
		e.modern.toaster.toast({ body });
		assert.equal(e.messages.at(-1).body, words);
	}
	e.modern.toaster.toast({ body: h(Row) });
	assert.equal(e.messages.at(-1).title, "Owned toast fixture", "the plugin's name, as there are no words");
	e.host.dispose();
});
test("modern and legacy share same toaster; normal strings numbers and empty values remain usable", () => {
	const e = createHarness();
	assert.equal(e.modern.toaster, e.legacy.toaster);
	for (const [body, expected] of [
		["plain", "plain"],
		[42, "42"],
		[null, ""],
		[undefined, ""],
		[false, "false"],
		[true, "true"],
	]) {
		const h = e.modern.toaster.toast({ title: "T", body });
		assert.equal(e.messages.at(-1).title, "T");
		assert.equal(e.messages.at(-1).body, expected);
		h.dismiss();
	}
	e.host.dispose();
});
test("normal modern call and legacy envelope unaffected", async () => {
	const e = createHarness();
	assert.deepEqual(plain(await e.modern.call("own_call", 1)), { ok: true });
	assert.deepEqual(plain(await e.legacy.callPluginMethod("own_legacy", { x: 2 })), {
		success: true,
		result: { ok: true },
	});
	assert.deepEqual(plain(e.calls), [
		{ method: "own_call", args: { args: [1], legacy: false } },
		{ method: "own_legacy", args: { args: { x: 2 }, legacy: true } },
	]);
	e.host.dispose();
});
test("text/action labels bound and logo remains diagnosed rather than rendered", () => {
	const e = createHarness();
	e.modern.toaster.toast({
		title: "x".repeat(100),
		body: e.h("button", { onClick() {} }, "z".repeat(500)),
		logo: e.h("img", { src: "https://example.invalid" }),
	});
	assert.equal(e.messages[0].body.length, 400);
	assert.equal(e.messages[0].actions[0].label.length, 40);
	assert.equal(e.messages[0].logo, undefined);
	assert.equal(e.host.status().unsupported.includes("notifications.logo"), true);
	e.host.dispose();
});

test("diagnostic callback disposal prevents creating a new notice", () => {
	let e;
	e = createHarness(undefined, {
		onStatus(status) {
			if (status.unsupported.includes("notifications.logo")) e.host.dispose();
		},
	});
	assert.throws(
		() => e.modern.toaster.toast({ body: "x", logo: e.h("img", { src: "https://example.invalid" }), onClick() {} }),
		/disposed/,
	);
	assert.equal(e.messages.length, 0);
});

/* A plugin whose button sends this message and then goes on with its own work. */
async function sent(t, create, message, before = "") {
	const messages = [];
	const e = await openPlugin(
		t,
		create,
		`(server=>{const h=window.SP_REACT.createElement;window.log=[];${before};
			return {content:h("button",{onClick(){server.toaster.toast(${message});window.log.push("after")}},"Send")};})`,
		{
			api: {
				id: "decky-example",
				notify(given) {
					messages.push(given);
					return { id: messages.length, dismiss() {} };
				},
			},
		},
	);
	e.click(e.find("main button"));
	assert.deepEqual([...e.realm.log], ["after"]);
	assert.deepEqual(e.host.status().errors, []);
	assert.equal(messages.length, 1);
	return { ...e, message: messages[0], log: e.realm.log };
}
const OWN = `function Own(){window.log.push("drawn");return h("b",null,"drawn text")}`;

withBoth(test, "the text of a styled message is shown, one line for each block", async (t, create) => {
	const e = await sent(
		t,
		create,
		`{title:h("span",{style:{color:"red"}},"Saved"),body:h("div",{style:{display:"flex"},className:"x"},
			h("div",null,"3 games"),h("ul",null,h("li",{key:1},"One"),h("li",{key:2},"Two ",h("b",null,"new"))))}`,
	);
	assert.equal(e.message.title, "Saved");
	assert.equal(e.message.body, "3 games\nOne\nTwo new");
	assert.deepEqual(e.host.status().unsupported, ["notifications.body", "notifications.title"]);
});

withBoth(test, "text given to a plugin's own part is shown without running that part", async (t, create) => {
	const e = await sent(
		t,
		create,
		`{title:h(Own,null,"Own title"),body:h(window.SP_REACT.Fragment,null,"Now: ",h(Own,{size:2},"half ",()=>1,{no:"element"},"done"))}`,
		OWN,
	);
	assert.equal(e.message.title, "Own title");
	assert.equal(e.message.body, "Now: half done");
	assert.deepEqual(e.host.status().unsupported, ["notifications.body", "notifications.title"]);
});

withBoth(test, "a part without readable text leaves the title, or the plugin's name", async (t, create) => {
	const titled = await sent(t, create, `{title:"Done",body:h(Own,{text:"hidden"})}`, OWN);
	assert.deepEqual([titled.message.title, titled.message.body], ["Done", ""]);
	const bare = await sent(t, create, `{title:h(Own),body:h("div",{style:{}},h(Own))}`, OWN);
	assert.ok(bare.message.title.trim(), "Framey shows nothing at all without a title or a text");
	assert.equal(bare.message.body, "");
});

withBoth(test, "a styled box or an own button that can be pressed becomes a button", async (t, create) => {
	const box = await sent(t, create, `{body:h("div",{style:{},onClick:()=>window.log.push("box")},"Open the log")}`);
	assert.deepEqual(plain(box.message.actions), [{ id: "decky-action-0", label: "Open the log" }]);
	await box.message.onaction("decky-action-0");
	assert.deepEqual([...box.log], ["after", "box"]);
	const own = await sent(
		t,
		create,
		`{body:h(DFL.Focusable,{onClick:()=>window.log.push("around")},"Ready ",h(DFL.DialogButton,{onClick:()=>window.log.push("own")},"Start"))}`,
	);
	assert.equal(own.message.body, "Ready Start");
	assert.deepEqual(plain(own.message.actions), [{ id: "decky-action-0", label: "Start" }], "The inner one counts");
	await own.message.onaction("decky-action-0");
	assert.deepEqual([...own.log], ["after", "own"]);
});

withBoth(test, "a press Framey cannot offer is left out, and the message is shown", async (t, create) => {
	const press = `onClick(){}`;
	const e = await sent(
		t,
		create,
		`{title:h("a",{${press}},"Title"),body:h("div",{style:{},${press}},h(Own,{${press}}),
			...["a","b","c","d"].map(key=>h(Own,{key,${press}},key)))}`,
		OWN,
	);
	assert.equal(e.message.title, "Title");
	assert.equal(e.message.body, "a b c d");
	assert.deepEqual(
		plain(e.message.actions).map(action => action.label),
		["a", "b", "c"],
	);
});

test("a message without any text carries the name the toaster was given", () => {
	const messages = [];
	const toaster = createFrameyDeckyToasts({
		api: { id: "decky-example", notify: given => (messages.push(given), { id: 1, dismiss() {} }) },
		name: "Example",
		view: () => createFrameyViewRuntime({}),
		active() {},
		isDisposed: () => false,
		own() {},
		missing() {},
	});
	toaster.toast({});
	toaster.toast({ body: "text" });
	assert.deepEqual(
		messages.map(({ title, body }) => [title, body]),
		[
			["Example", ""],
			["", "text"],
		],
	);
});
