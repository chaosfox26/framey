/* The version list for one plugin or for Framey itself: look, read the notes, install, go back. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.kit || privateApi.versions) return;
	const { T, call, tx, put, col, row, ui, obj, day, reportContext, GREY, GOOD, BAD, WARN, TITLE, DANGER } =
		privateApi.kit;
	privateApi.versions = (k, id, title, back, gate, plugin) => {
		let rows = [],
			more = false,
			page = 1,
			info = "",
			err = "";
		const g = gate || (f => f());
		const eligible = v => v.eligible === true && v.current !== true;
		const reason = v => v.reason || T(v.current === true ? "v.installed" : "c.unavailable");
		const vlabel = v => v.version + (v.current ? "  " + T("v.installed") : "") + (v.label ? "  " + v.label : "");
		const vsub = v =>
			[day(v.published), v.downgrade ? T("v.older") : "", !eligible(v) ? reason(v) : ""].filter(Boolean).join("  |  ");
		const list = () =>
			k.show(
				tx(TITLE, title),
				row(k.btn(T("c.back"), back)),
				info && col(GREY, info),
				err && col(BAD, err),
				err &&
					row(k.reportButton(reportContext(plugin || (id !== "_loader" ? { id } : null), err, "version_list_failed"))),
				k.bounded
					? put(
							tx(""),
							...rows.map(v =>
								k.row ? k.row(vlabel(v), vsub(v), () => detail(v)) : k.btn(vlabel(v), () => detail(v)),
							),
							!rows.length && !err && col(GREY, T("v.none")),
						)
					: ui().list({
							items: rows.map(v => ({ id: v.tag, label: vlabel(v), sub: vsub(v) })),
							onselect: tag => detail(rows.find(v => v.tag === tag)),
							empty: T("v.none"),
						}),
				more && row(k.btn(T("v.more"), () => load(page + 1))),
			);
		const detail = v => {
			const cm = obj(v.compat);
			k.show(
				tx(TITLE, vlabel(v)),
				k.bounded && col(GREY, vsub(v)),
				v.published && col(GREY, T("v.published", { d: day(v.published) })),
				cm.msg && col(cm.badge === "ok" ? GOOD : GREY, cm.msg),
				v.downgrade && col(WARN, T("v.limits")),
				!eligible(v) && col(GREY, reason(v)),
				row(
					k.btn(T(v.downgrade ? "v.goback" : "v.install"), () => install(v, false), {
						disabled: !eligible(v),
						primary: !v.downgrade,
					}),
					k.btn(T("v.notes"), () => k.notes(id, v.tag, vlabel(v), () => detail(v))),
				),
				row(k.btn(T("c.back"), list)),
			);
		};
		const install = (v, ok) => {
			if (!eligible(v)) return;
			if (v.downgrade && !ok)
				return k.ask(
					T("v.confirm_title", { v: v.version }),
					T("v.confirm_text", { v: v.version }),
					[[T("v.goback"), () => install(v, true), DANGER]],
					() => detail(v),
				);
			const start = () =>
				k.work(
					T("v.installing", { v: v.version }),
					() => call("ver_install", { id, tag: v.tag, confirm: !!ok }),
					(r, out) => {
						if (r.confirm)
							return k.ask(
								T("v.confirm_title", { v: v.version }),
								r.confirm,
								[[T("v.goback"), () => install(v, true), DANGER]],
								() => detail(v),
							);
						if (r.current === true) return k.result(out, {}, T("m.already"), back);
						const result = r.error || r.ok || r.staged ? r : { error: T("c.noanswer") };
						k.result(
							out,
							result,
							T("v.installed_ok", {
								v: typeof r.version === "string" && r.version ? r.version : v.version,
							}),
							back,
							reportContext(plugin || (id !== "_loader" ? { id } : null), "", "version_install_failed"),
						);
					},
					{ announced: true },
				);
			g(start, () => detail(v));
		};
		const load = pg => {
			k.hold(true);
			return call("ver_list", { id, page: pg })
				.then(
					k.guard(r => {
						k.hold(false);
						if (r.error) err = r.error;
						else {
							err = "";
							page = pg;
							rows = rows.concat(
								(Array.isArray(r.versions) ? r.versions : []).filter(
									v => v && typeof v === "object" && typeof v.tag === "string",
								),
							);
							more = !!r.more;
							info = r.note || info;
						}
						list();
					}),
				)
				.catch(
					k.guard(error => {
						k.hold(false);
						if (k.bad) k.bad(error);
					}),
				);
		};
		k.show(tx(TITLE, title), row(k.btn(T("c.back"), back)), col(GREY, T("c.loading")));
		return load(1);
	};
})();
