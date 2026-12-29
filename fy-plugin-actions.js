/* Everything that changes an installed plugin: update, repair, go back, remove. Each risky step asks first. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.kit || !privateApi.results || privateApi.pluginActions) return;
	const { T, call, tx, col, row, say, warn, obj, version, reportContext, GREY, BAD, UP, TITLE, DANGER } =
		privateApi.kit;
	const saved = privateApi.results;
	privateApi.pluginActions = page => {
		const { k, back } = page;
		const quick = (method, arg, okText) => {
			page.changing();
			k.hold(true);
			return call(method, arg)
				.then(
					k.guard(r => {
						k.hold(false);
						page.last = { id: typeof arg === "string" ? arg : obj(arg).id, result: r };
						if (r.error) warn(r.error);
						else if (Array.isArray(r.purge_failed) && r.purge_failed.length)
							warn(T("m.purge_failed", { count: r.purge_failed.length }));
						else if (okText) say(okText);
						if (!r.error && Array.isArray(r.order)) {
							page.data.st = r;
							return page.home();
						}
						return page.draw();
					}, k.lateError),
				)
				.catch(k.guard(page.failed, k.lateError));
		};
		const thaw = (m, cont) => {
			const f = obj(page.data.st.frozen)[m.id];
			if (!f) return cont();
			k.ask(
				T("m.thaw_title"),
				T("m.thaw_text", { name: m.name, v: version(f.version) }),
				[
					[
						T("m.thaw_ok"),
						() =>
							call("mod_freeze", { id: m.id, frozen: false }).then(
								k.guard(r => {
									if (r.error) {
										warn(r.error);
										page.draw();
									} else cont();
								}),
							),
					],
				],
				back,
			);
		};
		const update = m =>
			k.work(
				T("m.updating", { name: m.name }),
				() => call("update", m.id),
				(r, out) => {
					if (!r.error && r.current === true) {
						page.checked[m.id] = { state: "current" };
						return k.result(out, {}, T("m.already"), back);
					}
					const valid = r.ok === true || r.ok === m.id;
					const result = r.error || valid ? r : { error: T("c.noanswer") };
					if (!result.error) delete page.checked[m.id];
					k.result(
						out,
						result,
						T(r.version ? "m.updated_v" : "m.updated", { name: m.name, v: r.version }),
						back,
						reportContext(m, "", "plugin_update_failed"),
					);
				},
				{ announced: true },
			);
		const updateAsk = m => {
			const s = obj(page.checked[m.id]);
			const n =
				typeof s.notes === "string"
					? page.window
						? s.notes
						: s.notes.length > 600
							? s.notes.slice(0, 600) + "..."
							: s.notes
					: "";
			let used = false;
			k.show(
				tx(TITLE, T("m.update")),
				col(
					"#fff",
					T("m.plan_row", { name: m.name, from: version(m.version), to: s.latest ? version(s.latest) : T("m.newest") }),
					20,
				),
				n && col(GREY, T("s.notes_head") + "\n" + n, 18),
				row(
					k.btn(
						T("m.install"),
						() => {
							if (!used) {
								used = true;
								update(m);
							}
						},
						{ primary: true },
					),
					k.btn(T("c.cancel"), back),
				),
			);
		};
		const fin = (method, m, title, okKey) =>
			k.work(
				title,
				() => {
					page.changing();
					return call(method, m.id);
				},
				(r, out) =>
					k.result(
						out,
						r.pending ? { error: T("m.still") } : r,
						T(okKey, { name: m.name }),
						back,
						reportContext(m, "", "plugin_recovery_failed"),
					),
				{ announced: method !== "finish" },
			);
		const repair = (m, reset, confirm) =>
			k.work(
				T("m.repairing", { name: m.name }),
				() => call("repair", { id: m.id, reset, confirm }),
				(r, out) => {
					if (r.confirm)
						return k.ask(
							T("m.repair_reset"),
							r.confirm,
							[[T("m.repair_reset_ok"), () => repair(m, true, true), DANGER]],
							back,
						);
					k.result(out, r, T("m.repaired", { name: m.name }), back, reportContext(m, "", "plugin_repair_failed"));
				},
				{ announced: true },
			);
		const repairAsk = m =>
			k.ask(
				T("m.repair_title", { name: m.name }),
				T("m.repair_text"),
				[
					[T("m.repair_ok"), () => repair(m, false, false), { primary: true }],
					[T("m.repair_reset"), () => repair(m, true, false), DANGER],
				],
				back,
			);
		const removeAsk = (m, purge) =>
			k.ask(
				T(purge ? "m.rmd_title" : "m.rm_title", { name: m.name }),
				[
					T(purge ? "m.rmd_text" : "m.rm_text"),
					m.linked && T("m.linked_note"),
					m.privileged && T("m.privileged_remove"),
				]
					.filter(Boolean)
					.join("\n"),
				[
					[
						T(purge ? "m.rmd_ok" : "m.rm_ok"),
						() => {
							page.more = "";
							quick("uninstall", { id: m.id, purge }, T("m.removed", { name: m.name }));
						},
						DANGER,
					],
				],
				back,
			);
		/* One question for both ways to remove. Deleting the data asks once more. */
		const removeChoice = m =>
			k.ask(
				T("m.rm_title", { name: m.name }),
				[T("w.remove_text"), m.linked && T("m.linked_note"), m.privileged && T("m.privileged_remove")]
					.filter(Boolean)
					.join("\n"),
				[
					[
						T("m.rm_ok"),
						() => quick("uninstall", { id: m.id, purge: false }, T("m.removed", { name: m.name })),
						DANGER,
					],
					[T("m.remove_data"), () => removeAsk(m, true), DANGER],
				],
				back,
			);
		const comp = (m, c) =>
			k.work(
				T("m.comp_dl", { name: c.name }),
				() => call("companion_fetch", { id: m.id, name: c.name }),
				(r, out) =>
					k.result(
						out,
						r,
						[T("m.comp_ok", { name: c.name }), r.digest, r.note].filter(Boolean).join("\n"),
						back,
						reportContext(m, "", "plugin_companion_failed"),
					),
			);
		const results = (r, out) => {
			if (!Array.isArray(r.results)) return k.result(out, { error: r.error || T("c.noanswer") }, "", back);
			r.results.forEach(x => {
				if (x && (x.state === "ok" || x.state === "current")) delete page.checked[x.id];
			});
			const v = saved.fromReply(r);
			saved.keep(v);
			saved.paint(k, out, v, () => {
				saved.keep(null);
				back();
			});
		};
		const plan = () => {
			k.show(tx(TITLE, T("m.updall")), row(k.btn(T("c.back"), back)), col(GREY, T("c.checking")));
			k.hold(true);
			return call("batch_plan", {}).then(
				k.guard(r => {
					k.hold(false);
					const items = (Array.isArray(r.items) ? r.items : [])
						.filter(x => x && typeof x === "object")
						.slice(0, page.window ? undefined : 32);
					if (r.error || !items.length)
						return k.show(
							tx(TITLE, T("m.updall")),
							col(r.error ? BAD : GREY, r.error || T("m.none")),
							row(k.btn(T("c.back"), back)),
						);
					const ok = items.filter(x => x.eligible === true);
					const rest = items.filter(x => x.eligible !== true);
					k.show(
						tx(TITLE, T("m.updall")),
						col(ok.length ? UP : GREY, T("m.plan_count", { count: ok.length }), 20, true),
						row(
							k.btn(
								T("m.apply", { count: ok.length }),
								() =>
									k.work(T("m.updating_all"), () => call("batch_apply", { ids: ok.map(x => x.id) }), results, {
										announced: true,
									}),
								{ disabled: !ok.length, primary: true },
							),
							k.btn(T("c.cancel"), back),
						),
						...ok.map(x =>
							col("#fff", T("m.plan_row", { name: x.name || x.id, from: version(x.from), to: version(x.to) }), 19),
						),
						...rest.map(x => col(GREY, T("m.plan_skip", { name: x.name || x.id, reason: x.reason || "" }), 18)),
					);
				}),
			);
		};
		const restoreAsk = m =>
			k.ask(
				T("m.restore_title", { name: m.name }),
				T("m.restore_text", { name: m.name }),
				[[T("m.restore_ok"), () => fin("rollback", m, T("m.restoring"), "m.restored"), DANGER]],
				back,
			);
		return {
			quick,
			thaw,
			updateAsk,
			finish: fin,
			repairAsk,
			removeAsk,
			removeChoice,
			restoreAsk,
			companion: comp,
			updateAll: plan,
		};
	};
})();
