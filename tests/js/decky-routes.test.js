"use strict";
/* The addresses that a Decky plugin gives its own pages. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { createFrameyDeckyRoutes } = require("../../decky_runtime/compat/decky-routes.js");

function routes() {
	const thing = () => ({ style: {}, setAttribute() {}, append() {}, showModal() {}, close() {}, remove() {}, focus() {} });
	const drawn = [];
	const React = { createContext: () => ({}), createElement: (type, props) => ({ type, props }) };
	const ReactDOM = { createRoot: () => ({ render: it => drawn.push(it), unmount() {} }) };
	const made = createFrameyDeckyRoutes({
		name: "Made up",
		enabled: true,
		page: () => ({ createElement: thing, querySelector: thing, body: thing(), activeElement: null }),
		view: () => ({ React, ReactDOM }),
		active() {},
		isDisposed: () => false,
		unsupported(name) {
			throw new Error(name);
		},
		safely: fn => fn(),
		publish() {},
		failRuntime() {},
		closeMenus() {},
		finishDialogsOwnedBy() {},
	});
	made.start();
	return { ...made, open: path => (made.navigation.Navigate(path), drawn.at(-1).props.value.params) };
}
const Page = () => null;

test("the last parts of an address may be left out, as in Steam's own", () => {
	const { router, open } = routes();
	router.addRoute("/pictures/:appid/:kind?", Page);
	assert.deepEqual(open("/pictures/700101/logo"), { appid: "700101", kind: "logo" });
	assert.deepEqual(open("/pictures/700101"), { appid: "700101", kind: undefined });
	assert.throws(() => open("/pictures"), /unknownRoute/);
	assert.throws(() => open("/pictures/700101/logo/more"), /unknownRoute/);
	router.removeRoute("/pictures/:appid/:kind?");
	assert.throws(() => open("/pictures/700101"), /unknownRoute/);
});

test("the address that says more is chosen, and only a name at the end can be left out", () => {
	const { router, open } = routes();
	router.addRoute("/pictures/:appid/:kind?", Page);
	router.addRoute("/pictures/new", Page);
	assert.deepEqual(open("/pictures/new"), {});
	for (const wrong of ["/pictures/:kind?/more", "/pictures?", "/pictures/:?", "/pictures/:kind??"])
		assert.throws(() => router.addRoute(wrong, Page), /nativeRoutes.path/, wrong);
});
