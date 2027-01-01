/* Pages of a plugin's own among Steam's: with an address, a way back and a way forward, as Steam's have them.
 *
 * Steam takes the first page in its list that fits an address. Ours stand at the end of that list (page-changes.js finds
 * it), so an address of Steam's stays Steam's. A page goes in when Steam comes to its address for the first time, not
 * before. Where the page of a plugin that is gone was, Steam would show nothing: then it goes one step further back.
 *
 * offer(plugin, path, draw) -> the plugin has a page at `path`: "/pictures/:appid". draw(box) draws it in an element of
 *                       Steam's page, and gives { turn({ pathname, search }), end() }. turn() hears each address that
 *                       Steam shows while the page is open
 * show(plugin, path, to) -> opens the address `to`, which belongs to `path`. A promise: did it come?
 * take(plugin, path)  -> this page is no more. Steam goes back to where the person was, if it is open
 * off(plugin)         -> all of the plugin's. Runs none of its code. Returns a function that takes down what is drawn
 * shows(plugin)       -> does Steam's address belong to a page of this plugin's?
 * back()              -> one step back
 * pressed()           -> the document in which the press happens that Steam's page has in hand, or null
 * size                -> how many need a place in Steam's lists
 * into(lists)         -> Steam's lists as they are now. dispose() -> Steam's lists as they were
 * ready() looks for Steam's lists and says whether they are there; left() hears that there is one page less. */

/* address -> did Steam stand there before Framey came? Then nobody knows what lies behind it. Of each page of ours that
 * Steam has shown: they stay in its way back, also when all of Framey has left. So this list and one listener stay in
 * Steam then, until the next Framey takes them over. Out here they hold nothing else. Without such a page, nothing stays. */
const FRAMEY_WAS_HERE = Symbol.for("framey.pages that were here");
const frameyNameOf = ({ pathname = "", search = "" } = {}) => {
	try {
		return decodeURI(pathname + search); // Steam may write a letter in another way than the plugin did.
	} catch {
		return pathname + search;
	}
};
/* `stays`: is there a page after all, a moment later? Never go(0): that would load the whole page of Steam's again. */
const frameyStepBack = (steam, way, first, stays = () => false) => {
	const HOME = "/library/home",
		at = frameyNameOf(way.location);
	if (first) return void way.replace(HOME);
	way.go(-1);
	steam.setTimeout(() => frameyNameOf(way.location) === at && !stays() && way.replace(HOME), 1000);
};
const frameyLeaveBehind = (steam, way, shown) => {
	const stop = way.listen(() => {
		const at = frameyNameOf(way.location);
		if (shown.has(at)) frameyStepBack(steam, way, shown.get(at));
	});
	steam[FRAMEY_WAS_HERE] = () => {
		delete steam[FRAMEY_WAS_HERE];
		stop();
		return shown;
	};
};

const createFrameyOwnPages = function ({ window, React, layout, model, ready, left }) {
	const PRESS = /^(click|dblclick|contextmenu|(pointer|mouse|touch|key)(down|up|start|end)|vgp_on\w+)$/,
		WAITS = 3000, // Ms for Steam's lists to be found, and then for the page to come.
		SOON = 200, // Ms in which Steam has drawn a page that it knows.
		KEPT = 200; // Addresses.
	const owned = new Map(); // path -> { entry, who: plugin -> draw, now: the plugin that opened it last, wanted }
	const open = new Set(); // What is drawn now: { path, plugin, look, clear }
	const shown = window[FRAMEY_WAS_HERE]?.() ?? new Map();
	let list = null, // Steam's list of pages
		seen = [], // and all that ever held one of ours, weakly: React may go back to an older one.
		stopTurns = null;

	const quietly = fn => {
		try {
			return fn();
		} catch {
			return undefined; // Nothing of ours may fail in Steam's own drawing.
		}
	};
	const way = () => layout.now("main-window").value?.m_history;
	const address = () => {
		const { pathname = "", search = "" } = way()?.location ?? {};
		return { pathname, search };
	};
	const here = () => frameyNameOf(address());
	const began = here();
	const pause = ms => new Promise(done => window.setTimeout(done, ms));

	/* ---------- which page is it? ---------- */

	const pathsIn = entry => [entry?.props?.path].flat().filter(path => typeof path === "string");
	/* How well does an address fit? 0: not at all. More for each word that is the same. */
	function fit(path, name, exact = true) {
		const want = path.split("/"),
			have = name
				.split("?")[0]
				.replace(/(.)\/$/, "$1")
				.split("/");
		if (exact && have.length > want.length) return 0;
		const right = want.every((step, n) => (step[0] === ":" ? have[n] || step.endsWith("?") : step === have[n]));
		return right ? 1 + want.filter(step => step[0] !== ":").length : 0;
	}
	const pathOf = name =>
		[...owned.keys()].reduce((best, path) => (fit(path, name) > (best ? fit(best, name) : 0) ? path : best), null);
	const ours = entry => [...owned.values()].some(it => it.entry === entry);
	const isSteams = name =>
		!!list?.some(entry => !ours(entry) && pathsIn(entry).some(path => fit(path, name, !!entry.props.exact)));
	const isDrawn = () => [...open].some(it => it.plugin);
	const isOpen = (plugin, path) => [...open].some(it => it.plugin === plugin && (!path || it.path === path));

	/* ---------- the pages ---------- */

	/* The part that stands in Steam's page. Always the same one for an address, so Steam does not begin it anew. */
	const partOf = path =>
		function FrameyOwnPage() {
			const place = React.useRef(null);
			React.useLayoutEffect(() => {
				const it = { path, plugin: null };
				let drawn = null,
					by = null;
				it.clear = () => {
					const old = drawn;
					drawn = by = it.plugin = null;
					quietly(() => old?.end());
				};
				it.look = () => {
					const name = here();
					it.path = (!isSteams(name) && pathOf(name)) || it.path; // Steam took the first that fits. This is the one that fits best.
					const about = owned.get(it.path),
						draw = about?.who.get(about.now);
					if (draw !== by) {
						it.clear();
						drawn = (draw && quietly(() => draw(place.current))) ?? null;
						by = draw;
						it.plugin = drawn && about.now;
					}
					if (drawn && pathOf(here())) note();
					quietly(() => drawn?.turn(address()));
				};
				open.add(it);
				it.look();
				return () => {
					open.delete(it);
					it.clear();
				};
			}, []);
			return React.createElement("div", { ref: place, style: { width: "100%", height: "100%" } });
		};
	function note() {
		const at = here();
		if (shown.has(at) || isSteams(at)) return; // That one is Steam's, also when the plugin asked for it.
		shown.set(at, at === began);
		if (shown.size > KEPT) shown.delete(shown.keys().next().value);
	}
	function put() {
		const like = list?.find(it => pathsIn(it).includes(model));
		if (!like) return;
		for (const [path, it] of owned) {
			if (!it.wanted) continue;
			it.entry ??= React.createElement(
				like.type,
				{ key: "framey " + path, path, exact: true },
				React.createElement(partOf(path)),
			);
			if (!list.includes(it.entry)) list.push(it.entry);
		}
		seen = seen.filter(ref => ref.deref());
		if (!seen.some(ref => ref.deref() === list)) seen.push(new WeakRef(list));
	}
	function takeOut(entry) {
		for (const ref of seen) {
			const all = ref.deref(),
				at = all ? all.indexOf(entry) : -1;
			if (at >= 0) all.splice(at, 1);
		}
		seen = seen.filter(ref => ref.deref());
	}
	function unwanted(it) {
		if (it.entry) takeOut(it.entry);
		it.entry = null;
		it.wanted = false;
		left();
	}

	/* ---------- Steam comes to an address ---------- */

	const stepBack = () => quietly(() => frameyStepBack(window, way(), shown.get(here()), isDrawn));
	/* One that Steam does not know yet. Its list is looked for once, and Steam is asked to look again. */
	async function bring(path) {
		const it = owned.get(path),
			name = here();
		it.wanted = true;
		put(); // Mostly in time for what Steam is about to draw.
		const found = await ready(),
			still = () => owned.get(path) === it && it.wanted && here() === name;
		if (owned.get(path) !== it) return;
		if (!found || isSteams(name)) return unwanted(it);
		put();
		await pause(SOON);
		if (still() && !isDrawn())
			quietly(() => way().replace(address().pathname + address().search, way().location.state));
	}
	function arrived() {
		for (const it of [...open]) it.look();
		const name = here(),
			path = pathOf(name);
		if (path) {
			if (!owned.get(path).wanted && !isSteams(name)) bring(path);
		} else if (shown.has(name)) stepBack();
	}
	function listen() {
		if (owned.size || shown.size) stopTurns ??= layout.onTurn(() => quietly(arrived));
		else {
			stopTurns?.();
			stopTurns = null;
		}
	}
	listen();

	/* -> what takes down the drawing, if there is one. Runs none of the plugin's code by itself. */
	function drop(plugin, paths) {
		const theirs = [...open].filter(it => it.plugin === plugin && paths.includes(it.path));
		for (const path of paths) {
			const it = owned.get(path);
			it.who.delete(plugin);
			if (it.now === plugin) it.now = [...it.who.keys()].at(-1);
			if (it.who.size) continue;
			if (it.entry) takeOut(it.entry);
			owned.delete(path);
		}
		if (theirs.length) stepBack();
		if (paths.length) {
			listen();
			left();
		}
		return () => theirs.forEach(it => it.clear());
	}
	const pathsOf = plugin => [...owned].filter(([, it]) => it.who.has(plugin)).map(([path]) => path);

	return Object.freeze({
		offer(plugin, path, draw) {
			if (!owned.has(path)) owned.set(path, { entry: null, who: new Map(), now: plugin, wanted: false });
			owned.get(path).who.set(plugin, draw);
			listen();
			if (!isDrawn() && pathOf(here()) === path) quietly(arrived); // Steam stands there already, and shows nothing.
		},
		async show(plugin, path, to) {
			const it = owned.get(path);
			if (!way() || !it?.who.has(plugin)) return false;
			it.wanted = true;
			const found = await Promise.race([ready(), pause(WAITS)]);
			if (owned.get(path) !== it || !it.who.has(plugin)) return false; // It has gone meanwhile.
			const from = here(),
				goal = frameyNameOf({ pathname: to });
			if (!found || isSteams(goal)) {
				if (!it.entry) unwanted(it);
				return false;
			}
			const before = it.now;
			it.now = plugin;
			put();
			let there = false;
			/* The person or the plugin has gone on, or back, before the page was looked for again. */
			const gone = () => {
				const on = here() === goal;
				there ||= on;
				return there && !on;
			};
			if (from !== goal) {
				quietly(() => way().push(to));
				if (!gone() && there) note();
			}
			for (const each of open) each.look();
			for (let waited = 0; !isOpen(plugin, path) && !gone() && waited < WAITS; waited += 50) await pause(50);
			if (isOpen(plugin, path) || gone()) return true;
			/* Another page of Steam's has this address too, in a way that was not seen before. */
			if (owned.get(path) === it) it.now = before;
			shown.delete(goal);
			if (goal !== from && here() === goal) quietly(() => way().go(-1));
			return false;
		},
		take: (plugin, path) => void (owned.get(path)?.who.has(plugin) && drop(plugin, [path])()),
		off: plugin => drop(plugin, pathsOf(plugin)),
		shows(plugin) {
			const name = here(),
				path = pathOf(name);
			return !!path && owned.get(path).now === plugin && !isSteams(name);
		},
		back: () => void quietly(() => way().go(-1)),
		pressed() {
			const { event } = window;
			return PRESS.test(event?.type) ? (event.target?.ownerDocument ?? null) : null;
		},
		get size() {
			return [...owned.values()].filter(it => it.wanted).length;
		},
		into(lists) {
			list = lists.find(all => all.some(it => pathsIn(it).includes(model))) ?? null;
			put();
		},
		/* Steam's lists are looked for anew. */
		out() {
			for (const { entry } of owned.values()) if (entry) takeOut(entry);
			list = null;
		},
		dispose() {
			for (const it of [...open]) it.clear();
			for (const { entry } of owned.values()) if (entry) takeOut(entry);
			owned.clear();
			stopTurns?.();
			stopTurns = null;
			if (shown.size) quietly(() => frameyLeaveBehind(window, way(), shown));
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyOwnPages };
