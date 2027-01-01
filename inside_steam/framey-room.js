/* What a plugin made for Framey gets in its room. Its file steam.js says `Framey.register({ start, dispose })`, as its
 * main.js does in Framey's window, and start(steam, api) begins its work:
 *
 *   steam.game(draw)  -> a place on the page of every game. draw(box, { id, name }) fills it, each time such a page opens
 *   steam.home(draw)  -> a place on Steam's home page, below its row of games. draw(box) fills it
 *   steam.library({ id, title, draw }) -> a tab in Steam's library. draw(box) fills it, each time the tab opens
 *   steam.tab({ id, title, icon, draw }) -> a tab in Steam's side menu. draw(box) fills it. `icon`: a few letters, or
 *                        a function that draws into a small box
 *   Each gives back a function that takes it away. draw may give back one that tidies up when Steam takes the box away.
 *   api               -> the plugin's own helper and Framey, under the names they have in main.js (room-api.js), and
 *                        Steam's windows: api.steam.windows, .style and .run (own-windows.js)
 *
 * The same modules as for Decky plugins do the work (page-changes.js, steam-tabs.js), and the maker needs no React.
 * room.js asks for it by the kind "framey"; what it gives is told in decky-room.js. */
/* One box that a plugin fills. `spot` is { draw, failed, filled, pressed } as long as the plugin runs; after that it is empty, and
 * neither draw nor what it gave back is called any more. `filled`: what empties the boxes on the screen. Out here, because Steam may keep these functions, and in here
 * nothing leads to the room. */
const frameyFill = function (spot, outer, css, about) {
	if (!spot.draw) return undefined;
	const box = outer.ownerDocument.createElement("div");
	box.style.cssText = css;
	for (const kind of ["click", "vgp_onok"]) box.addEventListener(kind, event => spot.pressed?.(event), true);
	outer.append(box);
	let tidy = null;
	const broke = error => {
		box.remove();
		spot.failed?.(error);
	};
	try {
		const back = about ? spot.draw(box, { ...about }) : spot.draw(box);
		if (typeof back === "function") tidy = back;
		else if (typeof back?.then === "function") back.then(null, broke);
	} catch (error) {
		broke(error);
	}
	const end = () => {
		if (!spot.filled?.delete(end)) return box.remove();
		try {
			tidy?.();
		} catch (error) {
			spot.failed?.(error); // It may have taken its own place away.
		}
		box.remove();
	};
	spot.filled.add(end);
	return end;
};
const frameyBoxes = new WeakMap(); // Steam's React -> the part that holds such a box
const frameyBoxOf = function (React) {
	if (!frameyBoxes.has(React))
		frameyBoxes.set(React, ({ spot, css, about }) => {
			const at = React.useRef(null);
			React.useLayoutEffect(() => frameyFill(spot, at.current, css, about), [spot, css, about?.id]);
			return React.createElement("div", { ref: at });
		});
	return frameyBoxes.get(React);
};

const createFrameyOwnRoom = function ({ api, id, name, window, React, table, pages, noted, failed, whenClosing }) {
	const PAGE = "/library/app/:appid",
		HOME = "/library/home",
		LIBRARY = "/library",
		DEEP = 4; // Parts of Steam's inside each other, before the one that draws what is looked for.
	const h = React.createElement,
		Box = frameyBoxOf(React);
	const { patches, pages: changes, tabs, styles, allowed } = pages;
	const inWindows = createFrameyOwnWindows({
		id,
		window,
		windows: pages.windows,
		styles: pages.windowStyles,
		execute: api._inWindow,
		allowed,
		whenClosing,
		onNo: fn => api.events.on("framey windows", fn), // As window_scripts.py says it.
		failed,
	});
	const mine = patches.of(id),
		spots = new Set();
	let plugin = null,
		gone = false,
		count = 0,
		redraw = () => {};
	const empty = spot => {
		spot.draw = spot.failed = spot.filled = spot.pressed = null;
		spots.delete(spot);
	};
	const emptyAll = () => spots.forEach(empty);
	const clear = spot => {
		for (const end of [...(spot.filled ?? [])]) end();
	};
	whenClosing("undo", () => {
		gone = true;
		const page = changes.off(id),
			card = tabs.off(id);
		redraw = () => (page(), card());
	});
	whenClosing("redraw", () => redraw());
	whenClosing("listeners", emptyAll);
	const spotFor = draw => {
		const spot = { draw, failed, filled: new Set(), pressed: api._pressed };
		spots.add(spot);
		return spot;
	};
	function may(what) {
		if (!gone && allowed()) return true;
		noted("missing", what);
		return false;
	}
	const wants = (it, what) => {
		if (typeof it !== "function") throw new TypeError(what + " needs a function that draws");
	};

	/* The box on a game's page is known by its style name, which layout.js learns as Steam draws it. The place comes
	 * right after the header with the play button. */
	const isBox = it =>
		Array.isArray(it?.props?.children) &&
		typeof it.props.className === "string" &&
		!!styles.InnerContainer &&
		it.props.className.split(" ").includes(styles.InnerContainer);
	const SPACE = "padding: 12px 2.8vw 0";
	function game(draw) {
		wants(draw, "steam.game");
		if (!may("steam.game")) return () => {};
		const key = "framey-" + id + "-" + ++count,
			spot = spotFor(draw);
		const inside = (args, drawn) => {
			const of = args[0]?.overview,
				box = frameyFindParts.inDrawing(drawn, isBox);
			if (box && of)
				box.props.children.splice(
					1,
					0,
					h(Box, { key, spot, css: SPACE, about: { id: of.appid, name: of.display_name } }),
				);
			else noted("missing", "Steam's page of a game");
			return drawn;
		};
		const way = [it => frameyFindParts.inDrawing(it, x => x?.props?.children?.props?.overview)?.props?.children];
		const change = entry => {
			const page = frameyFindParts.inDrawing(entry, x => typeof x?.renderFunc === "function");
			if (page) mine.after(page, "renderFunc", mine.tree(way, inside));
			return entry;
		};
		if (!changes.add(id, PAGE, change)) noted("missing", "Steam's page of a game");
		return () => {
			changes.remove(id, PAGE, change);
			clear(spot); // The page that is open is not drawn anew for this.
			empty(spot);
		};
	}

	/* Puts something into one of Steam's other pages. Steam's own part for a page may stand inside others that draw nothing
	 * but it. So the way goes inwards until `sign` finds the place. work(place, given): `given` are the part's properties. */
	function into(path, what, sign, work) {
		const follow =
			(left = DEEP) =>
			(args, drawn) => {
				const place = sign(drawn);
				if (place) work(place, args[0] ?? {});
				else if (left && React.isValidElement(drawn) && typeof drawn.type !== "string")
					mine.after(drawn, "type", follow(left - 1));
				else if (drawn) noted("missing", what); // Steam draws nothing at all while it has nothing to show.
				return drawn;
			};
		const change = entry => {
			mine.after(entry.children, "type", follow());
			return entry;
		};
		changes.add(id, path, change);
		return () => changes.remove(id, path, change);
	}
	const given = (it, names) => !!it?.props && names.every(name => it.props[name] !== undefined);
	const keyOf = () => "framey-" + id + "-" + ++count;

	/* Of all rows of parts that hold Steam's games, the innermost. The place comes right after the games in it. */
	function belowGames(drawn) {
		const isGames = it => given(it, table.drawn.home.given);
		let found = null;
		frameyFindParts.inDrawing(drawn, row => {
			const at = Array.isArray(row) ? row.findIndex(it => frameyFindParts.inDrawing(it, isGames)) : -1;
			if (at >= 0) found = { row, at };
			return false;
		});
		return found;
	}
	function home(draw) {
		wants(draw, "steam.home");
		if (!may("steam.home")) return () => {};
		const key = keyOf(),
			spot = spotFor(draw);
		const leave = into(HOME, "the games on Steam's home page", belowGames, ({ row, at }) =>
			row.splice(at + 1, 0, h(Box, { key, spot, css: SPACE })),
		);
		return () => {
			leave();
			clear(spot);
			empty(spot);
		};
	}

	const tabsOf = drawn =>
		frameyFindParts.inDrawing(drawn, it => given(it, table.drawn.library.given) && Array.isArray(it.props.tabs));
	function library({ id: which, title, draw } = {}) {
		wants(draw, "steam.library");
		if (typeof which !== "string" || !which || typeof title !== "string" || !title)
			throw new TypeError("steam.library needs an id and a title");
		if (!may("steam.library")) return () => {};
		/* It becomes a part of Steam's address for the tab. */
		const own = "framey-" + id + "-" + which.replace(/[^\w-]/g, "_"),
			spot = spotFor(draw);
		const content = h(Box, { key: own, spot, css: PANEL });
		const leave = into(LIBRARY, "the tabs of Steam's library", tabsOf, ({ props }, { tab: open }) => {
			props.tabs = [...props.tabs.filter(it => it.id !== own), { id: own, title, content }];
			if (open === own) props.activeTab = own; // Steam does not know this one, and has chosen another.
		});
		return () => {
			leave();
			clear(spot);
			empty(spot);
		};
	}

	const ICON = "width: 1.5em; height: 1.5em";
	const PANEL = "padding: 8px 16px 16px";
	function tab({ id: which, title, icon = String(title).slice(0, 1), draw } = {}) {
		wants(draw, "steam.tab");
		if (typeof which !== "string" || !which || typeof title !== "string" || !title)
			throw new TypeError("steam.tab needs an id and a title");
		if (!may("steam.tab")) return () => {};
		const picture = typeof icon === "function" ? h(Box, { spot: spotFor(icon), css: ICON }) : String(icon).slice(0, 3);
		const content = h(Box, { key: which, spot: spotFor(draw), css: PANEL });
		tabs.add(id, { id: which, title, icon: picture, content }, name);
		return () => tabs.remove(id, which);
	}

	return Object.freeze({
		async load({ code }) {
			window.Framey = Object.freeze({
				register(it) {
					if (plugin) throw new Error("Framey.register was called twice");
					plugin = it;
				},
			});
			/* As a plain script of the room's own window, like main.js in Framey's. */
			new window.Function(code + "\n//# sourceURL=" + id + "/steam.js")();
			if (typeof plugin?.start !== "function") throw new TypeError("steam.js has to call Framey.register({ start })");
			const { call, fetch, stream, openURL, events, headset } = api,
				steam = Object.freeze({ ...api.steam, ...inWindows.api });
			await plugin.start(
				Object.freeze({ game, home, library, tab }),
				Object.freeze({ id, call, fetch, stream, openURL, events, steam, headset }),
			);
		},
		show: () => false, // Its page in Framey's window is its main.js.
		hide() {},
		/* Steam draws its page anew a moment later, so nothing waits for that. */
		goodbye() {
			spots.forEach(clear);
			inWindows.back();
			return plugin?.dispose?.();
		},
		dispose() {
			plugin = null;
		},
		forget() {
			plugin = null;
			inWindows.forget();
			emptyAll();
		},
		renew() {},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyOwnRoom };
