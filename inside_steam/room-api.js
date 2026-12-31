/* Framey, as one plugin's room can reach it: its helper, events, downloads, links and messages. The other end is
 * calls.py in Framey's service, which decides what is allowed.
 *
 * createFrameyRoomApi({ id, key, world, send, pressed }) -> { api, hear, show, close }
 *   api        -> what decky-host.js asks for, under the names it has in Framey's window
 *   send(text) -> puts one message on the line. It holds the key of this opening, which nobody else is told.
 *   pressed()  -> has the person just pressed something in Steam? (steam-windows.js)
 *   hear(text) -> an answer or an event has come
 *   show(on)   -> the plugin's panel can be seen, or no longer
 *   close()    -> nothing goes out or comes in any more, and whoever waits is not told */
const createFrameyRoomApi = function ({ id, key, world, send, pressed = () => false }) {
	const LONGEST = 256 * 1024, // One message, as in Framey's window.
		JUST = 5000, // So long, in ms, a press counts: as long as the browser counts one.
		AT_ONCE = 64,
		MESSAGE = 8000; // How long Steam shows one, in ms.
	const waiting = new Map(),
		ears = new Map(),
		watchers = new Set();
	const { JSON, Promise, Error } = world;
	let number = 0,
		closed = false,
		press = -JUST;
	/* Many plugins ask their helper something first and for a file after that. A controller's press can only be seen in
	 * its own moment, so each question looks. Not by the clock of the day, which somebody can set back. */
	const justPressed = () => {
		if (pressed()) press = performance.now();
		return performance.now() - press < JUST;
	};
	const refusal = (code, words) => Object.assign(new Error(words), { code });

	function ask(what) {
		if (closed) return Promise.reject(refusal("disposed", "The plugin is closed"));
		justPressed();
		if (waiting.size >= AT_ONCE)
			return Promise.reject(refusal("busy", "This plugin waits for " + AT_ONCE + " answers already"));
		const text = JSON.stringify({ ...what, k: key, n: ++number });
		if (text.length > LONGEST) return Promise.reject(refusal("too_large", "This is too much for one message"));
		return new Promise(answer => {
			waiting.set(number, answer);
			send(text);
		});
	}
	/* Framey's own calls fail as they do in its window: an answer with an error is one. */
	const framey = (method, arg) =>
		ask({ core: method, a: arg }).then(back => {
			if (back?.error) throw refusal(back.code, String(back.error));
			return back;
		});
	const tellSafely = (fn, ...what) => {
		try {
			fn(...what);
		} catch {} // The host's own functions; they report a plugin's errors themselves.
	};

	const api = {
		id,
		call: (method, arg) => ask({ m: method, a: arg }),
		/* Whether it may, Framey's service decides. A refusal is an answer here, as with Decky, and no error. */
		executeInTab: (tab, wait, code) =>
			ask({ w: { tab, wait: wait === true, code: String(code) } }).then(
				back => ({ success: back?.success === true, result: back?.result ?? back?.error ?? null }),
				error => ({ success: false, result: error.message }),
			),
		fetch: (url, how) => framey("fetch", { ...how, url }),
		openURL: url => framey("open_url", { url }),
		/* The question stands in Framey's window, which comes up for it (fy_choose.py). */
		files: {
			choose: what =>
				framey("files_choose", { ...what, inside: true, pressed: justPressed() }).then(back => back.picked),
		},
		/* Steam shows it. It has no buttons there, and Steam does not say when it was pressed. */
		notify({ title, body, onclose }) {
			const timer = world.setTimeout(onclose, MESSAGE);
			framey("steam_notify", { title, body }).catch(() => {}); // For example when the person turned them off.
			return { id: number, dismiss: () => world?.clearTimeout(timer) };
		},
		/* For plugins made for Framey, as in their main.js. */
		steam: { notify: ({ title, body }) => framey("steam_notify", { title, body }) },
		events: {
			on(name, fn) {
				const mine = { name, fn };
				if (!ears.has(name)) ears.set(name, new Set());
				ears.get(name).add(mine);
				return () => ears.get(name)?.delete(mine);
			},
		},
		visible: false, // An ordinary value: a getter could keep the closed room in memory (decky-names.js).
		onVisible(fn) {
			const mine = { fn };
			watchers.add(mine);
			return () => watchers.delete(mine);
		},
		cleanup: () => () => {}, // The room itself closes the host.
	};

	return Object.freeze({
		api,
		hear(text) {
			if (closed) return;
			const said = JSON.parse(text);
			if (said.n) {
				const answer = waiting.get(said.n);
				waiting.delete(said.n);
				answer?.(said.out);
			} else for (const { fn } of [...(ears.get(said.event) ?? [])]) tellSafely(fn, said.payload);
		},
		show(on) {
			if (on === api.visible) return;
			api.visible = on;
			for (const { fn } of [...watchers]) tellSafely(fn, on);
		},
		close() {
			closed = true;
			waiting.clear();
			ears.clear();
			watchers.clear();
			world = send = null;
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyRoomApi };
