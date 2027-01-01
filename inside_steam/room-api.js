/* Framey, as one plugin's room can reach it: its helper, events, long work, downloads, links and messages. The other end is
 * calls.py in Framey's service, which decides what is allowed.
 *
 * createFrameyRoomApi({ id, key, world, send, pressed, isPress, handling }) -> { api, hear, show, close }
 *   api        -> what decky-host.js asks for, under the names it has in Framey's window
 *   send(text) -> puts one message on the line. It holds the key of this opening, which nobody else is told.
 *   pressed()  -> has the person just pressed something in Steam? This one and the next two are of steam-windows.js
 *   isPress(event), handling() -> is this a press that happens now? And which event has Steam's page in hand?
 *   hear(text) -> an answer or an event has come
 *   show(on)   -> the plugin's panel can be seen, or no longer
 *   close()    -> nothing goes out or comes in any more, and whoever waits is not told */
const createFrameyRoomApi = function ({
	id,
	key,
	world,
	send,
	pressed = () => false,
	isPress = () => false,
	handling = () => undefined,
}) {
	const LONGEST = 256 * 1024, // One message, as in Framey's window.
		JUST = 5000, // So long, in ms, a press counts: as long as the browser counts one.
		ONE_PRESS = 300, // A press is several events: down, up, Steam's button, click. Closer than this they are one.
		AT_ONCE = 64,
		TOLD_MAX = 12,
		MESSAGE = 8000; // How long Steam shows one, in ms.
	const waiting = new Map(),
		told = new Map(), // What the plugin does when one of its messages is pressed, for the last few of them.
		ears = new Map(),
		watchers = new Set();
	const { JSON, Promise, Error } = world;
	const HEADSET = "framey headset"; // As fy_headset.py says it. A plugin's own event has no space in its name.
	let number = 0,
		closed = false,
		press = -JUST;
	/* Many plugins ask their helper something first and for a file after that. A controller's press can only be seen in
	 * its own moment, so each question looks. Not by the clock of the day, which somebody can set back. */
	const justPressed = () => {
		if (pressed()) press = performance.now();
		return performance.now() - press < JUST;
	};
	/* For a place in Steam the press has to be on this plugin, and one press opens one place. Whether somebody pressed
	 * anything in Steam does not say that: then a plugin with a timer could take the person out of the game that they went
	 * back to. So every way in which a press reaches the plugin tells it here, while it happens: its handlers
	 * (room-guards.js), its page (decky-places.js), its boxes (framey-room.js), and its own window's listeners. */
	const UNOPENED = new Set(["not_in_library", "bad_place", "invalid_arguments", "place_gone"]);
	let mine = { used: true },
		mineAt = -JUST;
	function notice(event) {
		if (closed || !isPress(event)) return;
		const now = performance.now();
		if (now - mineAt > ONE_PRESS) mine = { used: false };
		mineAt = now;
	}
	function toPlace(asked) {
		api._pressed();
		const its = mine;
		if (its.used || performance.now() - mineAt >= JUST)
			return Promise.reject(refusal("not_pressed", "A place in Steam opens only right after a press on this plugin"));
		its.used = true;
		return framey("steam_open", asked).then(
			back => ({ opened: back?.opened ?? null }),
			error => {
				/* Nothing was opened, so the same press may still open something: the store page, or the right address. */
				if (UNOPENED.has(error.code)) its.used = false;
				throw error;
			},
		);
	}
	const refusal = (code, words) => Object.assign(new Error(words), { code });

	function ask(what) {
		if (closed) return Promise.reject(refusal("disposed", "The plugin is closed"));
		justPressed();
		notice(world.event);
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
	function message({ title, body, picture, press, sound, popup, duration, onPress }) {
		const asked = { title, body, picture, press, sound, popup, duration };
		if (typeof onPress === "function") {
			asked.told = Math.random().toString(36).slice(2);
			told.set(asked.told, onPress);
			if (told.size > TOLD_MAX) told.delete(told.keys().next().value);
		}
		return framey("steam_notify", asked);
	}
	/* Somebody pressed one of them in Steam, which is a press on this plugin. The service is told first that the plugin
	 * takes it, as Framey opens the plugin's page otherwise. */
	function messagePressed(name) {
		const act = told.get(name);
		if (!act) return;
		framey("steam_notify", { heard: name }).catch(() => {});
		mine = { used: false };
		mineAt = performance.now();
		tellSafely(act);
	}
	const headset = createFrameyHeadset({ ask: (method, arg) => framey(method, { ...arg, room: true }), world });
	const news = createFrameySteamNews({ ask: framey, world });
	let pieces = null,
		runs = null;
	const work = () => (runs ??= createFrameyRuns({ ask: what => framey("work", what), world }));
	const tellSafely = (fn, ...what) => {
		try {
			fn(...what);
		} catch {} // The host's own functions; they report a plugin's errors themselves.
	};

	const api = {
		id,
		call: (method, arg) => ask({ m: method, a: arg }),
		/* Whether it may, Framey's service decides. A refusal is an answer here, as with Decky, and no error. */
		executeInTab: (...what) => api._inWindow(...what).then(({ success, result }) => ({ success, result })),
		/* The same with the reason of a refusal as a `code`, for own-windows.js. */
		_inWindow: (tab, wait, code) =>
			ask({ w: { tab, wait: wait === true, code: String(code) } }).then(
				back => ({ success: back?.success === true, result: back?.result ?? back?.error ?? null, code: back?.code }),
				error => ({ success: false, result: error.message, code: error.code }),
			),
		fetch: (url, how) => framey("fetch", { ...how, url }),
		stream(url, how) {
			if (closed) return ask(); // It refuses.
			pieces ??= createFrameyPieces({ ask: what => framey("fetch", what), world });
			return pieces(url, how);
		},
		/* The helper's functions by name, for as long as they take, as in Framey's window (fy-api.js). */
		run: (name, ...args) => (closed ? ask() : work().run(name, args)),
		jobs: () => (closed ? ask() : work().jobs()),
		openURL: url => framey("open_url", { url }),
		/* The question stands in Framey's window, which comes up for it (fy_choose.py). */
		files: {
			choose: what =>
				framey("files_choose", { ...what, inside: true, pressed: justPressed() }).then(back => back.picked),
		},
		/* Steam shows it, without buttons. `picture` may still be on its way: decky-toasts.js paints it. */
		notify({ onclose, picture, ...more }) {
			const timer = world.setTimeout(onclose, MESSAGE);
			const send = picture => message({ ...more, picture }).catch(() => {}); // Turned off by the person, for example.
			if (picture) picture.then(send);
			else send();
			return { id: number, dismiss: () => world?.clearTimeout(timer) };
		},
		/* A place in Steam, as { place, … } or as an address that a Decky plugin has. */
		_toPlace: toPlace,
		/* Something of the plugin's hears an event, or it asks for a place: is that a press? */
		_pressed(event) {
			for (const it of event ? [event] : [handling(), world?.event]) notice(it);
		},
		/* For plugins made for Framey, as in their main.js. */
		steam: {
			notify: message,
			open: (place, { appId, page, id, text } = {}) => toPlace({ place, appId, page, id, text }),
			downloads: news.downloads,
			games: news.games,
		},
		headset: headset.api,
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
			} else if (said.event === "steam:press") messagePressed(said.payload);
			else if (said.event === HEADSET) headset.hear(said.payload);
			else for (const { fn } of [...(ears.get(said.event) ?? [])]) tellSafely(fn, said.payload);
		},
		show(on) {
			if (on === api.visible) return;
			api.visible = on;
			for (const { fn } of [...watchers]) tellSafely(fn, on);
		},
		close() {
			closed = true;
			headset.close();
			news.close();
			waiting.clear();
			told.clear();
			ears.clear();
			watchers.clear();
			world = send = pieces = runs = null;
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyRoomApi };
