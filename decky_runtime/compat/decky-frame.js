/* The iframe one plugin lives in: its page, its size, and cleaning up its timers,
 * listeners, observers and object URLs when the plugin goes away. */
const createFrameyDeckyFrame = function ({
	title,
	resources,
	isDisposed,
	safely,
	own,
	recordError,
	unsupported,
	fetchNoCors,
	onLayout,
}) {
	let frame, realm, container, ownerWindow, availableHeight;
	const open = (panel, graphRoot, streamRoot) => {
		container = panel;
		frame = container.ownerDocument.createElement("iframe");
		frame.title = title;
		ownerWindow = container.ownerDocument.defaultView;
		const sizingAncestors = [];
		for (let node = container.parentElement; node && sizingAncestors.length < 32; node = node.parentElement)
			sizingAncestors.push(node);
		availableHeight = () => {
			const bounds = container.getBoundingClientRect(),
				css = ownerWindow.getComputedStyle(container);
			const padding = (parseFloat(css.paddingTop) || 0) + (parseFloat(css.paddingBottom) || 0);
			let height =
				Number(css.flexGrow) > 0
					? ownerWindow.innerHeight - bounds.top
					: container.clientHeight || ownerWindow.innerHeight - bounds.top;
			height = Math.min(height, ownerWindow.innerHeight - bounds.top);
			for (const ancestor of sizingAncestors) {
				const style = ownerWindow.getComputedStyle(ancestor);
				if (!/(auto|scroll|hidden|clip)/.test(style.overflowY)) continue;
				const rect = ancestor.getBoundingClientRect();
				height = Math.min(
					height,
					rect.top + ancestor.clientTop + ancestor.clientHeight - bounds.top - (parseFloat(style.paddingBottom) || 0),
				);
			}
			return Math.max(1, height - padding);
		};
		frame.style.cssText =
			"display:block;width:100%;height:" + availableHeight() + "px;min-height:0;border:0;color-scheme:dark";
		container.append(frame);
		realm = frame.contentWindow;
		const doc = realm.document;
		const streams = streamRoot ? " " + streamRoot : "";
		doc.open();
		doc.write(
			"<!doctype html><html><head><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-eval' blob:" +
				(graphRoot ? " " + graphRoot : "") +
				"; style-src 'unsafe-inline'; img-src data: blob:" +
				streams +
				"; media-src data: blob:" +
				streams +
				"; font-src data:" +
				streams +
				"; connect-src 'none'; base-uri 'none'; form-action 'none'\"><style>html{height:100%;overflow:auto}body{min-height:100%;margin:0;background:#0e141b;color:#e6edf4;font:14px system-ui}button,input,select,textarea{font:inherit;accent-color:#66c0f4}button,select,textarea,input:not([type=checkbox]){padding:8px;border:1px solid #526477;border-radius:4px;background:#1b2838;color:inherit}button{cursor:pointer}header{display:flex;align-items:center;padding:8px 12px 0}header>*{flex:1}header:not(:has(button,input,select,a[href],[role=button])){display:none}header button{min-width:44px!important;min-height:40px!important}.fy-decky-section{padding:12px}.fy-decky-section h2{font-size:16px}.fy-decky-row{margin:8px 0}.fy-decky-field{display:flex;align-items:center;flex-wrap:wrap;justify-content:space-between;gap:10px;margin:10px 0}.fy-decky-field small{flex-basis:100%;color:#b5c0cb}.fy-decky-scroll{overflow:auto}.fy-decky-ModalRoot{display:flex;flex-direction:column;flex:1;min-height:0;max-height:100%}.fy-decky-DialogHeader{font-size:21px;font-weight:bold;margin:0 0 12px;flex:none}.fy-decky-DialogSubHeader{font-size:18px;font-weight:bold;margin:8px 0}.fy-decky-DialogBodyText{white-space:pre-wrap;margin:8px 0;flex:none}.fy-decky-DialogBody{margin:12px 0;min-height:0;overflow:auto;flex:1}.fy-decky-DialogFooter{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px;flex:none}.fy-decky-DialogControlsSection{display:flex;flex-direction:column;gap:8px}.fy-decky-DialogControlsSectionHeader{font-weight:bold}dialog[data-framey-plugin-dialog]::backdrop{background:rgba(0,0,0,.65)}.fy-decky-spinner{animation:fy-decky-spin .9s linear infinite;vertical-align:middle;flex-shrink:0}@keyframes fy-decky-spin{to{transform:rotate(360deg)}}@media(prefers-reduced-motion:reduce){.fy-decky-spinner{animation:none}}</style></head><body><header></header><main></main></body></html>",
		);
		doc.close();
		return realm;
	};
	function instrument(realm) {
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
		target.addEventListener = function (name, listener, init) {
			add.call(this, name, listener, init);
			if (!listener) return;
			const owner = this,
				event = String(name),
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
			remove.call(this, name, listener, init);
			const event = String(name),
				useCapture = capture(init);
			const entry = registrations
				.get(this)
				?.find(entry => entry.event === event && entry.listener === listener && entry.capture === useCapture);
			if (entry) release(this, entry);
		};
		const createURL = realm.URL.createObjectURL.bind(realm.URL),
			revokeURL = realm.URL.revokeObjectURL.bind(realm.URL);
		realm.URL.createObjectURL = blob => {
			const url = createURL(blob);
			own(() => revokeURL(url));
			return url;
		};
		realm.fetch = fetchNoCors;
		for (const name of ["WebSocket", "XMLHttpRequest", "EventSource", "Worker", "SharedWorker"])
			realm[name] = function () {
				return unsupported("network." + name);
			};
		realm.open = () => unsupported("window.open");
		realm.addEventListener("error", event => recordError(event.error || event.message));
		realm.addEventListener("unhandledrejection", event => recordError(event.reason));
	}
	const watchLayout = () => {
		const doc = realm.document;
		const measureLayout = () => {
			if (isDisposed()) return;
			const scrolling = doc.scrollingElement || doc.documentElement;
			const viewportHeight = doc.documentElement.clientHeight,
				viewportWidth = doc.documentElement.clientWidth;
			const contentHeight = scrolling.scrollHeight,
				contentWidth = scrolling.scrollWidth;
			const overflow = contentHeight > viewportHeight + 1 || contentWidth > viewportWidth + 1;
			const next = {
				overflow,
				mode: overflow ? "scroll" : "fit",
				viewportHeight,
				contentHeight,
				viewportWidth,
				contentWidth,
			};
			onLayout(next);
		};
		const contentObserver = new realm.MutationObserver(measureLayout);
		contentObserver.observe(doc.body, { subtree: true, childList: true, characterData: true, attributes: true });
		if (ownerWindow.ResizeObserver) {
			const resize = new ownerWindow.ResizeObserver(() => {
				if (isDisposed()) return;
				const height = availableHeight() + "px";
				if (frame.style.height !== height) frame.style.height = height;
				measureLayout();
			});
			resize.observe(container);
			own(() => resize.disconnect());
		}
		if (realm.ResizeObserver) {
			const contentResize = new realm.ResizeObserver(measureLayout);
			contentResize.observe(doc.body);
		}
		measureLayout();
	};
	return Object.freeze({ open, instrument, watchLayout, remove: () => frame?.remove() });
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyFrame };
