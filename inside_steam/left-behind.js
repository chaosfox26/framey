/* What a plugin puts into Steam's own page past the room: through the window that Steam's data hands over, a part's own
 * element, or `parent`. Its styles, boxes, listeners and values go with it; Steam's and another plugin's stay.
 *
 * Whose something is, is only said when it is certain: an element made with the room's own document is of the room's world,
 * a listener is a function of that world, and for all else the browser says which script put it there. That is asked
 * at the few places through which things come in: the page's head, body and root. Steam's drawing puts what it draws deeper, so
 * it never passes here. A place asks only while it is used, and nothing runs at rest. What stood there before, or came from
 * anybody else, is noted as such: a plugin may take Steam's own out and put it back, and it is still Steam's.
 *
 * of(id, world, isOwn) -> one room's part: { from(url), deafen(), clear(), end() }
 *    from(url) -> the plugin's code comes from here
 *    deafen()  -> ends its listeners
 *    clear()   -> takes out what is still there. True when something was left because Steam has its own in it: Steam may just
 *                 be taking that out. Runs none of the plugin's code once its frame is gone
 *    end()     -> forgets the room
 * look()    -> Steam may have opened a window since. The service's sign of life asks for it, so there is no clock in here
 * dispose() -> Steam's page is as it was
 *
 * What stays, because nobody can say whose it is: what a plugin made with Steam's document and put deep into Steam's
 * drawing, where it goes when Steam draws that place anew, and what it changed on an element of Steam's. */

/* Out here because Steam may keep it for ever: it holds the cell, which dispose() empties. */
const frameyPlace = (name, cell, home) =>
	function (...given) {
		const at = this ?? home,
			real = Object.getPrototypeOf(at)[name];
		let after;
		try {
			after = cell.passes?.(name, at, given, cell.place);
		} catch {} // Whatever is wrong with our look at it, Steam's call goes through.
		const back = Reflect.apply(real, at, given);
		after?.();
		return back;
	};
const createFrameyLeftBehind = function ({ window: steam, windows, isSteams }) {
	const PUTS = ["append", "prepend", "appendChild", "insertBefore", "insertAdjacentElement"],
		SWEEP = 64, // So many, before those are forgotten that the plugin has taken away itself.
		FRAMES = 4;
	const rooms = new Map(),
		places = new Map(), // Steam's window -> { doc, ats, styles, mine }: where Framey stands before a function there
		others = new WeakSet(), // What came to these places from somebody who is no plugin, or whom nobody knows
		values = new Map(); // The style of a root or a body -> name -> { own, puts: [{ room, now }] }, the newest last
	/* Steam's list of windows may fail after an update of Steam. What is known here goes all the same. */
	function all() {
		try {
			return windows.all();
		} catch {
			return [];
		}
	}

	/* ---------- whose is it? ---------- */

	/* The script that called the place, and no other: when a plugin asks Steam for a page, what Steam then puts in is Steam's. */
	function caller(place) {
		const { Error } = steam,
			limit = Error.stackTraceLimit,
			at = {};
		let lines;
		try {
			Error.stackTraceLimit = FRAMES;
			Error.captureStackTrace(at, place);
			lines = String(at.stack).split("\n");
		} finally {
			Error.stackTraceLimit = limit;
		}
		/* A line of the browser's own, such as a list's forEach, has no script. */
		return lines.find(line => /^\s+at .*:\d+:\d+\)?$/.test(line)) ?? "";
	}
	function whoseCall(place) {
		const line = caller(place),
			found = [...rooms.values()].filter(it =>
				it.sources.some(from => line.includes("(" + from) || line.includes(" " + from)),
			);
		return found.length === 1 ? found[0] : null;
	}
	const madeIn = (room, node) => room.isNode(node);
	const roomOf = node => [...rooms.values()].find(it => madeIn(it, node) || it.nodes.has(node));

	/* ---------- the places ---------- */

	function putting(name, given, place) {
		const nodes = (
			name === "insertAdjacentElement" ? [given[1]] : name === "insertBefore" ? [given[0]] : given
		).flatMap(it => (it?.nodeType === 11 ? [...it.childNodes] : it?.nodeType ? [it] : []));
		let caller;
		for (const node of nodes) {
			if (node.isConnected || others.has(node)) continue; // Something of somebody's that only moves.
			const room = roomOf(node) || (caller ??= whoseCall(place) ?? false);
			if (room) remember(room, node);
			else others.add(node);
		}
		return undefined;
	}
	function remember({ nodes }, node) {
		if (nodes.size >= SWEEP) for (const old of nodes) if (!old.isConnected) nodes.delete(old);
		nodes.add(node);
	}
	function listening(at, [type, heard, how]) {
		const fn = typeof heard === "function" ? heard : heard?.handleEvent;
		if (typeof fn !== "function" || steam.Object.getPrototypeOf(fn) === steam.Function.prototype) return;
		const room = [...rooms.values()].find(it => it.isOwn(fn));
		if (!room) return;
		const { ears } = room;
		if (ears.length >= room.sweepAt) {
			room.ears = ears.filter(it => it.heard.deref());
			room.sweepAt = steam.Math.max(SWEEP, room.ears.length * 2);
		}
		room.ears.push({
			at,
			type,
			heard: new steam.WeakRef(heard),
			capture: typeof how === "object" ? how?.capture === true : !!how,
		});
	}
	const read = (style, name) => [style.getPropertyValue(name), style.getPropertyPriority(name)];
	const same = (one, other) => one[0] === other[0] && one[1] === other[1];
	/* "overflow" stands for two values, and Steam may have set only one of them. */
	function each(name) {
		if (String(name).startsWith("--")) return [name];
		const { style } = steam.document.createElement("i");
		style.setProperty(name, "initial");
		return [...style];
	}
	/* Several plugins may set one value. So all of them are kept in their order: whoever goes takes only its own away. */
	function setting(at, [name], place) {
		const room = whoseCall(place);
		if (!room) return undefined;
		const before = each(name).map(it => [it, read(at, it)]);
		return () => {
			if (!values.has(at)) values.set(at, new Map());
			const names = values.get(at);
			for (const [one, was] of before) {
				let it = names.get(one);
				/* Somebody else has set it since. Then that is what comes back. */
				if (!it || !same(it.puts.at(-1).now, was)) names.set(one, (it = { own: was, puts: [] }));
				it.puts = [...it.puts.filter(put => put.room !== room), { room, now: read(at, one) }];
			}
		};
	}
	function putBack(room) {
		for (const [style, names] of values)
			for (const [name, it] of names) {
				const newest = it.puts.at(-1);
				it.puts = it.puts.filter(put => put.room !== room);
				/* Only what nobody has changed since. */
				if (newest.room === room && same(read(style, name), newest.now))
					style.setProperty(name, ...(it.puts.at(-1)?.now ?? it.own));
				if (!it.puts.length) names.delete(name);
			}
	}
	const cell = {
		passes(name, at, given, place) {
			if (name === "addEventListener") return listening(at, given);
			if (at[name] !== place) return undefined; // Somebody's own function stands before ours: it calls for everybody.
			return name.endsWith("Property") ? setting(at, given, place) : putting(name, given, place);
		},
	};
	function watch(win) {
		const doc = windows.documentOf(win),
			{ documentElement: root, head, body } = doc;
		if (!body) return;
		const mine = [],
			front = [head, body, root];
		const place = (at, name) => {
			if (steam.Object.prototype.hasOwnProperty.call(at, name)) return; // Steam has one of its own there.
			const own = { passes: (...what) => cell.passes?.(...what) };
			const fn = (own.place = frameyPlace(name, own, win));
			steam.Object.defineProperty(at, name, { value: fn, configurable: true, writable: true });
			mine.push({ at, name, fn, own });
		};
		for (const at of front) for (const node of at.childNodes) if (!roomOf(node)) others.add(node);
		for (const at of front) for (const name of PUTS) place(at, name);
		for (const at of [win, doc, root, body]) place(at, "addEventListener");
		for (const at of [root, body]) for (const name of ["setProperty", "removeProperty"]) place(at.style, name);
		places.set(win, { doc, ats: [win, doc, ...front], styles: [root.style, body.style], mine });
	}
	function giveBack({ mine }) {
		for (const { at, name, fn, own } of mine) {
			own.passes = own.place = null;
			try {
				if (at[name] === fn) delete at[name];
			} catch {} // A window that went to a page of the web answers nothing any more.
		}
	}
	/* What a plugin did in a window that is gone needs no way back, and would keep that window in memory. */
	function forget({ doc, ats, styles }) {
		for (const room of rooms.values()) {
			for (const node of room.nodes) if (node.ownerDocument === doc) room.nodes.delete(node);
			room.ears = room.ears.filter(it => !ats.includes(it.at));
		}
		for (const style of styles) values.delete(style);
	}
	function look() {
		for (const [win, it] of places)
			if (windows.documentOf(win) !== it.doc) {
				giveBack(it);
				places.delete(win);
				forget(it);
			}
		for (const win of rooms.size ? all() : [])
			try {
				if (!places.has(win)) watch(win);
			} catch {} // A window that is just closing. No plugin may be kept out for it.
	}

	/* ---------- one room ---------- */

	function of(id, world, isOwn) {
		const { prototype } = world.Node,
			{ isPrototypeOf } = steam.Object.prototype,
			made = new steam.WeakSet();
		/* The browser may drop the object of an element that nobody holds, and make it anew in Steam's name when it is looked at.
		 * One that stands in such a set it keeps, for as long as the element lives. */
		for (const name of ["createElement", "createElementNS"]) {
			const make = world.Document.prototype[name];
			world.Document.prototype[name] = function (...given) {
				const node = Reflect.apply(make, this, given);
				made.add(node);
				return node;
			};
		}
		const room = {
			isOwn,
			isNode: node => isPrototypeOf.call(prototype, node),
			sources: ["framey-window/" + id + ".js:", id + "/steam.js:"], // Its code in Steam's windows, and of one made for Framey
			nodes: new Set(),
			ears: [],
			sweepAt: SWEEP,
		};
		rooms.set(id, room);
		look();
		/* Something of Steam's or of another plugin's in it? */
		const foreign = node =>
			[node, ...(node.querySelectorAll?.("*") ?? [])].some(
				it => isSteams(it) || others.has(it) || ![undefined, room].includes(roomOf(it)),
			);
		function* there() {
			yield* room.nodes;
			for (const win of all())
				for (const node of windows.documentOf(win).querySelectorAll("*")) if (room.isNode(node)) yield node;
		}
		return steam.Object.freeze({
			from(url) {
				room.sources.push(url + ":");
				/* Its other files lie beside it. A file that lies in no folder has none. */
				const folder = url.slice(0, url.lastIndexOf("/") + 1);
				if (/^\w+:\/\/[^/]+\/./.test(folder)) room.sources.push(folder);
			},
			deafen() {
				look(); // Whatever is listed after this can still be asked.
				for (const { at, type, heard, capture } of room.ears.splice(0)) {
					const it = heard.deref();
					if (it) at.removeEventListener(type, it, capture);
				}
				/* Its own function in the place of ours would stay for ever, and hide from us who calls. */
				for (const { mine } of places.values())
					for (const { at, name, fn } of mine) if (at[name] !== fn && isOwn(at[name])) at[name] = fn;
			},
			clear() {
				let left = false;
				for (const node of [...there()]) {
					if (!node.isConnected) continue;
					if (foreign(node)) left = true;
					else node.remove();
				}
				putBack(room);
				return left;
			},
			end() {
				if (rooms.get(id) === room) rooms.delete(id);
			},
		});
	}

	return Object.freeze({
		of,
		look,
		dispose() {
			cell.passes = null;
			for (const it of places.values()) giveBack(it);
			places.clear();
			values.clear();
			rooms.clear();
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyLeftBehind };
