/* What one plugin has for changing Steam's pages, under the names it knows from Decky. Gone with its room.
 * -> { router, parts }, for decky-host.js */
const createFrameyRoomPages = function ({ patches, pages, styles, allowed, id, noted, whenClosing }) {
	const mine = patches.of(id);
	let redraw = () => {},
		gone = false; // Its goodbye comes after this, and must not change anything anew.
	const may = () => !gone && allowed();
	whenClosing("undo", () => {
		gone = true;
		redraw = pages.off(id);
	});
	whenClosing("redraw", () => redraw());

	const missing = name => noted("missing", name);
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
	return Object.freeze({
		router: {
			addPatch(path, fn) {
				if (!may() || !pages.add(id, path, fn)) missing("routerHook.addPatch " + path);
				return fn;
			},
			removePatch: (path, fn) => pages.remove(id, path, fn),
			addGlobalComponent: () => missing("routerHook.addGlobalComponent"),
			removeGlobalComponent() {},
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
			appDetailsHeaderClasses: named("appDetailsHeaderClasses", {}),
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyRoomPages };
