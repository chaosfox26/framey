/* One plugin's room: a hidden frame in Steam's page with the plugin's own copy of the browser's world. It is given
 * Steam's drawing library behind guards (room-guards.js), a view of Steam's data (steam-data.js) and Framey itself
 * (room-api.js), and everything it leaves in Steam through them can be taken out. What else it finds depends on its kind:
 * `kinds` has a maker for each (decky-room.js, framey-room.js).
 *
 * start(plugin)     -> loads the plugin's file and calls it. Rejects when that fails; then close it.
 * show(spot), hide()-> draws its panel in an element, also of another window, and takes it away
 * hear(text)        -> an answer or an event from Framey's service
 * lend(fn)          -> the plugin's function, safe to give to Steam
 * whenClosing(stage, fn) -> for the modules that change Steam for it: "undo", "redraw", "listeners" or "line"
 * close()           -> the six stages of a removal, in order. Always ends, always takes the frame out.
 * drop(), settle()  -> the same for a plugin that froze, without running any of its code. drop() does all that
 *                      matters at once, because Steam's page is halted then; settle() takes down what the plugin
 *                      drew, and redraws, when it goes on. */

/* An observer that changes what it watches is called again before anything else in Steam gets its turn. One that always
 * does would hold Steam for ever, so it loses its hurry: after MANY rounds in one turn there is a PAUSE before each next
 * call, with all that happened meanwhile, until the plugin has come to rest. A round is counted for the whole room, however
 * many observers are called in it: a plugin may make a new one each time. Returns what ends all of them. */
const calmFrameyObservers = (room, steam) => {
	const MANY = 100,
		PAUSE = 100; // Milliseconds
	const all = new Set(),
		gone = new steam.FinalizationRegistry(ref => all.delete(ref)),
		{ port1, port2 } = new steam.MessageChannel();
	let rounds = 0,
		counted = false, // this round
		slow = false,
		waiting = 0, // Observers with something kept for later
		asked = false; // to hear of Steam's next turn
	port1.onmessage = () => {
		asked = false;
		rounds = 0;
		slow = waiting > 0;
	};
	const nextTurn = () => {
		if (!asked) port2.postMessage(0);
		asked = true;
	};
	const count = () => {
		if (counted) return;
		counted = true;
		rounds++;
		steam.queueMicrotask(() => (counted = false)); // After all that are called in this round.
	};
	const Base = room.MutationObserver;
	const Calm = class extends Base {
		#kept = null;
		#timer = 0;
		#hear;
		constructor(hear) {
			super(typeof hear === "function" ? changes => this.#came(changes) : hear);
			this.#hear = hear;
			const ref = new steam.WeakRef(this);
			all.add(ref);
			gone.register(this, ref);
		}
		#came(changes) {
			if (this.#kept) return void this.#kept.push(...changes);
			nextTurn();
			count();
			if (!slow && rounds <= MANY) return steam.Reflect.apply(this.#hear, this, [changes, this]);
			slow = true;
			waiting++;
			this.#kept = changes;
			this.#timer = steam.setTimeout(() => {
				const kept = this.#take();
				steam.Reflect.apply(this.#hear, this, [kept, this]);
			}, PAUSE);
		}
		#take() {
			if (!this.#kept) return new room.Array();
			const kept = this.#kept;
			steam.clearTimeout(this.#timer);
			this.#kept = null;
			waiting--;
			nextTurn();
			return kept;
		}
		takeRecords() {
			return this.#take().concat(super.takeRecords());
		}
		disconnect() {
			this.#take();
			super.disconnect();
		}
	};
	const { disconnect } = Calm.prototype; // Not what a plugin puts in its place: at the end none of its code runs.
	steam.Object.defineProperty(Calm, "name", { value: "MutationObserver" });
	room.MutationObserver = Calm;
	return () => {
		for (const it of all) {
			const one = it.deref();
			if (one) steam.Reflect.apply(disconnect, one, []);
		}
		all.clear();
		port1.close();
	};
};
const createFrameyRoom = function ({
	window: steam,
	id,
	parts,
	shared,
	failed,
	noted = () => {},
	door,
	send,
	windows,
	pages,
	kinds,
	layout,
	table,
	leftBehind,
	goodbye = 2000,
}) {
	/* Kinds of thing that plugins test with instanceof. Steam's own are of another window, and count as well. */
	const KINDS = ["Map", "Set", "Array", "Object", "Promise", "Error", "Date", "Element", "HTMLElement"];
	const REDRAWN = 300; // Ms that Steam may take to draw anew what the plugin had changed.
	const { document } = steam;
	const hooks = { undo: [], redraw: [], listeners: [], line: [] };
	let frame = document.createElement("iframe"),
		win = null,
		host = null,
		line = null,
		spotted = null,
		around = null,
		closing = null,
		state = "opening";
	const done = new Set();
	const fail = (kind, error, onPage) => {
		if (onPage) host?.renew(); // A part that broke stays away. So a page that is kept is drawn anew.
		try {
			failed(kind, error);
		} catch {}
	};

	frame.style.display = "none";
	frame.setAttribute("data-framey-room", id);
	frame.setAttribute("aria-hidden", "true");
	document.body.append(frame);
	win = frame.contentWindow;
	/* The only things here that belong to the room's window. takeOut() lets go of them: Steam may keep one of our
	 * small functions for ever, and through it anything named here would keep the whole room in memory. */
	let own = { Function: win.Function, array: win.Array.prototype, load: null, blank: null };
	/* A class that extends one of Steam's, as every class part does, counts as Steam's by instanceof. So for those
	 * the browser is asked in which window the class was made: an object made in its name, with no form of its own
	 * given, gets the form of that window. */
	const madeHere = type => {
		const name = steam.Function.prototype.bind.call(type);
		steam.Object.defineProperty(name, "prototype", { value: undefined });
		return steam.Object.getPrototypeOf(steam.Reflect.construct(steam.Array, [], name)) === own.array;
	};
	const isOwn = fn => {
		if (!own) return false;
		if (fn instanceof own.Function) return true;
		const from = steam.Object.getPrototypeOf(fn);
		return typeof from === "function" && from !== steam.Function.prototype && !!fn.prototype && madeHere(fn);
	};
	const guards = createFrameyGuards({
		parts,
		isOwn,
		failed: fail,
		absent: name => noted("absent", name),
		id,
		heard: () => line?.api._pressed(),
	});
	pages?.patches.guard(id, guards.own);
	/* What it puts into Steam's page past all of this. */
	let put = leftBehind?.of(id, win, isOwn);
	if (put) hooks.listeners.push(put.deafen);

	/* ---------- the plugin's world ---------- */

	/* A function of its own, so that none of these names outlives it. */
	(function furnish(room) {
		/* The first script of the frame. Its name tells the watcher whose frame this is, before the plugin runs. */
		const first = room.document.createElement("script");
		first.textContent =
			"window.frameyRoom = { load: url => import(url), blank: () => function () {} };\n//# sourceURL=framey-room/" +
			id +
			"/start.js";
		room.document.head.append(first);
		({ load: own.load, blank: own.blank } = room.frameyRoom);
		delete room.frameyRoom;
		first.remove();
		delete room[door]; // The browser puts it into every window.

		const isKind = room.Function.prototype[Symbol.hasInstance];
		for (const kind of KINDS) {
			const mine = room[kind],
				steams = steam[kind];
			Object.defineProperty(mine, Symbol.hasInstance, {
				value(it) {
					return isKind.call(this, it) || (this === mine && it instanceof steams);
				},
			});
		}
		for (const name of shared.names)
			Object.defineProperty(room, name, {
				configurable: true,
				get: () => shared.get(name),
				set(value) {
					shared.set(name, value, id);
				},
			});
		const data = createFrameySteamData({
			window: steam,
			room,
			lend: guards.lend,
			headset: () => line?.api.headset,
			note: (kind, name) => (kind === "goodbye" ? fail(kind) : noted(kind, name)),
		});
		hooks.listeners.push(data.release, calmFrameyObservers(room, steam));
		for (const [name, get] of Object.entries(data.names))
			Object.defineProperty(room, name, {
				configurable: true,
				get,
				set(value) {
					Object.defineProperty(room, name, { value, writable: true, configurable: true });
				},
			});
		own.steam = data.names.SteamClient;
	})(win);

	function whenClosing(stage, fn) {
		if (state === "closing" || state === "closed") throw new Error("closed");
		hooks[stage].push(fn);
	}

	/* ---------- the plugin ---------- */

	/* What the plugin finds here is made by its kind: decky-room.js or framey-room.js. */
	async function start({ key = "", name = id, kind = "decky", ...plugin }) {
		if (plugin.url) put?.from(plugin.url);
		line = createFrameyRoomApi({ id, key, world: win, send, ...windows });
		const make = kinds[kind];
		if (!make) throw new Error("Framey does not know this kind of plugin");
		host = make({
			api: line.api,
			id,
			name,
			window: win,
			load: own.load,
			blank: own.blank,
			steamClient: own.steam(),
			React: parts.React,
			guards,
			pages,
			layout,
			table,
			noted,
			refused: what => noted("refused", what),
			fault: error => fail("timer", error),
			failed: error => fail("part", error),
			whenClosing,
		});
		await host.load(plugin);
		if (state !== "opening") throw new Error("closed");
		state = "open";
	}
	function hide() {
		if (!spotted) return;
		line.show(false);
		host.hide();
		spotted.remove();
		around.removeEventListener("pagehide", hide);
		spotted = around = null;
	}
	function show(spot) {
		if (state !== "open") return false;
		hide();
		spotted = spot.ownerDocument.createElement("div");
		spotted.style.cssText = "height:100%";
		spot.append(spotted);
		around = spot.ownerDocument.defaultView;
		around.addEventListener("pagehide", hide);
		if (host.show(spotted)) line.show(true);
		else hide();
		return !!spotted;
	}

	/* ---------- the way out ---------- */

	const run = stage => {
		for (const fn of hooks[stage].splice(0).reverse())
			try {
				fn();
			} catch (error) {
				fail("goodbye", error);
			}
	};
	async function sayGoodbye() {
		let timer;
		const late = new Promise(end => (timer = steam.setTimeout(end, goodbye)));
		try {
			await Promise.race([host?.goodbye(), late]);
		} finally {
			steam.clearTimeout(timer);
		}
	}
	const STAGES = [
		["undo", () => run("undo")],
		["redraw", () => run("redraw")],
		["goodbye", sayGoodbye],
		[
			"cut",
			() => {
				guards.cut();
				run("listeners");
			},
		],
		[
			"unmount",
			() => {
				hide();
				host?.dispose();
				guards.unmount();
				run("line");
				line?.close();
			},
		],
		["remove", takeOut],
		/* Without its frame, none of the plugin's code can run any more. */
		[
			"leftovers",
			async () => {
				if (put?.clear()) await new Promise(end => steam.setTimeout(end, REDRAWN));
				clearLast();
			},
		],
	];
	function clearLast() {
		try {
			put?.clear();
		} finally {
			put?.end();
			put = null;
		}
	}
	function takeOut() {
		shared.release(id);
		frame?.remove();
		frame = win = own = host = line = null;
		state = "closed";
	}
	function close() {
		if (state === "closed") return Promise.resolve();
		state = "closing";
		return (closing ||= (async () => {
			for (const [name, stage] of STAGES) {
				if (done.has(name)) continue;
				done.add(name);
				try {
					const wait = stage();
					if (wait) await wait;
				} catch (error) {
					fail("goodbye", error);
				}
			}
		})());
	}
	function drop() {
		if (state === "closed") return;
		for (const [name] of STAGES) done.add(name);
		for (const stage of [
			() => run("undo"),
			guards.forget,
			guards.cut,
			() => run("listeners"),
			() => host?.forget(),
			() => run("line"),
			() => line?.close(),
			takeOut,
			() => put?.clear(),
		])
			try {
				stage();
			} catch (error) {
				fail("goodbye", error);
			}
	}

	return Object.freeze({
		id,
		start,
		hear: text => line?.hear(text),
		show,
		hide,
		lend: guards.lend,
		close,
		drop,
		settle() {
			guards.bury();
			spotted?.remove();
			around?.removeEventListener("pagehide", hide);
			spotted = around = null;
			run("redraw");
			steam.setTimeout(clearLast, REDRAWN);
		},
		/* Only the plugin's changes to Steam's pages. The rest of it stays. */
		undo() {
			run("undo");
			/* Not at once: the last failure may have come while Steam was drawing. */
			steam.queueMicrotask(() => run("redraw"));
		},
		whenClosing,
		window: () => win,
		state: () => state,
		held: guards.held,
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyRoom };
