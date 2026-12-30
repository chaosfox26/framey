/* Full-page screens a plugin registers for itself. They stay inside that plugin's
 * iframe and never patch or navigate Steam's own router. */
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
}) {
	const routes = new Map();
	let routeHistory = [],
		routeModal = null,
		routeRoot = null,
		routeContext = null,
		routeTransition = false;
	const parseRoute = (value, pattern = false) => {
		if (
			typeof value !== "string" ||
			value.length > (pattern ? 256 : 1024) ||
			!value.startsWith("/") ||
			value.startsWith("//") ||
			/[\\#\s]/.test(value) ||
			Array.from(value).some(char => char.charCodeAt(0) < 32 || char.charCodeAt(0) === 127)
		)
			return unsupported("nativeRoutes.path");
		const queryAt = value.indexOf("?");
		if (pattern && queryAt !== -1) return unsupported("nativeRoutes.path");
		const search = queryAt === -1 ? "" : value.slice(queryAt);
		if (search.length > 512) return unsupported("nativeRoutes.path");
		const pathname = queryAt === -1 ? value : value.slice(0, queryAt);
		const parts = pathname.split("/").slice(1);
		if (!parts.length || parts.length > 16 || parts.some(part => !part)) return unsupported("nativeRoutes.path");
		let segments;
		try {
			segments = parts.map(part => decodeURIComponent(part));
		} catch {
			return unsupported("nativeRoutes.path");
		}
		if (
			segments.some(part => {
				if (part === "." || part === ".." || part.length > 128) return true;
				return pattern && part.startsWith(":")
					? !/^:[A-Za-z][A-Za-z0-9_]{0,39}$/.test(part)
					: !/^[\p{L}\p{N}_.~-]+$/u.test(part);
			})
		)
			return unsupported("nativeRoutes.path");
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
			return unsupported("nativeRoutes.nativePath");
		if ([...new URLSearchParams(search)].length > 32) return unsupported("nativeRoutes.path");
		return { pathname, search, segments };
	};
	const matchRoute = target => {
		let best;
		for (const route of routes.values()) {
			if (route.segments.length !== target.segments.length) continue;
			const params = {},
				names = new Set();
			let matches = true,
				score = 0;
			for (let i = 0; i < route.segments.length; i++) {
				const part = route.segments[i];
				if (part.startsWith(":")) {
					const key = part.slice(1);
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
		return best || unsupported("nativeRoutes.unknownRoute");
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
		const location = { pathname: current.pathname, search: current.search, hash: "" };
		const match = { params: { ...current.params }, path: current.route.path, url: current.pathname, isExact: true };
		const props = { ...current.route.props, location, match, history: { push: navigate, goBack: navigateBack } };
		try {
			routeRoot = view().ReactDOM.createRoot(modal.body);
			routeRoot.render(
				view().React.createElement(
					routeContext.Provider,
					{ value: { params: match.params, location } },
					view().React.createElement(current.route.Component, props),
				),
			);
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
		if (!page()) return unsupported("nativeRoutes.closedPage");
		if (routeHistory.length >= 64) return unsupported("nativeRoutes.historyLimit");
		if (routeHistory.at(-1)?.pathname === current.pathname && routeHistory.at(-1)?.search === current.search) return;
		routeHistory.push(current);
		showNativeRoute();
	}
	function navigateBack() {
		active();
		if (routeTransition) return unsupported("nativeRoutes.transition");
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
			publish();
		},
		removeRoute(path) {
			parseRoute(path, true);
			routes.delete(path);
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
		clear: () => routes.clear(),
		count: () => routes.size,
		pathname: () => routeHistory.at(-1)?.pathname ?? null,
		// What a dialog opened now belongs to, and the route its content should see.
		owner() {
			const current = routeHistory.at(-1);
			return {
				modal: routeModal,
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
