/* Framey's own updates: check, install, look at older versions and go back. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.kit || privateApi.frameyUpdates) return;
	const { T, call, day, GREY, DANGER } = privateApi.kit;
	privateApi.frameyUpdates = page => {
		const { k, back } = page;
		let lres = null,
			cand = null,
			info = null,
			line = null,
			loaderCheckSerial = 0;
		const checkedCandidate = c =>
			c &&
			typeof c.tag === "string" &&
			/^[A-Za-z0-9._-]{1,64}$/.test(c.tag) &&
			typeof c.commit === "string" &&
			/^[0-9a-f]{40}$/.test(c.commit);
		const check = (el, after) => {
			const serial = ++loaderCheckSerial;
			const screen = page.screen();
			k.hold(true, T("c.checking"));
			if (el) {
				el.textContent = T("c.checking");
				el.style.color = GREY;
			}
			const accept = r => {
				if (!page.alive() || serial !== loaderCheckSerial) return;
				const sameScreen = screen === page.screen();
				if (sameScreen) k.hold(false);
				lres = r.loader || null;
				cand = r.candidate || (lres && lres.candidate) || null;
				info = r.installed || null;
				line = lres ? null : T("c.failed", { msg: r.error || T("c.noanswer") });
				if (r.error || (lres && lres.state === "error")) page.supportError(r.error || lres.msg, "loader_check_failed");
				if (after && sameScreen && page.onHome() && checkedCandidate(cand) && lres && lres.state !== "error")
					return after();
				if (after && !line && (!lres || lres.state !== "current") && !checkedCandidate(cand))
					line = T("c.failed", { msg: (lres && lres.msg) || T("c.noanswer") });
				if (page.onHome() && page.showing("Updates")) page.home();
			};
			return call("loader_check").then(accept, error =>
				accept({ error: String((error && error.message) || T("c.noanswer")) }),
			);
		};
		/* Framey keeps one older version. An update replaces it, but only once the new Framey is in place. */
		const kept = () => page.data.loader.kept === true;
		const loaderUpdate = (confirm, selected) =>
			k.work(
				T("s.updating"),
				() => call("loader_update", { confirm, candidate: selected }),
				(r, out) => {
					if (r.confirm)
						return k.ask(
							T("s.downgrade_title"),
							r.confirm,
							[[T("s.update_now"), () => loaderUpdate(true, selected), DANGER]],
							back,
						);
					if (r.current) {
						lres = { state: "current" };
						return k.result(out, {}, T("s.already"), back);
					}
					if (r.ok) {
						lres = cand = null;
						try {
							sessionStorage.fyMsg = T("s.updated");
						} catch (e) {
							if (typeof privateApi.diagnostic === "function") privateApi.diagnostic("core.storage_failed");
						}
						const result = k.result(out, {}, T("s.restarting"), back);
						if (k.bounded) page.focusBack();
						return result;
					}
					k.result(out, r, "", back, r.error ? page.supportError(r.error, "loader_update_failed") : undefined);
				},
			);
		const identity = c =>
			[
				T("s.candidate", { tag: c.tag, c: String(c.commit || "").slice(0, 7) }),
				day(c.published) && T("s.published", { d: day(c.published) }),
			]
				.filter(Boolean)
				.join(", ");
		const updateAsk = () => {
			if (!checkedCandidate(cand)) return check(null, updateAsk);
			const selected = { tag: cand.tag, commit: cand.commit };
			return k.ask(
				T("s.update_title"),
				[
					cand ? identity(cand) : T("s.update_nocheck"),
					kept() && T("s.kept_next"),
					lres && lres.downgrade && T("v.limits"),
					lres && lres.notes && T("s.notes_head") + "\n" + lres.notes,
				]
					.filter(Boolean)
					.join("\n\n"),
				[[T("s.update_now"), () => loaderUpdate(false, selected), { primary: true }]],
				back,
			);
		};
		const finish = (method, title, okKey, arg) =>
			k.work(
				title,
				() => call(method, arg),
				(r, out) =>
					k.result(out, r, T(okKey), back, r.error ? page.supportError(r.error, method + "_failed") : undefined),
			);
		/* What the page shows about the last check. */
		const view = () => {
			const state = lres && lres.state;
			const installed = (info && info.version) || (window.FY_RUNTIME || {}).version;
			const commit = page.data.loader.commit || T("c.unknown");
			return {
				candidate: cand,
				ready: state === "update",
				failed: !!line || state === "error",
				status:
					line ||
					(state === "current"
						? T("s.current")
						: state === "update"
							? T(lres.downgrade ? "s.older" : "s.update_avail")
							: state === "error"
								? T("s.check_failed", { msg: lres.msg })
								: T("s.not_checked")),
				installed: installed ? T("s.installed", { v: installed, c: commit }) : T("s.installed_c", { c: commit }),
				offered: cand ? identity(cand) : T("s.not_checked"),
			};
		};
		const history = () =>
			k.versions("_loader", T("s.history"), back, (install, cancel) => {
				if (!kept()) return install();
				return k.ask(T("s.next_title"), T("s.kept_next"), [[T("s.kept_go"), install, { primary: true }]], cancel);
			});
		/* This cannot be undone, so it asks first, like going back does. */
		const removeKept = () =>
			k.ask(
				T("s.kept_title"),
				T("s.kept_goes"),
				[[T("s.done"), () => finish("loader_done", T("s.working"), "s.done_ok"), DANGER]],
				back,
			);
		/* The one way back that is offered: to the kept version or, while no working one is kept, to Framey 1.0.1. */
		const older = () => {
			const v = page.data.loader.first;
			if (!v && !kept()) return null;
			const ask = (title, text, yes, arg) => () =>
				k.ask(title, text, [[yes, () => finish("loader_roll", T("s.rolling"), "s.rolled", arg), DANGER]], back);
			return {
				said: kept() ? T("s.kept") : T("s.first_kept", { v }),
				name: v ? T("s.first", { v }) : T("s.rollback"),
				sub: v ? T("s.first_sub") : T("s.rollback_sub"),
				goBack: v
					? ask(T("s.first_title", { v }), T("s.first_text", { v }), T("s.first_go"), "first")
					: ask(T("s.rollback_title"), T("s.rollback_text"), T("s.rollback")),
			};
		};
		return { view, check, updateAsk, history, removeKept, older };
	};
})();
