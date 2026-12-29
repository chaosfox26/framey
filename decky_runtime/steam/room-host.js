/* Keeps the rooms in Steam's page. fy's service puts it there with the first room and takes it out after the last.
 *
 * It answers to `window.__frameyRooms`, whose `service` is the number of the Framey that made it. A host with
 * another number belongs to a Framey that is gone: it is always removed, never taken over.
 * installFrameyRooms(service, table) -> { answer, missing }; "found" means that rooms may open. */
const installFrameyRooms = async function (service, table, { window: steam = window, ...given } = {}) {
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
	const pause = ms => new Promise(end => steam.setTimeout(end, ms));

	const old = steam[NAME];
	if (old?.service === service) return { answer: "found", missing: [] };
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

	const rooms = new Map(),
		notes = new Map(),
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

	/* ---------- failures ---------- */

	function failed(id, kind) {
		const note = notes.get(id);
		if (!note) return;
		note.failures[kind] = (note.failures[kind] || 0) + 1;
		turn++;
		if (kind !== "part" && kind !== "handler" && kind !== "call") return;
		const now = steam.performance.now();
		note.recent = note.recent.filter(at => now - at < WITHIN);
		note.recent.push(now);
		if (note.recent.length < FAILURES || !note.changes) return;
		note.changes = false;
		note.why = "kept failing";
		rooms.get(id)?.undo();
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

	async function open({ id, url, changes = true }) {
		if (gone) throw new Error("closed");
		if (rooms.has(id)) await close(id);
		notes.set(id, { failures: {}, recent: [], changes, why: "", absent: new Set() });
		const room = createFrameyRoom({
			window: steam,
			id,
			parts,
			shared,
			failed: kind => failed(id, kind),
			absent: name => notes.get(id)?.absent.add(name),
		});
		rooms.set(id, room);
		turn++;
		try {
			await room.start(url);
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
		open,
		close: id => (id === undefined ? leave() : close(id)),
		drop,
		show: (id, spot) => rooms.get(id)?.show(spot) ?? false,
		hide: id => rooms.get(id)?.hide(),
		/* The sign of life: one number. A new one means that state() has news. It comes with the page's next piece
		 * of work, so a page that is stuck cannot give it, not even while it is halted. */
		pulse() {
			listen();
			return new Promise(answer => next(() => answer(turn)));
		},
		state: () => ({
			turn,
			rooms: [...rooms].map(([id, room]) => {
				const { failures, changes, why, absent } = notes.get(id);
				return { id, state: room.state(), failures: { ...failures }, changes, why, absent: [...absent].slice(0, 5) };
			}),
		}),
		raise() {
			test.raise?.(++test.asked);
			return true;
		},
		draws: () => box.textContent === String(test.asked),
		/* For the parts of Framey that change Steam for a plugin. */
		room: id => rooms.get(id),
		layout,
	});
	function tidy() {
		if (tidied) return;
		tidied = true;
		steam.clearTimeout(alone);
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
