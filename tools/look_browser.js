"use strict";
/* A page that Framey can load its window into, for tools/look_inside.py: jsdom, spoken to as Steam's page is.
 *
 * Each line that comes in is one message of the debugger protocol, and each line that goes out an answer or an event.
 * Only what fy_session.py uses is here. Nothing is drawn. Run in the closed room alone. */
const { createInterface } = require("node:readline");
const { JSDOM, VirtualConsole } = require(require.resolve("jsdom", { paths: [process.argv[2]] }));

const say = message => process.stdout.write(JSON.stringify(message) + "\n");
const reason = error => String((error && error.stack) || (error && error.message) || error).split("\n")[0];
const wrong = error => say({ method: "Look.error", params: { text: reason(error).slice(0, 300) } });
process.on("unhandledRejection", wrong);
process.on("uncaughtException", wrong);

const virtualConsole = new VirtualConsole();
/* What jsdom cannot do, such as playing sound, is not the plugin's mistake. */
virtualConsole.on("jsdomError", error => error.type !== "not-implemented" && wrong(error.detail || error.cause || error));
const { window } = new JSDOM("<!doctype html><html><head></head><body></body></html>", {
	url: "https://steamloopback.host/",
	runScripts: "outside-only",
	pretendToBeVisual: true,
	virtualConsole,
});
/* What a real page has and jsdom does not. */
window.IntersectionObserver = class {
	constructor(tell) {
		this.tell = tell;
	}
	observe(target) {
		queueMicrotask(() => this.tell([{ isIntersecting: true, target }]));
	}
	unobserve() {}
	disconnect() {}
};
window.ResizeObserver = class {
	observe() {}
	unobserve() {}
	disconnect() {}
};
/* Whatever is on the page counts as shown. */
Object.defineProperty(window.HTMLElement.prototype, "offsetParent", { get: () => window.document.body });

const kept = new Map();
let last = 0;
const result = (value, whole) => {
	if (whole || value === null || !["object", "function"].includes(typeof value))
		return { type: typeof value, value: value === undefined ? undefined : value };
	const objectId = "object-" + ++last;
	kept.set(objectId, value);
	return { type: typeof value, objectId };
};
const METHODS = {
	"Runtime.addBinding": ({ name }) => {
		const call = payload => say({ method: "Runtime.bindingCalled", params: { name, payload: String(payload) } });
		window[name] = call.bind(null); // Framey takes only one that the browser made, and such a one shows no text.
	},
	"Runtime.evaluate": ({ expression, returnByValue }) => ({ result: result(window.eval(expression), returnByValue) }),
	"Runtime.callFunctionOn": ({ objectId, functionDeclaration, arguments: args = [], returnByValue }) => {
		const given = args.map(arg => ("objectId" in arg ? kept.get(arg.objectId) : arg.value));
		return { result: result(window.eval("(" + functionDeclaration + ")").apply(kept.get(objectId), given), returnByValue) };
	},
	"Runtime.releaseObject": ({ objectId }) => void kept.delete(objectId),
};
createInterface({ input: process.stdin }).on("line", line => {
	const { id, method, params } = JSON.parse(line);
	try {
		say({ id, result: (METHODS[method] && METHODS[method](params || {})) || {} });
	} catch (error) {
		const description = String((error && error.stack) || error);
		say({ id, result: { result: { type: "object" }, exceptionDetails: { text: "Uncaught", exception: { description } } } });
	}
});
