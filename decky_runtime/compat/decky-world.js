/* The world one plugin runs in, its window: Framey ends its timers, listeners, observers and object
 * URLs when the plugin goes away, and answers what Framey does not let through. */
const createFrameyDeckyWorld = function ({
	resources,
	isDisposed,
	safely,
	own,
	recordError,
	unsupported,
	fetchNoCors,
	door,
}) {
	function instrument(realm) {
		"use strict"; // So that "this" is empty, and not the window of this code, when a plugin names no window.
		const timeoutIntervalTimers = new Map();
		for (const [start, stop, repeat] of [
			["setTimeout", "clearTimeout", false],
			["setInterval", "clearInterval", true],
			["requestAnimationFrame", "cancelAnimationFrame", false],
		]) {
			const schedule = realm[start].bind(realm),
				cancel = realm[stop].bind(realm),
				timers = start === "requestAnimationFrame" ? new Map() : timeoutIntervalTimers;
			realm[start] = (fn, ...args) => {
				if (isDisposed()) return 0;
				if (typeof fn !== "function") throw new TypeError("Timer callback must be a function");
				const id = schedule(
					function () {
						"use strict";
						if (!repeat) {
							resources.delete(timers.get(id));
							timers.delete(id);
						}
						if (!isDisposed()) safely(() => Reflect.apply(fn, this, arguments));
					},
					...args,
				);
				const cleanup = () => cancel(id);
				timers.set(id, cleanup);
				resources.add(cleanup);
				return id;
			};
			realm[stop] = id => {
				resources.delete(timers.get(id));
				timers.delete(id);
				cancel(id);
			};
		}
		for (const name of ["MutationObserver", "ResizeObserver", "IntersectionObserver"]) {
			const Base = realm[name];
			if (Base)
				realm[name] = class extends Base {
					constructor(callback) {
						super((...args) => {
							if (!isDisposed()) safely(() => callback(...args));
						});
						own(() => this.disconnect());
					}
				};
		}
		const target = realm.EventTarget.prototype,
			add = target.addEventListener,
			remove = target.removeEventListener;
		const registrations = new WeakMap();
		const capture = init => (typeof init === "object" && init !== null ? !!init.capture : !!init);
		const release = (owner, entry) => {
			resources.delete(entry.cleanup);
			const entries = registrations.get(owner);
			if (!entries) return;
			const index = entries.indexOf(entry);
			if (index !== -1) entries.splice(index, 1);
			if (!entries.length) registrations.delete(owner);
		};
		/* A plugin that writes addEventListener(...) without "window." means its own window. The browser knows that by
		 * itself. Here it has to be said, or it would be the window that Framey's code runs in: Steam's. */
		target.addEventListener = function (name, listener, init) {
			const owner = this ?? realm;
			add.call(owner, name, listener, init);
			if (!listener) return;
			const event = String(name),
				useCapture = capture(init);
			let entries = registrations.get(owner);
			if (!entries) registrations.set(owner, (entries = []));
			if (entries.some(entry => entry.event === event && entry.listener === listener && entry.capture === useCapture))
				return;
			const entry = { event, listener, capture: useCapture, cleanup: null };
			entry.cleanup = () => {
				release(owner, entry);
				remove.call(owner, event, listener, useCapture);
			};
			entries.push(entry);
			resources.add(entry.cleanup);
		};
		target.removeEventListener = function (name, listener, init) {
			const owner = this ?? realm;
			remove.call(owner, name, listener, init);
			const event = String(name),
				useCapture = capture(init);
			const entry = registrations
				.get(owner)
				?.find(entry => entry.event === event && entry.listener === listener && entry.capture === useCapture);
			if (entry) release(owner, entry);
		};
		const createURL = realm.URL.createObjectURL.bind(realm.URL),
			revokeURL = realm.URL.revokeObjectURL.bind(realm.URL);
		realm.URL.createObjectURL = blob => {
			const url = createURL(blob);
			own(() => revokeURL(url));
			return url;
		};
		realm.fetch = fetchNoCors;
		const nearby = door()?.socket(realm, () => unsupported("network.WebSocket"));
		/* Inside Steam this matters for one more reason: a request that waits would hold all of Steam. */
		for (const name of ["WebSocket", "XMLHttpRequest", "EventSource", "Worker", "SharedWorker"])
			realm[name] = function () {
				return unsupported("network." + name);
			};
		if (nearby) realm.WebSocket = nearby;
		realm.open = () => unsupported("window.open");
		realm.addEventListener("error", event => recordError(event.error || event.message));
		realm.addEventListener("unhandledrejection", event => recordError(event.reason));
	}
	return Object.freeze({ instrument });
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyWorld };
