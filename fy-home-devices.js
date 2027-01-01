/* Devices at home in Framey's window: the list of what is there, the number pad, the question before a plugin may use one,
   and taking it back. Front door: core.homeDevices.choose(plugin, key), which a plugin reaches as api.home.choose, and
   core.homePages.devices(ui), which gives wanted(), open() and manage(). The service's side is fy_home_ask.py. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	const kit = core && core.homeKit;
	if (!kit || core.homeDevices) return;
	const { add, call, cutOff, failure, list, node, text } = kit;
	const T = core.word;
	const PER_PAGE = 3,
		SETTLE = 500;
	const style = document.createElement("style");
	style.dataset.fy = "core";
	style.textContent = `
.fyh-who{flex:none;margin:4px 14px;color:#a9a9bd;line-height:26px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.fyh-pad{flex:none;display:grid;grid-template-columns:repeat(5,1fr);gap:8px;padding:12px 14px 0}
.fyh-pad .fyh-b{justify-content:center;background:#1d1d2b;font-size:28px;font-weight:600}
.fyh-pad .fyh-wide{grid-column:span 3;font-size:22px}
.fyh-typed{flex:none;display:flex;padding:8px 14px 0}
.fyh-typed .fyh-field{font-size:28px}
.fyh-kept{padding:0 14px}
.fyh-rest{flex:1}
.fyh-q{flex:none;padding:2px 14px 0;font-size:22px;line-height:30px;font-weight:600;overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden}
.fyh-q+.fyh-sub{flex:none;padding:0 14px;font-size:20px;line-height:26px}
.fyh-notes{flex:none;margin:6px 14px 0;padding:8px 16px 10px;border-radius:22px;background:#1d1d2b;font-size:19px;line-height:24px}
.fyh-notes>div{overflow-wrap:anywhere}
.fyh-notes>div+div{margin-top:5px}`;
	document.head.append(style);

	const refusal = (code, message) => Object.assign(new Error(message), { code });
	/* The one question under way: {id, key, resolve, reject}. */
	let asking = null;
	const end = (how, value, back) => {
		const was = asking;
		asking = null;
		if (!was) return;
		if (back) framey.open(was.id);
		was[how](value);
	};
	/* A question comes only from a press that a person has just made on the plugin's own page. One press is good for one
	   question, so that "Not now" or opening the page does not bring the next one. */
	const LASTS = 5000;
	let press = null,
		byKey = false;
	/* A browser makes a click of its own from a key on a button (detail 0). Those two are one press, and so is a key held
	   down, which repeats both. */
	const listen = event => {
		const key = event.type === "keydown";
		if ((key && !["Enter", " "].includes(event.key)) || !__trusted(event, true)) return;
		const fromKey = byKey && !key && event.detail === 0;
		byKey = key;
		if (fromKey || event.repeat) return;
		const page = core.shell?.panel.querySelector('[role="tabpanel"]');
		press = page && page.contains(event.target) ? { id: core.shell.owner(), at: performance.now() } : null;
	};
	["click", "keydown"].forEach(type => window.addEventListener(type, listen, true));
	core.onEnd(() => ["click", "keydown"].forEach(type => window.removeEventListener(type, listen, true)));
	const pressed = id => {
		const was = press;
		press = null;
		return !!was && was.id === id && performance.now() - was.at < LASTS;
	};
	const choose = (id, key) =>
		new Promise((resolve, reject) => {
			if (asking) return reject(refusal("busy", T("hv.framey_is_already_asking")));
			if (!core.singleWindow() || !framey.pages.home)
				return reject(refusal("no_window", T("hv.this_needs_frameys_own_window")));
			if (framey.panelOpen === false || core.shell.owner() !== id)
				return reject(refusal("not_shown", T("hv.ask_while_your_page_is_on_the_screen")));
			if (!pressed(id)) return reject(refusal("needs_press", T("hv.ask_when_a_button_is_pressed")));
			asking = { id, key: String(key), resolve, reject };
			framey.open("#home");
		});
	core.homeDevices = Object.freeze({ choose });

	core.homePages = core.homePages || {};
	core.homePages.devices = ui => {
		const { act, alive, button, foot, iconButton, now, onLeave, pager, problem, row, rows, said, top, wait } = ui;
		const no = () => end("resolve", null, true);
		/* Close, a tab or another window: whoever leaves without an answer has not said yes. From one screen of the question
		   to the next it stays open. */
		const keep = () => {
			const mine = asking;
			if (!mine) return;
			mine.on = true;
			onLeave(() => {
				mine.on = false;
				setTimeout(() => asking === mine && !mine.on && !mine.sent && end("resolve", null), 0);
			});
		};
		const show = (nodes, back) => {
			const at = ui.show(nodes, back);
			keep();
			return at;
		};
		const trouble = (title, error, back) => {
			problem(title, error, back);
			keep();
		};
		const request = more => ({ id: asking.id, key: asking.key, ...more });
		/* A very long name ends in "…". In the question the address below it says which device it is. */
		const brief = value => (text(value).length > 32 ? text(value, 31).trim() + "…" : text(value));
		const plain = (x, about) =>
			text(x.name) && x.name !== x.address ? T("hv.quoted", { name: brief(x.name) }) : about;

		const open = () => {
			const at = show([top(no, T("hv.devices_at_home")), node("fyh-none fyh-late", T("hv.one_moment"))], no);
			return call("home_ask", request()).then(who => {
				if (!alive(at)) return;
				if (who.error) return end("reject", refusal(text(who.code) || "home_failed", failure(who)), true);
				return search(who);
			});
		};
		/* A label that the title has no room for stands in the line below. */
		const title = who =>
			text(who.label).length <= 20 ? T("hv.choose_label", { what: text(who.label) }) : T("hv.choose_a_device");
		const wants = who => node("fyh-who", T("hv.asks_for", { name: brief(who.plugin), what: text(who.label, 40) }));
		const typing = (who, back) => act(T("hv.type_its_address"), () => type(who, text(who.begins, 16), back));
		const home = () => ui.pages.plugins.open();
		const search = who => {
			if (!asking) return home();
			const bar = node("fyh-bar");
			bar.append(document.createElement("i"));
			bar.setAttribute("role", "progressbar");
			bar.setAttribute("aria-label", T("hv.looking_for_devices"));
			const at = show(
				[
					top(no, title(who)),
					wants(who),
					add(node("fyh-about"), node("fyh-text", T("hv.looking_for_devices_in_your_home_network")), bar),
					foot(
						act(T("hv.not_now"), no),
						typing(who, () => search(who)),
					),
				],
				no,
			);
			const mine = request();
			let looking = true;
			onLeave(() => looking && call("home_search", { ...mine, stop: true }));
			return call("home_search", mine).then(reply => {
				looking = false;
				if (alive(at)) found(who, reply, 0);
			});
		};
		const found = (who, reply, at, message = "") => {
			if (!asking) return home();
			const devices = list(reply.devices),
				pages = Math.ceil(devices.length / PER_PAGE),
				again = (to, error) => found(who, reply, to, error);
			const none =
				reply.error || reply.searched === false
					? T("hv.framey_cannot_search_on_this_headset")
					: T("hv.no_device_announced_itself");
			show(
				[
					top(no, title(who), pages > 1 && iconButton("update", T("hv.search_again"), () => search(who))),
					message ? node("fyh-who fyh-bad", message) : wants(who),
					devices.length
						? rows(
								...devices
									.slice(at * PER_PAGE, (at + 1) * PER_PAGE)
									.map((x, i) =>
										row({ name: text(x.name, 40), sub: text(x.address, 40) }, i, () =>
											look(who, { at: text(x.host, 80), address: x.address, name: x.name }, error => again(at, error)),
										),
									),
							)
						: add(node("fyh-about"), node("fyh-text fyh-why", none)),
					foot(
						pages < 2 && act(T("hv.search_again"), () => search(who)),
						typing(who, () => again(at)),
						pager(at, pages, again, true),
					),
				],
				no,
			);
		};
		/* `again` shows the screen it began on, with the words of a failure if there was one. */
		const look = (who, what, again) =>
			wait(
				call("home_look", request(what)),
				seen => question(who, seen, () => again()),
				error => {
					again(error);
					const line = ui.failedLine(error);
					if (line && cutOff(line)) trouble(title(who), error, () => again());
				},
			);

		const KEYS = [..."1234567890", [".", T("hv.dot")], [":", T("hv.colon")], ["", T("hv.delete")]];
		const type = (who, begun, back, message = "") => {
			if (!asking) return home();
			const field = document.createElement("input");
			field.className = "fyh-field";
			field.dataset.fy = "";
			field.setAttribute("aria-label", T("hv.address"));
			field.inputMode = "decimal";
			field.maxLength = 21;
			field.value = begun;
			const note = said(message || " ", message ? "bad" : "soft");
			const next = () => look(who, { at: field.value.trim() }, error => type(who, field.value, back, error));
			/* In braces: a handler that gives back false makes the browser drop the letter. */
			field.onkeydown = ev => {
				if (ev.key === "Enter" && ev.isTrusted) next();
			};
			const pad = node("fyh-rows fyh-pad");
			KEYS.forEach(([key, name = key]) => {
				const e = button(
					"",
					name,
					() => {
						field.value = key ? (field.value + key).slice(0, field.maxLength) : field.value.slice(0, -1);
						note.textContent = " ";
					},
					node("", key || name),
				);
				if (!key) e.className += " fyh-wide";
				pad.append(e);
			});
			show(
				[
					top(back, T("hv.type_its_address")),
					wants(who),
					add(node("fyh-typed"), field),
					pad,
					foot(act(T("hv.next"), next, "fyh-go"), note),
				],
				back,
			);
		};

		const question = (who, seen, back) => {
			const strict = seen.router === true || seen.sure !== true,
				name = brief(who.plugin),
				since = performance.now(),
				device = plain(seen, seen.router ? T("hv.your_router") : T("hv.this_device"));
			/* Neither answer counts in the first half second: a second press belongs to the screen before. */
			const calm = run => () => performance.now() - since >= SETTLE && run();
			const allow = () => {
				const mine = asking,
					at = now();
				if (!mine) return home();
				mine.sent = true;
				const chosen = { name: text(seen.name, 40) },
					sent = call("home_answer", request({ ticket: seen.ticket, strict }));
				/* The plugin hears what the service did, also when the window was closed meanwhile. */
				sent.then(reply => {
					mine.sent = false;
					if (!alive(at)) end("resolve", reply.error ? null : chosen);
				});
				return wait(
					sent,
					() => end("resolve", chosen, true),
					error => trouble(T("hv.nothing_was_allowed"), error, back),
					T("hv.nothing_was_allowed"),
				);
			};
			const says = text(who.why, 60) && node("fyh-says", T("hv.it_says", { why: text(who.why, 60) }));
			const notes = add(
				node("fyh-notes"),
				seen.router
					? node("fyh-bad", T("hv.this_is_your_router"))
					: strict && node("fyh-ask", T("hv.framey_cannot_tell_for_certain_which_device_this_is")),
				node("", T("hv.the_plugin_may_do_whatever_the_device_allows")),
				says,
				!seen.encrypted
					? node("fyh-soft", T("hv.not_encrypted_others_at_home_could_read_along"))
					: seen.own_certificate && node("fyh-soft", T("hv.the_device_vouches_for_itself_as_many_do")),
				node(
					"fyh-soft",
					name.length <= 16 ? T("hv.take_it_back_any_time", { name }) : T("hv.take_it_back_any_time_this_plugin"),
				),
			);
			show(
				[
					top(back, strict ? T("hv.look_twice") : T("hv.allow_this")),
					node("fyh-q", T("hv.let_it_use", { name, device })),
					node("fyh-sub", T("hv.address_and_port", { address: text(seen.address, 40), port: seen.port })),
					notes,
					foot(
						act(T("hv.not_now"), calm(no)),
						act(
							strict ? T("hv.allow_anyway") : T("hv.allow"),
							calm(allow),
							(strict ? "fyh-stop" : "fyh-go") + " fyh-hand",
						),
					),
				],
				back,
			);
		};

		/* What one plugin may use, under More on its page: devices at home, and files and folders the person picked. */
		const asksHome = x => Object.keys(kit.obj(x.home)).length > 0;
		const label = x =>
			x.picked
				? T(asksHome(x) ? "hv.what_it_may_use" : "hv.files_and_folders")
				: asksHome(x)
					? T("hv.devices_at_home")
					: "";
		const folderOf = f => {
			const files = Array.isArray(f.files) ? f.files : null,
				name =
					files?.length === 1
						? files[0]
						: files
							? T("hv.count_files_in", { count: files.length, name: f.name })
							: f.name;
			const where = f.here ? text(f.where, 200) : T("hv.not_there_now");
			return {
				name: text(name, 200).replace(/(?!\u200d)[\p{C}]/gu, "\ufffd"),
				about: T(f.write ? "hv.read_and_change" : "hv.read_only") + " · " + where,
				forget: ["files_drop", { root: f.root }],
			};
		};
		const deviceOf = d => ({
			name: text(d.name, 40),
			about: [text(d.label, 40), text(d.address, 40)].filter(Boolean).join(" · "),
			forget: ["home_forget", { key: d.key }],
		});
		const manage = (x, back, message = "", page = 0) => {
			const at = ui.hold();
			const name = brief(x.name) || x.id,
				title = label(x);
			const ask = (wanted, method) => (wanted ? call(method, { id: x.id }) : {});
			return Promise.all([ask(asksHome(x), "home_list"), ask(x.picked, "files_kept")]).then(([home, files]) => {
				if (!alive(at)) return;
				const kept = [...list(home.devices).map(deviceOf), ...list(files.picked).map(folderOf)],
					pages = Math.max(1, Math.ceil(kept.length / PER_PAGE)),
					now = Math.min(page, pages - 1),
					fault = [home, files].find(reply => reply.error);
				const drop = it =>
					wait(
						call(it.forget[0], { id: x.id, ...it.forget[1] }),
						() => manage(x, back, T("hv.removed"), now),
						error => problem(title, error, () => manage(x, back)),
						T("hv.was_not_removed", { name: it.name }),
					);
				const none = x.picked ? "hv.may_use_nothing" : "hv.may_use_no_device";
				const own = x.picked ? "hv.its_own_python_program_can_open_files_without" : null;
				ui.show(
					[
						top(back, title),
						node("fyh-who", fault ? failure(fault) : T(kept.length ? "hv.may_use" : none, { name })),
						rows(
							...kept.slice(now * PER_PAGE, (now + 1) * PER_PAGE).map(it =>
								add(
									node("fyh-row fyh-kept"),
									add(node("fyh-words"), node("fyh-name", it.name), node("fyh-sub", it.about)),
									button("fyh-act", T("hv.remove_name", { name: it.name }), () => drop(it), node("", T("hv.remove"))),
								),
							),
						),
						x.has_backend && node("fyh-who", T(own || "hv.its_own_python_program_can_reach_devices_at_home_without")),
						message || pages > 1
							? foot(
									said(message),
									pager(now, pages, to => manage(x, back, "", to), !!message),
								)
							: node("fyh-rest"),
					],
					back,
				);
			});
		};
		return { wanted: () => !!asking && !asking.on, open, label, manage, now };
	};
})();
