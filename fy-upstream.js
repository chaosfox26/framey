/* Is a plugin still looked after? Shows what its project page says. It never changes a plugin. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.kit || privateApi.upstream) return;
	const { T, call, tx, put, col, row, warn, obj, day, clip, reportContext, GREY, GOOD, BAD, WARN, TITLE } =
		privateApi.kit;
	const MT = {
		archived: ["mt.archived", "\u25A0", WARN],
		declared: ["mt.declared", "\u25B2", WARN],
		recent: ["mt.recent", "\u25CF", GOOD],
		none: ["mt.none", "\u25CB", GREY],
		unknown: ["mt.unknown", "\u25C7", GREY],
	};
	const mt = r => MT[obj(r).label] || MT.unknown;
	const when = s => (typeof s === "number" && s > 0 ? new Date(s * 1000).toLocaleString() : "");
	const yes = v => T(v === true ? "mt.yes" : "mt.no");
	privateApi.upstream = page => {
		const { k } = page;
		const record = id => obj(obj(page.data.maint)[id]);
		const pull = ids => {
			if (!page.window) ids = ids.slice(0, 64);
			const groups = [];
			for (let at = 0; at < ids.length; at += 64) groups.push(ids.slice(at, at + 64));
			return Promise.all(
				groups.map(group =>
					call("maint_get", { ids: group }).then(
						k.guard(r => {
							if (r.records) Object.assign(page.data.maint, r.records);
						}),
					),
				),
			);
		};
		const chip = (m, r) => {
			const [key, glyph, color] = mt(r);
			const b = k.btn(T(key), () => details(m), {
				css:
					"flex:none;justify-content:flex-start;gap:8px;font-size:18px;overflow-wrap:anywhere;background:#101018;border:2px solid " +
					color +
					";color:" +
					color,
			});
			b.setAttribute(
				"aria-label",
				T("mt.aria", {
					name: m.name,
					label: T(key),
					stale: r.stale ? " (" + T("mt.stale") + ")" : "",
				}),
			);
			const g = tx("", glyph),
				l = tx("", T(key));
			g.setAttribute("aria-hidden", "true");
			l.dataset.mt = "label";
			b.replaceChildren(g, l);
			return b;
		};
		const maintRow = m => {
			const r = record(m.id);
			const s = tx("font-size:16px;color:" + GREY, T("mt.stale"));
			s.dataset.mt = "stale";
			return (
				r.label &&
				put(
					tx("display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:8px"),
					tx("font-size:16px;color:" + GREY, T("mt.caption")),
					chip(m, r),
					r.stale && s,
				)
			);
		};
		const details = m => {
			const r = record(m.id),
				[key, glyph, color] = mt(r),
				d = obj(r.declaration),
				f = obj(r.failure);
			const ev = (Array.isArray(r.evidence) ? r.evidence : []).slice(0, 12);
			const reason = clip(r.reason, 400);
			const days = T("mt.days", { count: r.window_days | 0 });
			const path = r.scope === "plugin path";
			const ln = (text, c) => text && col(c || "#fff", text, 18);
			k.show(
				tx(TITLE, T("mt.title", { name: m.name })),
				col(color, glyph + " " + T(key) + (r.stale ? "  (" + T("mt.stale") + ")" : ""), 22, true),
				ln(reason, "#fff"),
				r.label === "none" && !/does not establish abandonment/.test(reason) && ln(T("mt.none_note"), GREY),
				ln(
					r.repo &&
						T("mt.repo", {
							repo: clip(r.repo, 200),
							branch: clip(r.branch, 100) || T("c.unknown"),
						}),
				),
				ln(r.source && T("mt.source", { source: clip(r.source, 200) })),
				ln(r.scope && (path ? T("mt.scope_path", { path: clip(r.path, 200) }) : T("mt.scope_repo"))),
				ln(r.repo && (r.commit_at ? T("mt.commit", { d: day(r.commit_at) }) : T("mt.no_commit"))),
				ln(
					r.repo &&
						(r.release_at
							? T("mt.release", {
									tag: clip(r.release_tag, 64) || T("c.unknown"),
									d: day(r.release_at),
								}) + (path ? " " + T("mt.release_repo") : "")
							: T("mt.no_release")),
				),
				ln(r.repo && T("mt.archived_flag", { v: yes(r.archived) })),
				ln(r.fork_of && T("mt.fork", { repo: clip(r.fork_of, 200) })),
				d.by &&
					ln(
						T("mt.decl", {
							by: clip(d.by, 80),
							date: d.date ? " (" + clip(d.date, 10) + ")" : "",
						}),
						WARN,
					),
				d.note && ln(T("mt.decl_note", { note: clip(d.note, 300) })),
				d.by &&
					ln(
						T("mt.decl_src", {
							file: clip(d.file, 220),
							commit: clip(d.commit, 40).slice(0, 7) || T("c.unknown"),
						}),
						GREY,
					),
				ln(r.declaration_note && T("mt.decl_ignored", { why: clip(r.declaration_note, 300) }), GREY),
				ln(r.checked_at ? T("mt.checked", { t: when(r.checked_at) }) : T("mt.never"), GREY),
				ln(T("mt.window", { days }), GREY),
				r.stale && ln(T("mt.stale_note"), GREY),
				f.reason &&
					ln(T("mt.failed", { reason: clip(f.reason, 300) }) + (when(f.at) ? " (" + when(f.at) + ")" : ""), BAD),
				r.retry_after * 1000 > Date.now() && ln(T("mt.retry", { t: when(r.retry_after) }), GREY),
				ev.length > 0 && col(GREY, T("mt.why"), 18, true),
				...ev.map(x => ln("- " + clip(x, 300), "#fff")),
				row(
					k.btn(T("mt.refresh"), () => refresh(m), { primary: true }),
					k.btn(T("c.back"), () => page.home()),
				),
				row(
					k.reportButton(
						reportContext(
							m,
							typeof f.reason === "string" ? f.reason : "",
							f.reason ? "plugin_maintenance_failed" : "plugin_details",
						),
					),
				),
				ln(T("mt.info"), GREY),
			);
		};
		const refresh = m => {
			k.hold(true);
			k.show(
				tx(TITLE, T("mt.title", { name: m.name })),
				row(k.btn(T("c.back"), () => page.home())),
				col(GREY, T("c.checking")),
			);
			return call("maint_refresh", { id: m.id })
				.then(
					k.guard(r => {
						k.hold(false);
						if (r.error) warn(r.error);
						else page.data.maint[m.id] = r;
						details(m);
					}),
				)
				.catch(k.guard(page.failed));
		};
		const refreshAll = el => {
			k.hold(true, T("c.checking"));
			if (el) {
				el.textContent = T("c.checking");
				el.style.color = GREY;
			}
			call("maint_refresh", { id: "all" })
				.then(
					k.guard(r => {
						k.hold(false);
						const n = Object.keys(obj(r.records)).length;
						if (r.error) page.line = [T("c.failed", { msg: r.error }), BAD];
						else {
							Object.assign(page.data.maint, r.records);
							page.line = [T("mt.refreshed", { count: n }), GOOD];
						}
						page.home();
					}),
				)
				.catch(k.guard(page.failed));
		};
		return { pull, record, row: maintRow, details, refresh, refreshAll };
	};
})();
