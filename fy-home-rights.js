/* The switch "Administrator rights" of a plugin, with its orange warning. The service does the work, in fy_admin_window.py.
   Front door: core.homeRights(ui) gives card(x, again, failed) for the card of an installed plugin and mark(x) for the
   Store, and core.rightsStrip(id) the same switch for the top of the plugin's own page. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit) return;
	const { add, call, failure, node, obj, text, trustedName } = core.homeKit;
	const T = core.word;
	const LOOK = 4000;

	const style = document.createElement("style");
	style.dataset.fy = "core";
	style.textContent = `
.fyh-rights{display:flow-root;margin-top:12px;padding:8px 6px 12px 18px;border-radius:22px;background:#1d1d2b;font-size:19px;line-height:24px}
.fyh-rights>.fyh-sw{float:right;margin-left:6px;height:64px}
.fyh-rights b{display:block;padding-top:6px;font-size:21px;line-height:28px;font-weight:600}
.fyh-rights :is(b,.fyh-warn){color:#ff9f43}
.fyh-rights .fyh-soft{padding-right:12px}
.fyh-over:empty{display:none}
.fyh-rights.fyh-strip{flex:none;margin:0 14px 4px;font-size:18px;line-height:22px;font-family:${core.FONT};color:#fff}
`;
	document.head.append(style);

	/* One sentence of its maker or of Framey's list about what this plugin does with the rights, in the chosen language. */
	const does = about => {
		const words = obj(about.does),
			lang = framey.i18n.lang();
		return text(words[lang], 110) || text(words[lang.split("-")[0]], 110) || text(words.en, 110);
	};
	const line = (key, vars) => node("fyh-warn", T(key, vars));
	/* A plugin whose whole backend runs as administrator can do everything. One with a service of its own says what that does. */
	const warning = (about, part) =>
		about.right === "backend" ? line("rights.all_" + part) : line("rights." + part, { does: does(about) });
	/* The warning stands there before the press, and stays while the switch is on. */
	/* `at.page` is above the plugin's own page, and `at.stopped` a plugin that does not run. */
	const words = (about, at) => {
		const wrong = text(about.wrong, 300),
			why = wrong && node("fyh-bad", core.say(wrong));
		if (about.still) return [line("rights.still"), why];
		if (about.on && about.has) return [warning(about, "on"), why];
		if (about.waits === "app") return [line("rights.app")];
		if (about.waits === "setup") return [line("rights.setup")];
		if (about.waits === "now") return [line("rights.coming")];
		if (wrong) return [warning(about, "short"), why];
		if (about.on) return [line("rights.coming")];
		if (about.own) return [line("rights.own")];
		if (about.right === "backend") return [warning(about, at.stopped ? "need" : "off")];
		/* A plugin with an installer of its own may name a command for the terminal on its page. */
		return [warning(about, at.page ? "off_page" : "off")];
	};
	const heading = () => Object.assign(document.createElement("b"), { textContent: T("rights.title") });
	const block = (about, control, at) => {
		const e = add(node("fyh-rights"), control, heading(), ...words(about, at));
		e.setAttribute("role", "group");
		e.setAttribute("aria-label", T("rights.title"));
		return e;
	};
	const turn = (id, on) => call(on ? "admin_on" : "admin_off", id);
	/* The App is on another device, so the switch may begin to count while it is on screen. "status" lets the service go on. */
	const follow = (id, about, changed) => {
		if (!about.on || (about.has && !about.still)) return () => {};
		let timer;
		const look = async () => {
			if (framey.panelOpen !== false) {
				await call("status");
				const now = await call("admin_state", id);
				if (!now.error && JSON.stringify(now) !== JSON.stringify(about)) return timer && changed();
			}
			if (timer) timer = setTimeout(look, LOOK);
		};
		timer = setTimeout(look, LOOK);
		return () => {
			clearTimeout(timer);
			timer = 0;
		};
	};

	core.homeRights = ui => {
		const { alive, now, toggle, wait } = ui;
		return {
			/* Nothing for a plugin that wants no such rights. again() shows its card anew, with what is true then. */
			card(x, again) {
				const about = obj(x.administrator),
					name = trustedName(x);
				if (!about.right) return null;
				if (about.refused) return node("fyh-text fyh-why fyh-soft", core.say(text(about.refused, 300)));
				const press = on =>
					wait(
						turn(x.id, on),
						() => again(),
						error => {
							const at = now();
							/* The card says it itself when the service kept the reason. It does not for "busy". */
							call("admin_state", x.id).then(kept => alive(at) && again(text(kept.wrong) ? "" : error));
						},
						T(on ? "rights.not_given" : "rights.not_taken", { name }),
					);
				return block(about, toggle(T("rights.title"), about.on, press, false, "fyh-hand"), { stopped: !!x.fail });
			},
			/* What the card's page has to run while it is shown. */
			follow: (x, again) => follow(x.id, obj(x.administrator), again),
			/* Before the install: the same colour and the same sentence, and that it is off at first. */
			mark(x) {
				const raw = x.administrator,
					about = typeof raw === "string" ? { right: raw } : obj(raw);
				if (!about.right && !about.service) return null;
				return add(node("fyh-rights"), heading(), warning(about, "store"));
			},
		};
	};

	/* Above a plugin's own page. It fills itself in, and stays empty for a plugin that wants no such rights. */
	core.rightsStrip = (id, changed = () => {}) => {
		const box = node("fyh-over"); // While it is empty it takes no room at all.
		let stop = () => {},
			busy = false;
		const draw = () =>
			call("admin_state", id).then(about => {
				stop();
				if (!box.isConnected) return about;
				if (!about.right || about.refused) {
					box.replaceChildren();
					return about;
				}
				const track = add(node("fyh-track"), document.createElement("i"));
				const control = framey.button("", "", event => {
					if (busy || !__byPerson(event, framey.toast)) return;
					busy = true;
					control.dataset.busy = "true";
					turn(id, !about.on).then(reply => {
						busy = false;
						draw().then(kept => {
							if (reply.error && !text(kept.wrong)) framey.toast(core.say(failure(reply)), 6000);
						});
					});
				});
				control.removeAttribute("style");
				control.className = "fyh-b fyh-sw";
				control.append(track);
				control.setAttribute("role", "switch");
				control.setAttribute("aria-label", T("rights.title"));
				control.setAttribute("aria-checked", String(about.on));
				const strip = block(about, control, { page: true });
				strip.classList.add("fyh-strip");
				/* The page's title may be a name of the person's own, or be the same as one. */
				const called = core.trustedName(id);
				if (called) strip.querySelector("b").after(node("", called));
				box.replaceChildren(strip);
				stop = follow(id, about, draw);
				changed();
				return about;
			});
		draw();
		return { box, stop: () => stop() };
	};
})();
