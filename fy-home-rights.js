/* Administrator rights of plugins in the window: the one warning, what waits for the Framey App, taking rights back and
   giving them again. The service does the work, in fy_admin_window.py.
   Front door: core.rightsOf(item) says what has to be asked before an install, and what the answer sends.
   core.homeRights(ui) gives waiting(status, back) for the list, and card(x, back, again, update, known) for one
   plugin. update() leads to its newest version, and known says that this one is older. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit) return;
	const { add, call, node, obj, text } = core.homeKit;
	const T = core.word;
	const KNOWN = ["network"];
	const warning = right => T("rights." + (KNOWN.includes(right) ? right : "unknown"));

	/* An update that needs what the plugin has already is an ordinary update, so it is not asked about. */
	core.rightsOf = item => {
		const right = text(item.administrator, 40);
		if (!right) return { asks: false, sends: {} };
		return {
			asks: item.installed_right !== right,
			warning: warning(right),
			sends: { administrator: right, name: text(item.name, 80) },
		};
	};

	core.homeRights = ui => {
		const { act, failedOn, foot, said, show, top, wait } = ui;
		const waiting = (now, back, done) => {
			const name = text(obj(now).name, 80);
			if (!name) return null;
			const wrong = text(now.wrong, 600),
				kind = ["update", "give"].includes(now.kind) ? "_" + now.kind : ""; // An install has the plain words.
			const open = () => {
				const drop = word => () => wait(call("admin_cancel"), () => done(word), failedOn(name, open, back), name);
				show(
					[
						top(back, name),
						add(node("fyh-about"), node("fyh-text fyh-whole", wrong || T("rights.app", { name }))),
						foot(
							wrong
								? act(T("rights.close"), drop(""), "fyh-go")
								: act(T("rights.stop" + kind), drop(T("rights.stopped" + kind))),
						),
					],
					back,
				);
			};
			const word = T(wrong ? "rights.ended" + kind : now.now ? "rights.goes_on" : "rights.waits", { name });
			return { word, button: act(T("rights.what"), open) };
		};
		/* {main, second, words, says}: what the card of an installed plugin shows. Empty for one that needs no right. */
		const card = (x, back, again, update, known) => {
			const right = text(obj(x.administrator).right, 40),
				name = text(x.name, 80) || x.id;
			if (!right) return {};
			/* Rights go only to the newest version, so for an older one the update is the way. */
			const older = { words: T("rights.only_update"), main: act(T("hp.update"), update, "fyh-go") };
			const tooOld = () =>
				show(
					[top(back, name), add(node("fyh-about"), node("fyh-text fyh-whole", older.words)), foot(older.main)],
					back,
				);
			const ask = (wrong = "") =>
				show(
					[
						top(back, name),
						add(node("fyh-about"), node("fyh-text fyh-whole", warning(right))),
						foot(
							act(
								T("rights.give_anyway"),
								() =>
									wait(
										call("admin_give", { id: x.id, name, administrator: right }).then(reply =>
											reply.code === "administrator_other_version" ? { older: true } : reply,
										),
										reply => (reply.older ? tooOld() : again(T("rights.given"))),
										failedOn(name, error => ask(error), back),
										T("rights.not_given", { name }),
										reply => reply.older && [T("rights.not_given", { name }), older.words],
									),
								"fyh-go fyh-hand",
							),
							said(wrong, "bad"),
						),
					],
					back,
				);
			if (x.administrator.has !== true)
				return known ? older : { words: T("rights.without"), main: act(T("rights.give"), () => ask(), "fyh-go") };
			const take = () =>
				wait(
					call("admin_take_back", { id: x.id }),
					() => again(T("rights.taken_back")),
					failedOn(name, error => again(error, "bad"), back),
					T("rights.not_taken_back", { name }),
				);
			return { second: act(T("rights.take_back"), take), says: warning(right) };
		};
		return { waiting, card };
	};
})();
