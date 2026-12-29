/* The Plugin tools pages as they look in the Framey window: the list, one plugin, and the extra tools. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.windowKit || privateApi.pluginsWindow) return;
	const { T, tx, col, obj, version, dmg, reportContext, openReport, GREY, GOOD, BAD, WARN, TITLE, DANGER, heading } =
		privateApi.kit;
	const SEARCH_FROM = 7;
	/* Turning a plugin on or off, keeping or removing it makes the service build the window anew. For that moment the place */
	/* in these pages is kept, so that you stay where you pressed. Later the page starts at the beginning, as usual. */
	const PLACE = "fyPluginsPlace",
		MOMENT = 15000;
	const keep = place => {
		try {
			sessionStorage[PLACE] = JSON.stringify({ ...place, at: Date.now() });
		} catch (e) {
			if (typeof privateApi.diagnostic === "function") privateApi.diagnostic("core.storage_failed");
		}
	};
	const kept = () => {
		try {
			const place = obj(JSON.parse(sessionStorage[PLACE] || "null"));
			delete sessionStorage[PLACE];
			return Math.abs(Date.now() - place.at) < MOMENT ? place : {};
		} catch (e) {
			return {};
		}
	};
	const MISFIT = { newer: "m.cp_newer", older: "m.cp_older", platform: "m.cp_platform", api: "m.cp_api" };
	privateApi.pluginsWindow = (page, tools) => {
		const { k } = page;
		const { row, said } = page.window;
		const { quick, thaw, updateAsk, finish, repairAsk, removeChoice, restoreAsk, companion, updateAll } = tools.actions;
		const upkeep = tools.upkeep;
		const before = kept();
		let selected = String(before.selected || ""),
			query = String(before.query || ""),
			inOptions = before.inOptions === true,
			mods = [];
		page.window.resume(before.places);
		page.changing = () => keep({ selected, query, inOptions, places: page.window.places() });
		const button = (label, run, options) => k.btn(label, run, options);
		const toggle = (m, label) =>
			k.sw(label, m.enabled, on =>
				quick(on ? "enable" : "disable", m.id, T(on ? "m.enabled_ok" : "m.disabled_ok", { name: m.name })),
			);
		/* One short line on how a plugin is doing. Problems come first. */
		const state = m => {
			const checked = obj(page.checked[m.id]),
				frozen = obj(page.data.st.frozen)[m.id],
				compat = obj(m.compat).badge;
			if (m.pending) return [T("m.partial"), WARN];
			if (m.fail || m.stuck)
				return [checked.state === "update" ? T("w.stopped_update", { v: checked.latest }) : T("w.stopped"), BAD];
			if (m.decky_runtime_available === false) return [T("w.decky_off"), WARN];
			if (checked.state === "update") return [T("m.update_avail", { v: checked.latest }), GOOD];
			if (m.held) return [T("m.held"), GREY];
			if (Object.hasOwn(MISFIT, compat)) return [T(MISFIT[compat]), WARN];
			if (!m.enabled) return [T("w.off"), GREY];
			if (checked.state === "error") return [T("w.check_failed"), WARN];
			if (frozen) return [T("m.frozen_at", { v: version(frozen.version) }), GREY];
			if (checked.state === "current") return [T("m.current"), GREY];
			return [m.version ? T("w.version", { v: m.version }) : T("w.on"), GREY];
		};
		/* Every value Framey holds, one per line, for a bug report or a curious person. */
		const lines = (value, path = "") =>
			value && typeof value === "object" && Object.keys(value).length
				? Object.entries(value).flatMap(([key, child]) =>
						lines(child, (path ? path + ", " : "") + key.replace(/_/g, " ")),
					)
				: [(path || "value") + ": " + (value && typeof value === "object" ? "none" : value == null ? "-" : value)];
		const details = (title, values, back) =>
			k.show(tx(TITLE, title), col("#fff", lines(values).join("\n")), button(T("c.back"), back));

		/* The same tile as in the Framey window and the launcher. */
		const tile = (m, place) => {
			if (!privateApi.pictures) return null;
			const { RING, dress } = privateApi.pictures;
			const e = document.createElement("span");
			e.setAttribute("aria-hidden", "true");
			e.textContent = String(m.name || m.id)
				.slice(0, 1)
				.toUpperCase();
			e.style.background = m.enabled ? RING[place % RING.length] : "#33334a";
			if (!m.enabled) e.style.color = "#a9a9bd";
			return dress(e, { id: m.id, version: m.version, icon: m.icon, off: !m.enabled });
		};
		const list = () => {
			const field = document.createElement("input");
			const update = Object.values(page.checked).some(x => obj(x).state === "update");
			const paint = typed => {
				const term = query.trim().toLocaleLowerCase();
				const found = mods.filter(m => [m.name, m.id].join(" ").toLocaleLowerCase().includes(term));
				const notes = [
					page.data.st.safe && col(WARN, T("w.safe")),
					dmg(k, page.data.ss, page.back),
					tools.skipped() > 0 && col(WARN, T("m.dropped", { count: tools.skipped() })),
				];
				const results = [
					...found.map((m, place) => {
						const [text, color] = state(m);
						return row(m.name || m.id, text, () => open(m.id), {
							color,
							mark: tile(m, place),
							extra: toggle(m, T("w.switch", { name: m.name })),
						});
					}),
					!mods.length && col(GREY, T("m.none")),
					mods.length > 0 && !found.length && col(GREY, T("w.no_match", { term: query.trim() })),
				];
				page.window.show(
					T("w.title"),
					[
						mods.length >= SEARCH_FROM && field,
						/* What a search finds must not end up on the next page, behind the warnings. */
						...(term ? [...results, ...notes] : [...notes, ...results]),
						update
							? button(T("m.updall"), updateAll, { primary: true })
							: mods.length > 0 && button(T("m.check"), () => tools.check(), { primary: true }),
						button(T("m.more"), more),
						page.line && said(page.line[0], page.line[1]),
					],
					{ first: typed, same: typed, key: "list" },
				);
				tools.shown();
			};
			field.placeholder = T("w.search");
			field.value = query;
			field.oninput = () => {
				const at = field.selectionStart;
				query = field.value;
				paint(true);
				if (document.activeElement === field) return;
				field.focus();
				field.setSelectionRange(at, at);
			};
			paint();
		};
		const open = id => {
			selected = id;
			inOptions = false;
			page.home();
		};
		/* It deletes the newer copy, which cannot be undone, so it asks first. */
		const keepAsk = m =>
			k.ask(
				T("s.kept_title"),
				T("m.held_text", { name: m.name, v: version(m.version) }),
				[[T("m.keep"), () => finish("finish", m, T("c.checking"), "m.kept"), DANGER]],
				page.back,
			);
		const plugin = m => {
			const [text, color] = state(m),
				checked = obj(page.checked[m.id]),
				last = page.last && page.last.id === m.id ? obj(page.last.result) : {},
				fail = obj(m.fail);
			const problem =
				last.error || fail.msg || (m.stuck ? T("m.noresp") : "") || (checked.state === "error" && checked.msg);
			const canUpdate = !m.nosource && !m.pending,
				newer = canUpdate && checked.state === "update",
				broken = !!(m.fail || m.stuck);
			const repair = primary => button(T("m.repair"), () => repairAsk(m), { primary });
			const look = primary => button(T("m.check"), () => tools.check(), { primary });
			k.show(
				heading(m.name || m.id, "plugin " + m.id),
				col(
					color,
					[m.version && T("w.version", { v: m.version }), text].filter((x, i, all) => all.indexOf(x) === i).join(". "),
				),
				problem && col(BAD, String(problem)),
				m.decky_runtime_available === false &&
					col(WARN, String(m.decky_runtime_reason || T("m.decky_off")).slice(0, 300)),
				m.nosource && col(GREY, m.nosource + "\n" + T("w.nosource_hint")),
				m.pending && col(GREY, T("m.partial_text") + "\n" + T("m.partial_hint")),
				m.held && !m.pending && col(GREY, T("m.held_text", { name: m.name, v: version(m.version) })),
				toggle(m, T("m.enabled")),
				row(T("m.versions"), T("w.versions_sub"), () =>
					k.versions(m.id, T("m.versions_title", { name: m.name }), page.back, go => thaw(m, go), m),
				),
				row(T("m.reload"), T("w.reload_sub"), () => quick("reload_one", m.id, T("m.reloaded", { name: m.name }))),
				row(T("w.options"), T("w.options_sub"), () => {
					inOptions = true;
					options(m);
				}),
				row(T("m.remove"), T("w.remove_sub"), () => removeChoice(m)),
				m.pending && row(T("m.again"), "", () => finish("finish", m, T("c.checking"), "m.complete")),
				(m.pending || m.held) &&
					row(T("m.restore"), "", () =>
						m.pending ? finish("rollback", m, T("m.restoring"), "m.restored") : restoreAsk(m),
					),
				m.pending
					? button(T("w.retry"), () => finish("retry", m, T("m.retrying"), "m.complete"), { primary: true })
					: newer
						? button(T("m.update"), () => thaw(m, () => updateAsk(m)), { primary: true })
						: broken
							? repair(true)
							: canUpdate && look(true),
				/* The same version again may fail again, so a newer one is always one press away. */
				broken && !m.pending && (newer ? repair(false) : canUpdate && look(false)),
				m.held && !m.pending && button(T("m.keep"), () => keepAsk(m)),
				(broken || last.error) &&
					k.reportButton(
						reportContext(
							m,
							String(last.error || fail.msg || ""),
							last.error
								? "plugin_management_failed"
								: ["load", "render", "backend"].includes(fail.what)
									? "plugin_" + fail.what + "_failed"
									: "plugin_failed",
						),
					),
				button(T("c.back"), () => open("")),
			);
			tools.shown();
		};
		/* What the plugin says through Steam while Framey is closed. Some plugins never do. */
		const messages = m => {
			const quiet = (page.data.st.quiet || []).includes(m.id),
				turn = () => quick("mod_quiet", { id: m.id, quiet: !quiet });
			return row(T("w.messages"), T(quiet ? "w.messages_off" : "w.messages_on"), turn, {
				extra: k.sw(T("w.messages") + ", " + (m.name || m.id), !quiet, turn),
			});
		};
		const options = m => {
			const st = page.data.st,
				frozen = !!obj(st.frozen)[m.id],
				hidden = st.hidden.includes(m.id),
				at = mods.indexOf(m),
				last = page.last && page.last.id === m.id ? obj(page.last.result) : {},
				chip = (window.FY_RUNTIME || {}).platform;
			const helpers = (Array.isArray(m.companions) ? m.companions : []).filter(
				c => c && typeof c.name === "string" && (!c.platform || !chip || c.platform === chip),
			);
			const again = () => options(m);
			/* At the end of the list the row stays, so one press too many cannot land on the opposite one. */
			const move = (label, delta, end) =>
				row(label, end ? T(delta < 0 ? "w.first" : "w.last") : "", () =>
					end ? undefined : quick("mod_order", { id: m.id, delta }),
				);
			const own = st.sort !== "name" && mods.length > 1;
			const rows = [
				last.error && col(BAD, String(last.error)),
				own && col(GREY, T("w.place", { n: at + 1, count: mods.length })),
				row(T(hidden ? "m.show" : "m.hide"), T(hidden ? "w.show_sub" : "w.hide_sub"), () =>
					quick("mod_hide", { id: m.id, hidden: !hidden }),
				),
				row(T(frozen ? "m.unfreeze" : "m.freeze"), T(frozen ? "w.unfreeze_sub" : "w.freeze_sub"), () =>
					quick("mod_freeze", { id: m.id, frozen: !frozen }),
				),
				messages(m),
				own && move(T("m.up"), -1, at === 0),
				own && move(T("m.down"), 1, at === mods.length - 1),
				row(T("m.repair"), T("w.repair_sub"), () => repairAsk(m)),
				upkeep && row(T("w.upkeep"), T("w.upkeep_sub"), () => upkeep.details(m)),
				...helpers.map(c => row(T("m.comp_btn", { name: c.name }), "", () => companion(m, c))),
				row(T("w.details"), T("w.details_sub"), () =>
					details(
						T("w.details"),
						{
							plugin: m,
							"last action": page.last && page.last.id === m.id ? page.last.result : {},
							"update check": obj(page.checked[m.id]),
							project: upkeep ? upkeep.record(m.id) : {},
							"stays on version": obj(obj(st.frozen)[m.id]).version || "no",
						},
						again,
					),
				),
				row(T("c.report"), "", () => openReport(reportContext(m, "", "plugin_details"))),
				button(T("c.back"), () => open(m.id)),
			];
			/* The title is the plugin's name on both of its screens, so this one gets a key of its own. */
			page.window.show(m.name || m.id, rows, { key: "options " + m.id });
			tools.shown();
		};
		const more = () => {
			const st = page.data.st,
				byName = st.sort === "name";
			k.show(
				heading(T("w.tools"), "more"),
				page.data.st.safe && col(WARN, T("m.safe_text")),
				row(T("m.updall"), T("w.updall_sub"), updateAll),
				row(T("m.check"), "", () => tools.check()),
				row(T("w.order"), T(byName ? "w.order_name" : "w.order_own"), () =>
					quick("mod_sort", byName ? "custom" : "name"),
				),
				upkeep && row(T("mt.refresh_all"), T("w.upkeep_sub"), () => upkeep.refreshAll()),
				row(T("w.link"), T("w.link_sub"), link),
				page.data.store.length > 0 && row(T("m.store_title"), T("w.folder_sub"), folder),
				page.line &&
					page.line[1] === BAD &&
					row(T("c.report"), page.line[0], () =>
						openReport(reportContext(null, page.line[0], "management_check_failed")),
					),
				row(T("w.details"), T("w.details_sub"), () =>
					details(
						T("w.details"),
						{
							settings: st,
							"settings file": page.data.ss || "ok",
							upkeep: page.data.mp,
							"skipped entries": tools.skipped(),
						},
						more,
					),
				),
				button(T("c.back"), page.home),
			);
		};
		const link = () => {
			const field = document.createElement("input");
			field.placeholder = T("m.link_hint");
			k.show(
				tx(TITLE, T("w.link")),
				field,
				col(GREY, T("s.trust")),
				button(T("m.install"), () => tools.installLink(field.value, more), { primary: true }),
				button(T("c.back"), more),
			);
		};
		const folder = () =>
			k.show(
				tx(TITLE, T("m.store_title")),
				...page.data.store.map(m =>
					row(
						m.name || m.id,
						T(m.installed ? "w.installed" : "w.not_installed") +
							(m.version ? ". " + T("w.version", { v: m.version }) : ""),
						() =>
							k.show(
								heading(m.name || m.id, "folder " + m.id),
								col("#fff", T(m.installed ? "w.installed" : "w.not_installed")),
								col(GREY, T("s.trust")),
								button(
									T(m.installed ? "m.remove" : "m.install"),
									() => (m.installed ? removeChoice(m) : quick("add", m.id, T("m.installed_ok", { name: m.name }))),
									{ primary: !m.installed },
								),
								button(T("c.back"), folder),
							),
					),
				),
				button(T("c.back"), more),
			);
		return {
			home(all) {
				mods = all;
				const m = mods.find(x => x.id === selected);
				if (m) (inOptions ? options : plugin)(m);
				else {
					selected = "";
					inOptions = false;
					list();
				}
			},
		};
	};
})();
