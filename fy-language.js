/* The page to choose the language of Framey's own words. Framey brings this file only when the page is opened.
   Front door: core.homeLanguage(ui, back, found) shows it, where found is the service's answer to language_list. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit || core.homeLanguage) return;
	const { PER_PAGE, add, call, inEnglish, list, node, text } = core.homeKit,
		T = core.word;
	/* One text may have several forms, for one and for many, and not every language has the same ones. */
	const count = keys => new Set(keys.map(key => String(key).replace(/_(zero|one|two|few|many|other)$/, ""))).size;
	core.homeLanguage = (ui, back, found) => {
		const { about, act, foot, pager, report, row, rows, said, show, top, wait } = ui;
		const all = count(core.wordsIn("en"));
		const languages = [
			{ code: "en", name: "English", english: true, share: 100 },
			...list(found.languages).map(x => ({
				code: x.code,
				name: text(x.name, 40),
				reader: text(x.read_by, 80),
				share: Math.min(100, Math.floor((count(x.keys) / all) * 100)),
			})),
		];
		const chosen = found.chosen || "en";
		const origin = x => (x.english ? T("l.own") : x.reader ? T("l.read_by", { name: x.reader }) : T("l.machine"));
		const page = (at = 0) => {
			const damaged = Array.isArray(found.damaged) ? found.damaged : [];
			const note = damaged.length
				? said(T("l.damaged", { code: damaged[0] }), "bad")
				: languages.length === 1 && said(T("l.none"));
			show(
				[
					top(back, [T("l.title"), inEnglish("l.title")].filter(Boolean).join(" · ")),
					rows(
						...languages.slice(at * PER_PAGE, at * PER_PAGE + PER_PAGE).map((x, i) => {
							const tag = x.code === chosen ? T("l.in_use") : x.share < 100 ? x.share + "%" : "";
							return row(
								{ name: x.name, sub: origin(x), plain: true, tag, tagTone: x.code === chosen ? "good" : "soft" },
								at * PER_PAGE + i,
								() => one(x, () => page(at)),
							);
						}),
					),
					foot(note, pager(at, Math.ceil(languages.length / PER_PAGE), page, !!note)),
				],
				back,
			);
		};
		const one = (x, home, wrong = "") => {
			const use = () =>
				wait(
					call("language_set", { code: x.code }),
					/* The service now loads the whole window again, and it opens where it was. */
					() => ui.remember({ tab: "settings", section: "language" }),
					error => one(x, home, error),
					T("l.not_changed"),
				);
			const lines = [
				!x.english && T(x.reader ? "l.about_read" : "l.about_machine", { name: x.reader }),
				x.share < 100 && T("l.share", { share: x.share }),
				!x.english && T("l.still_english"),
			].filter(Boolean);
			show(
				[
					top(home, x.name),
					about(
						{ name: x.name, plain: true },
						0,
						x.english && origin(x),
						"soft",
						...lines.map(line => node("fyh-text fyh-why", line)),
					),
					wrong && add(node("fyh-foot"), said(wrong, "bad")),
					foot(
						x.code !== chosen && act(T("l.use"), use, "fyh-go"),
						!x.english && act(T("l.correct"), () => report(T("l.reads_wrong", { name: x.name }), "language_words")),
					),
				],
				home,
			);
		};
		page();
	};
})();
