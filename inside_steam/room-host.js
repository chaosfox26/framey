/* Keeps the rooms in Steam's page. fy's service puts it there with the first room and takes it out after the last.
 *
 * It answers to `window.__frameyRooms`, whose `service` is the number of the Framey that made it. A host with
 * another number belongs to a Framey that is gone: it is always removed, never taken over.
 * installFrameyRooms(service, table, { door }) -> { answer, missing }; "found" means that rooms may open. `door` is the
 * name of the function by which the browser takes messages for Framey (calls.py). It is taken off the page at once.
 * Plugins made for Framey can come at once. For another kind its maker is brought first, with learn({ kind: make }). */
const installFrameyRooms = async function (service, table, { window: steam = window, door, ...given } = {}) {
	const NAME = "__frameyRooms",
		MARK = "data-framey-room",
		FAILURES = 3, // of a plugin's parts, within
		WITHIN = 5 * 60000, // these ms: then its changes to Steam's pages go
		ALONE = 5 * 60000, // without a word from the service: then everything goes
		LEAVE = 3000, // the longest that all goodbyes together may take
		OLD = 4000; // the longest an old host may take to leave
	/* Names by which plugins find each other. Each lives as long as the plugin that set it. */
	const SHARED = ["MicroSDeck", "AUDIOLOADER_MENUMUSIC", "__DECK_SHELVES_API__"];
	const { document } = steam;
	const send = steam[door] ?? (() => {});
	delete steam[door];
	const some = names => [...names].slice(0, 5);
	const pause = ms => new Promise(end => steam.setTimeout(end, ms));

	const old = steam[NAME];
	if (old?.service === service) {
		for (const room of document.querySelectorAll("[" + MARK + "]")) delete room.contentWindow?.[door];
		return { answer: "found", missing: [] };
	}
	if (old) {
		try {
			await Promise.race([old.close(), pause(OLD)]);
		} catch {}
		for (const left of document.querySelectorAll("[" + MARK + "]")) left.remove();
		delete steam[NAME];
	}
	const layout = createFrameyLayout({ window: steam, table, ...given });
	const ready = await layout.needs("rooms");
	if (ready.answer !== "found") {
		layout.dispose();
		return ready;
	}
	const part = async name => (await layout.find(name)).value;
	const parts = {
		React: await part("react"),
		JSX: await part("jsx"),
		page: await part("page-part"),
		drawing: await part("drawing"),
	};
	const { React } = parts;
	parts.mistakes = createFrameyMistakes({ React });
	/* Kept by the layout, so that a plugin's search finds them at once. */
	await part("reaction");
	await part("menus");

	const patches = createFrameyPatchList({
		React,
		mistakes: parts.mistakes,
		failed: id => failed(id, "call"),
		drawn: layout.learn,
	});
	const pages = createFrameyPageChanges({
		window: steam,
		React,
		layout,
		patches,
		failed: id => failed(id, "call"),
		noted: (id, kind, name, there) => notes.get(id)?.[kind][there ? "delete" : "add"](name),
		news: () => void turn++,
	});
	const tabs = createFrameySteamTabs({
		window: steam,
		React,
		layout,
		patches,
		failed: id => failed(id, "call"),
		noted: (id, kind, name, there) => notes.get(id)?.[kind][there ? "delete" : "add"](name),
	});
	const menus = createFrameySteamMenus({
		React,
		layout,
		patches,
		sign: table.drawn["menu of a game"],
		news: () => void turn++,
	});
	const windows = createFrameySteamWindows({ window: steam, layout }),
		windowStyles = createFrameyWindowStyles({ window: steam, windows });
	const onTop = createFrameyOnTop({
		window: steam,
		place: layout.mainWindow,
		failed: (id, kind) => failed(id, kind),
	});
	const rooms = new Map(),
		notes = new Map(),
		kinds = { framey: createFrameyOwnRoom },
		names = new Map();
	let turn = 1, // goes up whenever state() has something new
		alone = 0,
		gone = null,
		tidied = false;
	/* As the page's next piece of work. A message, because a hidden page may hold timers back. */
	const next = fn => {
		const { port1, port2 } = new steam.MessageChannel();
		port1.onmessage = () => {
			port1.close();
			fn();
		};
		port2.postMessage(0);
	};

	/* ---------- does Steam's drawing library still draw? ---------- */

	const box = document.createElement("div");
	box.setAttribute(MARK, "");
	box.style.display = "none";
	document.body.append(box);
	const test = { asked: 0, raise: null };
	const Counter = () => {
		const [count, raise] = React.useState(0);
		test.raise = raise;
		return String(count);
	};
	const counter = parts.drawing.createRoot(box);
	counter.render(React.createElement(Counter));

	/* React writes on each element whose drawing it is. One that Steam's own copy of React holds is Steam's now. */
	const holder = Object.keys(box).find(key => key.startsWith("__reactContainer$")) ?? "",
		drawnIn = holder.replace("Container", "Fiber");
	const leftBehind = createFrameyLeftBehind({
		window: steam,
		windows,
		/* Without that sign it cannot be known. Then only what has nothing in it is taken for the plugin's alone. */
		isSteams: it => (holder ? !!(it[drawnIn] || it[holder]) : it.childElementCount > 0),
	});

	/* Steam counts how deep it is inside a change of its values, and tells nobody of anything until it is out again. Code
	 * that was ended in there leaves that count up for good. So: does one that wants to hear at once still hear? */
	function hears() {
		const watch = layout.now("reaction").value;
		let heard = !watch;
		try {
			watch?.(
				() => 1,
				() => {
					heard = true;
				},
				{ fireImmediately: true },
			)();
		} catch {
			return true; // Another trouble, and not one that a restart of Steam is known to mend.
		}
		return heard;
	}

	/* ---------- failures ---------- */

	function failed(id, kind) {
		const note = notes.get(id);
		if (!note) return;
		note.failures[kind] = (note.failures[kind] || 0) + 1;
		turn++;
		if (kind !== "part" && kind !== "handler" && kind !== "call") return;
		const now = steam.performance.now();
		/* Only the last few: a function that Steam calls for each changed value can fail very often. */
		note.recent.push(now);
		if (note.recent.length > FAILURES) note.recent.shift();
		if (note.recent.length < FAILURES || now - note.recent[0] >= WITHIN || !note.changes || note.stopping) return;
		/* Not in the middle of a drawing: React draws a piece that failed a second time, and reports it to Steam as an
		 * error of its own when that suddenly works. */
		note.stopping = true;
		next(() => {
			if (notes.get(id) !== note) return;
			note.changes = false;
			note.why = "kept failing";
			turn++;
			rooms.get(id)?.undo();
		});
	}
	const shared = {
		names: SHARED,
		get: name => names.get(name)?.value,
		set: (name, value, id) => void names.set(name, { value, id }),
		release(id) {
			for (const [name, it] of names) if (it.id === id) names.delete(name);
		},
	};

	/* ---------- rooms ---------- */

	async function open({ id, changes = true, ...plugin }) {
		if (gone) throw new Error("closed");
		if (rooms.has(id)) await close(id);
		notes.set(id, {
			failures: {},
			recent: [],
			changes,
			why: "",
			absent: new Set(),
			refused: new Set(),
			missing: new Set(),
		});
		const room = createFrameyRoom({
			window: steam,
			id,
			parts,
			shared,
			failed: kind => failed(id, kind),
			noted: (kind, name, there) => notes.get(id)?.[kind][there ? "delete" : "add"](name),
			door,
			send,
			windows,
			kinds,
			layout,
			table,
			leftBehind,
			pages: {
				patches,
				pages,
				menus,
				tabs,
				onTop,
				windows,
				windowStyles,
				styles: layout.styles,
				allowed: () => notes.get(id)?.changes === true,
			},
		});
		rooms.set(id, room);
		turn++;
		try {
			await room.start(plugin);
			return { ok: true };
		} catch {
			const { absent } = notes.get(id) || {};
			if (rooms.get(id) === room) await close(id);
			return { ok: false, absent: [...(absent || [])].slice(0, 5) };
		}
	}
	async function close(id) {
		const room = rooms.get(id);
		if (!room) return;
		await room.close();
		if (rooms.get(id) === room) rooms.delete(id);
		turn++;
	}
	/* For a frozen plugin, or when Framey ends and Steam is busy. Runs while Steam's page is halted, so it does
	 * everything in one go. `leaving`: the host goes too, without waiting for anything a plugin may hold up. */
	function drop(ids = [...rooms.keys()], leaving = false) {
		const dropped = ids.map(id => rooms.get(id)).filter(Boolean);
		for (const room of dropped) {
			room.drop();
			rooms.delete(room.id);
		}
		turn++;
		next(() => {
			for (const room of dropped) room.settle();
			if (leaving) tidy();
		});
		return dropped.length;
	}
	function listen() {
		steam.clearTimeout(alone);
		if (!gone) alone = steam.setTimeout(() => host.close(), ALONE);
	}

	const host = Object.freeze({
		service,
		learn: more => void Object.assign(kinds, more),
		open,
		close: id => (id === undefined ? leave() : close(id)),
		drop,
		show: (id, spot) => rooms.get(id)?.show(spot) ?? false,
		hide: id => rooms.get(id)?.hide(),
		/* Its panel into the element with this mark, in Framey's own window or in Steam's main one, which can hold
		 * Framey too. The service made the mark's words harmless. */
		async place(id, mark) {
			const room = rooms.get(id);
			room?.hide();
			if (!mark) return "shown";
			if (room?.state() !== "open") return "";
			const main = (await layout.find("main-window")).value?.BrowserWindow;
			for (const place of [steam.__frameyPanelHost?.popup, main]) {
				const spot = place && !place.closed && place.document.querySelector("[data-framey-place='" + mark + "']");
				if (spot) return room.show(spot) ? "shown" : "no panel";
			}
			return "no place";
		},
		hear: (id, text) => rooms.get(id)?.hear(text),
		/* The sign of life: one number. A new one means that state() has news. It comes with the page's next piece
		 * of work, so a page that is stuck cannot give it, not even while it is halted. */
		pulse() {
			listen();
			layout.again(); // Steam's window may have come late, or be a new one.
			return new Promise(answer =>
				next(() => {
					answer(turn); // First: without this sign of life the page counts as stuck.
					try {
						onTop.look();
						leftBehind.look();
					} catch {}
				}),
			);
		},
		state: () => ({
			turn,
			rooms: [...rooms].map(([id, room]) => {
				const { failures, changes, why, ...asked } = notes.get(id);
				return {
					id,
					state: room.state(),
					failures: { ...failures },
					changes,
					why,
					absent: some(asked.absent), // Parts of React that it asked for and Steam lacks,
					missing: some(asked.missing), // calls of Steam's program that are no longer there,
					refused: some(asked.refused), // and what it wanted to change.
					pages: pages.of(id), // { changes, lacks }: the addresses of Steam's pages,
					menu: menus.of(id), // and whether it changes the menu of a game.
					here: pages.shows(id), // Is the page that Steam shows now one that it changes, or its own?
					touches: patches.lasts(id), // Does it keep something of Steam's changed whatever page is open?
				};
			}),
		}),
		scripts: createFrameyWindowScripts({ windows, layout }),
		raise() {
			test.raise?.(++test.asked);
			return true;
		},
		draws: () => box.textContent === String(test.asked) && hears(),
		/* For the parts of Framey that change Steam for a plugin. */
		room: id => rooms.get(id),
		layout,
	});
	function tidy() {
		if (tidied) return;
		tidied = true;
		steam.clearTimeout(alone);
		pages.dispose();
		tabs.dispose();
		menus.dispose();
		windowStyles.dispose();
		leftBehind.dispose();
		layout.dispose();
		try {
			counter.unmount();
		} catch {}
		box.remove();
		if (steam[NAME] === host) delete steam[NAME];
	}
	/* A goodbye may loop and take others down with it. So this waits a while for all of them, and then goes. */
	function leave() {
		return (gone ||= (async () => {
			steam.clearTimeout(alone);
			await Promise.race([Promise.all([...rooms.keys()].map(id => close(id))), pause(LEAVE)]);
			if (rooms.size) drop(undefined, true);
			else tidy();
		})());
	}
	/* While this looked for Steam's parts, another Framey may have come. */
	if (steam[NAME]) {
		await leave();
		return { answer: "not sure", missing: [] };
	}
	Object.defineProperty(steam, NAME, { value: host, configurable: true, enumerable: false });
	listen();
	return { answer: "found", missing: [] };
};
if (typeof module !== "undefined" && module.exports) module.exports = { installFrameyRooms };
