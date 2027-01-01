/* What one plugin has for changing Steam's pages and its side menu, under the names it knows from Decky. Gone with its room.
 * draw(part, box): draws a part of the plugin in an element of Steam's page, and gives back what takes it down.
 * -> { router, parts, tabs, seen, windows, own }, for decky-host.js. `seen` tells a tab whether it is the open one, and
 * `own` opens the plugin's own pages in Steam, and holds a place over Steam's window (decky-routes.js) */
const createFrameyRoomPages = function ({
	patches,
	pages,
	tabs,
	onTop,
	windowStyles,
	name,
	styles,
	allowed,
	id,
	noted,
	whenClosing,
	draw,
}) {
	/* The headset's window of Steam, in the numbers that Decky has for Steam's windows. A plugin may name another. */
	const HERE = 4,
		OVER = Symbol("a place over Steam's window"); // No name that the plugin could give to a part of its own.
	const mine = patches.of(id);
	let redraw = () => {},
		gone = false; // Its goodbye comes after this, and must not change anything anew.
	const may = () => !gone && allowed();
	whenClosing("undo", () => {
		gone = true;
		const ends = [pages.off(id), tabs.off(id), onTop.off(id)];
		redraw = () => ends.forEach(end => end());
		windowStyles.off(id);
	});
	whenClosing("redraw", () => redraw());

	const missing = name => noted("missing", name);
	/* The plugin's own changes, by address, under the name that Decky keeps every plugin's. A room knows no other's. */
	const theirs = new Map();
	/* Without a yes to it, or on a page that Framey cannot change yet, the rest of the plugin still works. */
	const whenAllowed =
		(name, change) =>
		(...what) => {
			if (may()) return change(...what);
			missing(name);
			return { unpatch() {}, hasUnpatched: true };
		};
	const named = (list, known) =>
		new Proxy(
			{},
			{
				get(_, name) {
					if (typeof name !== "string") return undefined;
					if (known[name] === undefined) missing("Steam." + list + "." + name);
					return known[name];
				},
			},
		);
	/* Steam's own ids are numbers, and the plugins choose numbers too. Each plugin has its own. */
	const tabsHook = {
		add(tab) {
			if (!may()) return missing("tabsHook.add");
			if (!tab || !["number", "string"].includes(typeof tab.id)) throw new TypeError("A tab needs an id");
			tabs.add(id, tab, name);
		},
		removeById: which => tabs.remove(id, which),
		addPatch(which, fn) {
			if (may()) tabs.change(id, which, fn);
			else missing("tabsHook.addPatch");
			return fn;
		},
		removePatch: (which, fn) => tabs.unchange(id, which, fn),
	};
	/* A call that answers later, so its reason goes to whoever waits for it: see decky-host.js. */
	const inWindows =
		(name, change) =>
		(...what) => {
			if (may()) return change(id, ...what);
			missing(name);
			throw new Error("This plugin may not change Steam's pages now");
		};
	return Object.freeze({
		own: {
			offer: (path, draw) => void (may() && pages.own.offer(id, path, draw)),
			open: async (path, to) => may() && pages.own.show(id, path, to),
			close: path => pages.own.take(id, path),
			over: draw => void (may() && onTop.put(id, OVER, draw)),
			away: () => onTop.take(id, OVER),
			back: pages.own.back,
			pressed: pages.own.pressed,
		},
		tabs: tabsHook,
		seen: tabs.Seen,
		windows: {
			injectCssIntoTab: inWindows("injectCssIntoTab", windowStyles.add),
			removeCssFromTab: inWindows("removeCssFromTab", windowStyles.remove),
		},
		router: {
			addPatch(path, fn) {
				/* Whether Steam has this page is known later, and noted then. */
				if (!may() || !pages.add(id, path, fn)) missing("routerHook.addPatch " + path);
				else theirs.set(path, (theirs.get(path) ?? new Set()).add(fn));
				return fn;
			},
			removePatch(path, fn) {
				theirs.get(path)?.delete(fn);
				pages.remove(id, path, fn);
			},
			routerState: Object.freeze({ _routePatches: theirs }),
			addGlobalComponent(name, part, where = HERE) {
				if (where !== HERE) missing("routerHook.addGlobalComponent for a desktop");
				else if (may()) onTop.put(id, name, box => draw(part, box));
				else missing("routerHook.addGlobalComponent");
			},
			removeGlobalComponent(name, where = HERE) {
				if (where === HERE) onTop.take(id, name);
			},
		},
		parts: {
			afterPatch: whenAllowed("DFL.afterPatch", mine.after),
			beforePatch: whenAllowed("DFL.beforePatch", mine.before),
			replacePatch: whenAllowed("DFL.replacePatch", mine.replace),
			callOriginal: mine.callOriginal,
			createReactTreePatcher: mine.tree,
			wrapReactType: mine.wrapType,
			wrapReactClass: mine.wrapType,
			findInTree: (tree, test, how) => frameyFindParts.inTree(tree, test, how),
			findInReactTree: (tree, test) => frameyFindParts.inDrawing(tree, test),
			appDetailsClasses: named("appDetailsClasses", styles),
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyRoomPages };
