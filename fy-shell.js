/* The panel: its frame, its pages, and the way between them.
   Front door: framey.open, toggle, restore and redraw; core.shell for the launcher; core.setPageNavigation for pages. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.shell) return;
	const { el, tile, icon, session: sessionValue, stamp, safe, cleanup, as } = core.tools;
	const serializeJSON = JSON.stringify;
	const PromiseConstructor = Promise;
	const gonePages = new WeakSet();
	const gen = Math.random().toString(36).slice(2);
	let currentTab = "",
		pageState = {},
		returnTo = null;
	core.adopt = v => {
		if (!v || !Array.isArray(v.order) || !Array.isArray(v.hidden)) return;
		const was = serializeJSON(pageState);
		pageState = { order: v.order, hidden: v.hidden, names: v.names, trusted: v.trusted };
		if (isOpen() && serializeJSON(pageState) !== was) {
			const visible = shown();
			if (!visible.some(t => key(t) === currentTab)) show(visible[0]);
			else paint();
		}
	};
	const closeReport = () => core.report && cleanup(() => core.report.close());
	let pageNavigation = null,
		refreshLanding = null;
	const navigationCallback = fn =>
		safe(() => {
			const result = fn();
			if (result && typeof result.then === "function")
				PromiseConstructor.resolve(result).catch(() => core.diagnostic("core.panel_failed"));
		}, "core.panel_failed");
	const landingIndex = { "#plugins": 0, "#browse": 0 };
	const landingFocus = { "#plugins": "", "#browse": "" };
	const panel = el(
		"position:fixed;top:11px;right:11px;z-index:99999;box-sizing:border-box;max-width:calc(100vw - 22px);overflow:hidden;background:#101018;color:#fff;border-radius:32px;padding:12px;display:none;flex-direction:column;gap:10px;font:20px " +
			core.FONT +
			";box-shadow:0 12px 36px #0006",
	);
	panel.setAttribute("role", "region");
	panel.setAttribute("aria-label", "Framey");
	panel.className = "fy-panel";
	core.singleWindow = () => panel.dataset.fyNavigation === "single";
	const onHome = () => currentTab === "#home" && core.singleWindow();
	const content = el("flex:1;min-width:0;min-height:0;overflow:auto;overscroll-behavior:contain;padding:4px;order:2");
	const rail = el("display:flex;flex:none;gap:6px;min-width:0;order:1");
	const header = el("display:flex;align-items:center;gap:8px;min-width:0;flex:none;order:0");
	header.className = "fy-panel-header";
	const title = el(
		"font-size:20px;font-weight:700;line-height:1.25;flex:1;min-width:0;overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden",
		"Framey",
	);
	content.id = "fy-content-" + gen;
	content.setAttribute("role", "tabpanel");
	rail.setAttribute("role", "tablist");
	rail.setAttribute("aria-label", "Framey destinations");
	rail.setAttribute("aria-orientation", "horizontal");
	panel.append(header, rail, content);
	core.setPanelLayout = layout => {
		const value = layout === "compact" ? "compact" : "window";
		const changed = panel.dataset.fyLayout !== value;
		panel.dataset.fyLayout = value;
		panel.dataset.fyNavigation =
			value === "window" && (window.FY_RUNTIME || {}).panel_navigation === "launcher" ? "single" : "legacy";
		panel.style.top = value === "compact" ? "auto" : "11px";
		panel.style.bottom = value === "compact" ? "11px" : "auto";
		if (currentTab === "#launcher") core.launcher.draw();
		place();
		if (changed && pageNavigation && typeof pageNavigation.onLayout === "function")
			navigationCallback(() => pageNavigation.onLayout(value));
		else if (changed && refreshLanding && landingIndex[currentTab] !== undefined && content.firstChild)
			refreshLanding(content.firstChild);
		return value;
	};
	/* The Framey window has one width, and grows downwards only when a page needs it, so Back and Close stay where they
	   are. Only an older plugin that does not fit gets the wider window it was built for, and that is remembered. */
	const WIDTH = 560,
		WIDE = 778,
		HEIGHT = 520,
		TALLEST = 698;
	const wide = new Set(),
		tall = new Set();
	let grown = 0,
		drawn = true;
	const ownerOf = t => t && (t.plugin || (core.apiOf(t) ? t.id : ""));
	const place = () => {
		const compact = core.panelLayout() === "compact",
			single = core.singleWindow();
		/* Framey's own window hides this header. A page that could not be drawn needs it: there is always a way out. */
		panel.dataset.fyHome = String(onHome() && drawn);
		/* Framey's own first screens have one line more at the bottom: see fy-home-dev.js. */
		const more = (onHome() && core.homeLine) || 0;
		const height = single ? HEIGHT + more + grown : compact ? 298 : 585,
			width = single ? (wide.has(currentTab) ? WIDE : WIDTH) : compact ? 360 : 520;
		panel.style.maxHeight = "min(" + height + "px,calc(100vh - 22px))";
		if (currentTab === "#launcher") {
			panel.style.height = "72px";
			return;
		}
		panel.style.width = width + "px";
		panel.style.height = height + "px";
		panel.style.left = single ? "max(11px,calc(50% - " + width / 2 + "px))" : "auto";
		panel.style.right = single ? "auto" : "11px";
		panel.style.removeProperty("transform");
	};
	/* Runs when the page on screen changes. A page that would scroll even in the wider window keeps the normal width. */
	const fit = () => {
		if (!isOpen() || !core.singleWindow() || onHome() || currentTab === "#launcher") return;
		const over = content.scrollHeight - content.clientHeight,
			across = content.scrollWidth - content.clientWidth;
		const tooTall = grown + over > TALLEST - HEIGHT && !tall.has(currentTab);
		if (ownerOf(find(currentTab)) && !wide.has(currentTab) && (across > 1 || tooTall)) {
			wide.add(currentTab);
			grown = 0;
			place();
			if (across < 2 && content.scrollHeight - content.clientHeight > TALLEST - HEIGHT) {
				wide.delete(currentTab);
				tall.add(currentTab);
				place();
			}
			return fit();
		}
		if (over < 2 || grown === TALLEST - HEIGHT) return;
		grown = Math.min(TALLEST - HEIGHT, grown + over);
		place();
	};
	/* A page that fills the window keeps its own size when something is added inside it, so additions are watched too. */
	const watchers = [
		typeof ResizeObserver === "function" && new ResizeObserver(fit),
		typeof MutationObserver === "function" && new MutationObserver(fit),
	].filter(Boolean);
	const watch = body =>
		watchers.forEach(x => {
			x.disconnect();
			if (body) x.observe(body, { childList: true, subtree: true });
		});
	core.panelLayout = () => panel.dataset.fyLayout;
	core.setPanelLayout((window.FY_RUNTIME || {}).panel_layout);
	const style = document.createElement("style");
	style.dataset.fy = "core";
	const ONE = '.fy-panel[data-fy-navigation="single"]:not([data-fy-home="true"])',
		CORE = ONE + ':not([data-fy-owner="plugin"])>[role="tabpanel"]';
	style.textContent = `
.fy-r{-webkit-appearance:none;height:12px;border-radius:6px;background:#33334a;flex:1;margin:0 10px}
.fy-r::-webkit-slider-thumb{-webkit-appearance:none;width:40px;height:40px;border-radius:20px;background:#fff}
:where(.fy-panel) :is([role=button],[role=tab]){min-height:48px;min-width:48px;cursor:pointer;box-sizing:border-box}
.fy-panel [role=button]:hover,.fy-panel [role=tab]:hover{filter:brightness(1.15)}
.fy-panel [role=button]:active{transform:scale(.985)}
.fy-panel [role=button]:hover,.fy-panel :focus-visible{outline:3px solid #9b6fe0;outline-offset:-3px}
.fy-panel .fy-turn [aria-disabled="true"]{opacity:.45;cursor:default}
.fy-panel ::selection{background:#41569c;color:#fff}
.fy-panel{scrollbar-color:#33334a transparent;caret-color:#9b6fe0}
.fy-panel [data-fy-route]{white-space:normal;overflow-wrap:anywhere;text-align:left;justify-content:flex-start}
.fy-panel[data-fy-layout="compact"] .fy-page-heading{display:none}
.fy-panel .fy-hd{flex:none;width:64px;height:64px;justify-content:center;border:3px solid transparent;border-radius:22px;background:none;color:#a9a9bd}
.fy-panel .fy-hd:is(:hover,:focus-visible){outline:0;background:linear-gradient(#1d1d2b,#1d1d2b) padding-box,linear-gradient(135deg,#5585ff,#d940b8) border-box}
.fy-panel[data-fy-layout="compact"] .fy-hd{width:48px;height:48px;border-radius:16px}
${ONE}{gap:4px!important}
${ONE}>.fy-panel-header{height:72px;padding-left:14px;gap:0!important}
${ONE}>.fy-panel-header>.fy-hd{width:72px}
${ONE}>.fy-panel-header>.fy-back{margin:0 4px 0 -8px}
${ONE}>.fy-panel-header>.fy-title{font-size:24px!important;font-weight:600!important}
${ONE}>.fy-panel-header>img,${ONE}>.fy-panel-header>.fy-back:not([data-fy-shown="true"]),${ONE}>[role="tablist"],${ONE}>.fy-turn:not([data-fy-shown="true"]){display:none!important}
${ONE}>[role="tabpanel"]{padding:4px 14px 8px!important}
${CORE} :is([role="button"],[role="switch"]){border-radius:14px!important;border:2px solid transparent!important;background:#1d1d2b!important;font-size:16px!important;outline:0!important}
${CORE} :is([role="button"],[role="switch"]):is(:hover,:focus-visible){border-color:#9b6fe0!important}
${CORE} :is([aria-pressed="true"],.fy-p){background:#2b3a6e!important}
${CORE} .fy-c{min-height:48px;padding:0 14px;gap:10px;border-radius:14px;font-size:16px}
${CORE} :is(input:not([type="range"]),select,textarea){box-sizing:border-box;min-width:0;background:#1d1d2b;color:#fff;border:2px solid #33334a;border-radius:12px}
`;
	document.head.append(style);
	const headButton = (label, drawn, run) => {
		const button = framey.button("", "", run),
			svg = icon(drawn);
		button.className = "fy-hd";
		button.style.background = button.style.borderRadius = "";
		button.setAttribute("aria-label", label);
		svg.setAttribute("width", "28");
		button.append(svg);
		return button;
	};
	const goBack = () => {
		if (pageNavigation && typeof pageNavigation.onBack === "function") {
			navigationCallback(() => pageNavigation.onBack());
			return;
		}
		if (hasHome() && core.singleWindow()) {
			show(find("#home"));
			/* This button is not on that screen, so the focus cannot stay on it. */
			if (!content.contains(document.activeElement) && !focusFirst()) focusTab();
			return;
		}
		const from = currentTab;
		landingFocus[section(from)] = from;
		show(find(section(from)));
		const target = [...content.querySelectorAll("[data-fy-route]")].find(node => node.dataset.fyRoute === from);
		if (target) target.focus();
		else focusTab();
	};
	const back = headButton("Back", "back", goBack);
	/* These are made before the chosen language is there, so they get their names when a page is shown. */
	const nameButtons = () => {
		for (const [button, name] of [
			[back, "Back"],
			[close, "Close"],
			[previous, "Previous"],
			[next, "Next"],
		])
			button.setAttribute("aria-label", core.say(name));
		previous.textContent = core.say("Previous");
		next.textContent = core.say("Next");
		footer.setAttribute("aria-label", core.say("Page navigation"));
	};
	/* The window of its own shows Back only when it leads to Framey's first screen; the strip of tiles never shows it. */
	const backShown = () => {
		if (currentTab === "#launcher") return false;
		return core.singleWindow() ? back.dataset.fyShown === "true" : back.style.display !== "none";
	};
	back.classList.add("fy-back");
	title.className = "fy-title";
	const close = headButton("Close", "close", () => go(false));
	header.append(back);
	if (typeof window.FY_ICON_URL === "string" && window.FY_ICON_URL) {
		const icon = document.createElement("img");
		icon.dataset.fy = "";
		icon.alt = "";
		icon.setAttribute("aria-hidden", "true");
		icon.src = window.FY_ICON_URL;
		icon.style.cssText = "width:32px;height:32px;flex:none";
		header.append(icon);
	}
	const more = headButton("More", "more", () => {
		const plugin = homePlugin();
		if (!plugin) return;
		core.homePlugin = plugin;
		show(find("#home"));
	});
	more.style.display = "none";
	header.append(title, more, close);
	const footer = el("display:none;flex:none;align-items:center;gap:8px;order:3");
	footer.className = "fy-turn"; /* Rules find it by this: its name is in the chosen language. */
	footer.setAttribute("role", "navigation");
	footer.setAttribute("aria-label", "Page navigation");
	const pageCount = el(
		"flex:1;min-width:0;text-align:center;font-size:16px;color:#ff7fdc;white-space:nowrap;overflow:hidden",
	);
	pageCount.setAttribute("aria-live", "polite");
	const turnPage = delta => {
		const nav = pageNavigation;
		if (!nav || nav.route !== currentTab || typeof nav.onPage !== "function") return;
		const index = nav.index + delta;
		if (index < 0 || index >= nav.count) return;
		navigationCallback(() => nav.onPage(index));
	};
	const previous = framey.button("Previous", "padding:8px 12px;font-size:17px;flex:none", () => turnPage(-1));
	const next = framey.button("Next", "padding:8px 12px;font-size:17px;flex:none", () => turnPage(1));
	previous.setAttribute("aria-label", "Previous");
	next.setAttribute("aria-label", "Next");
	footer.append(previous, pageCount, next);
	panel.append(footer);
	const hasHome = () => !!(framey.pages && framey.pages.home);
	const homePlugin = () => ownerOf(find(currentTab)) || "";
	const routeHeader = () => {
		const current = find(currentTab);
		title.textContent =
			core.singleWindow() && current
				? label(current)
				: currentTab === section(currentTab)
					? "Framey"
					: current
						? label(current)
						: "Framey";
		back.style.display = currentTab === section(currentTab) ? "none" : "flex";
		if (pageNavigation && pageNavigation.title) title.textContent = String(pageNavigation.title);
		if (pageNavigation && typeof pageNavigation.onBack === "function") back.style.display = "flex";
		/* A page opened from the Framey window always has a way back to it. */
		const leads = hasHome() && core.singleWindow() && !onHome();
		back.dataset.fyShown = String(leads);
		if (leads) back.style.display = "flex";
		more.style.display = leads && homePlugin() ? "flex" : "none";
		more.setAttribute("aria-label", core.say("More for " + title.textContent));
		nameButtons();
		footer.dataset.fyShown = String(currentTab === "#developer");
	};
	core.clearPageNavigation = () => {
		pageNavigation = null;
		footer.style.display = "none";
		content.style.overflow = "auto";
		routeHeader();
	};
	core.setPageNavigation = options => {
		if (
			!options ||
			!Number.isInteger(options.count) ||
			options.count < 1 ||
			!Number.isInteger(options.index) ||
			options.index < 0 ||
			options.index >= options.count
		)
			return false;
		pageNavigation = Object.assign({}, options, { route: currentTab });
		core.move?.pager(previous, next, turnPage);
		footer.style.display = options.count > 1 ? "flex" : "none";
		footer.dataset.fyPage = String(options.index);
		footer.dataset.fyPages = String(options.count);
		content.style.overflow = "hidden";
		previous.setAttribute("aria-disabled", String(options.index === 0));
		next.setAttribute("aria-disabled", String(options.index === options.count - 1));
		pageCount.textContent = core.say(options.index + 1 + " of " + options.count);
		pageCount.setAttribute(
			"aria-label",
			(options.label ? core.say(String(options.label)) + " " : "") + pageCount.textContent,
		);
		routeHeader();
		if (options.title) title.textContent = String(options.title);
		if (typeof options.onBack === "function") back.style.display = "flex";
		return true;
	};
	const launcherPage = {
		id: "#launcher",
		name: "Launcher",
		render() {
			core.launcher.draw(true);
		},
	};
	const page = (id, name, k) => ({
		id,
		name,
		short: name,
		render(box) {
			const m = framey.pages && framey.pages[k];
			if (m && typeof m.render === "function") return m.render(box);
			const missing = el("font-size:22px;font-weight:700;line-height:1.25", core.say(name + " is not available."));
			const recover = k === "store" || k === "decky_store";
			const description = el(
				"font-size:18px;line-height:1.3;color:#c1c5d7",
				core.say("Your plugins are in Plugin tools. Reloading Framey may bring this page back."),
			);
			const button = framey.button(core.say("Open Plugin tools"), "min-height:48px;padding:8px 14px", () =>
				framey.open("#modules"),
			);
			const screens = recover ? [missing, description, button] : [missing];
			const display = index => {
				const count = core.panelLayout() === "compact" ? screens.length : 1;
				const at = Math.min(index, count - 1);
				box.replaceChildren(...(count === 1 ? screens : [screens[at]]));
				core.setPageNavigation({ index: at, count, onPage: display, onLayout: () => display(at) });
			};
			display(0);
		},
		leave() {
			const m = framey.pages && framey.pages[k];
			if (m && typeof m.leave === "function") return m.leave();
		},
		dispose() {
			const m = framey.pages && framey.pages[k];
			if (!m || gonePages.has(m)) return;
			gonePages.add(m);
			if (typeof m.dispose === "function") return m.dispose();
		},
	});
	const store = page("#discover", "Store", "store");
	const deckyStore = page("#decky-store", "Decky Store", "decky_store");
	const dev = {
		id: "#developer",
		name: "Developer",
		short: "Dev",
		render(box) {
			framey.dev.render(box);
		},
	};
	const key = t => t.id || t.short;
	/* The name that the person gave this plugin, or "". */
	core.ownName = id => String((pageState.names || {})[id] || "");
	/* Its name for a question about trust, when that is more than the maker's name alone, or "". The service decides. */
	core.trustedName = id => String((pageState.trusted || {})[id] || "");
	const label = t => {
		const own = !t.plugin && ownerOf(t) && core.ownName(t.id);
		if (own) return own;
		const name = String(t.name || t.short || t.id || "").trim() || "?";
		return ownerOf(t) ? name : core.say(name);
	};
	const section = id =>
		id === "#browse" || id === "#discover" || id === "#decky-store"
			? "#browse"
			: id === "#settings" || id === "#developer"
				? "#settings"
				: "#plugins";
	const routeButton = (t, text) => {
		const button = framey.button(
			text ? core.say(text) : label(t),
			"min-height:52px;padding:12px 14px;font-size:19px;line-height:1.35;background:#222234;justify-content:flex-start;text-align:left",
			() => {
				landingFocus[section(key(t))] = key(t);
				show(t);
			},
		);
		const textLabel = button.textContent;
		button.setAttribute("aria-label", textLabel);
		button.title = textLabel;
		button.dataset.fyRoute = key(t);
		return button;
	};
	const destinations = [
		{
			id: "#plugins",
			name: "Plugins",
			render(box) {
				renderPlugins(box);
			},
		},
		{
			id: "#browse",
			name: "Browse",
			render(box) {
				renderLanding(box, "#browse");
			},
		},
		page("#settings", "Settings", "settings"),
	];
	const landingItems = route =>
		route === "#browse"
			? [
					{ page: store, text: "Framey Store" },
					{ page: deckyStore, text: "Decky catalog" },
				]
			: [
					...shown()
						.filter(t => core.apiOf(t) || t.plugin)
						.map(page => ({ page })),
					{ page: find("#modules"), text: "Plugin tools" },
				];
	const renderLanding = (box, route = currentTab, target = "") => {
		const hadFocus = box.contains(document.activeElement);
		const focused =
			target === false
				? ""
				: target || (box.contains(document.activeElement) && document.activeElement.dataset.fyRoute);
		const items = landingItems(route);
		const size = core.panelLayout() === "compact" ? 1 : 3;
		const count = Math.max(1, Math.ceil(items.length / size));
		if (focused) {
			const position = items.findIndex(item => key(item.page) === focused);
			if (position >= 0) landingIndex[route] = Math.floor(position / size);
		}
		const index = Math.max(0, Math.min(count - 1, landingIndex[route] || 0));
		landingIndex[route] = index;
		box.replaceChildren();
		const heading = el(
			"font-size:24px;font-weight:700;margin:4px 0 14px",
			core.say(route === "#plugins" ? "Plugins" : "Browse"),
		);
		heading.className = "fy-page-heading";
		box.append(heading);
		const list = el("display:flex;flex-direction:column;gap:8px");
		items.slice(index * size, index * size + size).forEach(item => {
			const button = routeButton(item.page, item.text);
			button.style.fontSize = "18px";
			button.style.lineHeight = "1.25";
			button.style.padding = "10px 14px";
			if (item.page.plugin) {
				button.style.marginLeft = "16px";
				button.style.background = "#191925";
			}
			const text = el(
				"display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden",
				button.textContent,
			);
			button.replaceChildren(text);
			list.append(button);
		});
		box.append(list);
		core.setPageNavigation({
			index,
			count,
			onPage(value) {
				landingIndex[route] = value;
				renderLanding(box, route, false);
			},
			onLayout() {
				renderLanding(
					box,
					route,
					(content.contains(document.activeElement) && document.activeElement.dataset.fyRoute) ||
						(box.querySelector("[data-fy-route]") && box.querySelector("[data-fy-route]").dataset.fyRoute) ||
						landingFocus[route],
				);
			},
		});
		if (focused && hadFocus) {
			const node = [...box.querySelectorAll("[data-fy-route]")].find(item => item.dataset.fyRoute === focused);
			if (node) node.focus({ preventScroll: true });
			else focusTab();
		}
	};
	const renderPlugins = box => renderLanding(box, "#plugins", landingFocus["#plugins"]);
	refreshLanding = box => renderLanding(box, currentTab);
	const isOpen = () => panel.style.display !== "none";
	const all = () => {
		const o = pageState.order || [];
		const rank = p => {
			const i = o.indexOf(p.id);
			return i < 0 ? o.length : i;
		};
		const pg = framey.panelPages ? framey.panelPages() : [];
		return [
			...framey.plugins
				.filter(p => !p.dead)
				.sort((a, b) => rank(a) - rank(b))
				.flatMap(p => [p, ...pg.filter(g => g.plugin === p.id)]),
			page("#modules", "Plugin tools", "modules"),
			store,
			deckyStore,
			...destinations,
			...(core.windowPages || []),
			...(hasHome() && core.singleWindow() ? [page("#home", "Framey", "home")] : []),
			...(core.launcher ? [launcherPage] : []),
			...(framey.dev ? [dev] : []),
		];
	};
	const find = id => all().find(t => key(t) === id);
	const shown = () => all().filter(t => !(pageState.hidden || []).includes(t.plugin || t.id));
	const tabs = () => [...rail.children];
	const stop = t => tabs().forEach(x => (x.tabIndex = x === t ? 0 : -1));
	const reveal = t => {
		if (t && typeof t.scrollIntoView === "function")
			safe(() => t.scrollIntoView({ block: "nearest", inline: "nearest", behavior: "auto" }), "core.panel_failed");
	};
	const focusTab = () => {
		if (currentTab === "#launcher") {
			core.launcher.focus();
			return;
		}
		if (core.singleWindow()) {
			if (!focusFirst()) close.focus({ preventScroll: true });
			return;
		}
		const t = tabs().find(x => x.getAttribute("aria-selected") === "true") || tabs()[0];
		if (t) {
			stop(t);
			t.focus({ preventScroll: true });
			reveal(t);
		}
	};
	const focusFirst = () => {
		const c = content.querySelector('[tabindex="0"],input,textarea,select,button');
		if (!c) return false;
		c.focus();
		return true;
	};
	const paint = () => {
		if (currentTab === "#launcher") {
			core.launcher.draw();
			return;
		}
		const had = rail.contains(document.activeElement);
		as("", drawFrame);
		if (had) focusTab();
	};
	const drawFrame = () => {
		rail.replaceChildren();
		content.removeAttribute("aria-labelledby");
		destinations.forEach(t => {
			const on = key(t) === section(currentTab);
			const b = tile(
				"height:48px;flex:1;min-width:0;justify-content:center;text-align:center;font-weight:700;font-size:18px;padding:8px 4px;background:" +
					(on ? "#3658a8" : "#222234"),
				label(t),
				ev => __trusted(ev) && show(t),
				"tab",
			);
			b.id = "fy-tab-" + gen + "-" + rail.childElementCount;
			b.setAttribute("aria-controls", content.id);
			b.setAttribute("aria-selected", String(on));
			if (on && !core.singleWindow()) content.setAttribute("aria-labelledby", b.id);
			b.tabIndex = on ? 0 : -1;
			rail.append(b);
		});
		routeHeader();
		if (landingIndex[currentTab] !== undefined && content.firstChild) refreshLanding(content.firstChild);
	};
	rail.addEventListener("keydown", ev => {
		const a = tabs();
		const i = a.indexOf(ev.target);
		if (i < 0) return;
		if (ev.key === "ArrowDown") {
			ev.preventDefault();
			focusFirst();
			return;
		}
		if (!["ArrowRight", "ArrowLeft", "ArrowUp", "Home", "End"].includes(ev.key)) return;
		const j =
			ev.key === "ArrowRight"
				? i + 1
				: ev.key === "ArrowLeft" || ev.key === "ArrowUp"
					? i - 1
					: ev.key === "Home"
						? 0
						: a.length - 1;
		ev.preventDefault();
		const t = a[Math.max(0, Math.min(a.length - 1, j))];
		stop(t);
		t.focus({ preventScroll: true });
		reveal(t);
	});
	/* One step back, and from the first screen out of the window. */
	const oneBack = () => (backShown() ? goBack() : go(false));
	panel.addEventListener("keydown", ev => {
		if (ev.defaultPrevented) return;
		const pressed = core.tools.keyOf(ev);
		if (pressed === "Escape") {
			ev.preventDefault();
			if (__trusted(ev)) oneBack();
		} else if (
			/* Beside the tabs, right leads back to them when nothing else is there. */
			pressed === "ArrowRight" &&
			!core.singleWindow() &&
			content.contains(ev.target) &&
			!/^(INPUT|TEXTAREA|SELECT)$/.test(ev.target.tagName) &&
			!core.move?.key(ev)
		) {
			ev.preventDefault();
			focusTab();
		}
	});
	/* Above a plugin's own page: its switch "Administrator rights", see fy-home-rights.js. */
	let strip = null;
	const unwell = new Set(); // plugins whose page did not load when it was last opened
	const show = t => {
		if (currentTab !== key(t)) {
			closeReport();
			core.post("window_page", key(t)); // If Steam's pages go, Framey opens on this one again.
		}
		const inside = content.contains(document.activeElement);
		const old = currentTab !== key(t) && find(currentTab);
		if (old && old.leave) cleanup(old.leave);
		if (core.launcher) core.launcher.cancel();
		if (currentTab !== key(t)) grown = 0;
		currentTab = key(t);
		drawn = true;
		panel.dataset.fyLauncher = String(currentTab === "#launcher");
		const owner = ownerOf(t);
		panel.dataset.fyOwner = owner ? "plugin" : "core";
		place();
		core.clearPageNavigation();
		content.setAttribute("aria-label", label(t));
		sessionValue("fyTab", currentTab);
		content.replaceChildren();
		paint();
		const body = el("");
		content.append(body);
		if (strip) {
			strip.stop();
			strip.box.remove();
		}
		strip = owner && core.rightsStrip ? core.rightsStrip(owner, fit) : null;
		if (strip) content.before(strip.box);
		watch(body);
		const source = owner || "_core",
			generation = stamp(source);
		const failed = () => {
			if (!body.isConnected || body.parentNode !== content || currentTab !== key(t) || generation !== stamp(source))
				return;
			core.diagnostic("core.callback_failed");
			drawn = false;
			place();
			core.clearPageNavigation();
			title.textContent = owner ? label(t) : "Framey";
			const reload = framey.button(core.say("Reload"), "min-height:64px;padding:0 24px;margin-top:20px", () =>
				core.call(owner ? "reload_one" : "reload", owner || undefined).then(reply => {
					if (reply && reply.error) framey.toast(core.say(reply.error), 4000);
				}),
			);
			reload.style.display = "inline-flex";
			body.replaceChildren(el("font-size:22px;line-height:1.35", core.say("This page did not load.")), reload);
			if (!owner) return;
			unwell.add(owner);
			core.post("fail", { id: owner, what: "render", msg: "render failed" });
		};
		/* It is tried anew, so the card need not say "Stopped working" any more. If it fails again, that is said again. */
		if (unwell.delete(owner)) core.post("fail", { id: owner, what: "render", msg: "" });
		try {
			const result = as(owner, () => t.render(body, core.apiOf(t)));
			if (result && typeof result.then === "function") PromiseConstructor.resolve(result).catch(failed);
		} catch (error) {
			failed();
		}
		fit();
		if (core.shownChanged) core.shownChanged();
		if (inside && !focusFirst()) focusTab();
		told();
	};
	/* Notes that somebody has to read, by what they are about: "removed-clock|". The service says each of them again to
	   every new window, until one answers note_read: after a person's own press, or when its time ran out before their eyes. */
	const unread = new Map();
	const inSight = () => isOpen() && currentTab !== "#launcher" && document.visibilityState === "visible";
	const showNotes = () => {
		if (core.ended() || !inSight()) return;
		[...unread].forEach(([about, it]) => {
			if (it.shown) return;
			const onclose = (reason, byHand) => {
				if (unread.get(about) !== it) return;
				const late = reason === "timeout";
				if (late && !inSight()) it.shown = null;
				else if (late || byHand) {
					unread.delete(about);
					if (!unread.size) document.removeEventListener("visibilitychange", showNotes);
					core.post("note_read", it.notice.note);
				}
			};
			it.shown = framey.notify({ ...it.notice, onclose });
		});
	};
	core.keepNote = notice => {
		const about = notice.note.split("|")[0],
			old = unread.get(about);
		if (old && old.notice.note === notice.note) return;
		unread.set(about, { notice, shown: null });
		if (old && old.shown) old.shown.dismiss();
		document.addEventListener("visibilitychange", showNotes); // Only while a note waits; twice is once.
		showNotes();
	};
	/* What a person should hear as soon as a full page is on screen. */
	const told = () => {
		if (!isOpen() || currentTab === "#launcher") return;
		showNotes();
		nameLost();
		if (core.homeKit) core.homeKit.tellLate();
	};
	const note = () => core.post("panel", isOpen() || !!(core.fullPage && core.fullPage()));
	/* Closing only hides the window. Framey's own pages are taken down, so they hold no memory and do no work until they
	   are opened again. A plugin's page stays, because it may have work to finish; api.onShown tells it. */
	const rest = () => {
		watch(null);
		const t = find(currentTab);
		if (!t || ownerOf(t)) return;
		if (t.leave) cleanup(t.leave);
		core.clearPageNavigation();
		content.replaceChildren();
	};
	/* Said once, by the first full page: over the strip of tiles it would cover them. */
	let named = false;
	const nameLost = () => {
		const files = core.lostFiles();
		if (named || !files.length) return;
		named = true;
		const more = files.length > 4 ? " and " + (files.length - 3) + " more" : "";
		const names = files.slice(0, more ? 3 : 4).join(", ");
		framey.toast(core.say("Part of Framey did not load: " + names + more + ". Reload or update Framey."), 8000);
	};
	const go = (on, id) => {
		if (core.ended()) return;
		if (on && !core.launcher && (id === "#launcher" || (!id && core.panelLayout() === "compact"))) {
			/* Without the strip of tiles, go straight to the window. */
			core.call("panel_launch", { route: framey.pages && framey.pages.home ? "#home" : "#settings" }).then(reply => {
				if (reply && reply.error) framey.toast(core.say("Could not open Framey. Try again."), 4000);
			});
			return;
		}
		if (!on) {
			closeReport();
			rest();
			if (core.launcher) core.launcher.cancel();
		}
		const was = isOpen();
		if (on && !was) returnTo = document.activeElement;
		panel.style.display = on ? "flex" : "none";
		if (on) {
			const visible = shown();
			const remembered = sessionValue("fyTab");
			const requested = id || (core.panelLayout() === "compact" ? "#launcher" : "");
			show(
				(requested && (find(requested) || find(requested.split(":")[0]))) ||
					visible.find(t => key(t) === remembered) ||
					(remembered ? visible[0] : find("#plugins")),
			);
		}
		if (on === was) return;
		sessionValue("fyOpen", on ? "1" : "");
		if (on) {
			focusTab();
			core.call("state_get");
		} else if (returnTo) {
			const o = returnTo;
			returnTo = null;
			safe(() => o.focus(), "core.panel_failed");
		}
		note();
		if (framey._panel) framey._panel(on);
	};
	framey.redraw = only => {
		if (core.ended() || !isOpen()) return;
		const t = find(currentTab);
		if (!t) show(shown()[0]);
		else if (only ? only === currentTab : core.apiOf(t)) show(t);
		else paint();
	};
	core.openLauncher = () => go(true, "#launcher");
	core.closePanel = () => {
		if (core.forgetPanel) core.forgetPanel();
		go(false);
	};
	framey.toggle = () => go(!isOpen());
	framey.open = id => go(true, id);
	framey.restore = () => {
		if (core.ended()) return;
		if (sessionValue("fyOpen")) go(true, sessionValue("fyRes") ? "#modules" : undefined);
		else note();
		const m = sessionValue("fyMsg");
		if (m) {
			framey.toast(m);
			sessionValue("fyMsg", "");
		}
	};
	core.tab = () => currentTab;
	core.onEnd(() => {
		closeReport();
		watch(null);
		document.removeEventListener("visibilitychange", showNotes);
		all()
			.filter(t => !t.plugin && !core.apiOf(t))
			.forEach(t => {
				if (t.dispose) cleanup(t.dispose);
			});
	});
	core.shell = Object.freeze({
		panel,
		route: core.tab,
		isOpen,
		hasHome,
		shown,
		key,
		label,
		owner: homePlugin,
		back: oneBack,
	});
	document.body.append(panel);
})();
