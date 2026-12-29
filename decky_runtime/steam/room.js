/* One plugin's room: a hidden frame in Steam's page with the plugin's own copy of the browser's world. It is given
 * Steam's drawing library behind guards (room-guards.js), and everything it leaves in Steam can be taken out.
 *
 * start(url)        -> loads the plugin's file and calls it. Rejects when that fails; then close it.
 * show(spot), hide()-> draws its panel in an element, also of another window, and takes it away
 * lend(fn)          -> the plugin's function, safe to give to Steam
 * whenClosing(stage, fn) -> for the modules that change Steam for it: "undo", "redraw", "listeners" or "line"
 * close()           -> the six stages of a removal, in order. Always ends, always takes the frame out.
 * drop(), settle()  -> the same for a plugin that froze, without running any of its code. drop() does all that
 *                      matters at once, because Steam's page is halted then; settle() takes down what the plugin
 *                      drew, and redraws, when it goes on. */
const createFrameyRoom = function ({ window: steam, id, parts, shared, failed, absent = () => {}, goodbye = 2000 }) {
	/* Kinds of thing that plugins test with instanceof. Steam's own are of another window, and count as well. */
	const KINDS = ["Map", "Set", "Array", "Object", "Promise", "Error", "Date", "Element", "HTMLElement"];
	const { document } = steam;
	const hooks = { undo: [], redraw: [], listeners: [], line: [] };
	let frame = document.createElement("iframe"),
		win = null,
		plugin = null,
		panel = null,
		closing = null,
		state = "opening";
	const done = new Set();
	const fail = (kind, error) => {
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
	let own = { Function: win.Function, array: win.Array.prototype, load: null };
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
	const guards = createFrameyGuards({ parts, isOwn, failed: fail, absent });

	/* ---------- the plugin's world ---------- */

	/* A function of its own, so that none of these names outlives it. */
	(function furnish(room) {
		/* The first script of the frame. Its name tells the watcher whose frame this is, before the plugin runs. */
		const first = room.document.createElement("script");
		first.textContent = "window.frameyLoad = url => import(url);\n//# sourceURL=framey-room/" + id + "/start.js";
		room.document.head.append(first);
		own.load = room.frameyLoad;
		delete room.frameyLoad;
		first.remove();

		room.addEventListener("error", event => fail("timer", event.error));
		room.addEventListener("unhandledrejection", event => fail("timer", event.reason));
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
		const library = guards.library();
		/* A request that waits without going on would hold all of Steam, and not even a halt helps then. */
		const { open } = room.XMLHttpRequest.prototype;
		room.XMLHttpRequest.prototype.open = function (...how) {
			if (how.length > 2 && !how[2])
				throw new room.DOMException("Framey allows no request that Steam has to wait for.", "InvalidAccessError");
			return open.apply(this, how);
		};
		Object.assign(room, { SP_REACT: library.react, SP_REACTDOM: library.page, SP_JSX: library.jsx });
	})(win);

	/* ---------- the plugin ---------- */

	async function start(url) {
		const file = await own.load(url);
		if (state !== "opening") throw new Error("closed");
		const made = typeof file.default === "function" ? file.default() : file.default;
		if (!made || typeof made !== "object") throw new Error("not a plugin");
		plugin = made;
		state = "open";
	}
	function hide() {
		const old = panel;
		panel = null;
		old?.root.unmount();
		old?.box.remove();
	}
	function show(spot) {
		if (state !== "open" || !plugin.content) return false;
		hide();
		const box = spot.ownerDocument.createElement("div");
		spot.append(box);
		panel = { box, root: guards.createRoot(box) };
		panel.root.render(plugin.content);
		return true;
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
		const field = panel?.box.ownerDocument.activeElement;
		if (field && panel.box.contains(field)) field.blur();
		const leave = plugin?.onDismount;
		if (typeof leave !== "function") return;
		let timer;
		const late = new Promise(end => (timer = steam.setTimeout(end, goodbye)));
		try {
			await Promise.race([leave.call(plugin), late]);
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
				guards.unmount();
				run("line");
			},
		],
		["remove", takeOut],
	];
	function takeOut() {
		shared.release(id);
		frame?.remove();
		frame = win = own = plugin = null;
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
			() => run("line"),
			takeOut,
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
		show,
		hide,
		lend: guards.lend,
		close,
		drop,
		settle() {
			guards.bury();
			panel?.box.remove();
			panel = null;
			run("redraw");
		},
		/* Only the plugin's changes to Steam's pages. The rest of it stays. */
		undo() {
			run("undo");
			run("redraw");
		},
		whenClosing(stage, fn) {
			if (state === "closing" || state === "closed") throw new Error("closed");
			hooks[stage].push(fn);
		},
		window: () => win,
		state: () => state,
		held: guards.held,
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyRoom };
