/* Independent, experimental Decky-facing host. The iframe owns lifecycle and globals;
 * it is an ordinary trusted-plugin realm, not a security sandbox. */
const createFrameyDeckyHost = function (api, options = {}) {
	if (
		!api ||
		typeof api.call !== "function" ||
		typeof api.cleanup !== "function" ||
		typeof api.events?.on !== "function"
	)
		throw new TypeError("A plugin-owned Framey API is required");
	if (typeof options.createViewRuntime !== "function") throw new TypeError("createViewRuntime is required");
	if (typeof options.name !== "string" || !options.name) throw new TypeError("Plugin name is required");
	if (
		options.assets != null &&
		(typeof options.assets !== "object" ||
			typeof options.assets.install !== "function" ||
			typeof options.assets.dispose !== "function")
	)
		throw new TypeError("Owned asset resolver install and dispose methods are required");
	if (options.createNavigation != null && typeof options.createNavigation !== "function")
		throw new TypeError("Navigation factory must be a function");
	if (options.createMenus != null && typeof options.createMenus !== "function")
		throw new TypeError("Menu factory must be a function");
	if (options.createSidebar != null && typeof options.createSidebar !== "function")
		throw new TypeError("Sidebar factory must be a function");
	if (options.moduleGraph === true && typeof options.createModules !== "function")
		throw new TypeError("Owned module graph factory is required");
	if (options.rpcResultVersion !== undefined && options.rpcResultVersion !== 1)
		throw new TypeError("Unsupported Framey RPC result envelope version");
	const unavailable = new Set(),
		errors = [],
		resources = new Set();
	/* The plugin runs in `realm`, and its panel is drawn in `page`: mostly one and the same frame. With `options.world`
	 * ({ window, load(url) }) it runs in that window for as long as it is on, and show() and hide() open and close the
	 * page beside it. load() then takes the address of its file instead of its text. With `options.keep` (kept-page.js)
	 * what a plugin with `alwaysRender` has drawn stays between two openings; renew() has it drawn anew next time. */
	let realm,
		page = null,
		frame = null,
		streamRoot = "",
		doorRoot = "",
		buttons = null,
		view,
		root,
		titleRoot,
		plugin,
		disposed = false,
		dismounted = false,
		ended = "",
		renewed = false,
		unregister;
	const nativeRoutesEnabled = options.nativeRoutes === true && !options.router;
	let modulesAdapter = null,
		loadStarted = false;
	const graphWaits = new Set();
	let sidebarAdapter = null;
	let menuAdapter = null,
		menuOwner = null,
		menuUnsupportedEpoch = 0;
	let navigationAdapter = null,
		navigationDiagnostic = null,
		navigationReady = false;
	let panel = "idle";
	let routes, dialogs;
	let layout = { overflow: false, mode: "pending", viewportHeight: 0, contentHeight: 0 };
	const status = () => ({
		experimental: true,
		panel,
		nativeRoutes: nativeRoutesEnabled,
		nativeRouteCount: routes.count(),
		nativeRoute: routes.pathname(),
		moduleGraph:
			typeof modulesAdapter?.status === "function"
				? { ...modulesAdapter.status() }
				: { scope: options.moduleGraph === true ? "owned-http-graph" : "single-bundle", state: "idle" },
		nativeDialogs: true,
		dialogCount: dialogs.count(),
		sidebar:
			typeof sidebarAdapter?.status === "function"
				? { ...sidebarAdapter.status() }
				: { scope: "unavailable", routeReporting: false },
		menus:
			typeof menuAdapter?.status === "function"
				? { ...menuAdapter.status() }
				: { scope: "unavailable", steamSideMenus: false, openCount: 0 },
		externalNavigation: {
			scope: navigationAdapter ? "framey-external-links" : "unavailable",
			lastDiagnostic: navigationDiagnostic ? { ...navigationDiagnostic } : null,
		},
		layout: { ...layout },
		steamIntegration: options.router && options.steamClient ? "provided-unverified" : "unavailable",
		unsupported: [...unavailable].sort(),
		errors: [...errors],
		...(ended ? { failure: ended } : {}), // The mistake that ended the page.
	});
	const publish = () => {
		try {
			options.onStatus?.(status());
		} catch {}
	};
	const graphErrorCodes = new Set([
		"invalid_arguments",
		"not_allowed",
		"service_closed",
		"busy",
		"rate_limited",
		"invalid_provenance",
		"unsupported_format",
		"code_limit",
		"code_changed",
		"code_expired",
		"stale_caller",
		"code_unavailable",
		"not_owned",
		"bad_response",
		"module_graph_invalid",
		"module_graph_disposed",
		"module_graph_unavailable",
		"module_graph_realm",
		"module_import_failed",
		"module_execution_failed",
		"module_capability_unsupported",
	]);
	const graphFailure = failure => {
		const code = graphErrorCodes.has(failure?.code) ? failure.code : "module_execution_failed";
		const safe = Object.assign(new Error("Module graph unavailable: " + code), { code });
		// Native stacks can contain capability URLs even when the message is fixed.
		safe.stack = safe.name + ": " + safe.message;
		return safe;
	};
	const errorMessage = error =>
		options.moduleGraph === true ? graphFailure(error).message : String(error?.message ?? error);
	const publicCapability = name =>
		options.moduleGraph === true
			? String(name)
					.replace(/http:\/\/127\.0\.0\.1:[0-9]+\/g\/[a-f0-9]{64}(?:\/[^\s"'<>]*)?/gi, "[module graph]")
					.replace(/[a-f0-9]{64}/gi, "[module graph token]")
			: name;
	const recordError = error => {
		options.onFault?.(error);
		if (errors.length < 50) errors.push(errorMessage(error));
		publish();
	};
	const missing = name => {
		unavailable.add(publicCapability(name));
		options.onMissing?.(publicCapability(name));
		publish();
	};
	/* Something that was missing has come. */
	const found = name => {
		unavailable.delete(name);
		options.onMissing?.(name, true);
		publish();
	};
	const unsupported = name => {
		missing(name);
		if (options.moduleGraph === true) throw graphFailure({ code: "module_capability_unsupported" });
		throw new Error("Framey compatibility: unsupported " + name);
	};
	let closing = false;
	let sleep = null; // SteamClient as this window has it: only the calls that tell of sleep and waking.
	const active = () => {
		if (disposed && !closing) throw new Error("Framey Decky host disposed");
	};
	const safely = fn => {
		try {
			const result = fn();
			if (result?.then) result.catch(recordError);
		} catch (error) {
			recordError(error);
		}
	};
	const own = cleanup => {
		resources.add(cleanup);
		return () => {
			if (resources.delete(cleanup)) safely(cleanup);
		};
	};
	const bound = new WeakMap();
	const absent = name =>
		new Proxy(function () {}, {
			get(_, key) {
				if (typeof key !== "string" || key === "then") return undefined;
				missing(name + "." + key);
				if (/^(Register|Unregister)/.test(key)) return undefined;
				return absent(name + "." + key);
			},
			apply() {
				return unsupported(name);
			},
		});
	const provider = (name, supplied, query = false, identities = [], standIn = () => undefined) =>
		new Proxy(supplied || {}, {
			get(target, key) {
				if (typeof key !== "string" || key === "then") return undefined;
				if (key in target) {
					const value = target[key];
					if (typeof value !== "function" || identities.includes(value)) return value;
					let targetBound = bound.get(target);
					if (!targetBound) bound.set(target, (targetBound = new WeakMap()));
					if (!targetBound.has(value)) targetBound.set(value, Object.assign(value.bind(target), value));
					return targetBound.get(value);
				}
				if (query && /^(find|get)/.test(key))
					return () => {
						missing(name + "." + key);
						return undefined;
					};
				return standIn(key) || ((..._args) => unsupported(name + "." + key));
			},
		});
	const graphDisposedError = () =>
		Object.assign(new Error("Module graph unavailable: module_graph_disposed"), { code: "module_graph_disposed" });
	const waitForGraph = promise =>
		new Promise((resolve, reject) => {
			if (disposed) {
				reject(graphDisposedError());
				Promise.resolve(promise).catch(() => {});
				return;
			}
			graphWaits.add(reject);
			Promise.resolve(promise).then(
				value => {
					if (graphWaits.delete(reject)) resolve(value);
				},
				error => {
					if (graphWaits.delete(reject)) reject(error);
				},
			);
		});
	const validGraphLease = value => {
		let fields;
		try {
			fields = value && Object.getOwnPropertyDescriptors(value);
		} catch {
			return null;
		}
		if (!fields || ["root", "entry", "token", "ttl"].some(key => !fields[key] || !("value" in fields[key])))
			return null;
		value = Object.fromEntries(["root", "entry", "token", "ttl"].map(key => [key, fields[key].value]));
		const match =
			typeof value?.root === "string" &&
			/^http:\/\/127\.0\.0\.1:([1-9][0-9]{0,4})\/g\/([a-f0-9]{64})\/$/.exec(value.root);
		return match &&
			Number(match[1]) <= 65535 &&
			value.token === match[2] &&
			value.entry === value.root + "dist/index.js" &&
			value.ttl === 600
			? Object.freeze(value)
			: null;
	};
	const closeOwnedMenus = owner => {
		if (!menuAdapter || menuAdapter.status().disposed || (owner !== undefined && menuOwner !== owner)) return;
		menuAdapter.closeAll();
	};
	const openContextMenu = (element, anchor, creationOptions) => {
		active();
		const focus = anchor?.ownerDocument === livePage() ? anchor : livePage()?.activeElement;
		const owner = focus?.closest?.("dialog") || null;
		const epoch = menuUnsupportedEpoch;
		try {
			const handle = menuAdapter.showContextMenu(element, anchor, creationOptions);
			menuOwner = owner;
			return handle;
		} catch (error) {
			if (epoch === menuUnsupportedEpoch) failRuntime(error);
			else recordError(error);
			throw error;
		}
	};
	const isDisposed = () => disposed,
		liveRealm = () => realm,
		livePage = () => routes.where() ?? page, // The panel, or a page of the plugin's own in Steam.
		liveView = () => view;
	const bridge = createFrameyDeckyBridge({
		api,
		resultVersion: options.rpcResultVersion,
		realm: liveRealm,
		active,
		isDisposed,
		safely,
		unsupported,
		errorMessage,
		onBackend: options.onBackend,
		ownFile: (url, init) =>
			streams?.mine(url) || url.startsWith("data:") ? browserFetch?.(url, init) : door?.fetch(url, init, browserFetch),
	});
	const { call, request, addEventListener, removeEventListener, fetchNoCors } = bridge;
	const files = createFrameyDeckyFiles({ api });
	let streams = null, // Only for a plugin that has large files or asks for some.
		door = null, // Only for a plugin that asks programs on this headset.
		browserFetch = options.world?.window.fetch?.bind(options.world.window); // Before a plugin has its own.
	const toaster = createFrameyDeckyToasts({
		api,
		name: options.name,
		view: liveView,
		active,
		isDisposed,
		missing,
		unsupported,
		own,
		safely,
		recordError,
		inSteam: !!options.world,
		paint: drawing =>
			createFrameyDeckyIcon({
				icon: drawing,
				view,
				page: realm.document,
				document: (options.world?.window ?? window).document,
			}),
	});
	const surface = {
		name: options.name,
		realm: liveRealm,
		page: livePage,
		view: liveView,
		active,
		isDisposed,
		missing,
		unsupported,
		safely,
		recordError,
		publish,
		failRuntime,
		closeMenus: closeOwnedMenus,
	};
	routes = createFrameyDeckyRoutes({
		...surface,
		enabled: nativeRoutesEnabled,
		page: () => page,
		inSight: () => api.visible !== false,
		tell: words => api.notify?.(words),
		steams: options.pages?.own,
		openFrame,
		finishDialogsOwnedBy: modal => dialogs.finishOwnedBy(modal),
	});
	dialogs = createFrameyDeckyDialogs({ ...surface, routes });
	const oldCalls = createFrameyDeckyOldCalls({ missing, warn: words => console.warn(options.name + ": " + words) });
	/* What Framey itself has to say about this plugin, such as where its older files are. It says so until a page has
	 * shown it, and so hears of that. */
	if (options.onNews) {
		const off = api.events.on("decky.framey.news", text => {
			if (disposed) return;
			options.onNews(String(text), () => {
				if (!disposed) Promise.resolve(api.call("framey_news", { heard: true })).catch(() => {}); // Then once more.
			});
		});
		if (typeof off === "function") own(off);
	}
	/* A Framey from before cannot be asked for places. Then only the plugin's own pages are there. */
	const places =
		typeof api._toPlace === "function"
			? createFrameyDeckyPlaces({
					...surface,
					api,
					inSteam: !!options.world,
					routes: nativeRoutesEnabled ? routes : null,
					web: url =>
						navigationAdapter
							? navigationAdapter.navigateToExternalWeb(url)
							: unsupported("Navigation.NavigateToExternalWeb"),
				})
			: null;
	/* Inside Steam, every promise that a plugin gets is one of its own window. A failed call that a plugin does not look at
	 * is then its own mistake. With one of ours, it would be Steam's, and go out to Valve as an error of Steam's. */
	const theirs = fn =>
		options.world
			? (...what) => {
					const back = fn(...what);
					if (typeof back?.then !== "function") return back;
					const own = options.world.window?.Promise;
					if (own) return new own((yes, no) => void back.then(yes, no));
					back.then(null, () => {}); // The room has gone, and nobody waits for this.
					return back;
				}
			: fn;
	/* The plugin's own fetch() and its fetchNoCors are one function, whichever of them it compares or replaces. */
	const theirFetch = theirs(fetchNoCors);
	const world = createFrameyDeckyWorld({
		resources,
		isDisposed,
		safely,
		own,
		recordError,
		unsupported,
		fetchNoCors: theirFetch,
		door: () => door,
	});
	/* For a page of the plugin's own in Steam: the same page as its panel has, beside it. */
	function openFrame(container) {
		const more = createFrameyDeckyFrame({ title: options.name, onLayout() {} }),
			opened = more.open(container, "", streamRoot);
		options.assets?.install(opened);
		buttons.open(opened.document);
		places?.hearPresses(opened); // Or a press on this page would not count for going to a place of Steam's.
		return { document: opened.document, watchLayout: more.watchLayout, remove: more.remove };
	}
	function openPage(container, graphRoot = "") {
		frame = createFrameyDeckyFrame({
			title: options.name + " compatibility panel",
			onLayout(next) {
				if (JSON.stringify(next) === JSON.stringify(layout)) return;
				layout = next;
				if (next.overflow) unavailable.add("layout.overflow");
				else unavailable.delete("layout.overflow");
				publish();
			},
		});
		const opened = frame.open(container, graphRoot, streamRoot, doorRoot);
		page = opened.document;
		browserFetch = opened.fetch?.bind(opened);
		routes.hears(page);
		places?.hearPresses(opened);
		return opened;
	}
	/* Whether the person can see the plugin's page: Framey's window may be closed around it. */
	const shown = {
		now: () => api.visible !== false,
		listen: fn => own(api.onVisible?.(() => safely(fn)) || (() => {})),
		seen: options.pages?.seen,
	};
	let parts = {};
	const routerHook = provider(
		"routerHook",
		options.router || (nativeRoutesEnabled ? { ...routes.router, ...options.pages?.router } : undefined),
	);
	const allTheirs = calls =>
		Object.fromEntries(Object.entries(calls).map(([name, it]) => [name, typeof it === "function" ? theirs(it) : it]));
	/* Steam's own windows, which only a plugin inside Steam can reach. */
	const inWindows = {
		executeInTab: (...what) => api.executeInTab?.(...what) ?? unsupported("executeInTab"),
		injectCssIntoTab: async (...what) =>
			options.pages?.windows?.injectCssIntoTab(...what) ?? unsupported("injectCssIntoTab"),
		removeCssFromTab: async (...what) =>
			options.pages?.windows ? options.pages.windows.removeCssFromTab(...what) : unsupported("removeCssFromTab"),
	};
	const modern = {
		...allTheirs({
			_version: options.pages?.tabs ? 3 : (options.apiVersion ?? 2),
			call,
			callable: method => theirs((...args) => call(method, ...args)),
			addEventListener,
			removeEventListener,
			routerHook,
			toaster,
			getExternalResourceURL: url => streams?.external(url) || unsupported("getExternalResourceURL"),
			...inWindows,
			openFilePicker: files.openFilePicker,
		}),
		fetchNoCors: theirFetch,
	};
	const legacy = allTheirs({
		callPluginMethod: async (method, kwargs = {}) => {
			try {
				if (!kwargs || Array.isArray(kwargs) || typeof kwargs !== "object")
					throw new TypeError("Legacy keyword arguments must be an object");
				return { success: true, result: await request(method, kwargs, true) };
			} catch (error) {
				return { success: false, result: errorMessage(error) };
			}
		},
		toaster,
		routerHook,
		fetchNoCors: bridge.legacyFetchNoCors,
		addEventListener,
		removeEventListener,
		...inWindows,
		callServerMethod: oldCalls.callServerMethod,
		openFilePicker: files.legacyFilePicker,
		openFilePickerV2: files.openFilePicker,
	});
	function controls() {
		const localNavigation = {
			...(menuAdapter
				? {
						CloseSideMenus: () => {
							closeOwnedMenus();
						},
					}
				: {}),
			...(nativeRoutesEnabled ? routes.navigation : {}),
			...places?.navigation,
			...(navigationAdapter ? { NavigateToExternalWeb: url => navigationAdapter.navigateToExternalWeb(url) } : {}),
		};
		const needs = { React: view.React, missing, realm, page: livePage, shown },
			boxes = dialogs.components();
		buttons = createFrameyDeckyButtons({
			React: view.React,
			realm,
			menus: menuAdapter,
			openMenu: openContextMenu,
			listensTo: view.listensTo,
			onError: recordError,
		});
		parts = {
			...createFrameyDeckyNames({ ...needs, shelf: options.shelf }),
			...createFrameyDeckyTabs({ ...needs, buttons }),
			...createFrameyDeckyFields(needs),
			...createFrameyDeckyReorder(needs),
			...createFrameyDeckyLooks({ ...needs, ConfirmModal: boxes.ConfirmModal }),
		};
		return createFrameyDeckyControls({
			React: view.React,
			realm,
			options,
			provider,
			missing,
			unsupported,
			navigation: localNavigation,
			menus: menuAdapter,
			openContextMenu,
			sidebar: sidebarAdapter,
			dialogs: boxes,
			routes: nativeRoutesEnabled ? routes : null,
			parts,
			buttons,
		});
	}
	/* Tells the plugin that it goes. What it answers may be waited for. */
	function sayGoodbye() {
		safely(() => {
			if (page?.hasFocus?.()) page.activeElement?.blur?.(); // Many plugins save a field when it is left.
		});
		if (!plugin || dismounted) return undefined;
		dismounted = true;
		return plugin.onDismount?.();
	}
	/* Everything that is drawn in the open page, but not what `keeping` is to stay. The plugin goes on. */
	/* `only`: what the plugin has open in Steam's window stays. */
	function closePanel(keeping = false, only = undefined) {
		menuOwner = null;
		dialogs.closeAll(only);
		safely(routes.close);
		safely(() => titleRoot?.unmount());
		titleRoot = null;
		if (keeping) return;
		options.keep?.drop();
		safely(() => root?.unmount());
		root = null;
	}
	function closePage() {
		frame?.remove();
		page = frame = null;
	}
	function cleanupHost(nextPanel) {
		if (disposed) return;
		disposed = true;
		for (const reject of graphWaits) reject(graphDisposedError());
		graphWaits.clear();
		if (typeof modulesAdapter?.dispose === "function") safely(() => modulesAdapter.dispose());
		if (sleep) safely(() => sleep.end());
		closing = true; // What the plugin still saves right now, here or while React cleans up, is sent.
		safely(sayGoodbye);
		if (typeof menuAdapter?.dispose === "function") safely(() => menuAdapter.dispose());
		closePanel();
		routes.clear();
		closing = false;
		safely(() => view?.dispose());
		bridge.dispose();
		for (const cleanup of resources) safely(cleanup);
		resources.clear();
		navigationReady = false;
		if (typeof navigationAdapter?.dispose === "function") safely(() => navigationAdapter.dispose());
		safely(() => options.assets?.dispose());
		closePage();
		if (typeof unregister === "function") safely(unregister);
		panel = nextPanel;
		publish();
	}
	function dispose() {
		cleanupHost("disposed");
	}
	function failRuntime(error) {
		if (disposed) return;
		ended = errorMessage(error);
		if (errors.length < 50) errors.push(ended);
		cleanupHost("failed");
	}
	/* Everything the plugin finds in its window, before any of its code runs. */
	function furnish(language) {
		world.instrument(realm);
		if (options.createNavigation) {
			navigationAdapter = options.createNavigation(api, {
				openSteamLink: places?.openLink,
				onUnsupported: capability => {
					if (!disposed) missing(capability);
				},
				onDiagnostic: diagnostic => {
					if (
						disposed ||
						!["window.open", "Navigation.NavigateToExternalWeb"].includes(diagnostic?.capability) ||
						!["bad_url", "disposed", "unavailable", "unsupported_shape", "request_failed"].includes(diagnostic?.code)
					)
						return;
					navigationDiagnostic = { capability: diagnostic.capability, code: diagnostic.code };
					recordError(diagnostic.capability + ": " + diagnostic.code);
					if (navigationReady && panel === "mounted" && typeof api.notify === "function") {
						try {
							Promise.resolve(
								api.notify({
									title: "Link unavailable",
									body: "Link could not be opened. This action is unavailable here.",
								}),
							).catch(() => {});
						} catch {}
					}
				},
			});
			if (
				!navigationAdapter ||
				typeof navigationAdapter.install !== "function" ||
				typeof navigationAdapter.dispose !== "function" ||
				typeof navigationAdapter.navigateToExternalWeb !== "function"
			)
				throw new TypeError("Native navigation adapter methods are required");
			navigationAdapter.install(realm);
			navigationReady = true;
		}
		options.assets?.install(realm);
		view = options.createViewRuntime(realm.document, { onError: failRuntime, onCaughtError: recordError });
		active();
		if (options.createMenus) {
			menuAdapter = options.createMenus({
				page: livePage,
				outside: routes.outside,
				React: view.React,
				ReactDOM: view.ReactDOM,
				buttons: () => buttons, // They come later, because they need the menus.
				onUnsupported: capability => {
					menuUnsupportedEpoch++;
					if (!disposed) missing(capability);
				},
				onError: error => {
					if (!disposed) recordError(error);
				},
				onChange: () => {
					if (!disposed) publish();
				},
			});
			if (
				!menuAdapter ||
				["Menu", "MenuItem", "showContextMenu", "closeAll", "status", "dispose"].some(
					key => typeof menuAdapter[key] !== "function",
				)
			)
				throw new TypeError("Owned menu adapter methods are required");
		}
		if (options.createSidebar) {
			sidebarAdapter = options.createSidebar({
				React: view.React,
				onUnsupported: capability => {
					if (!disposed) missing(capability);
				},
				onError: error => {
					if (!disposed) recordError(error);
				},
			});
			if (
				!sidebarAdapter ||
				typeof sidebarAdapter.SidebarNavigation !== "function" ||
				typeof sidebarAdapter.status !== "function"
			)
				throw new TypeError("Owned sidebar component and status are required");
		}
		routes.start();
		// Translate the browser/document locale data contract; no Steam hook is claimed.
		realm.LocalizationManager = {
			m_rgLocalesToUse: [language || realm.navigator.language || "en"],
			m_mapTokens: new Map(),
			m_mapFallbackTokens: new Map(frameyDeckySteamWords),
		};
		realm.SP_REACT = new Proxy(view.React, {
			get(target, key, receiver) {
				if (typeof key === "string" && key !== "__esModule" && !(key in target)) missing("SP_REACT." + key);
				return Reflect.get(target, key, receiver);
			},
		});
		realm.SP_REACTDOM = view.ReactDOM;
		realm.SP_JSX = view.JSX;
		realm.DFL = controls();
		view.known?.(realm.DFL); // Inside Steam: these are Framey's own.
		/* Inside Steam its program is mostly there, but not yet when Steam starts. Only Framey's window has the stand-in. */
		if (!options.steamClient && !options.world)
			sleep = createFrameyDeckySleep({ headset: api.headset, steam: api.steam, absent });
		const client = options.steamClient || sleep?.client || absent("SteamClient");
		realm.SteamClient = places ? places.steamClient(client) : client;
		/* Decky's loader, of which some plugins read these. There is no queue here, and a plugin sees no other. */
		realm.DeckyPluginLoader = { plugins: [{ name: options.name }], pluginReloadQueue: [], routerHook, toaster };
		realm.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit = {
			connect(version, name) {
				active();
				if (name !== options.name) throw new Error("Plugin identity mismatch");
				if (!Number.isInteger(version) || version < 1 || version > modern._version)
					throw new Error("Unsupported Decky API version");
				// Plugins take this one from here or from DFL, so both give the same.
				const { useQuickAccessVisible } = parts,
					tabs = version > 2 && { tabsHook: options.pages.tabs };
				return { ...modern, useQuickAccessVisible, ...tabs, _version: version };
			},
		};
	}
	async function load(source, format, container) {
		active();
		if (loadStarted) throw new Error("A host can load one plugin; dispose it before creating another");
		if (typeof source !== "string" || !["esm", "iife", "modern", "legacy"].includes(format))
			throw new TypeError("Expected source text and esm or iife format");
		if (!options.world && !container?.ownerDocument) throw new TypeError("A panel container is required");
		loadStarted = true;
		panel = "loading";
		publish();
		let graphLease = null,
			graphRoot = "";
		try {
			if (options.moduleGraph === true) {
				if (format !== "esm" && format !== "modern") unsupported("modules.graph.legacy");
				modulesAdapter = options.createModules({
					api,
					onLost: failRuntime,
					onError: error => {
						if (!disposed) recordError(error);
					},
				});
				if (
					!modulesAdapter ||
					["acquire", "import", "dispose", "status"].some(key => typeof modulesAdapter[key] !== "function")
				)
					throw new TypeError("Owned module graph adapter methods are required");
				graphLease = await waitForGraph(
					Promise.resolve(modulesAdapter.acquire()).then(value => {
						if (disposed) {
							if (typeof value?.token === "string" && /^[a-f0-9]{64}$/.test(value.token)) {
								try {
									Promise.resolve(api.compat?.modules?.revoke(value.token)).catch(() => {});
								} catch {}
							}
							throw graphDisposedError();
						}
						return value;
					}),
				);
				active();
				const checked = validGraphLease(graphLease);
				if (!checked)
					throw Object.assign(new Error("Invalid owned module graph lease"), { code: "module_graph_invalid" });
				graphRoot = checked.root;
			}
			if (!options.world && options.assets?.source) source = options.assets.source(source);
			if (options.streams === true) {
				streams = createFrameyDeckyStreams({
					ask: bridge.askStreams,
					clock: options.world?.window ?? container.ownerDocument.defaultView,
					say: state => !disposed && options.onBackend?.(state),
				});
				streamRoot = await streams.open();
				active();
				if (!options.world) source = streams.source(source);
			}
			if (options.door === true) {
				door = createFrameyDeckyDoor({
					ask: bridge.askDoor,
					clock: options.world?.window ?? container.ownerDocument.defaultView,
					say: state => !disposed && options.onBackend?.(state),
					own,
				});
				doorRoot = await door.open();
				active();
			}
			realm = options.world?.window ?? openPage(container, graphRoot);
			furnish((container?.ownerDocument ?? realm.parent.document).documentElement.lang);
			let factory;
			if (options.world) factory = (await options.world.load(source)).default;
			else if (format === "esm" || format === "modern") {
				if (graphLease) factory = (await waitForGraph(modulesAdapter.import(realm, graphLease))).default;
				else {
					const url = realm.URL.createObjectURL(new realm.Blob([source], { type: "text/javascript" }));
					const module = await realm.Function("url", "return import(url)")(url);
					factory = module.default;
				}
			} else factory = realm.eval(source);
			active();
			if (typeof factory !== "function") throw new TypeError("Original bundle must export a plugin factory");
			const produced = Promise.resolve(factory(legacy));
			if (graphLease) {
				plugin = await waitForGraph(
					produced.then(result => {
						if (disposed && result && !dismounted) {
							dismounted = true;
							try {
								Promise.resolve(result.onDismount?.()).catch(() => {});
							} catch {}
						}
						return result;
					}),
				);
			} else plugin = await produced;
			if (disposed && plugin && !dismounted) {
				dismounted = true;
				safely(() => plugin.onDismount?.());
			}
			active();
			if (!plugin || typeof plugin !== "object" || !(options.world || "content" in plugin))
				throw new TypeError("Plugin factory did not return panel content");
			if (page) drawPanel();
			panel = page ? "mounted" : "closed";
			publish();
			return status();
		} catch (error) {
			if (disposed && options.moduleGraph === true) throw graphFailure(error);
			if (!(disposed && panel === "failed") && errors.length < 50 && !errors.includes(errorMessage(error)))
				errors.push(errorMessage(error));
			if (!disposed) ended = errorMessage(error);
			if (!disposed) cleanupHost("failed");
			else publish();
			throw options.moduleGraph === true ? graphFailure(error) : error;
		}
	}
	function drawPanel() {
		buttons.open(page);
		if (renewed) {
			safely(() => root?.unmount());
			options.keep?.drop();
			renewed = false;
		}
		if (!options.keep?.bring(page)) {
			root = view.ReactDOM.createRoot(page.querySelector("main"));
			root.render(plugin.content);
		}
		active();
		drawTitle();
		active();
		frame.watchLayout();
	}
	/* For a plugin with a world of its own: its panel in this element, also of another window. False: it has none. */
	function show(container) {
		active();
		if (!options.world || !plugin?.content) return false;
		hide();
		const opened = openPage(container);
		try {
			options.assets?.install(opened);
			drawPanel();
		} catch (error) {
			renewed = true;
			hide();
			throw error;
		}
		panel = "mounted";
		publish();
		return true;
	}
	function hide() {
		if (!options.world || !page) return;
		menuAdapter?.closeAll();
		const keeping = !!options.keep && !!root && plugin?.alwaysRender === true;
		closePanel(keeping, page);
		if (keeping && !options.keep.rest(page)) renewed = true;
		closePage();
		panel = "closed";
		if (!disposed) publish();
	}
	/* For a plugin that froze: lets go of everything without running any of its code. What it drew is not taken down
	 * here, only out of sight. */
	function forget() {
		if (disposed) return;
		disposed = dismounted = true;
		bridge.forget();
		for (const cleanup of resources) safely(cleanup);
		resources.clear();
		safely(() => navigationAdapter?.dispose());
		safely(() => options.assets?.dispose());
		closePage();
		if (typeof unregister === "function") safely(unregister);
		panel = "disposed";
	}
	/* The plugin's own title bar, for its buttons. When it fails, the page goes on without it. */
	function drawTitle() {
		if (!plugin.titleView) return;
		const place = page.querySelector("header");
		const failed = error => {
			if (disposed) return;
			recordError(error);
			place.replaceChildren();
		};
		try {
			titleRoot = view.ReactDOM.createRoot(place, { onUncaughtError: failed });
			titleRoot.render(plugin.titleView);
		} catch (error) {
			failed(error);
		}
	}
	/* A still picture of the plugin's own icon, or "". Only once its page is open. */
	const icon = async () =>
		panel === "mounted"
			? createFrameyDeckyIcon({
					icon: plugin.icon,
					view,
					page,
					document: page.defaultView.frameElement.ownerDocument,
				})
			: "";
	unregister = api.cleanup(dispose);
	const renew = () => {
		renewed = true;
		routes.broke();
	};
	return Object.freeze({ load, status, icon, show, hide, renew, found, goodbye: sayGoodbye, forget, dispose });
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckyHost };
