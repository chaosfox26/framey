/* Devices at home in Framey's window: the list of what is there, the number pad, the question before a plugin may use one,
   and taking it back. Front door: core.homeDevices.choose(plugin, key), which a plugin reaches as api.home.choose, and
   core.homePages.devices(ui), which gives wanted(), open() and manage(). The service's side is fy_home_ask.py. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	const kit = core && core.homeKit;
	if (!kit || core.homeDevices) return;
	const { BESIDE, add, call, failure, list, node, text } = kit;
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
		const page = core.shell.panel.querySelector('[role="tabpanel"]');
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
			if (asking) return reject(refusal("busy", "Framey is already asking"));
			if (!core.singleWindow() || !framey.pages.home)
				return reject(refusal("no_window", "This needs Framey's own window"));
			if (framey.panelOpen === false || core.shell.owner() !== id)
				return reject(refusal("not_shown", "Ask while your page is on the screen"));
			if (!pressed(id)) return reject(refusal("needs_press", "Ask when a button is pressed"));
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
		const plain = (x, about) => (text(x.name) && x.name !== x.address ? "“" + brief(x.name) + "”" : about);

		const open = () => {
			const at = show([top(no, "Devices at home"), node("fyh-none fyh-late", "One moment…")], no);
			return call("home_ask", request()).then(who => {
				if (!alive(at)) return;
				if (who.error) return end("reject", refusal(text(who.code) || "home_failed", failure(who)), true);
				return search(who);
			});
		};
		/* A label that the title has no room for stands in the line below. */
		const title = who => (text(who.label).length <= 20 ? "Choose " + text(who.label) : "Choose a device");
		const wants = who => node("fyh-who", brief(who.plugin) + " asks for " + text(who.label, 40));
		const typing = (who, back) => act("Type its address", () => type(who, text(who.begins, 16), back));
		const home = () => ui.pages.plugins.open();
		const search = who => {
			if (!asking) return home();
			const bar = node("fyh-bar");
			bar.append(document.createElement("i"));
			bar.setAttribute("role", "progressbar");
			bar.setAttribute("aria-label", "Looking for devices");
			const at = show(
				[
					top(no, title(who)),
					wants(who),
					add(node("fyh-about"), node("fyh-text", "Looking for devices in your home network…"), bar),
					foot(
						act("Not now", no),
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
					? "Framey cannot search on this headset. You can type the address of the device."
					: "No device announced itself. Many do not. You can type its address: the device's app or your router shows it.";
			show(
				[
					top(no, title(who), pages > 1 && iconButton("update", "Search again", () => search(who))),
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
						pages < 2 && act("Search again", () => search(who)),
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
				error => (error.length > BESIDE ? trouble(title(who), error, () => again()) : again(error)),
			);

		const KEYS = [..."1234567890", [".", "Dot"], [":", "Colon"], ["", "Delete"]];
		const type = (who, begun, back, message = "") => {
			if (!asking) return home();
			const field = document.createElement("input");
			field.className = "fyh-field";
			field.dataset.fy = "";
			field.setAttribute("aria-label", "Address");
			field.inputMode = "decimal";
			field.maxLength = 21;
			field.value = begun;
			const note = said(message || " ", message ? "bad" : "soft");
			const next = () => look(who, { at: field.value.trim() }, error => type(who, field.value, back, error));
			field.onkeydown = ev => ev.key === "Enter" && ev.isTrusted && next();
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
					top(back, "Type its address"),
					wants(who),
					add(node("fyh-typed"), field),
					pad,
					foot(act("Next", next, "fyh-go"), note),
				],
				back,
			);
		};

		const question = (who, seen, back) => {
			const strict = seen.router === true || seen.sure !== true,
				name = brief(who.plugin),
				since = performance.now(),
				device = plain(seen, seen.router ? "your router" : "this device");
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
					error => trouble("Nothing was allowed", error, back),
					"Nothing was allowed",
				);
			};
			const says = text(who.why, 60) && node("fyh-says", "It says: “" + text(who.why, 60) + "”");
			const notes = add(
				node("fyh-notes"),
				seen.router
					? node("fyh-bad", "This is your router. It controls your whole home network.")
					: strict && node("fyh-ask", "Framey cannot tell for certain which device this is. It could be your router."),
				node("", "The plugin may do whatever the device allows."),
				says,
				!seen.encrypted
					? node("fyh-soft", "Not encrypted: others at home could read along.")
					: seen.own_certificate && node("fyh-soft", "The device vouches for itself, as many do."),
				node("fyh-soft", "Take it back any time: Plugins, " + (name.length <= 16 ? name : "this plugin") + ", More."),
			);
			show(
				[
					top(back, strict ? "Look twice" : "Allow this?"),
					node("fyh-q", "Let " + name + " use " + device + "?"),
					node("fyh-sub", text(seen.address, 40) + ", port " + seen.port),
					notes,
					foot(
						act("Not now", calm(no)),
						act(strict ? "Allow anyway" : "Allow", calm(allow), (strict ? "fyh-stop" : "fyh-go") + " fyh-hand"),
					),
				],
				back,
			);
		};

		/* What one plugin may use, under More on its page. */
		const manage = (x, back, message = "") => {
			const at = ui.hold();
			const name = brief(x.name) || x.id;
			return call("home_list", { id: x.id }).then(reply => {
				if (!alive(at)) return;
				const devices = list(reply.devices);
				const drop = d =>
					wait(
						call("home_forget", { id: x.id, key: d.key }),
						() => manage(x, back, "Removed"),
						error => problem("Devices at home", error, () => manage(x, back)),
						text(d.name, 40) + " was not removed",
					);
				ui.show(
					[
						top(back, "Devices at home"),
						node(
							"fyh-who",
							reply.error
								? failure(reply)
								: name + (devices.length ? " may use:" : " may use no device through Framey."),
						),
						rows(
							...devices.map(d =>
								add(
									node("fyh-row fyh-kept"),
									add(
										node("fyh-words"),
										node("fyh-name", text(d.name, 40)),
										node("fyh-sub", [text(d.label, 40), text(d.address, 40)].filter(Boolean).join(" · ")),
									),
									button("fyh-act", "Remove " + text(d.name, 40), () => drop(d), node("", "Remove")),
								),
							),
						),
						x.has_backend && node("fyh-who", "Its own Python program can reach devices at home without asking."),
						message ? foot(said(message)) : node("fyh-rest"),
					],
					back,
				);
			});
		};
		return { wanted: () => !!asking && !asking.on, open, manage, now };
	};
})();
