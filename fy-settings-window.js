/* The Settings pages as they look in the Framey window. Each group is one screen of rows. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.windowKit || privateApi.settingsWindow) return;
	const { T, col, tx, openReport, GREY, BAD, WARN, TITLE } = privateApi.kit;
	privateApi.settingsWindow = (page, parts) => {
		const { k } = page;
		const { row } = page.window;
		const { btn } = k;
		const about = (name, sub, text) =>
			row(name, sub, () => k.show(tx(TITLE, name), col("#fff", text), btn("c.back", page.home)));
		const onOff = on => T(on ? "s.state_on" : "s.state_off");

		const updates = ({ prefs, loader, support }) => {
			const now = parts.updates.view(),
				older = parts.updates.older(),
				early = prefs.test_versions === true || prefs.channel === "prerelease";
			return [
				col(now.failed ? BAD : "#fff", now.status, 20, true),
				col(GREY, now.installed),
				now.candidate && col(GREY, now.offered),
				now.candidate && now.candidate.prerelease && col(WARN, now.candidate.label || T("s.prerelease")),
				older && col(GREY, older.said),
				older && row(older.name, older.sub, older.goBack),
				loader.kept && row(T("s.done"), T("s.done_sub"), parts.updates.removeKept),
				now.candidate &&
					row(T("s.notes"), T("s.notes_sub"), () =>
						k.notes("_loader", now.candidate.tag, T("s.notes_title", { tag: now.candidate.tag }), page.home),
					),
				row(T("s.history"), T("s.history_sub"), parts.updates.history),
				about(
					T("s.channel"),
					early ? T("s.channel_early") : T("s.channel_stable"),
					T("s.ch_ro", { channel: early ? "prerelease" : "stable" }),
				),
				now.ready
					? btn(T("s.update"), parts.updates.updateAsk, { primary: true })
					: btn(T("s.check"), () => parts.updates.check(null), { primary: true }),
				now.failed && k.reportButton(support),
			];
		};
		const preferences = ({ prefs, state, auto, developer }) => [
			parts.pref(T("s.auto"), "autocheck", prefs.autocheck === true, page.back),
			col(auto.failed ? WARN : GREY, auto.text),
			parts.pref(T("s.notify_loader"), "notify_loader", prefs.notify_loader === true),
			parts.pref(T("s.notify_plugins"), "notify_plugins", prefs.notify_plugins === true),
			developer && parts.developer && row(T("s.dev_open"), T("s.dev_sub"), parts.developer),
			about(
				T("s.safe_about"),
				onOff(state.safe === true),
				T("s.safe_text") + "\n\n" + T("s.safe_ro", { state: T(state.safe === true ? "s.on" : "s.off") }),
			),
			about(T("s.dev_about"), onOff(developer), T("s.dev_ro", { state: T(developer ? "s.on" : "s.off") })),
			col(GREY, T("s.lang")),
		];
		const help = ({ damage, support }) => [
			damage === "corrupt" && col(BAD, T("sd.corrupt")),
			damage === "unreadable" && col(BAD, T("sd.unreadable")),
			col("#fff", T("s.trust")),
			row(T("s.panel"), T("s.panel_sub"), parts.openPanel),
			row(T("s.reload"), T("s.reload_sub"), parts.reload),
			damage === "corrupt" && btn(T("sd.repair"), parts.repair, { primary: true }),
			btn(T("c.report"), () => openReport(support)),
		];
		const unavailable = () => [col(GREY, T("c.unavailable"))];
		const GROUPS = {
			Updates: ["s.g_updates", data => (parts.updates ? updates(data) : unavailable())],
			Preferences: ["s.g_preferences", preferences],
			Decky: ["s.g_decky", () => parts.decky()],
			Maintenance: ["s.g_maintenance", () => parts.upkeep()],
			Worker: ["s.g_worker", () => parts.memory()],
			Support: ["s.g_support", help],
		};
		return (name, data) => {
			const [title, build] = GROUPS[name] || GROUPS.Support;
			page.window.show(T(title), build(data));
		};
	};
})();
