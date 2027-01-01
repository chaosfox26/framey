/* Every version of a plugin: the list, and one of them with its day, its news and its button. Framey brings this file
   only when somebody opens the page. The service's side is fy_versions.py.
   Front door: core.homeVersions(ui, x, {back, where, failed, clean, goBack}). x is the plugin, "where" the list that a
   page of the Store names for one that is not installed. goBack(x, failed) is what a plugin's own page does as well.
   With "clean" it puts the version that is here back at once, and shows the list only when that cannot be done. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit || core.homeVersions) return;
	const { PER_PAGE, call, failure, list, node, obj, text } = core.homeKit,
		T = core.word;

	/* Three lines have room above three rows, also in a small window. */
	const style = document.createElement("style");
	style.dataset.fy = "core";
	style.textContent = ".fyh-who.fyh-lead{-webkit-line-clamp:3}";
	document.head.append(style);

	const dayOf = day => {
		const at = /^\d{4}-\d\d-\d\d$/.test(day) ? Date.parse(day) : NaN;
		const form = { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" };
		return at >= 0 ? new Date(at).toLocaleDateString(core.dates && core.dates(), form) : "";
	};
	const nameOf = one => text(one.version, 60) || T("vs.no_number");
	/* What is said of it anywhere. Whether it worked is only known of the copy from before. */
	const marks = one =>
		[
			dayOf(one.day),
			one.newest && T("vs.newest"),
			one.test && T("vs.test_version"),
			one.kept && T(one.worked ? "vs.worked_here" : "vs.failed_here"),
		].filter(Boolean);

	core.homeVersions = (ui, x, { back, where = {}, failed, clean, goBack }) => {
		const { about, act, foot, pager, problem, reader, row, rows, show, top, wait } = ui;
		const name = text(x.name, 80) || x.id;
		let found = { versions: [] },
			page = 0;
		/* The rows. A sentence above them takes the place of one. */
		const choose = (at = page, wrong = "") => {
			const lead = wrong
					? [wrong]
					: [found.stays && T("vs.stays", { v: text(found.version, 60) }), core.say(text(found.note, 300))].filter(
							Boolean,
						),
				size = PER_PAGE - (lead.length ? 1 : 0),
				all = found.versions,
				count = Math.max(1, Math.ceil(all.length / size));
			page = Math.max(0, Math.min(at, count - 1));
			const again = page === count - 1 && found.more > 0 && act(T("vs.older_ones"), older);
			return show(
				[
					top(back, T("vs.versions")),
					lead.length > 0 && node("fyh-who fyh-lead fyh-" + (wrong ? "bad" : "soft"), lead.join(" ")),
					rows(
						...all.slice(page * size, page * size + size).map((one, i) => {
							const why = (!one.fits || one.kept) && !one.here && core.say(text(one.why, 300));
							return row(
								{
									name: nameOf(one),
									sub: why || marks(one).join(" · "),
									tone: why ? "ask" : "",
									icon: one.here ? "good" : one.kept ? "undo" : "layers",
									plain: !one.here,
									tag: one.here && T("ht.installed"),
								},
								page * size + i,
								() => open(one),
							);
						}),
					),
					foot(
						again,
						pager(page, count, to => choose(to), !!again),
					),
				],
				back,
			);
		};
		const load = (wrong, atOnce) =>
			wait(
				call("versions_list", { id: x.id, ...where }),
				reply => {
					found = { ...reply, versions: list(reply.versions) };
					const here = atOnce && found.versions.find(one => one.here);
					if (here && here.fits) return take(here);
					/* The note says more often why, for example that there is no connection. */
					choose(0, wrong || (here && core.say(text(found.note, 300) || text(here.why, 300))));
				},
				error => problem(name, error, back, () => load(wrong, atOnce), x, "versions_not_read"),
			);
		const older = () =>
			wait(
				call("versions_list", { id: x.id, ...where, more: found.more }),
				reply => {
					const next = list(reply.versions).map(one => ({ ...one, page: found.more })),
						here = page,
						/* A row that Framey made itself goes once the maker's own row for that copy is there. */
						named = one => one.key === "kept" && next.some(o => o.here === one.here && o.kept === one.kept);
					found = { ...found, more: reply.more, versions: [...found.versions.filter(one => !named(one)), ...next] };
					choose(next.length ? here + 1 : here);
				},
				error => choose(page, error),
			);
		/* The Store shows how far it is and offers Cancel. What only this page can answer comes back here. */
		const take = (one, programs) => {
			const arg = { id: x.id, ...where, key: one.key, identity: one.identity };
			if (one.page) arg.page = one.page;
			if (programs) arg.programs = programs;
			const answered = reply => {
				if (reply.code === "programs_first") askFirst(one, obj(reply.programs));
				else if (reply.code === "stale_catalog") load(failure(reply));
				else if (reply.code === "cancelled") choose();
				else return false;
				return true;
			};
			const request = () => call("versions_take", arg);
			const from = clean ? back : () => open(one);
			return ui.pages.store.install({ ...x, installed: !!found.version }, 0, from, request, answered);
		};
		/* It needs a program that does not come with it. The yes counts for exactly the ones named here. */
		const askFirst = (one, asked) => {
			const again = () => open(one),
				words = (Array.isArray(asked.words) ? asked.words : []).map(line => core.say(text(line, 600))).join("\n\n"),
				yes = () =>
					act(
						T("vs.fetch_too"),
						() =>
							take(
								one,
								list(asked.needs).map(need => text(need.sha256, 64)),
							),
						"fyh-go fyh-slow",
					);
			return reader(nameOf(one), words, again, yes);
		};

		const open = one => {
			const news = text(one.notes, 600),
				/* A withdrawn one that lies here can be used all the same, and still says why it was withdrawn. */
				why = core.say(text(one.why, 300)),
				/* The number alone does not say which way it goes when two cannot be compared, so the place in the list does. */
				at = found.versions.indexOf(one),
				here = found.versions.findIndex(each => each.here),
				/* A kept one that is newer than the one here takes updates. */
				stays = !one.newest && !one.here && (here < 0 || at > here),
				means = one.here
					? T("vs.again_means")
					: [one.kept ? T("vs.kept_means") : stays && here >= 0 && T("vs.gets_todays"), stays && T("vs.stays_then")]
							.filter(Boolean)
							.join(" ") || (here >= 0 ? T("vs.settings_stay") : T("press.trust"));
			let main = null;
			if (one.kept) main = act(T("vs.use_this"), () => goBack(x, failed), "fyh-go");
			else if (one.fits) main = act(T(one.here ? "vs.put_it_back" : "ht.install"), () => take(one), "fyh-go fyh-slow");
			return show(
				[
					top(() => choose(), name),
					about(
						{ name: nameOf(one), icon: one.here ? "good" : one.kept ? "undo" : "layers" },
						0,
						[one.here && T("ht.installed"), ...marks(one)].filter(Boolean).join(" · "),
						"soft",
						news && node("fyh-text fyh-whole", news),
						why && node("fyh-text fyh-why fyh-ask", why),
						(!why || one.kept) && node("fyh-text fyh-why fyh-soft", means),
					),
					foot(main, news.length > 220 && act(T("ht.read_more"), () => reader(nameOf(one), news, () => open(one)))),
				],
				() => choose(),
			);
		};
		show([top(back, T("vs.versions")), node("fyh-none fyh-late", T("h.loading"))], back);
		return load("", clean);
	};
})();
