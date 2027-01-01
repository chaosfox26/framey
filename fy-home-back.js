/* What a plugin's own page and its dots offer to undo: "Go back", taking updates again, and putting the same version back
   clean. The service's side is fy_version_back.py, and fy_jobs.py for a plugin with a part of the system.
   Front door: core.homeBack(ui, {find, options, versions, restart, comes}) gives earlier(x, failed), stays(x, frozen),
   goBack, goOn, clean(x) and again(x, index, back) for the page, and rows(x, index, failed, half) for its dots. Without this
   file both work, and offer none of it. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit) return;
	const { call, node, obj, text } = core.homeKit,
		{ icon } = core.tools,
		T = core.word;

	/* On the plugin's own page its picture stands under the plugin's. */
	const style = document.createElement("style");
	style.dataset.fy = "core";
	style.textContent = ".fyh-about>.fyh-again{margin:0 -14px}";
	document.head.append(style);

	core.homeBack = (ui, { find, options, versions, restart, comes }) => {
		const { about, act, foot, row, show, top, wait } = ui;
		const nameOf = x => text(x.name, 80) || x.id;
		const goBack = (x, failed) =>
			wait(
				call("versions_back", { id: x.id }),
				({ settings, todays, version }) =>
					find(
						x.id,
						T(settings ? "vs.is_here_with_settings" : todays ? "vs.is_here_with_todays" : "vs.is_here", {
							v: text(version, 60),
						}),
						"soft",
					),
				failed,
				T("hp.did_not_go_back", { name: nameOf(x) }),
			);
		const goOn = (x, failed) =>
			wait(
				call("mod_freeze", { id: x.id, frozen: false }),
				() => find(x.id, T("vs.takes_updates"), "soft"),
				failed,
				T("vs.still_stays", { name: nameOf(x) }),
			);
		/* A plugin with a part of the system, as Fan Control: "rollback" takes that part back too, or leaves both. */
		const whole = (x, index, failed) => {
			const back = () => options(x, index),
				go = () =>
					wait(
						call("rollback", x.id),
						() => find(x.id, T("hp.the_older_version_is_back")),
						failed,
						T("hp.did_not_go_back", { name: nameOf(x) }),
					);
			return show(
				[
					top(back, nameOf(x)),
					about(
						{ name: nameOf(x) },
						index,
						T("hp.go_back_a_version_question"),
						"soft",
						node("fyh-text", T("hp.this_puts_back_the_version_you_had_before_the_last")),
					),
					foot(act(T("c.cancel"), back), act(T("hp.go_back"), go, "fyh-stop")),
				],
				back,
			);
		};
		/* Whether its files can be fetched again. One from a file cannot. */
		const clean = x => !x.own_way && !x.pending && (!x.nosource || comes(x));
		const again = (x, index, back) => {
			const words = { name: T("vs.put_it_back"), sub: T("vs.fetched_again"), icon: "wrench", plain: true };
			const e = row(words, index, () => versions(x, back, undefined, true));
			e.classList.add("fyh-again");
			return e;
		};
		const plain = (at, picture, name, sub, run) =>
			row({ name: T(name), sub: T(sub), icon: picture, plain: true }, at, run);
		return {
			goBack,
			goOn,
			clean,
			again,
			/* The button for the copy from before the last update, where there is one. */
			earlier: (x, failed) =>
				!x.own_way && obj(x.kept).older === true && !x.pending && act(T("hp.go_back"), () => goBack(x, failed)),
			stays: (x, frozen) => !x.own_way && !!obj(frozen)[x.id],
			/* What stands under Update. Two of them are only half as wide where the files can be fetched again. */
			rows(x, index, failed, half) {
				const back = () => options(x, index),
					list = () => versions(x, back),
					start = () => restart(x, failed);
				if (clean(x))
					return [
						again(x, 1, back),
						half(icon("update"), T("hp.restart"), start),
						half(icon("layers"), T("vs.versions"), list),
					];
				const first = plain(1, "update", "hp.restart", "hp.if_it_is_acting_up", start);
				if (!x.own_way) return [first, plain(2, "layers", "vs.versions", "vs.another_or_again", list)];
				const undo = () => whole(x, index, failed),
					tools = () => framey.open("#modules");
				return [
					first,
					x.held
						? plain(2, "undo", "hp.go_back_a_version", "hp.undo_the_last_update", undo)
						: plain(2, "sliders", "hp.more_tools", "hp.versions_order_and_repair", tools),
				];
			},
		};
	};
})();
