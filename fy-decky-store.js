/* Opens Decky's list. Decky support is fetched or woken for it when needed; then the page belongs to the runtime. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.kit || (framey.pages && framey.pages.decky_store)) return;
	const { col, row, make, BAD, WARN } = privateApi.kit;
	const MUTED = "#b8b8cc";
	const text = (v, max = 600) => (typeof v === "string" ? v.slice(0, max) : "");
	const object = v => (v && typeof v === "object" && !Array.isArray(v) ? v : {});
	const call = (name, arg) =>
		Promise.resolve()
			.then(() => privateApi.call(name, arg))
			.then(object);
	let active = null,
		wanted = null;
	const leave = () => {
		if (active) active.dispose();
		active = null;
	};
	/* "opened" is false when the page starts again by itself. What the person just turned off or removed stays so then. */
	const render = (box, opened = true) => {
		const straight = wanted;
		wanted = null;
		leave();
		if (framey.pages.store) framey.pages.store.leave();
		let dead = false,
			handle = null,
			unsubscribe = null;
		const state = {
			dispose() {
				if (dead) return;
				dead = true;
				if (unsubscribe) unsubscribe();
				if (handle) handle.dispose();
				privateApi.clearPageNavigation();
			},
		};
		active = state;
		const alive = () => !dead && active === state && box.isConnected;
		const k = make(box);
		const T = privateApi.kit.T;
		const open = () => {
			if (!alive()) return;
			wanted = straight;
			render(box);
		};
		const why = reply => text(reply.error, 300) || text(object(reply.error).message, 300);
		/* Large enough to hit in the headset, and side by side, so that they do not touch. */
		const choices = (label, go) =>
			row(
				...[k.btn(label, go), k.btn(T("s.decky_settings"), () => framey.open("#settings:decky"))].map(button => {
					button.style.minHeight = "64px";
					return button;
				}),
			);
		const unavailable = reason => {
			if (!alive()) return;
			k.show(
				col(WARN, T("s.decky_store_unavailable")),
				reason && col(BAD, String(reason).slice(0, 300)),
				choices(T("h.try_again"), () => start(true)),
			);
		};
		/* The person turned it off or removed it, and stopped its plugins with it. Only their own press starts them again. */
		const off = fetched =>
			k.show(
				col(WARN, T("decks.is_off")),
				col(MUTED, T("decks.off_means"), 17),
				choices(T("decks.turn_on"), () => start(fetched)),
			);
		/* Framey's own part, checked by its fingerprint. It is fetched once, and woken after that. */
		const start = fetched => {
			const work = document.createElement("div"),
				bar = document.createElement("div");
			work.dataset.fyLiveWork = "";
			bar.className = "fyh-bar";
			bar.setAttribute("role", "progressbar");
			bar.setAttribute("aria-label", T("decks.getting"));
			bar.append(document.createElement("i"));
			work.append(bar);
			k.show(
				col(MUTED, T(fetched ? "decks.opening" : "decks.getting")),
				work,
				!fetched && col(MUTED, T("decks.once"), 17),
			);
			return call("decky_runtime_enable", { enabled: true }).then(
				reply => {
					if (privateApi.optionalRuntime) privateApi.optionalRuntime.invalidate(reply);
					if (reply.enabled === true) open();
					else unavailable(why(reply) || T("s.decky_unavailable"));
				},
				error => unavailable((error && error.message) || error),
			);
		};
		k.show(col(MUTED, "Loading plugins…"));
		call("decky_runtime_status", {})
			.then(async status => {
				if (!alive()) return;
				if (typeof status.enabled !== "boolean") return unavailable(why(status) || T("s.decky_unavailable"));
				if (!status.enabled) {
					if (why(status)) return unavailable(why(status));
					const here = status.installed === true;
					const theirs = here ? status.resting !== true : !opened;
					return theirs || status.plugins_wait === true ? off(here) : start(here);
				}
				const manager = privateApi.optionalRuntime;
				if (status.installed !== true) return unavailable(why(status) || T("s.decky_unavailable"));
				if (!manager || typeof manager.store !== "function") return unavailable(T("s.decky_unavailable"));
				const allowed = new Set([
					"catalog_sources",
					"catalog_list",
					"catalog_details",
					"catalog_assess",
					"catalog_import",
					"catalog_cancel",
					"catalog_job",
				]);
				const scopedCall = (name, arg) => {
					if (!alive() || !allowed.has(name)) return Promise.reject(new Error("Decky Store request is unavailable"));
					return privateApi.call(name, arg);
				};
				const context = {
					box,
					kit: { ...privateApi.kit, call: scopedCall },
					call: scopedCall,
					diagnostic: privateApi.diagnostic,
					report: privateApi.report,
					panelLayout: privateApi.panelLayout,
					singleWindow: privateApi.singleWindow,
					openHome: privateApi.openHome,
					setPageNavigation: privateApi.setPageNavigation,
					clearPageNavigation: privateApi.clearPageNavigation,
					storeView: privateApi.storeView,
					importEnabled: true,
					item: straight,
					leave: privateApi.singleWindow && privateApi.singleWindow() ? () => framey.open("#home") : null,
					alive,
				};
				const value = await manager.store(context);
				if (!alive()) {
					if (value && typeof value.dispose === "function") value.dispose();
					return;
				}
				if (!value || typeof value.dispose !== "function") throw new Error(T("s.decky_unavailable"));
				handle = value;
				/* A replaced or removed runtime leaves a dead page behind, so start again and say what is true now. */
				if (typeof manager.subscribe === "function")
					unsubscribe = manager.subscribe(() => alive() && render(box, false));
			})
			.catch(error => unavailable((error && error.message) || error));
		return state.dispose;
	};
	/* For Framey's other pages: opens this Store straight on one plugin of one of Decky's lists. Back leads home. */
	/* source: the name of one, or for somebody's own list what the service calls it, with its "url". */
	privateApi.openInDeckyStore = (id, source) => {
		const url = text(object(source).url, 2000);
		wanted = {
			id: text(id, 200),
			name: text(id, 200),
			_catalogSource: url ? "custom" : text(source, 40),
			_catalogURL: url,
		};
		framey.open("#decky-store");
	};
	Object.defineProperty(framey.pages, "decky_store", {
		value: Object.freeze({ render, leave, dispose: leave }),
		enumerable: true,
	});
})();
