/* Steam's own windows, found by the name or the title that a plugin gives. A page from the web is never among them: it is of
 * another origin, so it has no document for us, whatever title it gives itself. Framey's own window is not one of Steam's.
 *
 * documentOf(window)     -> its document, or null
 * named(name)            -> the open windows of this name: one of NAMES, a name that plugins for Decky know, Steam's own
 *                           key for a window, or its title
 * is(window, name)       -> is it one of these?
 * known(name)            -> might Steam have such a window, also while none is open?
 * list()                 -> [{ name, open }] of all that are known, and of those that are open and new to Framey
 * callOf(window)         -> what names exactly this one
 * all()                  -> every open window
 * pressed()              -> has the person just pressed something in one of them? The browser says so for about five
 *                           seconds, for pointer and keys. A controller's press is an event of Steam's own, so that counts
 *                           at its moment
 * isPress(event)         -> is this event a press, and happening now?
 * handling()             -> the event that Steam's page has in hand, or undefined
 * onNew(fn)              -> fn hears of each window that Steam opens. Returns how to end that. */
const createFrameySteamWindows = function ({ window, layout }) {
	/* Steam makes each of its windows on the headset with a key: this start, and a word of its own. Where there may be
	 * several, a number follows. The names stand only here; docs/plugins.md tells makers what each window is. */
	const KEY = "valve.steam.gamepadui.",
		LOGIN = "loginqrcode"; // Not offered to anybody by name.
	const NAMES = new Map([
		["main", "main"],
		["bar", "bar"],
		["side-menu", "barpopup"],
		["main-menu", "mainmenu"],
		["menu", "frame.menu"],
		["keyboard", "keyboard"],
		["notifications", "notifications"],
		["volume", "volumelevel"],
		["controllers", "vrcontrollers"],
		["tooltip", "tooltip"],
		["footer", "floatingfooter"],
		["game", "appoverlay"],
		["shared", null], // The hidden page in which Steam's code runs has no key.
	]);
	/* What the same windows are called on a Steam Deck, by plugins and by themes. */
	const DECKS = new Map([
		["SP", ["main"]],
		["Steam Big Picture Mode", ["main"]],
		["bigpicture", ["main"]],
		["QuickAccess", ["side-menu"]],
		["MainMenu", ["main-menu"]],
		["bigpictureoverlay", ["side-menu", "main-menu"]],
		["All", ["main", "side-menu", "main-menu"]],
	]);
	/* Steam numbers some of its windows: "QuickAccess_uid2". Plugins write that name with the number and without. */
	const plain = title => String(title).replace(/_uid\d+$/, "");
	const windowOf = popup => popup?.window ?? popup?.m_popup;
	const frameys = win => win === window.__frameyPanelHost?.popup;
	function documentOf(win) {
		try {
			return win && !win.closed && !frameys(win) && win.document?.head ? win.document : null;
		} catch {
			return null;
		}
	}
	const popups = () => [...(window.g_PopupManager?.GetPopups?.() ?? [])];
	const all = () => [...new Set([window, layout.mainWindow(), ...popups().map(windowOf)])].filter(documentOf);
	const born = new WeakMap(); // A window that is just being made is not in Steam's list yet.
	const keyOf = win => {
		const key = born.get(win) ?? popups().find(it => windowOf(it) === win)?.params?.strVROverlayKey;
		return typeof key === "string" && key.startsWith(KEY) ? key : "";
	};
	const nameOf = win => {
		if (win === window) return "shared";
		if (win === layout.mainWindow()) return "main";
		const word = keyOf(win)
			.slice(KEY.length)
			.replace(/(\.(\d+|\?))+$/, "");
		return [...NAMES].find(([, key]) => key === word)?.[0] ?? (word === LOGIN ? "" : word);
	};
	const is = (win, name) => {
		const doc = documentOf(win);
		if (!doc) return false;
		const wanted = String(name),
			own = nameOf(win);
		if (plain(doc.title) === plain(wanted) || (wanted && (own === wanted || keyOf(win) === wanted))) return true;
		return !!own && !!DECKS.get(plain(wanted))?.includes(own);
	};
	const named = name => all().filter(win => is(win, name));
	const known = name => NAMES.has(String(name)) || DECKS.has(plain(name)) || named(name).length > 0;
	function list() {
		const open = new Set(all().map(nameOf).filter(Boolean));
		return [...new Set([...NAMES.keys(), ...open])].map(name => ({ name, open: open.has(name) }));
	}
	const PRESS =
		/^(click|submit|change|(pointer|mouse|touch|key)(down|up|start|end)|vgp_on(ok|action|buttondown|buttonup))$/;
	return Object.freeze({
		documentOf,
		all,
		is,
		named,
		known,
		list,
		callOf: win => keyOf(win) || (NAMES.has(nameOf(win)) ? nameOf(win) : documentOf(win)?.title),
		/* Not Steam's hidden page itself: what Framey asks there looks like a press. */
		pressed: () =>
			PRESS.test(window.event?.type) ||
			all().some(win => win !== window && win.navigator?.userActivation?.isActive === true),
		/* A plugin that writes `event = …` without a name of its own leaves an event in its window that is long over. */
		isPress: event => !!event?.eventPhase && PRESS.test(event.type),
		handling: () => window.event,
		onNew(fn) {
			const heard = window.g_PopupManager?.AddPopupCreatedCallback?.(popup => {
				const win = windowOf(popup),
					key = popup?.params?.strVROverlayKey;
				if (win && key) born.set(win, key);
				fn(win);
			});
			return () => (heard?.Unregister ?? heard?.unregister)?.call(heard);
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameySteamWindows };
