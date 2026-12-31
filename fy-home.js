/* The Framey window: three tabs, and where the person was. Each tab is a page of its own in fy-home-*.js. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	const kit = core && core.homeKit;
	if (!kit || !framey.pages || framey.pages.home) return;
	const { add, node, obj } = kit,
		T = core.word;
	const TABS = [
		["plugins", "h.plugins"],
		["store", "h.store"],
		["settings", "h.settings"],
	];
	let live = null;
	const leave = () => {
		if (live) live.close();
		live = null;
	};
	/* Every opening is a new window to the browser, so the place is kept in storage they share. Only the tab, page and
	   plugin are kept, and only while the person is likely to want them back. */
	const KEEP = 30 * 60000;
	const remember = value => {
		try {
			localStorage.setItem("fyHome", JSON.stringify({ ...value, at: Date.now() }));
		} catch (error) {
			core.diagnostic("core.storage_failed");
		}
	};
	const recall = () => {
		try {
			const place = obj(JSON.parse(localStorage.getItem("fyHome") || "{}")),
				age = Date.now() - place.at;
			return age >= 0 && age < KEEP ? place : {};
		} catch (error) {
			return {};
		}
	};
	/* An install is over. If the person is still due to land on that plugin, they no longer are. */
	const forget = id => {
		if (recall().added === id) remember({ tab: "plugins" });
	};
	/* Whether opening Framey now would lead to that new plugin. */
	const landing = id => recall().added === id;
	/* Opens Framey on one place, such as the Updates screen, from a message. The strip of tiles asks for the window. */
	core.openHome = place => {
		remember(place);
		if (core.singleWindow()) framey.open("#home");
		else if (core.panelLayout() === "compact") core.call("panel_launch", { route: "#home" });
		else framey.open("#settings");
	};
	/* After a plugin is turned on, off, added or removed, the service loads this whole window again. The message, and the
	   updates that were found, are handed over once to the window that comes next. */
	const { session } = core.tools;
	const born = Math.random();
	const carry = (message, tone, checked, left) =>
		session("fyHomeNews", JSON.stringify({ message, tone, checked, left, by: born, at: Date.now() }));
	const forgetNews = () => session("fyHomeNews", "");
	const carried = () => {
		const found = core.tools.safe(() => obj(JSON.parse(session("fyHomeNews") || "{}")), "core.storage_failed") || {};
		return found.by !== born && Date.now() - found.at < 20000 ? found : {};
	};

	const render = box => {
		leave();
		box.classList.add("fyh");
		const ui = kit.make(box, () => (ui.pages.dev ? ui.pages.dev.line() : null));
		live = ui;
		const { act, button, closer, foot, report: reportProblem, show } = ui;
		const tabsBar = current => {
			const bar = node("fyh-top");
			if (typeof window.FY_ICON_URL === "string" && window.FY_ICON_URL) {
				const logo = document.createElement("img");
				logo.className = "fyh-logo";
				logo.alt = "";
				logo.src = window.FY_ICON_URL;
				bar.append(logo);
			}
			TABS.forEach(([id, key]) => {
				const e = button("fyh-tab fyh-way", T(key), () => tab(id), node("", T(key)));
				e.setAttribute("aria-current", id === current ? "page" : "false");
				e.setAttribute("aria-selected", String(id === current));
				bar.append(e);
			});
			return add(bar, closer());
		};
		const loading = id => show([tabsBar(id), node("fyh-none fyh-late", T("h.loading"))]);
		const unavailable = (id, message) =>
			show([
				tabsBar(id),
				node("fyh-none", message),
				foot(
					act(T("h.try_again"), () => tab(id), "fyh-go"),
					act(T("h.report"), () => reportProblem(message, "home_load_failed")),
				),
			]);
		const tab = (id, at, message, tone) => {
			const page = ui.pages[id];
			if (!page) return unavailable(id, T("h.this_page_did_not_load"));
			return page.open(at, message, tone);
		};

		const news = carried(),
			checked = obj(news.checked);
		Object.assign(ui, {
			tab,
			tabsBar,
			loading,
			unavailable,
			remember,
			forget,
			landing,
			carry,
			forgetNews,
			checked,
			pages: {},
		});
		TABS.forEach(([id]) => {
			const page = core.homePages && core.homePages[id];
			if (page) ui.pages[id] = page(ui);
		});
		if (core.homePages && core.homePages.dev) ui.pages.dev = core.homePages.dev(ui);
		if (core.homePages && core.homePages.devices) ui.pages.devices = core.homePages.devices(ui);
		const past = recall(),
			dots = core.homePlugin,
			wanted = dots || past.plugin;
		core.homePlugin = "";
		const land = () => {
			if (ui.pages.devices && ui.pages.devices.wanted()) return ui.pages.devices.open();
			if (news.left && ui.pages.plugins) return ui.pages.plugins.leftBehind(obj(news.left));
			/* Remove was pressed in the larger Store. */
			const { removal } = core.storeView || {},
				leaving = removal && ui.pages.plugins && removal.asked();
			if (leaving) {
				ui.loading("plugins");
				return ui.pages.plugins.takeOff(leaving, { large: true }, removal.back);
			}
			if ((wanted || past.added) && ui.pages.plugins) {
				ui.loading("plugins");
				/* The dots on a plugin's page lead to its list, unless there is something to say about it first. */
				if (dots && !news.message) return ui.pages.plugins.menu(dots);
				return wanted ? ui.pages.plugins.find(wanted, news.message, news.tone) : ui.pages.plugins.added(past.added);
			}
			if (past.arrived && ui.pages.plugins) return ui.pages.plugins.arrived(past.arrived, news.message);
			if (past.tab === "dev" && ui.pages.dev) return ui.pages.dev.open(past);
			if (past.tab === "store" && past.entry && ui.pages.store)
				return ui.pages.store.open(past.page, news.message, false, past.entry, past.typed);
			if (past.tab === "store") return tab("store", past.page);
			if (past.tab === "settings") return tab("settings", past.section, past.page);
			return tab("plugins", past.page, news.message, news.tone);
		};
		const landed = land();
		if (core.remoteNews) core.remoteNews();
		forgetNews();
		return landed;
	};
	framey.pages.home = Object.freeze({ render, leave, dispose: leave });
})();
