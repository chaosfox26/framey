/* The Plugin tools page: every installed plugin, its state, and the tools for it. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.kit || !privateApi.pluginActions || framey.pages.modules) return;
	const { T, call, tx, put, col, row, say, obj, clip, version, make, dmg, reportContext, GREY, GOOD, BAD, UP, WARN } =
		privateApi.kit;
	const { TITLE, DANGER } = privateApi.kit;
	const saved = privateApi.results;
	let live = null;
	privateApi.listen("maint", ev => {
		if (live && live.maint) live.maint(obj(ev).ids);
	});
	privateApi.listen("switched", () => {
		if (live) live.again();
	});
	privateApi.listen("update_result", (ev, info) => {
		const v = saved.fromReply(obj(ev));
		/* When all went well, Framey's own window says so itself, also when it is built anew and comes back to the plugin's */
		/* card. The reason of a failure would be lost with the screen that shows it. */
		if (!v.good || !info.open || info.tab !== "#home") saved.keep(v);
		const seen = live && live.box.isConnected && (!info.open || info.tab === "#modules") && live.idle();
		if (seen) live.show(v);
		if (!seen || !framey.panelOpen) framey.toast(v.text, 4000);
	});

	const COMPAT = new Map([
		["ok", ["m.cp_ok", GOOD]],
		["newer", ["m.cp_newer", WARN]],
		["older", ["m.cp_older", WARN]],
		["platform", ["m.cp_platform", WARN]],
		["api", ["m.cp_api", WARN]],
	]);
	const compat = cm => {
		const e = COMPAT.get(obj(cm).badge);
		return col(e ? e[1] : GREY, e ? T(e[0]) + (cm.msg ? ": " + cm.msg : "") : T("m.cp_unknown"), 17);
	};
	const verdict = (s, none) =>
		!s
			? none
				? [none + "\n" + T("m.nosource_hint"), GREY]
				: ["", GREY]
			: s.state === "current"
				? [T("m.current"), GOOD]
				: s.state === "update"
					? [T("m.update_avail", { v: s.latest }) + (s.known === false ? " " + T("m.commit_unknown_short") : ""), UP]
					: s.state === "none"
						? [s.msg + "\n" + T("m.nosource_hint"), GREY]
						: [T("m.check_failed", { msg: s.msg }), BAD];

	const modules = {
		render(box) {
			const k = make(box);
			const inPanel = !!box.closest(".fy-panel"),
				oneWindow = inPanel && !!privateApi.singleWindow && privateApi.singleWindow();
			const windowUI = oneWindow && privateApi.windowKit ? privateApi.windowKit(k, box) : null;
			/* This window has no bar to turn pages, so without its look the page is one long list that scrolls. */
			const plain = oneWindow && !windowUI;
			k.bounded = inPanel && !plain;
			const { btn, sw } = k;
			let selection = "";
			/* What the page knows. The action and upkeep modules read it and write back only their own part. */
			const page = {
				k,
				window: windowUI,
				data: { list: [], store: [], st: {}, mp: {}, maint: {} },
				checked: {},
				more: "",
				line: null,
				last: null,
				home: () => home(),
				draw: () => draw(),
				back: () => draw(),
				failed: error => fall(error),
				/* Called before a change to a plugin. The service may then build the whole window anew. */
				changing() {},
			};
			k.names = id => {
				const m = Array.isArray(page.data.list) && page.data.list.find(x => x.id === id);
				return m ? m.name : "";
			};
			let onHome = false,
				onResult = false;
			let bad = 0;
			const fall = e => {
				const error = (windowUI ? String((e && e.message) || "") : clip(e && e.message, 200)) || T("c.noanswer");
				k.show(
					tx(TITLE, T("m.title")),
					col(BAD, T("c.failed", { msg: error })),
					row(
						btn(T("c.retry"), () => draw(), { primary: true }),
						btn(T("c.close"), () => framey.toggle()),
					),
					row(k.reportButton(reportContext(null, error, "management_view_failed"))),
				);
			};
			k.bad = fall;
			if (windowUI) {
				const pages0 = k.pages;
				k.pages = (...args) => {
					onHome = false;
					onResult = false;
					return pages0(...args);
				};
			}
			const show0 = k.show;
			k.show = (...n) => {
				onHome = false;
				onResult = false;
				return show0(...n);
			};
			const draw = () =>
				Promise.all([call("list"), call("store"), call("state_get"), call("maint_prefs"), call("status")])
					.then(
						k.guard(([list, store, st, mp, sts]) => {
							const kept = a =>
								Array.isArray(a) ? a.filter(x => x && typeof x === "object" && !Array.isArray(x)) : [];
							const lst = Array.isArray(list) ? list.filter(m => m && typeof m.id === "string") : list;
							const sto = kept(store).filter(s => typeof s.id === "string");
							const arr = a => (Array.isArray(a) ? a.filter(x => typeof x === "string") : []);
							const s = Object.assign({}, obj(st), {
								hidden: arr(obj(st).hidden),
								order: arr(obj(st).order),
							});
							bad =
								(Array.isArray(list) ? list.length - lst.length : 0) +
								(Array.isArray(store) ? store.length - sto.length : 0);
							page.data = {
								list: lst,
								store: sto,
								st: s,
								mp: obj(mp),
								maint: {},
								ss: obj(sts).settings_state,
							};
							return upkeep && upkeep.pull(Array.isArray(lst) ? lst.map(m => m.id) : []);
						}),
					)
					.then(k.guard(() => home()))
					.catch(k.guard(fall));
			const back = page.back;
			k.back = back;
			const upkeep = privateApi.upstream ? privateApi.upstream(page) : null;
			const actions = privateApi.pluginActions(page);
			const { quick, thaw, updateAsk, finish, repairAsk, removeAsk, restoreAsk, companion, updateAll } = actions;
			const check = el => {
				k.hold(true, T("c.checking"));
				if (el) {
					el.textContent = T("c.checking");
					el.style.color = GREY;
				}
				call("check")
					.then(
						k.guard(r => {
							k.hold(false);
							if (!r.checked) page.line = [T("m.check_failed", { msg: r.error || T("c.noanswer") }), BAD];
							else {
								page.checked = obj(r.checked);
								const all = Object.values(obj(page.checked)).filter(x => x && typeof x === "object");
								const n = all.filter(x => x.state === "update").length;
								const f = all.filter(x => x.state === "error").length;
								const parts = [f && T("m.n_failed", { count: f }), n && T("m.n_updates", { count: n })].filter(Boolean);
								page.line = [parts.length ? parts.join(", ") : T("m.all_current"), f ? BAD : n ? UP : GOOD];
							}
							home();
						}),
					)
					.catch(k.guard(fall));
			};
			const approval = m => {
				const b = tx("border:3px solid " + WARN + ";border-radius:14px;padding:12px;margin-top:12px");
				return put(
					b,
					col(WARN, T("m.partial"), 22, true),
					col("#fff", T("m.partial_text"), 18),
					col(GREY, T("m.partial_hint"), 17),
					row(
						btn(T("m.retry"), () => finish("retry", m, T("m.retrying"), "m.complete"), {
							primary: true,
						}),
					),
					row(
						btn(T("m.again"), () => finish("finish", m, T("c.checking"), "m.complete")),
						btn(T("m.restore"), () => finish("rollback", m, T("m.restoring"), "m.restored"), DANGER),
					),
				);
			};
			const heldbox = m =>
				put(
					tx("border:3px solid " + UP + ";border-radius:14px;padding:12px;margin-top:12px"),
					col(UP, T("m.held"), 22, true),
					col("#fff", T("m.held_text", { name: m.name, v: version(m.version) }), 18),
					row(
						btn(T("m.restore"), () => restoreAsk(m), DANGER),
						btn(T("m.keep"), () => finish("finish", m, T("c.checking"), "m.kept"), { primary: true }),
					),
				);
			const failbox = m => {
				const f = m.fail || { what: "backend", msg: T("m.noresp") };
				return put(
					tx("border:3px solid " + BAD + ";border-radius:14px;padding:12px;margin-top:12px"),
					col(BAD, T(f.stage ? "m.failed_stage" : "m.failed", { what: f.what, stage: f.stage }), 20, true),
					col("#fff", f.msg, 18),
					f.at && col(GREY, new Date(f.at * 1000).toLocaleTimeString(), 16),
					row(
						btn(T("m.disable"), () => quick("disable", m.id, T("m.disabled_ok", { name: m.name }))),
						btn(T("m.reload"), () => quick("reload_one", m.id, T("m.reloaded", { name: m.name })), {
							primary: true,
						}),
					),
					row(
						btn(T("m.repair"), () => repairAsk(m)),
						btn(T("m.remove"), () => removeAsk(m, false)),
					),
					row(
						k.reportButton(
							reportContext(
								m,
								f.msg,
								["load", "render", "backend"].includes(f.what) ? "plugin_" + f.what + "_failed" : "plugin_failed",
							),
						),
					),
				);
			};
			const morePanel = (m, i, n) => {
				const st = page.data.st,
					fz = !!obj(st.frozen)[m.id],
					hid = (st.hidden || []).includes(m.id);
				const plat = (window.FY_RUNTIME || {}).platform;
				const cs = (Array.isArray(m.companions) ? m.companions : [])
					.filter(c => c && typeof c.name === "string" && (!c.platform || !plat || c.platform === plat))
					.slice(0, 4);
				return put(
					tx("margin-top:6px"),
					row(
						btn(T("m.reload"), () => quick("reload_one", m.id, T("m.reloaded", { name: m.name }))),
						btn(T(hid ? "m.show" : "m.hide"), () => quick("mod_hide", { id: m.id, hidden: !hid })),
					),
					row(
						btn(T(fz ? "m.unfreeze" : "m.freeze"), () => quick("mod_freeze", { id: m.id, frozen: !fz })),
						btn(T("m.repair"), () => repairAsk(m)),
					),
					st.sort !== "name" &&
						row(
							btn(T("m.up"), () => quick("mod_order", { id: m.id, delta: -1 }), {
								disabled: i === 0,
							}),
							btn(T("m.down"), () => quick("mod_order", { id: m.id, delta: 1 }), {
								disabled: i === n - 1,
							}),
						),
					row(
						btn(T("m.versions"), () =>
							k.versions(m.id, T("m.versions_title", { name: m.name }), back, c => thaw(m, c), m),
						),
						btn(T("m.remove"), () => removeAsk(m, false)),
					),
					row(btn(T("m.remove_data"), () => removeAsk(m, true), DANGER)),
					row(k.reportButton(reportContext(m, "", "plugin_details"))),
					...cs.map(c => row(btn(T("m.comp_btn", { name: c.name }), () => companion(m, c)))),
				);
			};
			const card = (m, i, n) => {
				const fz = obj(page.data.st.frozen)[m.id];
				const v = verdict(page.checked[m.id], m.nosource);
				const c = tx("background:#181826;border-radius:14px;padding:12px;margin-bottom:12px");
				return put(
					c,
					tx(
						"font-size:22px;font-weight:700;overflow-wrap:anywhere",
						m.name + (m.version ? "  " + T("c.ver", { v: m.version }) : ""),
					),
					tx(
						"font-size:17px;overflow-wrap:anywhere;color:" + GREY,
						m.commit ? T("m.commit", { c: m.commit }) : T("m.commit_unknown"),
					),
					(page.data.st.hidden || []).includes(m.id) && col(GREY, T("m.hidden"), 18),
					fz && col(UP, T("m.frozen_at", { v: version(fz.version) }), 18),
					v[0] && col(v[1], v[0]),
					compat(m.compat),
					m.decky_runtime_available === false &&
						col(WARN, String(m.decky_runtime_reason || T("m.decky_off")).slice(0, 300)),
					upkeep && upkeep.row(m),
					(m.fail || m.stuck) && failbox(m),
					put(
						tx("display:flex;flex-wrap:wrap;gap:10px;margin-top:10px;align-items:stretch"),
						!m.nosource &&
							!m.pending &&
							btn(T("m.update"), () => thaw(m, () => updateAsk(m)), {
								primary: !!(page.checked[m.id] && page.checked[m.id].state === "update"),
							}),
						btn(T(page.more === m.id ? "m.less" : "m.more"), () => {
							page.more = page.more === m.id ? "" : m.id;
							home();
						}),
						sw(T("m.enabled"), m.enabled, on =>
							quick(on ? "enable" : "disable", m.id, T(on ? "m.enabled_ok" : "m.disabled_ok", { name: m.name })),
						),
					),
					m.pending && approval(m),
					m.held && !m.pending && heldbox(m),
					page.more === m.id && morePanel(m, i, n),
				);
			};
			const installLink = (link, back) => {
				let host = link;
				try {
					host = new URL(link).host;
				} catch (e) {}
				k.ask(
					"Install from link?",
					"Install from " + host + "? The plugin and its backend run code with your user permissions.",
					[
						[
							T("m.install"),
							() =>
								k.work(
									T("m.installing"),
									() => call("install", link),
									(r, o) => {
										if (r.error) return k.result(o, r, "", back);
										say(T("m.installed_ok", { name: typeof r.ok === "string" ? r.ok : "" }));
										draw();
									},
								),
							{ primary: true },
						],
					],
					back,
				);
			};
			const tail = store => {
				const out = [];
				if (Array.isArray(store) && store.length) {
					out.push(tx("font-size:22px;font-weight:700;margin:16px 0 8px", T("m.store_title")));
					store.forEach(s =>
						out.push(
							row(
								tx(
									"flex:1;min-width:0;overflow-wrap:anywhere;font-size:21px;align-self:center",
									s.name + (s.version ? "  " + T("c.ver", { v: s.version }) : ""),
								),
								btn(
									T(s.installed ? "m.remove" : "m.install"),
									() => (s.installed ? removeAsk(s, false) : quick("add", s.id, T("m.installed_ok", { name: s.name }))),
									{ css: "width:130px;flex:none" },
								),
							),
						),
					);
				}
				const url = document.createElement("input");
				url.dataset.fy = "core";
				url.placeholder = T("m.link_hint");
				url.style.cssText =
					"width:100%;box-sizing:border-box;height:56px;font-size:20px;border-radius:12px;border:0;padding:0 14px;margin-top:16px";
				out.push(url, row(btn(T("m.install"), () => installLink(url.value, draw), { primary: true })));
				return out;
			};
			const paint = () => {
				const { list, store, st } = page.data;
				if (!Array.isArray(list))
					return k.show(
						tx(TITLE, T("m.title")),
						col(BAD, obj(list).error || T("c.unavailable")),
						row(
							btn(T("c.retry"), () => draw()),
							k.reportButton(reportContext(null, obj(list).error || T("c.unavailable"), "management_list_failed")),
						),
					);
				const custom = st.sort !== "name";
				const rank = new Map((st.order || []).map((id, i) => [id, i]));
				const mods = list
					.slice()
					.sort((a, b) => (rank.has(a.id) ? rank.get(a.id) : 1e9) - (rank.has(b.id) ? rank.get(b.id) : 1e9));
				const sum = col(page.line ? page.line[1] : GREY, page.line ? page.line[0] : "", 19);
				const banner = () =>
					put(
						tx("border:3px solid " + WARN + ";border-radius:14px;padding:12px;margin-bottom:12px"),
						col(WARN, T("m.safe_title"), 22, true),
						col("#fff", T("m.safe_text"), 18),
					);
				if (inWindow) return inWindow.home(mods);
				if (k.bounded) {
					const selected = mods.find(m => m.id === selection);
					if (selected) {
						k.show(
							tx(TITLE, selected.name),
							row(
								btn("c.back", () => {
									selection = "";
									home();
								}),
							),
							card(selected, mods.indexOf(selected), mods.length),
						);
						onHome = true;
						return;
					}
					const tools = () =>
						k.show(
							tx(TITLE, "Manage plugins"),
							row(btn("c.back", home)),
							dmg(k, page.data.ss, back),
							st.safe && banner(),
							btn(T(custom ? "m.sort_custom" : "m.sort_name"), () => quick("mod_sort", custom ? "name" : "custom")),
							btn(T("m.check"), () => check(sum), { primary: true }),
							btn(T("m.updall"), updateAll),
							upkeep && btn(T("mt.refresh_all"), () => upkeep.refreshAll(sum)),
							sum,
							page.line &&
								page.line[1] === BAD &&
								k.reportButton(reportContext(null, page.line[0], "management_check_failed")),
							...tail(store),
						);
					k.pages(T("m.title"), [
						...mods.map(m =>
							btn(m.name, () => {
								selection = m.id;
								home();
							}),
						),
						btn("Manage plugins", tools),
						!mods.length && col(GREY, T("m.none")),
					]);
					onHome = true;
					return;
				}
				k.show(
					tx(TITLE, T("m.title")),
					plain && col(WARN, T("c.plain")),
					dmg(k, page.data.ss, back),
					st.safe && banner(),
					row(
						btn(T(custom ? "m.sort_custom" : "m.sort_name"), () => quick("mod_sort", custom ? "name" : "custom")),
						btn(T("m.check"), () => check(sum), { primary: true }),
					),
					row(btn(T("m.updall"), updateAll), upkeep && btn(T("mt.refresh_all"), () => upkeep.refreshAll(sum))),
					sum,
					page.line &&
						page.line[1] === BAD &&
						row(k.reportButton(reportContext(null, page.line[0], "management_check_failed"))),
					page.data.mp &&
						page.data.mp["maint.window_days"] > 0 &&
						col(GREY, T("mt.window_line", { days: T("mt.days", { count: page.data.mp["maint.window_days"] }) }), 16),
					bad > 0 && col(WARN, T("m.dropped", { count: bad }), 18),
					!mods.length && col(GREY, T("m.none"), 20),
					...mods.map((m, i) => card(m, i, mods.length)),
					...tail(store),
				);
				onHome = true;
			};
			const inWindow =
				windowUI && privateApi.pluginsWindow
					? privateApi.pluginsWindow(page, {
							actions,
							upkeep,
							check,
							installLink,
							skipped: () => bad,
							shown: () => {
								onHome = true;
							},
						})
					: null;
			const home = () => {
				try {
					paint();
				} catch (e) {
					fall(e);
				}
			};
			const showRes = v => {
				k.hold(false);
				const out = tx("");
				k.show(tx(TITLE, T("m.res_title")), out);
				saved.paint(k, out, v, () => {
					saved.keep(null);
					draw();
				});
				onResult = true;
			};
			live = {
				box,
				idle: () => onHome || onResult,
				again: () => {
					if (k.alive() && onHome) draw();
				},
				show: showRes,
				maint: ids => {
					const have =
						Array.isArray(ids) && Array.isArray(page.data.list)
							? page.data.list.map(m => m.id).filter(id => ids.includes(id))
							: [];
					if (upkeep && k.alive() && onHome && have.length)
						upkeep.pull(have).then(
							k.guard(() => {
								if (onHome) home();
							}),
						);
				},
			};
			const pend = saved.read();
			if (pend) showRes(pend);
			else draw();
		},
	};
	Object.defineProperty(framey.pages, "modules", {
		value: Object.freeze({ render: modules.render }),
		enumerable: true,
	});
})();
