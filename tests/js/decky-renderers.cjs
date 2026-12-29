"use strict";
// Draws Framey's @decky/ui controls with both renderers a plugin may meet: Framey's own, and the
// real React 19 that Steam uses. React is a test tool (react and react-dom 19.1.1 beside jsdom,
// see FRAMEY_JSDOM); it is never part of Framey or of the Decky package.
const assert = require("node:assert/strict");
const { makeDom } = require("./harness");
const { compatSource } = require("./decky-compat-source.cjs");

const REACT = "19.1.1";
const parts = new Function(
	compatSource() +
		"\nreturn { createFrameyDeckyHost, createFrameyViewRuntime, createFrameyDeckyMenus, createFrameyDeckySidebar };",
)();
const tools = name =>
	require(process.env.FRAMEY_JSDOM ? require.resolve(name, { paths: [process.env.FRAMEY_JSDOM] }) : name);

let installed = true;
try {
	assert.equal(tools("react/package.json").version, REACT);
	assert.equal(tools("react-dom/package.json").version, REACT);
} catch {
	installed = false;
}

/* React 19 as Steam's page has it: no hydrateRoot, and the drawing part names no version. */
function steamReact(document, { onError }) {
	// React asks for its page through these names while it loads and with each event.
	Object.assign(globalThis, { window: document.defaultView, document, IS_REACT_ACT_ENVIRONMENT: true });
	const React = tools("react"),
		{ createPortal } = tools("react-dom"),
		{ createRoot } = tools("react-dom/client"),
		jsx = tools("react/jsx-runtime"),
		roots = new Set();
	const act = work => {
		let result;
		React.act(() => {
			result = work();
		});
		return result;
	};
	return {
		React,
		JSX: jsx,
		act,
		ReactDOM: {
			createPortal,
			createRoot(node, own) {
				const root = createRoot(node, { onUncaughtError: onError, ...own });
				roots.add(root);
				return {
					render: value => act(() => root.render(value)),
					unmount() {
						if (roots.delete(root)) act(() => root.unmount());
					},
				};
			},
		},
		dispose() {
			for (const root of roots) act(() => root.unmount());
			roots.clear();
		},
	};
}
const frameyView = (document, options) => ({ ...parts.createFrameyViewRuntime(document, options), act: work => work() });
const RENDERERS = { "Framey's renderer": frameyView, ["React " + REACT]: steamReact };

/* Runs a test once with each renderer. Without React installed its half says that it was skipped. */
function withBoth(test, title, run) {
	for (const [name, create] of Object.entries(RENDERERS))
		test(
			title + " (" + name + ")",
			{ skip: create === steamReact && !installed && "react " + REACT + " is not installed beside jsdom" },
			t => run(t, create),
		);
}

/* What a browser has and jsdom does not, as far as these pages use it. */
function borrow(realm) {
	realm.URL.createObjectURL ||= () => "blob:made-up";
	realm.URL.revokeObjectURL ||= () => {};
	const dialog = realm.HTMLDialogElement.prototype;
	dialog.showModal ||= function () {
		this.open = true;
	};
	dialog.close ||= function () {
		this.open = false;
	};
}

/* Opens a made-up plugin in a real host on a jsdom page. `source` is the plugin's bundle. */
async function openPlugin(t, create, source, options = {}) {
	const { window, document } = makeDom({ loadFiles: [], fakeTimers: false });
	const failures = [],
		warnings = [],
		visible = new Set();
	const say = console.error;
	console.error = (...words) => warnings.push(words.map(String).join(" "));
	let view,
		inSight = true;
	const host = parts.createFrameyDeckyHost(
		{
			call: async () => null,
			events: { on: () => () => {} },
			cleanup: () => () => {},
			get visible() {
				return inSight;
			},
			onVisible(fn) {
				visible.add(fn);
				return () => visible.delete(fn);
			},
			...options.api,
		},
		{
			name: "Example",
			nativeRoutes: true,
			createViewRuntime(inner, given) {
				view = create(inner, {
					onCaughtError: given.onCaughtError,
					onError(error) {
						failures.push(error);
						given.onError(error);
					},
				});
				return view;
			},
			createMenus: parts.createFrameyDeckyMenus,
			createSidebar: parts.createFrameyDeckySidebar,
			...options,
		},
	);
	t.after(() => {
		host.dispose();
		console.error = say;
		window.close();
	});
	const box = document.createElement("div");
	document.body.append(box);
	const put = box.append.bind(box);
	box.append = frame => {
		put(frame);
		borrow(frame.contentWindow);
	};
	await host.load(source, options.moduleGraph ? "esm" : "iife", box);
	const realm = document.querySelector("iframe").contentWindow,
		page = realm.document;
	return {
		host,
		realm,
		page,
		failures,
		warnings,
		listening: () => visible.size,
		act: work => view.act(work),
		/* What Framey says when its window closes or opens. */
		show(now) {
			inSight = now;
			view.act(() => [...visible].forEach(fn => fn(now)));
		},
		find: selector => page.querySelector(selector),
		all: selector => [...page.querySelectorAll(selector)],
		text: () => page.querySelector("main").textContent,
		press: (node, key) => {
			const event = new realm.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true });
			view.act(() => node.dispatchEvent(event));
			return event;
		},
		click: node => view.act(() => node.click()),
	};
}
/* A bundle whose panel is this expression; it may use R, h and DFL. */
const panel = (content, before = "") =>
	`(()=>{const R=window.SP_REACT,h=R.createElement;${before};return {content:h(function Panel(){${
		content.includes("return ") ? content : "return " + content
	}})};})`;
module.exports = { REACT, RENDERERS, installed, withBoth, openPlugin, panel };
