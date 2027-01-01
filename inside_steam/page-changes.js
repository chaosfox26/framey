/* Lets plugins change Steam's pages: one change in Steam for each page, and all plugins behind it, each for itself.
 *
 * Steam keeps its pages in two lists, the second for what it shows over a game (layout.js finds them). A page's entry
 * there is exchanged for one of ours (page-entry.js). Which pages there are is Steam's word alone, so a new one needs
 * nothing here. When Steam makes its lists anew, ours goes in again. A page that is open already is not
 * drawn anew for that. Ours comes to it with the next turn inside it, and it may begin from nothing then.
 *
 * add(plugin, path, fn)    -> is this an address at all? fn gets the entry's properties, as in Decky. An address that
 *                             Steam does not have is noted as missing for the plugin, until Steam has it
 * remove(plugin, path, fn) -> takes that one back
 * of(plugin)   -> { changes, lacks }: the addresses of the pages that it changes now, and of those that Steam does not have
 * shows(plugin) -> does it change the page at Steam's address now, or is that page its own? Also while Steam shows an
 *                 error there, and has no lists
 * news()       is called when of() may have another answer
 * own          -> the pages that a plugin adds to Steam's (own-pages.js): offer, show, take, back, pressed
 * off(plugin)  -> all of them. Runs none of its code. Returns a function that has the open page drawn again
 * dispose()    -> Steam's own lists again */
const createFrameyPageChanges = function ({ window, React, layout, patches, failed, noted, news = () => {} }) {
	const ROUTER = "router",
		GAME = "/library/app/:appid",
		TRIES = 3, // Times that Framey looks for Steam's lists again when a page is opened, without having seen them.
		SOON = 2000, // Ms after which an opened page must have been drawn through ours.
		AT_ONCE = 200; // Ms after which Steam has drawn, if only a part of it.
	const newPage = createFrameyPageEntry({ React, patches, failed });
	const own = createFrameyOwnPages({ window, React, layout, model: GAME, ready, left: () => left() });
	const pages = new Map(); // address -> { page, list: Steam's list, at: the place in it, steams, ours }
	let count = 0,
		lists = [], // Steam's lists as they are now
		maker = null, // the part of Steam that makes them, as React has it
		unhook = null,
		stopTurns = null,
		timer = 0,
		misses = 0,
		known = false, // Has Framey ever seen Steam's lists?
		closed = false;
	/* React may throw away the drawing whose lists we saw last, after a mistake, and go on with an older one. So every list
	 * that has had an entry of ours is remembered, weakly, and gets Steam's own back. */
	const instead = new WeakMap(); // an entry of ours -> { steams: Steam's own, whose place it took, it: the page }
	let seen = [];
	function giveBack(it) {
		for (const ref of seen)
			ref.deref()?.forEach((entry, n, list) => {
				const was = instead.get(entry);
				if (was?.it === it) list[n] = was.steams;
			});
		it.ours = null;
	}

	/* ---------- the entries ---------- */

	const nameOf = path => (path === GAME ? "Steam's page of a game" : "Steam's page " + path);
	const isAt = (entry, path) => [entry?.props?.path].flat().includes(path);
	function put(it) {
		if (!it.list) return;
		/* Something else may stand there by now. Then that stays, and only what we draw with is made anew. */
		const standing = !it.ours || it.list[it.at] === it.ours;
		const ours = it.page.build();
		if (ours && it.list) {
			it.ours = ours;
			instead.set(ours, { steams: it.steams, it });
			if (standing) it.list[it.at] = ours;
		} else if (!it.page.entries.length) {
			it.page.rest();
			if (!it.page.shown.size || it.page.stays) giveBack(it);
		}
	}
	function place(path, it) {
		const list = lists.find(all => all.some(entry => isAt(entry, path))),
			at = list?.findIndex(entry => isAt(entry, path)),
			steams = list && (instead.get(list[at])?.steams ?? list[at]),
			there = !!list && it.page.take(steams);
		for (const { plugin } of it.page.entries) noted(plugin, "missing", nameOf(path), there);
		if (!there) return void (it.list = it.ours = null);
		if (list === it.list && list[at] === it.ours) return;
		if (!seen.some(ref => ref.deref() === list)) seen.push(new WeakRef(list));
		Object.assign(it, { list, at, steams, ours: null });
		put(it);
	}
	function use(next) {
		lists = next;
		seen = seen.filter(ref => ref.deref());
		for (const [path, it] of [...pages]) place(path, it);
		own.into(next);
		news();
	}

	/* ---------- Steam's lists ---------- */

	const isList = it => Array.isArray(it) && it.some(one => one?.props?.path);
	/* The part that makes the lists is given a function around its own, only where it stands now. */
	const hook = part =>
		frameyChangePart(part, draw => {
			const drawn = draw(),
				next = [];
			try {
				frameyFindParts.inDrawing(drawn, it => void (isList(it) && next.push(it)));
				if (next.some(list => list.some(entry => isAt(entry, GAME)))) use(next);
			} catch {} // Never an error of ours in Steam's own drawing.
			return drawn;
		});
	function listen(fn) {
		stopTurns?.();
		stopTurns = layout.onTurn(fn);
	}
	let looking = null;
	function look() {
		looking ||= (async () => {
			const said = await layout.whenLoaded(ROUTER);
			looking = null;
			if (closed || !(pages.size || own.size) || unhook) return;
			if (said.answer !== "found") {
				for (const [path, { page }] of pages)
					for (const { plugin } of page.entries) noted(plugin, "missing", nameOf(path), false);
				/* Steam has no list at all while it says that a page of its own failed. The next page is another chance.
				 * Where they were never seen, this Steam may write them in another way, and Framey soon stops looking. */
				if (known || misses++ < TRIES) listen(look);
				return;
			}
			known = true;
			maker = layout.makerOf(said.value);
			unhook = maker ? hook(maker) : () => {};
			use(layout.besides(said.value));
			for (const { page } of pages.values()) again(page); // One may have been drawn without the plugins meanwhile.
			listen(turned);
		})();
	}
	async function ready() {
		if (!unhook) look();
		await looking;
		return !!unhook;
	}
	/* Is this page open, by Steam's address? The first entry that fits is the one that Steam draws. */
	const isOpen = it =>
		it.list?.findIndex(entry =>
			[entry?.props?.path].flat().some(path => path && layout.isAt(path, entry.props.exact)),
		) === it.at;
	const renew = () => {
		leave();
		look();
	};
	/* Steam may make its window anew, with lists we have not seen. It also makes its lists anew after a page of its own
	 * could not be drawn. React then cuts the part that made the old ones off from the rest. */
	function turned() {
		const was = maker;
		window.setTimeout(() => closed || maker !== was || was?.return !== null || renew(), AT_ONCE);
		window.clearTimeout(timer);
		timer = window.setTimeout(() => {
			const open = [...pages.values()].filter(isOpen);
			if (!open.length) return;
			if (open.every(it => it.page.shown.size)) return void (misses = 0);
			if (misses >= TRIES) return;
			misses++;
			renew();
		}, SOON);
	}
	/* Steam gets its own entries back too: the same list may be found again, and is then taken up as it was. */
	function leave() {
		for (const it of pages.values()) {
			giveBack(it);
			it.list = null;
		}
		own.out();
		lists = [];
		window.clearTimeout(timer);
		stopTurns?.();
		stopTurns = null;
		unhook?.();
		unhook = maker = null;
		layout.forget(ROUTER);
	}
	/* A page that nobody changes any more, and nobody looks at. */
	function sweep() {
		for (const [path, it] of pages)
			if (!it.page.entries.length && (it.page.stays || !it.page.shown.size || !it.ours)) {
				giveBack(it);
				pages.delete(path);
			}
		if (!pages.size && !own.size) leave();
	}

	function changed(path, it) {
		if (!unhook) {
			if (it.page.entries.length) look();
		} else if (it.list) put(it);
		else place(path, it);
		news();
		sweep();
	}
	const again = page => {
		for (const fn of [...page.shown]) fn();
	};
	/* Next, and not in the middle of what React is doing. */
	const left = () => void window.setTimeout(() => closed || sweep());
	/* Keeps the plugins' own order on every page. */
	function without(test) {
		const had = [];
		for (const [path, it] of [...pages]) {
			const rest = it.page.entries.filter(entry => !test(path, entry));
			if (rest.length === it.page.entries.length) continue;
			it.page.change(rest);
			changed(path, it);
			had.push(it.page);
		}
		return () => had.forEach(again);
	}
	return Object.freeze({
		own,
		add(plugin, path, fn) {
			if (closed || typeof path !== "string" || !path.startsWith("/") || typeof fn !== "function") return false;
			if (!pages.has(path)) pages.set(path, { page: newPage(left), list: null, at: -1, steams: null, ours: null });
			const it = pages.get(path);
			it.page.change([...it.page.entries, { plugin, fn, key: plugin + "@" + ++count }]);
			changed(path, it);
			again(it.page);
			return true;
		},
		remove: (plugin, path, fn) => without((at, entry) => at === path && entry.plugin === plugin && entry.fn === fn)(),
		of(plugin) {
			const all = unhook ? [...pages].filter(([, it]) => it.page.entries.some(entry => entry.plugin === plugin)) : [];
			const those = found => all.filter(([, it]) => !!it.list === found).map(([path]) => path);
			return { changes: those(true), lacks: those(false) };
		},
		shows: plugin =>
			own.shows(plugin) ||
			[...pages].some(
				([path, it]) =>
					it.page.entries.some(entry => entry.plugin === plugin) && (it.list ? isOpen(it) : layout.isAt(path)),
			),
		off(plugin) {
			const redraw = patches.off(plugin),
				pagesToo = without((_, entry) => entry.plugin === plugin),
				ownToo = own.off(plugin);
			return () => {
				redraw();
				pagesToo();
				ownToo();
			};
		},
		dispose() {
			closed = true;
			own.dispose();
			leave();
			pages.clear();
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyPageChanges };
