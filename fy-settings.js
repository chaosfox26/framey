/* The Settings pages: what each group holds, and the two ways to lay it out. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.kit || privateApi.settingsReady) return;
	privateApi.settingsReady = true;
	const { T, call, tx, col, row, say, warn, obj, make, ui, GREY, BAD, WARN, TITLE } = privateApi.kit;
	const shownName = name =>
		name === "Maintenance" ? T("s.g_maintenance") : name === "Worker" ? T("s.g_worker") : name;
	let stopPanelUpdates = null;
	const leaveSettings = () => {
		const stop = stopPanelUpdates;
		stopPanelUpdates = null;
		if (stop) stop();
	};

	const settings = {
		render(box, requestedCategory) {
			leaveSettings();
			const k = make(box);
			const { btn, sw } = k;
			const inPanel = !!box.closest(".fy-panel"),
				oneWindow = inPanel && typeof privateApi.singleWindow === "function" && privateApi.singleWindow();
			const windowLayout =
				oneWindow && typeof privateApi.windowKit === "function" && typeof privateApi.settingsWindow === "function";
			/* This window has no bar to turn pages, so without its look a group is one long page that scrolls. */
			const plain = oneWindow && !windowLayout;
			let settingsCategory = oneWindow
					? typeof requestedCategory === "string"
						? requestedCategory
						: "Preferences"
					: requestedCategory === "Decky"
						? "Decky"
						: "",
				settingsPage = 0,
				categoryPage = 0,
				supportPage = 0,
				settingsHomeVisible = false,
				settingsScreenSerial = 0;
			const categoryNames = ["Updates", "Preferences", "Decky", "Maintenance", "Worker", "Support"];
			k.bounded = inPanel && !plain;
			const look = windowLayout ? privateApi.windowKit(k, box) : null;
			const show = k.show;
			const showScreen = (...nodes) => {
				settingsHomeVisible = true;
				settingsScreenSerial++;
				return (k.rawShow || show)(...nodes);
			};
			k.show = (...nodes) => {
				settingsHomeVisible = false;
				settingsScreenSerial++;
				if (typeof privateApi.clearPageNavigation === "function") privateApi.clearPageNavigation();
				return show(...nodes);
			};
			if (typeof k.pages === "function") {
				const pages = k.pages;
				k.pages = (...args) => {
					settingsHomeVisible = false;
					settingsScreenSerial++;
					return pages(...args);
				};
			}
			const textScreens = (text, color = "#fff") => {
				let rest = String(text || "");
				if (plain) return rest ? [() => [col(color, rest)]] : [];
				const pages = [];
				while (rest) {
					let end = Math.min(72, rest.length);
					if (end < rest.length) end = rest.lastIndexOf(" ", end) > 24 ? rest.lastIndexOf(" ", end) : end;
					const part = rest.slice(0, end);
					pages.push(() => [tx("font-size:18px;line-height:1.35;overflow-wrap:anywhere;color:" + color, part)]);
					rest = rest.slice(end).trimStart();
				}
				return pages;
			};
			const setNavigation = (count, title, onPage, onBack) => {
				if (!oneWindow && typeof privateApi.setPageNavigation === "function")
					privateApi.setPageNavigation({ index: settingsPage, count, title, onPage, onBack, onLayout: () => home() });
			};
			let st = { prefs: {} },
				auto = {},
				mp = {},
				ss = null,
				panelClosed = false;
			const saving = new Set();
			const supportContext = { error: "", code: "settings_support" };
			const supportError = (error, code) => {
				supportContext.error = String(error || T("c.noanswer")).slice(0, 300);
				supportContext.code = code;
				return { ...supportContext };
			};
			k.names = id => (id === "_loader" ? T("s.framey") : "");
			const draw = () => {
				k.show(tx(TITLE, T("s.title")), col(GREY, T("c.loading")));
				return Promise.all([
					call("loader"),
					call("state_get"),
					call("autocheck_status"),
					call("maint_prefs"),
					call("status"),
				]).then(
					k.guard(([l, s, a, m, x]) => {
						if (l.error || s.error || !s.prefs || typeof s.prefs !== "object" || Array.isArray(s.prefs))
							return k.bad(new Error(l.error || s.error || T("c.noanswer")));
						page.data.loader = l;
						st = s;
						auto = a;
						mp = m;
						ss = obj(x).settings_state;
						home();
					}),
					k.guard(e => k.bad(e)),
				);
			};
			const back = () => draw();
			k.back = back;
			/* What the Updates, Decky and Panel status parts may use. */
			const page = {
				k,
				back,
				plain,
				window: look && {
					...look,
					show(...args) {
						settingsHomeVisible = true;
						settingsScreenSerial++;
						look.show(...args);
					},
				},
				data: { loader: {} },
				alive: () => !panelClosed && k.alive(),
				showing: name => settingsCategory === name,
				screen: () => settingsScreenSerial,
				onHome: () => settingsHomeVisible,
				home: () => home(),
				focusBack() {
					const button = box.closest(".fy-panel")?.querySelector(".fy-back");
					if (button && button.isConnected && button.style.display !== "none") button.focus();
				},
				support() {
					settingsCategory = "Support";
					settingsPage = supportPage;
					home();
				},
				turn(count) {
					settingsPage = Math.min(settingsPage, count - 1);
					return settingsPage;
				},
				turnTo(index) {
					settingsPage = index;
				},
				setNavigation,
				textScreens,
				supportError,
			};
			const part = name => (typeof privateApi[name] === "function" ? privateApi[name](page) : null);
			const updates = part("frameyUpdates"),
				deckyBox = part("deckySettings") || (() => [col(GREY, T("c.unavailable"))]),
				panel = part("panelStatus");
			k.bad = e => {
				const context = supportError((e && e.message) || e, "settings_error");
				k.show(
					tx(TITLE, T("s.title")),
					col(BAD, T("c.failed", { msg: context.error.slice(0, 200) })),
					row(btn(T("c.retry"), draw), k.reportButton(context)),
				);
			};
			/* shows: what the control has to say for a saved value, where that is not the value itself. */
			const write = (method, key, value, el, previous, apply, after, shows = v => v) => {
				if (saving.has(key)) {
					if (el) el.value = shows(previous);
					return;
				}
				saving.add(key);
				if (el) {
					el.disabled = true;
					el.setAttribute("aria-busy", "true");
				}
				const done = r => {
					if (panelClosed || !k.alive()) return;
					const values = method === "prefs_set" ? r.prefs : r;
					const saved = values && values[key];
					if (el) {
						el.disabled = false;
						el.removeAttribute("aria-busy");
					}
					if (r.error || typeof saved !== typeof value) {
						if (el) el.value = shows(previous);
						supportError(r.error, "settings_save_failed");
						warn(r.error || T("c.noanswer"));
						return;
					}
					apply(saved);
					if (el) el.value = shows(saved);
					if (after) after();
				};
				return call(method, { [key]: value }).then(
					r => {
						saving.delete(key);
						done(r);
					},
					e => {
						saving.delete(key);
						done({ error: String((e && e.message) || T("c.noanswer")) });
					},
				);
			};
			const savePref = (key, value, el, after, shows) =>
				write(
					"prefs_set",
					key,
					value,
					el,
					obj(st.prefs)[key],
					saved => {
						st = { ...st, prefs: { ...obj(st.prefs), [key]: saved } };
					},
					after,
					shows,
				);
			const pref = (label, key, value, after) => sw(label, value, (v, el) => savePref(key, v, el, after));
			const lazyDev = () => {
				k.hold(true);
				framey.lazy("dev").then(
					k.guard(() => {
						k.hold(false);
						if (framey.dev && framey.open) framey.open("#developer");
						else warn("Restart Framey to open Developer tools.");
					}),
					k.guard(e => {
						k.hold(false);
						warn(e.message);
					}),
				);
			};
			const maintPref = key => (v, el) =>
				write("maint_prefs", key, v, el, mp[key], saved => {
					mp = { ...mp, [key]: saved };
				});
			const maintBox = () => {
				if (mp.error || typeof mp["maint.window_days"] !== "number") return [col(GREY, T("mt.unavailable"), 16)];
				const window = ui().slider({
					label: T("mt.window_label"),
					min: 30,
					max: 1825,
					step: 5,
					value: mp["maint.window_days"],
					format: v => T("mt.days", { count: v }),
					onchange: v => maintPref("maint.window_days")(v, window),
				});
				return [
					sw(T("mt.bg"), mp["maint.enabled_background"] === true, maintPref("maint.enabled_background")),
					col(GREY, T("mt.bg_text"), 16),
					window,
				];
			};
			const workerBox = () => {
				const value = obj(st.prefs).workers_max;
				if (!Number.isInteger(value) || value < 1 || value > 3) return [];
				/* 3 is the word for "as many as fit", from the time when three was the most. */
				const alone = v => v === 1;
				const one = sw(T("s.workers"), alone(value), (v, el) => savePref("workers_max", v ? 1 : 3, el, null, alone));
				return [one, col(GREY, T("s.workers_text"), 16)];
			};
			const categoryHome = () => {
				settingsCategory = "";
				settingsPage = categoryPage;
				home();
			};
			const repairSettings = () =>
				k.ask(
					T("sd.repair_title"),
					T("sd.repair_text"),
					[
						[
							T("sd.repair_ok"),
							() =>
								call("settings_repair").then(
									k.guard(reply => {
										if (reply.ok) say(T("sd.repaired"));
										else warn(reply.error || T("c.noanswer"));
										back();
									}),
								),
							{ primary: true },
						],
					],
					back,
				);
			/* What the automatic check is doing, in one sentence. */
			const autoStatus = () => {
				const failed =
					!!auto.error ||
					typeof auto.enabled !== "boolean" ||
					(auto.enabled &&
						(!Number.isFinite(auto.last) || auto.last < 0 || !Number.isFinite(new Date(auto.last * 1000).getTime())));
				const text = failed
					? T("c.unavailable") + (auto.error ? ". " + T("c.failed", { msg: String(auto.error).slice(0, 200) }) : "")
					: !auto.enabled
						? T("s.auto_off")
						: auto.last
							? T("s.auto_last", { d: new Date(auto.last * 1000).toLocaleString() })
							: T("s.auto_never");
				return { failed, text };
			};
			const openPanelStatus = () => {
				supportPage = settingsPage;
				settingsCategory = "Panel status";
				settingsPage = 0;
				home();
			};
			const reloadPlugins = () => {
				k.hold(true);
				const failed = error => {
					k.hold(false);
					supportError(error, "module_reload_failed");
					warn(error);
				};
				return call("reload").then(
					k.guard(r => {
						if (r.error) return failed(r.error);
						k.hold(false);
						say(T("s.reloaded"));
					}, k.lateError),
					k.guard(error => failed(error.message), k.lateError),
				);
			};
			const groups =
				look &&
				privateApi.settingsWindow(page, {
					updates,
					pref,
					decky: deckyBox,
					upkeep: maintBox,
					memory: () => {
						const parts = workerBox();
						return parts.length ? parts : [col(GREY, T("s.memory_none"))];
					},
					/* Advanced in the Framey window has the way in. Without that page, this one is the only one left. */
					developer: privateApi.shell.hasHome() ? null : lazyDev,
					openPanel: openPanelStatus,
					reload: reloadPlugins,
					repair: repairSettings,
				});
			const windowHome = () => {
				if (settingsCategory === "Panel status" && panel) return panel.show();
				const prefs = obj(st.prefs);
				groups(settingsCategory, {
					prefs,
					state: st,
					loader: page.data.loader,
					auto: autoStatus(),
					developer: obj(prefs.dev).enabled === true,
					damage: ss,
					support: supportContext,
				});
			};
			const home = () => {
				if (windowLayout) return windowHome();
				const p = obj(st.prefs);
				const dev = p.dev && p.dev.enabled === true;
				const names = dev ? categoryNames.concat("Developer") : categoryNames;
				if (!settingsCategory) {
					settingsPage = Math.min(settingsPage, names.length - 1);
					categoryPage = settingsPage;
					const categories = tx("");
					categories.setAttribute("role", "group");
					categories.setAttribute("aria-label", "Settings categories");
					categories.append(
						btn(shownName(names[settingsPage]), () => {
							settingsCategory = names[settingsPage];
							settingsPage = 0;
							home();
						}),
					);
					showScreen(categories);
					setNavigation(names.length, T("s.title"), page => {
						settingsPage = page;
						home();
					});
				} else if (settingsCategory === "Panel status" && panel) {
					if (panel.section.parentNode !== box) showScreen(panel.section);
					panel.show();
				} else {
					let pages;
					if (settingsCategory === "Updates" && !updates) pages = textScreens(T("c.unavailable"));
					else if (settingsCategory === "Updates") {
						const now = updates.view();
						pages = [
							() => [
								row(
									btn(T("s.check"), () => updates.check(null), { primary: true }),
									btn(T("s.update"), updates.updateAsk, { primary: now.ready }),
								),
							],
							...textScreens(now.status, now.failed ? BAD : "#fff"),
							...textScreens(now.installed),
							...textScreens(now.offered),
							...(now.candidate && now.candidate.prerelease
								? textScreens(now.candidate.label || T("s.prerelease"), WARN)
								: []),
							...textScreens(
								T("s.ch_ro", {
									channel: p.test_versions === true || p.channel === "prerelease" ? "prerelease" : "stable",
								}),
							),
							() => [
								row(
									btn(
										T("s.notes"),
										() => k.notes("_loader", now.candidate.tag, T("s.notes_title", { tag: now.candidate.tag }), home),
										{ disabled: !now.candidate },
									),
									btn(T("s.history"), updates.history),
								),
							],
						];
						if (now.failed) pages.push(() => [row(k.reportButton(supportContext))]);
						const older = updates.older();
						if (older)
							pages.push(...textScreens(older.said), () => [
								row(page.data.loader.kept && btn(T("s.done"), updates.removeKept), btn(older.name, older.goBack)),
							]);
					} else if (settingsCategory === "Decky") {
						pages = deckyBox().map(node => () => [node]);
					} else if (settingsCategory === "Preferences") {
						const now = autoStatus();
						if (now.failed && !supportContext.error)
							supportError(auto.error || T("c.unavailable"), "autocheck_status_unavailable");
						pages = [
							() => [pref(T("s.auto"), "autocheck", p.autocheck === true, draw)],
							...textScreens(now.text),
							() => [pref(T("s.notify_loader"), "notify_loader", p.notify_loader === true)],
							() => [pref(T("s.notify_plugins"), "notify_plugins", p.notify_plugins === true)],
							...textScreens(T("s.lang")),
							...textScreens(T("s.safe_ro", { state: T(st.safe === true ? "s.on" : "s.off") })),
							...textScreens(T("s.safe_text")),
							...textScreens(T("s.dev_ro", { state: T(dev ? "s.on" : "s.off") })),
						];
					} else if (settingsCategory === "Maintenance") {
						const parts = maintBox();
						pages =
							mp.error || typeof mp["maint.window_days"] !== "number"
								? textScreens(T("mt.unavailable"))
								: [() => [parts[0]], ...textScreens(T("mt.bg_text")), () => [parts[2]]];
					} else if (settingsCategory === "Worker") {
						const parts = workerBox();
						pages = parts.length
							? [() => [parts[0]], ...textScreens(T("s.workers_text"))]
							: textScreens(T("s.memory_none"));
					} else if (settingsCategory === "Developer") {
						pages = [() => [row(btn(T("s.dev_open"), lazyDev))]];
					} else {
						pages = [
							() => [row(k.reportButton(supportContext))],
							() => [row(btn("Panel status", openPanelStatus))],
							...textScreens(T("s.trust")),
							() => [row(btn(T("s.reload"), reloadPlugins))],
						];
						if (ss === "corrupt")
							pages.unshift(...textScreens(T("sd.corrupt"), BAD), () => [
								row(btn(T("sd.repair"), repairSettings, { primary: true })),
							]);
						if (ss === "unreadable") pages.unshift(...textScreens(T("sd.unreadable"), BAD));
					}
					if (plain) return showScreen(col(WARN, T("c.plain")), ...pages.flatMap(part => part()));
					settingsPage = Math.min(settingsPage, pages.length - 1);
					showScreen(...pages[settingsPage]());
					setNavigation(
						pages.length,
						shownName(settingsCategory),
						page => {
							settingsPage = page;
							home();
						},
						categoryHome,
					);
				}
			};
			stopPanelUpdates = () => {
				panelClosed = true;
				if (typeof privateApi.clearPageNavigation === "function") privateApi.clearPageNavigation();
				if (panel) panel.stop();
			};
			draw();
		},
	};
	privateApi.windowPages = (privateApi.windowPages || []).concat(
		["Preferences", "Updates", "Decky", "Maintenance", "Worker", "Support"].map(name =>
			Object.freeze({
				id: "#settings:" + name.toLowerCase(),
				name: shownName(name),
				short: shownName(name),
				render: box => settings.render(box, name),
				leave: leaveSettings,
			}),
		),
	);
	Object.defineProperty(framey.pages, "settings", {
		value: Object.freeze({ render: settings.render, leave: leaveSettings, dispose: leaveSettings }),
		enumerable: true,
	});
	Object.freeze(framey.pages);
})();
