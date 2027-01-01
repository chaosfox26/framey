/* Steam's windows for a plugin made for Framey: its styles and its code there, by the names in steam-windows.js. It is part
 * of the plugin's `api.steam` (framey-room.js).
 *
 *   windows()              -> [{ name, open }]
 *   style(name, css)       -> a style in every window of that name, now and later
 *   run(name, code, ...given) -> runs a text or a function there. What it says comes back as `value`, also a promise's
 * Each gives { ok, open, value?, code?, error?, remove() } and never throws. `open`: false means that Steam has not opened
 * this window now, and that the style or the code waits for it. If the code gives back a function, that is its way back: it
 * is called when the plugin goes, and the code runs again in each new window of that name.
 *
 * Styles belong to the plugin's place in Steam. Whether code may run is asked of Framey's service each time (`execute`), also
 * for a window that opens later: so a yes that was taken back counts at once, and whoever freezes Steam has a name.
 *
 *   back()   -> calls the ways back. They are the plugin's code
 *   forget() -> the same without calling them, after a freeze
 *   onNo(fn) -> given: tells when the person takes their yes back */
const createFrameyOwnWindows = function ({
	id,
	window,
	windows,
	styles,
	execute,
	allowed,
	whenClosing,
	onNo,
	failed = () => {},
}) {
	const WAYS = "framey.ways-back", // Under this symbol a window keeps what its code gave back.
		TITLED = 1000, // Ms after which a new window has its title at the latest.
		REFUSED = ["asked", "not_allowed"];
	const works = new Set(); // { name, text, slot, seen, stays, over, running, missed }: the code that runs, waits or has a way back
	let last = Promise.resolve(),
		stop = null,
		gone = false,
		forgotten = false;
	const no = (code, error) => ({ ok: false, code, error, remove() {} });
	const may = () => !gone && allowed();
	const NOT_NOW = ["not_now", "This plugin may not change Steam's pages now"];
	const noWindow = name => no("no_window", 'Steam has no window called "' + String(name).slice(0, 60) + '"');

	/* ---------- a style ---------- */

	async function style(name, css) {
		if (!may()) return no(...NOT_NOW);
		if (typeof css !== "string") return no("bad_style", "A style is a text");
		if (!windows.known(name)) return noWindow(name);
		try {
			let mine = styles.add(id, name, css, true);
			return {
				ok: true,
				open: windows.named(name).length > 0,
				remove() {
					if (mine && !gone) styles.remove(id, name, mine);
					mine = null;
				},
			};
		} catch (error) {
			return no(error.code, error.message);
		}
	}

	/* ---------- code ---------- */

	const textOf = (code, given) => {
		if (typeof code === "string") return code;
		if (typeof code !== "function") throw new TypeError("Code is a text or a function");
		return "(" + code + ")(" + given.map(it => JSON.stringify(it) ?? "undefined").join(", ") + ")";
	};
	const wrapped = ({ text, slot }) =>
		`((said, tell) => (typeof said?.then === "function" ? Promise.resolve(said).then(tell) : tell(said)))((0, eval)(${JSON.stringify(
			text + "\n//# sourceURL=framey-window/" + id + ".js",
		)}), said => {
			const ways = (globalThis[Symbol.for("${WAYS}")] ??= {}), slot = ${JSON.stringify(slot)}, late = slot in ways;
			delete ways[slot];
			if (typeof said !== "function") return JSON.stringify({ value: said ?? null });
			if (late) said(); // It was to go while its code was still running.
			else ways[slot] = said;
			return "{}";
		})`;
	const waysOf = win => (windows.documentOf(win) ? win[Symbol.for(WAYS)] : null) ?? {};
	/* Where code may still be running, a mark takes the place of its way back: by the time that it is through, nobody may
	 * hear its answer any more. Then it goes back by itself. */
	const mark = (work, win) => {
		if (windows.documentOf(win)) (win[Symbol.for(WAYS)] ??= {})[work.slot] = null;
	};
	/* Calls the way back of this work, wherever there is one. */
	function end(work) {
		work.over = true;
		works.delete(work);
		for (const win of windows.all()) {
			const ways = waysOf(win),
				way = ways[work.slot];
			delete ways[work.slot];
			if (win === work.running) mark(work, win);
			try {
				way?.();
			} catch (error) {
				failed(error);
			}
		}
	}
	/* `missed`: Steam closed the window before the code was through, as a small menu can at any moment. That is no mistake of
	 * the plugin, and whatever the code did went with the window. So it waits for the next one. */
	async function into(work, win) {
		work.seen.add(win);
		work.running = win;
		work.missed = false;
		const said = await execute(windows.callOf(win), true, wrapped(work));
		work.running = null;
		const answer = said.success ? JSON.parse(said.result) : {}; // With a way back it has no `value`.
		if (!windows.documentOf(win) && !("value" in answer) && !REFUSED.includes(said.code)) {
			work.missed = true;
			work.stays = !work.over;
			return { ok: true, open: false, value: null };
		}
		if (!said.success) {
			if (!said.code) mark(work, win); // It may only have taken too long.
			return no(said.code ?? "failed", String(said.result));
		}
		if (work.over) end(work);
		else if (waysOf(win)[work.slot]) work.stays = true;
		return { ok: true, open: true, value: answer.value ?? null };
	}
	async function begin(work) {
		if (work.over) return no(...NOT_NOW);
		const there = windows.named(work.name),
			remove = () => (end(work), follow()),
			waits = { ok: true, open: false, value: null, remove };
		if (!there.length) {
			/* The person may have to answer first, so the service is asked at once and not when the window opens. */
			const said = await execute(work.name, true, "0");
			if (REFUSED.includes(said.code)) return no(said.code, said.result);
			work.stays = !work.over;
			return waits;
		}
		let first = null;
		for (const win of there) {
			const said = await into(work, win);
			if (!work.missed) first ??= said;
			if (REFUSED.includes(said.code)) break;
		}
		return first ? { ...first, remove } : waits;
	}
	/* One after the other: the service lets each plugin run one piece of code at a time. */
	const inTurn = job => (last = last.then(job, job));
	async function run(name, code, ...given) {
		let text;
		try {
			text = textOf(code, given);
		} catch (error) {
			return no("bad_code", error.message);
		}
		if (!may()) return no(...NOT_NOW);
		if (!windows.known(name)) return noWindow(name);
		const work = {
			name,
			text,
			slot: id + " " + Math.random().toString(36).slice(2),
			seen: new WeakSet(),
			stays: false,
			over: false,
			running: null,
			missed: false,
		};
		works.add(work);
		return inTurn(async () => {
			try {
				return await begin(work);
			} catch (error) {
				return no("failed", String(error?.message ?? error));
			} finally {
				settle(work);
			}
		});
	}

	/* ---------- windows that open later ---------- */

	/* It stays as long as it waits or has a way back. A window may have opened while its code was running in another. */
	function settle(work) {
		if (!work.stays) works.delete(work);
		follow();
		if (work.stays) for (const win of windows.named(work.name)) look(win);
	}
	async function again(work, win) {
		if (!works.has(work) || !windows.documentOf(win)) return;
		const said = await into(work, win);
		/* Nobody waits for this answer any more. A mistake is counted like one in a part that Steam draws. */
		if (!said.ok && !REFUSED.includes(said.code)) failed(new Error(said.error));
		work.stays = !work.over && (work.missed || windows.all().some(it => waysOf(it)[work.slot]));
		settle(work);
	}
	function look(win) {
		for (const work of works)
			if (work.stays && !work.seen.has(win) && windows.is(win, work.name)) {
				work.seen.add(win);
				inTurn(() => again(work, win)).catch(failed);
			}
	}
	/* One listener in Steam, only while something waits or has a way back. */
	function follow() {
		const needed = [...works].some(it => it.stays);
		if (needed && !stop)
			stop = windows.onNew(win => {
				look(win);
				window.setTimeout(() => look(win), TITLED);
			});
		if (needed || !stop) return;
		const over = stop;
		stop = null;
		try {
			over();
		} catch {} // Then Steam keeps a listener that finds nothing to do.
	}

	/* ---------- the way out ---------- */

	function back() {
		for (const work of [...works]) end(work);
		follow();
	}
	function forget() {
		forgotten = true;
		for (const work of works) {
			work.over = true;
			for (const win of windows.all()) delete waysOf(win)[work.slot];
		}
		works.clear();
		follow();
	}
	whenClosing("undo", () => {
		gone = true;
		styles.off(id);
		/* Not at once: after a freeze this runs while Steam's page is halted, and then forget() comes next. */
		Promise.resolve().then(() => forgotten || back());
	});
	onNo(back);

	return Object.freeze({ api: Object.freeze({ windows: async () => windows.list(), style, run }), back, forget });
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyOwnWindows };
