/* Full-page screens a plugin registers for itself. Pressed in the plugin's panel, one opens in that panel's iframe, over
 * it. For a plugin that runs inside Steam it opens as a page of Steam's when the press was in Steam's own window.
 *
 * A menu or dialog that belongs to neither gets a see-through page over all of Steam's window, as long as it is open.
 *
 * steams: { offer(path, draw), open(path, to), close(path), over(draw), away(), back(), pressed() } from room-pages.js,
 *         only inside Steam
 * openFrame(box) -> { document, watchLayout(), remove() }: a page like the panel's, in an element of Steam's
 * page() is the panel's document, and inSight() says whether the person can see it. `where()` is the document of the
 * plugin's page in Steam while that is the one in use; hears(document) and broke() keep it true. `outside` is for menus
 * and dialogs: place() -> the document to open one in, or null; under(node) -> where a thing of Steam's stands, when that
 * place is the see-through one, and undefined otherwise; refused(name) says that there is no
 * place, and whether that was enough: outside of Steam it is a mistake, as before. */
const createFrameyDeckyRoutes = function ({
	name,
	enabled,
	page,
	view,
	active,
	isDisposed,
	unsupported,
	safely,
	publish,
	failRuntime,
	closeMenus,
	finishDialogsOwnedBy,
	missing = () => {},
	recordError = () => {},
	tell = () => {},
	inSight = () => true,
	steams = null,
	openFrame,
}) {
	const routes = new Map();
	let routeHistory = [],
		routeModal = null,
		routeRoot = null,
		routeContext = null,
		routeTransition = false,
		inSteam = null, // The plugin's page that Steam shows: { doc, main, route, current, root, frame, broken }
		over = null, // The see-through page over Steam's window: { doc, behind }
		told = false,
		used = null; // The document in which the person did something last.
	const parseRoute = (value, pattern = false, refuse = unsupported) => {
		if (
			typeof value !== "string" ||
			value.length > (pattern ? 256 : 1024) ||
			!value.startsWith("/") ||
			value.startsWith("//") ||
			/[\\#\s]/.test(value) ||
			Array.from(value).some(char => char.charCodeAt(0) < 32 || char.charCodeAt(0) === 127)
		)
			return refuse("nativeRoutes.path");
		/* In a pattern, names at the end may be left out: "/pictures/:appid/:kind?" */
		const queryAt = pattern ? -1 : value.indexOf("?");
		const search = queryAt === -1 ? "" : value.slice(queryAt);
		if (search.length > 512) return refuse("nativeRoutes.path");
		const pathname = queryAt === -1 ? value : value.slice(0, queryAt);
		const parts = pathname.split("/").slice(1);
		if (!parts.length || parts.length > 16 || parts.some(part => !part)) return refuse("nativeRoutes.path");
		let segments;
		try {
			segments = parts.map(part => decodeURIComponent(part));
		} catch {
			return refuse("nativeRoutes.path");
		}
		if (
			segments.some(part => {
				if (part === "." || part === ".." || part.length > 128) return true;
				return pattern && part.startsWith(":")
					? !/^:[A-Za-z][A-Za-z0-9_]{0,39}\??$/.test(part)
					: !/^[\p{L}\p{N}_.~-]+$/u.test(part);
			})
		)
			return refuse("nativeRoutes.path");
		const needed = pattern ? segments.findLastIndex(part => !part.endsWith("?")) + 1 : segments.length;
		if (segments.slice(0, needed).some(part => part.endsWith("?"))) return refuse("nativeRoutes.path");
		if (
			[
				"library",
				"store",
				"steam",
				"app",
				"apps",
				"home",
				"settings",
				"downloads",
				"friends",
				"login",
				"collection",
				"collections",
			].includes(segments[0].toLowerCase())
		)
			return refuse("nativeRoutes.nativePath");
		if ([...new URLSearchParams(search)].length > 32) return refuse("nativeRoutes.path");
		return { pathname, search, segments, needed };
	};
	const matchRoute = (target, refuse = unsupported) => {
		let best;
		for (const route of routes.values()) {
			const given = target.segments.length;
			if (given < route.needed || given > route.segments.length) continue;
			const params = {},
				names = new Set();
			let matches = true,
				score = 0;
			for (let i = 0; i < route.segments.length; i++) {
				const part = route.segments[i];
				if (part.startsWith(":")) {
					const key = part.replace(/^:|\?$/g, "");
					if (names.has(key)) {
						matches = false;
						break;
					}
					names.add(key);
					params[key] = target.segments[i];
				} else if (part !== target.segments[i]) {
					matches = false;
					break;
				} else score++;
			}
			if (matches && (!best || score > best.score)) best = { ...target, route, params, score };
		}
		return best || refuse("nativeRoutes.unknownRoute");
	};
	const closeNativeRoutes = () => {
		const modal = routeModal,
			ownedRoot = routeRoot;
		routeModal = null;
		routeRoot = null;
		routeHistory = [];
		if (!modal) return;
		routeTransition = true;
		try {
			finishDialogsOwnedBy(modal);
			safely(() => closeMenus(modal.dialog));
			safely(() => ownedRoot?.unmount());
			modal.back.onclick = null;
			modal.close.onclick = null;
			modal.dialog.oncancel = null;
			modal.dialog.onclose = null;
			if (modal.dialog.open) modal.dialog.close();
			modal.dialog.remove();
			modal.main.hidden = false;
			modal.main.inert = false;
			if (!isDisposed() && modal.focus?.isConnected) modal.focus.focus({ preventScroll: true });
		} finally {
			routeTransition = false;
		}
		publish();
	};
	const content = current => {
		const { createElement } = view().React,
			location = { pathname: current.pathname, search: current.search, hash: "" },
			match = { params: { ...current.params }, path: current.route.path, url: current.pathname, isExact: true },
			props = { ...current.route.props, location, match, history: { push: navigate, goBack: navigateBack } };
		return createElement(
			routeContext.Provider,
			{ value: { params: match.params, location } },
			createElement(current.route.Component, props),
		);
	};

	/* ---------- as a page of Steam's ---------- */

	/* Draws one of the plugin's pages in Steam's. The same page with another address goes on, with the new values. */
	const drawn = path => box => {
		const frame = openFrame(box),
			doc = frame.document,
			it = { doc, frame, main: doc.querySelector("main"), current: null, broken: false };
		/* As in Steam: many of Decky's pages are "100%" of the box they stand in, with a list that scrolls inside. */
		doc.body.style.height = "100%";
		it.main.style.cssText = "display:flow-root;height:100%";
		it.root = view().ReactDOM.createRoot(it.main);
		hears(doc);
		inSteam = it;
		used = doc;
		return {
			turn({ pathname, search }) {
				const target = parseRoute(pathname + search, false, () => null),
					next = target && matchRoute(target, () => null);
				if (next?.route.path !== path || it.broken) return; // Steam is on its way to a page of its own.
				if (it.current?.route === next.route && it.current.pathname + it.current.search === pathname + search) return;
				const first = !it.current;
				it.current = next;
				it.root.render(content(next));
				if (first) frame.watchLayout();
				publish();
			},
			end() {
				if (inSteam === it) inSteam = null;
				safely(() => finishDialogsOwnedBy(it));
				safely(() => closeMenus());
				safely(() => it.root.unmount());
				frame.remove();
				if (!isDisposed()) publish();
			},
		};
	};
	/* A part that breaks vanishes alone. When that was all of the page, Framey says so, with a way out. */
	const sorry = it => {
		it.broken = true;
		safely(() => it.root.unmount());
		const box = it.doc.createElement("div"),
			words = it.doc.createElement("p"),
			back = it.doc.createElement("button");
		box.setAttribute("role", "alert");
		box.style.cssText = "padding:56px 24px 24px;font:18px system-ui";
		words.textContent = "This page of " + name + " stopped working.";
		back.type = "button";
		back.textContent = "Back";
		back.style.cssText = "min-width:96px;min-height:64px;font:inherit";
		back.onclick = () => steams.back();
		box.append(words, back);
		it.main.replaceChildren(box);
		back.focus({ preventScroll: true });
	};
	const toSteam = async current => {
		let came = false;
		try {
			came = await steams.open(current.route.path, current.pathname + current.search);
		} catch (error) {
			recordError(error);
		}
		if (came || isDisposed()) return;
		if (page()) return safely(() => openHere(current));
		missing("nativeRoutes.steamPage");
		const body = "Steam could not show this page of " + name + ". Open the plugin in Framey.";
		safely(() => tell({ title: "Page not opened", body, onclose() {} }));
	};
	/* Is the person in Steam's own window now, and not in the plugin's panel? Without a press, the panel counts if they
	 * can see it: then the plugin has waited for something first. */
	const fromSteam = () => {
		const press = steams?.pressed();
		return !!steams && (press ? press !== page() : !!where() || !page() || !inSight());
	};
	const hears = doc => {
		for (const kind of ["pointerdown", "keydown", "click"]) doc.addEventListener(kind, () => void (used = doc), true);
	};
	/* `over` comes first: while it is open, it covers everything else in Steam's window. */
	const isHere = it => !!it && (used === it.doc || !page());
	const placeNow = () => [over, inSteam].find(isHere) ?? null;
	const where = () => placeNow()?.doc ?? null;
	const shownNow = () => {
		const at = placeNow();
		return at ? at.current : routeHistory.at(-1);
	};

	/* ---------- over Steam's window ---------- */

	/* Drawn at once, or not at all: then there is no window of Steam's now, or the plugin may not change it. */
	function openOver() {
		let first = true;
		steams.over(box => {
			if (!first) return () => {}; // Steam has a new window. What was open went with the old one.
			first = false;
			const behind = box.ownerDocument,
				focused = behind.activeElement,
				full = box.appendChild(behind.createElement("div"));
			full.style.cssText = "position:fixed;inset:0";
			const frame = openFrame(full),
				doc = frame.document,
				it = { doc, behind, current: null };
			/* Of the same colour scheme as its frame, or the browser would paint a ground of its own. */
			doc.documentElement.style.colorScheme = "dark";
			doc.body.style.background = "none";
			frame.watchLayout();
			hears(doc);
			over = it;
			used = doc;
			const look = () => {
				if (over !== it || doc.querySelector("dialog,[data-framey-menu-root]")) return;
				over = null;
				steams.away();
				if (focused?.isConnected && focused !== behind.body) focused.focus({ preventScroll: true });
			};
			const watch = new doc.defaultView.MutationObserver(look);
			watch.observe(doc.body, { childList: true });
			queueMicrotask(look); // Whoever asked for it may have opened nothing.
			return () => {
				if (over === it) over = null;
				watch.disconnect();
				safely(() => finishDialogsOwnedBy(it));
				frame.remove();
			};
		});
		return over?.doc ?? null;
	}
	const outside = Object.freeze({
		place: () => where() ?? (fromSteam() ? openOver() : null) ?? page(),
		under(node) {
			if (!over || where() !== over.doc || node?.ownerDocument === over.doc) return undefined;
			return node?.ownerDocument === over.behind && node.isConnected ? (node.getBoundingClientRect?.() ?? null) : null;
		},
		/* No mistake of the plugin's: it may not cost it its changes. */
		refused(capability) {
			if (!steams) return false;
			missing(capability);
			if (told) return true;
			told = true;
			const title = name + " wants to show something";
			safely(() => tell({ title, body: "Open " + name + " in Framey, then try again.", onclose() {} }));
			return true;
		},
	});

	/* ---------- over the panel ---------- */

	const showNativeRoute = () => {
		const current = routeHistory.at(-1);
		if (!current) return closeNativeRoutes();
		const doc = page();
		if (!routeModal) {
			const dialog = doc.createElement("dialog"),
				header = doc.createElement("header"),
				body = doc.createElement("div"),
				title = doc.createElement("h2"),
				back = doc.createElement("button"),
				close = doc.createElement("button"),
				main = doc.querySelector("main");
			dialog.setAttribute("aria-label", name + " custom route");
			dialog.style.cssText =
				"box-sizing:border-box;position:fixed;inset:0;margin:0;width:100%;height:100%;max-width:none;max-height:none;border:0;padding:12px;background:#0e141b;color:#e6edf4";
			header.style.cssText = "display:flex;align-items:center;gap:8px;margin-bottom:12px;flex:none";
			title.style.cssText = "flex:1;min-width:0;font:16px system-ui;overflow-wrap:anywhere;margin:0";
			body.style.cssText = "min-height:0;overflow:auto;flex:1";
			back.type = close.type = "button";
			back.textContent = "Back";
			close.textContent = "Close";
			back.onclick = () => navigateBack();
			close.onclick = () => closeNativeRoutes();
			dialog.oncancel = event => {
				event.preventDefault();
				closeNativeRoutes();
			};
			dialog.onclose = () => closeNativeRoutes();
			header.append(back, title, close);
			dialog.append(header, body);
			routeModal = { dialog, body, title, back, close, main, focus: doc.activeElement };
			main.hidden = true;
			main.inert = true;
			doc.body.append(dialog);
			if (typeof dialog.showModal !== "function") return unsupported("nativeRoutes.dialog");
			dialog.showModal();
			dialog.style.display = "flex";
			dialog.style.flexDirection = "column";
		}
		routeTransition = true;
		try {
			safely(() => closeMenus(routeModal.dialog));
			safely(() => routeRoot?.unmount());
			routeRoot = null;
		} finally {
			routeTransition = false;
		}
		const modal = routeModal;
		modal.title.textContent = current.pathname;
		try {
			routeRoot = view().ReactDOM.createRoot(modal.body);
			routeRoot.render(content(current));
			active();
			modal.back.focus({ preventScroll: true });
			publish();
		} catch (error) {
			failRuntime(error);
			throw error;
		}
	};
	function navigate(path) {
		active();
		if (routeTransition) return unsupported("nativeRoutes.transition");
		const current = matchRoute(parseRoute(path));
		if (fromSteam()) return void toSteam(current);
		openHere(current);
	}
	function openHere(current) {
		if (!page()) return unsupported("nativeRoutes.closedPage");
		if (routeHistory.length >= 64) return unsupported("nativeRoutes.historyLimit");
		if (routeHistory.at(-1)?.pathname === current.pathname && routeHistory.at(-1)?.search === current.search) return;
		routeHistory.push(current);
		showNativeRoute();
	}
	function navigateBack() {
		active();
		if (routeTransition) return unsupported("nativeRoutes.transition");
		if (isHere(inSteam) || (inSteam && !routeHistory.length)) return steams.back();
		routeHistory.pop();
		showNativeRoute();
	}
	const nativeNavigation = { Navigate: navigate, NavigateBack: navigateBack };
	const nativeRouter = {
		addRoute(path, Component, props = {}) {
			active();
			const parsed = parseRoute(path, true);
			if (typeof Component !== "function" && !(Component && typeof Component === "object"))
				throw new TypeError("Native route component required");
			// Match property-spread semantics for null and legacy callable bags;
			// callable values are never invoked as route wrappers.
			if ((props !== null && typeof props !== "object" && typeof props !== "function") || Array.isArray(props))
				throw new TypeError("Native route props must be a property bag");
			if (!routes.has(path) && routes.size >= 64) return unsupported("nativeRoutes.registrationLimit");
			if (routes.has(path)) this.removeRoute(path);
			routes.set(path, { ...parsed, path, Component, props: { ...props } });
			steams?.offer(path, drawn(path));
			publish();
		},
		removeRoute(path) {
			parseRoute(path, true);
			routes.delete(path);
			steams?.close(path);
			if (routeHistory.at(-1)?.route.path === path) closeNativeRoutes();
			else routeHistory = routeHistory.filter(entry => entry.route.path !== path);
			publish();
		},
	};
	return Object.freeze({
		navigation: nativeNavigation,
		router: nativeRouter,
		close: closeNativeRoutes,
		start() {
			if (enabled)
				routeContext = view().React.createContext({ params: {}, location: { pathname: "", search: "", hash: "" } });
		},
		clear() {
			routes.clear();
			inSteam = over = used = null;
		},
		where,
		outside,
		hears,
		/* A part of a page that the plugin drew has broken. Looked at once React is done with it. */
		broke() {
			const it = inSteam;
			if (!it || it.broken) return;
			it.doc.defaultView.setTimeout(() => inSteam === it && !it.main.childNodes.length && safely(() => sorry(it)));
		},
		count: () => routes.size,
		pathname: () => shownNow()?.pathname ?? null,
		// What a dialog opened now belongs to, and the route its content should see.
		owner() {
			const current = shownNow();
			return {
				modal: placeNow() ?? routeModal,
				state: {
					params: { ...current?.params },
					location: { pathname: current?.pathname || "", search: current?.search || "", hash: "" },
				},
			};
		},
		provide: (state, content) =>
			enabled ? view().React.createElement(routeContext.Provider, { value: state }, content) : content,
		current: () => view().React.useContext(routeContext),
	});
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyRoutes };
