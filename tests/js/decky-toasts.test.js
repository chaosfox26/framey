"use strict";
// Independently authored synthetic regressions against the full Framey-owned host.
// Closure seams expose lexical APIs/ownership only; no vendor plugin code is loaded.
const { test } = require("node:test"),
	assert = require("node:assert/strict"),
	vm = require("node:vm");
const { compatSource } = require("./decky-compat-source.cjs");
const { createFrameyViewRuntime } = require("../../decky_runtime/compat/framey-view.js");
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
test("more than three combined actions rejects before notification creation", () => {
	const e = createHarness(),
		body = e.h("span", null, ...["a", "b", "c"].map(label => e.h("button", { onClick() {} }, label)));
	assert.throws(() => e.modern.toaster.toast({ body, onClick() {} }), /three actions/);
	assert.equal(e.messages.length, 0);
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
test("structured body rejects non-elements, functions, cycles, nested actions and excessive bounds", () => {
	const e = createHarness(),
		cyclic = [];
	cyclic.push(cyclic);
	let deep = "x";
	for (let i = 0; i < 20; i++) deep = e.h("span", null, deep);
	const values = [
		{ type: "span", props: { children: "forged" } },
		e.h(() => {
			throw Error("never executed");
		}),
		cyclic,
		e.h("a", { onClick() {} }, e.h("button", { onClick() {} }, "nested")),
		deep,
		Array(130).fill("x"),
	];
	for (const body of values) assert.throws(() => e.modern.toaster.toast({ body }));
	assert.equal(e.messages.length, 0);
	e.host.dispose();
});
test("unsupported navigation/render properties fail instead of dropping callbacks", () => {
	const e = createHarness();
	for (const body of [
		e.h("a", { href: "https://example.invalid" }, "URL"),
		e.h("span", { onMouseOver() {} }, "hover"),
		e.h("button", { ref: {} }, "ref"),
		e.h("span", { dangerouslySetInnerHTML: { __html: "x" } }),
	])
		assert.throws(() => e.modern.toaster.toast({ body }));
	assert.equal(e.messages.length, 0);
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
