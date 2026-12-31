/* Steam's own windows, found by the title that a plugin gives. A page from the web is never among them: it is of another
 * origin, so it has no document for us, whatever title it gives itself. Framey's own window is not one of Steam's.
 *
 * documentOf(window)     -> its document, or null
 * named(title)           -> the open windows with this title. "SP" is what Decky's plugins call the main window.
 * is(window, title)      -> is it one of these?
 * all()                  -> every open window
 * pressed()              -> has the person just pressed something in one of them? The browser says so for about five
 *                           seconds, for pointer and keys. A controller's press is an event of Steam's own, so that counts
 *                           at its moment
 * onNew(fn)              -> fn hears of each window that Steam opens. Returns how to end that. */
const createFrameySteamWindows = function ({ window, layout }) {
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
	const all = () =>
		[
			...new Set([window, layout.mainWindow(), ...[...(window.g_PopupManager?.GetPopups?.() ?? [])].map(windowOf)]),
		].filter(documentOf);
	const is = (win, title) =>
		plain(documentOf(win)?.title) === plain(title) || (title === "SP" && win === layout.mainWindow());
	const PRESS =
		/^(click|submit|change|(pointer|mouse|touch|key)(down|up|start|end)|vgp_on(ok|action|buttondown|buttonup))$/;
	return Object.freeze({
		documentOf,
		all,
		is,
		named: title => all().filter(win => is(win, title)),
		/* Not Steam's hidden page itself: what Framey asks there looks like a press. */
		pressed: () =>
			PRESS.test(window.event?.type) ||
			all().some(win => win !== window && win.navigator?.userActivation?.isActive === true),
		onNew(fn) {
			const heard = window.g_PopupManager?.AddPopupCreatedCallback?.(popup => fn(windowOf(popup)));
			return () => (heard?.Unregister ?? heard?.unregister)?.call(heard);
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameySteamWindows };
