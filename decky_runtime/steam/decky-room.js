/* What a Decky plugin gets in its room: the same world as in Framey's window (decky-host.js), drawn with Steam's own
 * library, and with its changes to Steam's pages. room.js asks for it by the kind "decky".
 *
 * given: api, id, name, window, load, steamClient, guards, pages, layout, table, blank, noted(kind, name), refused(name),
 *        fault(error) and whenClosing(stage, fn), all from room.js; `lists` holds the names of Steam's styles
 * -> { load(plugin), show(spot), hide(), goodbye(), dispose(), forget(), renew() }, as room.js wants from every kind */
const createFrameyDeckyRoom = function (given, lists) {
	const { api, id, name, window, guards, pages, noted, whenClosing } = given;
	const notice = createFrameyDeckyNotice({ again: "Turn this plugin off and on again." });
	/* Before the plugin's own code runs. Whatever way the room ends, its listeners end with it. */
	const shelf = createFrameyPartViews({
		table: given.table,
		lists,
		layout: given.layout,
		room: window,
		blank: given.blank,
		lend: guards.lend,
		refused: given.refused,
	});
	whenClosing("listeners", shelf.release);
	/* In an element of Steam's page, as a drawing of its own. */
	function draw(part, box) {
		const root = guards.createRoot(box);
		root.render(guards.library().react.createElement(part));
		return root.unmount;
	}
	/* What decky-host.js draws with here: Steam's own library, behind the guards. */
	const drawing = () => {
		const { react: React, page: ReactDOM, jsx: JSX, known } = guards.library();
		return { React, ReactDOM, JSX, known, dispose() {} };
	};
	let host = null;
	return Object.freeze({
		load({ url, format = "esm", assets, ...more }) {
			host = createFrameyDeckyHost(api, {
				...more,
				name,
				world: { window, load: given.load },
				steamClient: given.steamClient,
				nativeRoutes: true,
				shelf,
				onMissing: what => noted("missing", what),
				pages: pages && createFrameyRoomPages({ ...pages, id, name, noted, whenClosing, draw }),
				createViewRuntime: drawing,
				createNavigation: createFrameyDeckyNavigation,
				createMenus: createFrameyDeckyMenus,
				createSidebar: createFrameyDeckySidebar,
				assets: assets && createFrameyDeckyAssets(name, assets),
				keep: createFrameyKeptPage(window.document),
				onFault: given.fault,
				onStatus: notice.onStatus,
				onBackend: notice.onBackend,
			});
			return host.load(url, format);
		},
		show: spot => host.show(notice.open(spot)),
		hide() {
			host?.hide();
			notice.close();
		},
		goodbye: () => host?.goodbye(),
		dispose: () => host?.dispose(),
		forget: () => host?.forget(),
		renew: () => host?.renew(),
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyDeckyRoom };
