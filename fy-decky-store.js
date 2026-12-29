/* Opens the Decky Store: checks that Decky support is on, then hands the page to the installed runtime. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.kit || (framey.pages && framey.pages.decky_store)) return;
	const { col, make, BAD, WARN } = privateApi.kit;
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
	const render = box => {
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
		const unavailable = (reason, disabled = false) => {
			if (!alive()) return;
			const nodes = [
				col(WARN, T(disabled ? "s.decky_store_off" : "s.decky_store_unavailable")),
				col(MUTED, T(disabled ? "s.decky_explain" : "s.decky_store_recover"), 17),
			];
			if (reason) nodes.push(col(BAD, String(reason).slice(0, 300)));
			nodes.push(
				k.btn(T("s.decky_settings"), () => {
					framey.open("#settings:decky");
				}),
			);
			k.show(...nodes);
		};
		k.show(col(MUTED, "Loading plugins…"));
		call("decky_runtime_status", {})
			.then(async status => {
				if (!alive()) return;
				const reason = text(status.error, 300) || text(object(status.error).message, 300);
				if (status.enabled === false) return unavailable(reason, true);
				if (status.enabled !== true || status.installed !== true)
					return unavailable(reason || T("s.decky_unavailable"));
				const manager = privateApi.optionalRuntime;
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
				if (typeof manager.subscribe === "function") unsubscribe = manager.subscribe(() => alive() && render(box));
			})
			.catch(error => unavailable((error && error.message) || error));
		return state.dispose;
	};
	/* For Framey's other pages: opens this Store straight on one plugin of one of Decky's lists. Back leads home. */
	privateApi.openInDeckyStore = (id, source) => {
		wanted = { id: text(id, 200), name: text(id, 200), _catalogSource: text(source, 40), _catalogURL: "" };
		framey.open("#decky-store");
	};
	Object.defineProperty(framey.pages, "decky_store", {
		value: Object.freeze({ render, leave, dispose: leave }),
		enumerable: true,
	});
})();
