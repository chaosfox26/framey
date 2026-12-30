/* Lets plugins change Steam's pages: one change in Steam for each page, and all plugins behind it, each for itself.
 * Today only the page of a game.
 *
 * Steam keeps a list of its pages (layout.js finds it). The game's entry in it is exchanged for one of ours. When Steam
 * makes the list anew, ours goes in again. A page that is open already keeps its entry until it is opened next, because
 * exchanging it at once would begin the page from nothing.
 *
 * add(plugin, path, fn)    -> is this a page that can be changed? fn gets the entry's properties, as in Decky
 * remove(plugin, path, fn) -> takes that one back
 * off(plugin)  -> all of them. Runs none of its code. Returns a function that has the open page drawn again
 * dispose()    -> Steam's own list again */
const createFrameyPageChanges = function ({ window, React, layout, patches, failed, noted }) {
	const PAGE = "/library/app/:appid",
		ROUTER = "router",
		SOON = 2000; // Ms after which an opened page must have been drawn through ours.
	let entries = [],
		count = 0,
		list = null, // Steam's list of pages, the place of ours in it, and what stood there
		at = -1,
		steams = null,
		ours = null,
		now = null, // what the plugins have made of it, see build()
		unhook = null,
		stopTurns = null,
		timer = 0,
		misses = 0,
		closed = false;
	const shown = new Set();
	/* React may throw away the drawing whose list we saw last, after a mistake, and go on with an older one. So every list
	 * that has had an entry of ours is remembered, weakly, and gets Steam's own back. */
	const instead = new WeakMap(); // an entry of ours -> Steam's own, whose place it took
	let lists = [];
	function giveBack() {
		for (const ref of lists) {
			const old = ref.deref(),
				place = old ? old.findIndex(it => instead.has(it)) : -1;
			if (place >= 0) old[place] = instead.get(old[place]);
		}
		lists = [];
	}

	/* ---------- the entry ---------- */

	/* Draws the page's inside. A part of its own, so that it can be drawn again without the rest, and so that a mistake
	 * in there stays in there. While a plugin is left out, its changes are not made at all. */
	const plugins = () => entries.map(it => it.plugin);
	const made = without => (without.size && now ? build(without) : now);
	const Inside = ({ args, steam, without, strict }) =>
		patches.keep((made(without)?.draw ?? steam).apply(undefined, args), strict);
	/* The same for a plugin that has put something else in the place of Steam's part. */
	const Whole = ({ own, without, strict }) => {
		const it = made(without);
		return patches.keep(it ? (it.draw ? it.entry.props.children : it.whole) : own, strict);
	};
	const careful = more => React.createElement(patches.Careful, { plugins, shown, ...more });

	/* Steam's part for this page, whose renderFunc draws what is inside. `drew` is what that one drew last. */
	function own(entry) {
		const inside = entry.props.children;
		if (!React.isValidElement(inside) || typeof inside.props.renderFunc !== "function") return { inside };
		const draw = patches.seen(inside.props.renderFunc),
			it = { drew: null };
		it.steam = (...args) => (it.drew = { out: draw(...args) }).out;
		it.inside = React.cloneElement(inside, { renderFunc: it.steam });
		return it;
	}
	/* -> { entry, draw, whole }: the entry for Steam's list, and either what draws the page's inside, or what a plugin has
	 * put in place of it all. Of a plugin's answer only the `children` count; the rest of the entry stays Steam's. A
	 * plugin that fails may have left its copy half changed. So then all of it is made once more, without that one. */
	function build(without = new Set()) {
		const entry = steams,
			failing = new Set();
		again: for (;;) {
			const it = own(entry);
			/* Copies, because plugins write into them. */
			let props = { ...entry.props };
			if (React.isValidElement(it.inside)) props.children = React.cloneElement(it.inside);
			for (const one of entries) {
				const { plugin, key, fn } = one;
				if (failing.has(one) || without.has(plugin)) continue;
				try {
					const said = patches.run(plugin, key, () => fn(props));
					if (said && typeof said === "object") props = said;
					if (props.path !== PAGE || props.children == null) throw new TypeError("This is no page any more");
				} catch (error) {
					failing.add(one);
					failed(plugin, error);
					continue again;
				}
			}
			const whole = props.children,
				{ steam } = it;
			const known = steam && React.isValidElement(whole) && typeof whole.props.renderFunc === "function";
			const draw = (...args) => {
				it.drew = null;
				const out = whole.props.renderFunc(...args);
				if (out === undefined && !(it.drew && it.drew.out === undefined)) throw new TypeError("Nothing was drawn");
				return out;
			};
			const children = known
				? React.cloneElement(whole, {
						renderFunc: (...args) => careful({ inside: Inside, steam, args, base: without }),
					})
				: careful({ inside: Whole, own: entry.props.children });
			return { entry: { ...entry, props: { ...entry.props, children } }, draw: known ? draw : null, whole };
		}
	}
	function put() {
		if (!list) return;
		/* Something else may stand there by now. Then that stays, and only what we draw with is made anew. */
		const standing = !ours || list[at] === ours;
		if (entries.length) {
			const next = build();
			if (!list || !entries.length) return; // The last one failed too often and is gone, and so is all of this.
			now = next;
			ours = next.entry;
			instead.set(ours, steams);
			if (standing) list[at] = ours;
		} else {
			giveBack();
			ours = now = null;
		}
	}
	function use(next) {
		const place = next.findIndex(it => it?.props?.path === PAGE);
		if (place < 0 || (next === list && next[place] === ours)) return;
		lists = lists.filter(ref => ref.deref());
		if (!lists.some(ref => ref.deref() === next)) lists.push(new WeakRef(next));
		[list, at, steams, ours] = [next, place, instead.get(next[place]) ?? next[place], null];
		put();
	}

	/* ---------- Steam's list ---------- */

	const isList = it => Array.isArray(it) && it.some(one => one?.props?.path === PAGE);
	/* The part that makes the list is given a function around its own, only where it stands now. */
	function hook(part) {
		const again = drawn => {
			const next = frameyFindParts.inDrawing(drawn, isList);
			try {
				if (next) use(next);
			} catch {} // Never an error of ours in Steam's own drawing.
			return drawn;
		};
		if (typeof part.stateNode?.render === "function") {
			const it = part.stateNode,
				own = Object.hasOwn(it, "render"),
				real = it.render;
			const mine = () => again(real.call(it));
			it.render = mine;
			return () => {
				if (it.render !== mine) return;
				if (own) it.render = real;
				else delete it.render;
			};
		}
		const real = part.type;
		const mine = function (...args) {
			return again(real.apply(this, args));
		};
		const both = fn => {
			for (const it of [part, part.alternate]) if (it) fn(it);
		};
		both(it => (it.type = mine));
		return () => both(it => it.type === mine && (it.type = real));
	}
	let looking = null;
	function look() {
		looking ||= (async () => {
			const said = await layout.whenLoaded(ROUTER);
			looking = null;
			if (closed || !entries.length || unhook) return;
			if (said.answer !== "found") {
				for (const { plugin } of entries) noted(plugin, "missing", "Steam's page of a game");
				return;
			}
			const maker = layout.makerOf(said.value);
			unhook = maker ? hook(maker) : () => {};
			use(said.value);
			again(); // A page may have been drawn without the plugins while this looked.
			stopTurns = layout.onTurn(turned);
		})();
	}
	/* Steam may make its window anew, with a list we have not seen. */
	function turned() {
		window.clearTimeout(timer);
		timer = window.setTimeout(() => {
			if (shown.size) misses = 0;
			if (shown.size || !layout.isAt(PAGE) || misses >= 3) return;
			misses++;
			leave();
			look();
		}, SOON);
	}
	/* Steam gets its own entry back too: the same list may be found again, and is then taken up as it was. */
	function leave() {
		giveBack();
		ours = now = null;
		window.clearTimeout(timer);
		stopTurns?.();
		stopTurns = null;
		unhook?.();
		unhook = list = steams = null;
		layout.forget(ROUTER);
	}

	function changed() {
		if (entries.length && !unhook) return look();
		put();
		if (!entries.length) leave();
	}
	const again = () => {
		for (const fn of [...shown]) fn();
	};
	return Object.freeze({
		add(plugin, path, fn) {
			if (closed || path !== PAGE || typeof fn !== "function") return false;
			entries = [...entries, { plugin, path, fn, key: plugin + "@" + ++count }];
			changed();
			again();
			return true;
		},
		remove(plugin, path, fn) {
			const before = entries.length;
			entries = entries.filter(it => it.plugin !== plugin || it.path !== path || it.fn !== fn);
			if (entries.length === before) return;
			changed();
			again();
		},
		off(plugin) {
			const redraw = patches.off(plugin);
			const had = entries.some(it => it.plugin === plugin);
			entries = entries.filter(it => it.plugin !== plugin);
			if (had) changed();
			return () => {
				redraw();
				if (had) again();
			};
		},
		dispose() {
			closed = true;
			entries = [];
			put();
			leave();
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyPageChanges };
