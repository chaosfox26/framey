/* The Settings page: updates, Decky plugins, the advanced pages and help.
   Front door: open(section), where section may be "updates", "check" (which also looks for a new Framey), "decky",
   "advanced" or "help". */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit) return;
	const { BESIDE, PER_PAGE, UNCHANGED, add, call, failure, list, node, obj, plain, text } = core.homeKit;
	const T = key => framey.i18n.t("core", key);
	const UNREAD = "Could not read your settings";
	/* So many letters fit beside a long button and an arrow. */
	const SHORT = 28;
	/* Turning Decky plugins on can take a minute, and the person may leave and come back meanwhile. So this is kept here
	   and not on one screen: which way it is turning, and how to show the news on the Settings page that is open now. */
	let turning = null,
		decksChanged = () => {};
	core.homePages = core.homePages || {};
	core.homePages.settings = ui => {
		const {
			about,
			act,
			alive,
			card,
			failedOn,
			foot,
			hold,
			loading,
			pager,
			problem,
			remember,
			report: reportProblem,
			row,
			rows,
			said,
			show,
			tab,
			tabsBar,
			tell,
			toggle,
			top,
			wait,
			working,
		} = ui;
		let data = {};
		const openSettings = (section, turned) => {
			const at = loading("settings");
			return Promise.all([
				call("state_get"),
				call("decky_runtime_status", {}),
				call("loader"),
				call("panel_status"),
				call("update_news"),
			]).then(([state, runtime, loader, panel, found]) => {
				if (!alive(at)) return;
				data = { state, runtime, loader, panel, found };
				if (section === "advanced") return advanced(turned === 1 ? 1 : 0);
				const page = { updates, check: lookNow, decky, help }[section] || settings;
				page();
			});
		};
		const at = (section, page) => remember({ tab: "settings", ...(section && { section }), ...(page && { page }) });
		const version = () => text(obj(window.FY_RUNTIME).version, 40);
		const prefs = () => obj(obj(data.state).prefs);
		/* What Framey could not find in Steam, in the service's own words. Empty when all is well. */
		const steamNews = () => {
			const found = list(obj(data.panel).problems)
				.map(x => text(x.message))
				.filter(Boolean);
			return [
				obj(data.panel).inside_steam === true && "Framey opened inside Steam, because its own window did not work.",
				found[0],
				found.length > 1 && "And " + (found.length - 1) + " more.",
			]
				.filter(Boolean)
				.join(" ");
		};
		const readable = () => !!obj(data.state).prefs;
		/* Without the daily check Framey only looks when a button is pressed, whatever else was chosen. */
		const news = () =>
			!readable()
				? { sub: UNREAD, tone: "bad" }
				: obj(data.found).n > 0
					? { sub: data.found.n + (data.found.n === 1 ? " update ready" : " updates ready") }
					: prefs().autocheck !== true
						? { sub: "Only when you check" }
						: {
								sub:
									prefs().notify_loader || prefs().notify_plugins
										? "Tells you when one is ready"
										: "Checks daily, won't tell you",
							};
		const savePrefs = (change, redraw) =>
			wait(
				call("prefs_set", change),
				reply => {
					if (reply.prefs) data.state = { ...obj(data.state), prefs: reply.prefs };
					if (prefs().autocheck !== true) data.found = {};
					if (Object.keys(change).every(key => prefs()[key] === change[key])) redraw();
					else redraw(UNCHANGED, "bad");
				},
				failedOn(
					"Settings",
					error => redraw(error, "bad"),
					() => redraw(),
				),
				"Your settings were not saved",
			);
		/* An older version is no update: it is there for whoever wants it, and does not ask to be pressed. */
		const offer = (loader, brief, run) =>
			loader.downgrade
				? act(T(brief ? "ease.use_older" : "ease.use_the_older_one"), run)
				: act(brief ? "Update" : "Update Framey", run, "fyh-go");
		/* The one button for Framey's own updates. It checks, then turns into the update. */
		const updateBar = (result, message, tone, redraw, arrow = false) => {
			const loader = obj(obj(result).loader),
				ready = loader.state === "update";
			const news = ready
				? "Framey " + text(loader.latest, 40) + (loader.downgrade ? " is older than yours" : " is ready")
				: loader.state === "current"
					? "You have the latest version"
					: obj(data.loader).trying > 0
						? "You are trying build " + data.loader.trying
						: version() && "Framey " + version();
			const words = message || news || " ",
				note = said(words, tone);
			/* A longer message and the arrow to the next page both fit beside a shorter button. */
			const brief = arrow && words.length > SHORT;
			const check = () => {
				note.textContent = "Checking…";
				wait(
					call("loader_check"),
					reply => {
						const found = obj(reply.loader);
						if (found.state !== "error") return redraw(reply);
						/* Only the service knows whether it could really look. Any other error is a check that failed. */
						if (found.code === "no_release") return redraw(null, "No newer version yet");
						const wrong = plain(text(found.msg)) || "The check did not work.";
						if (wrong.length <= BESIDE) return redraw(null, wrong, "bad");
						problem("Updates", wrong, () => redraw(), check, null, "update_check_failed");
					},
					failedOn(
						"Updates",
						error => redraw(null, error, "bad"),
						() => redraw(),
					),
					"Framey could not check for updates",
				);
			};
			const bar = foot(
				ready
					? offer(loader, brief, () => upgrade(loader, () => redraw(result), redraw))
					: act(brief ? "Check again" : "Check for updates", check),
				note,
			);
			return Object.assign(bar, { check });
		};
		const settings = (result, message, tone) => {
			at();
			const decks = deckyNow();
			/* Turning it on for the first time also asks for the news. After that the separate choices are kept. */
			const daily = on =>
				savePrefs(
					on && !prefs().notify_loader && !prefs().notify_plugins
						? { autocheck: true, notify_loader: true, notify_plugins: true }
						: { autocheck: on },
					(error, kind) => settings(result, error, kind),
				);
			const bar = updateBar(result, message, tone, settings);
			const turn = show([
				tabsBar("settings"),
				rows(
					row(
						{ name: "Updates", ...news(), icon: "update" },
						0,
						() => updates(result),
						readable() && toggle("Updates", prefs().autocheck === true, daily),
					),
					row(
						{ name: "Decky plugins", sub: decks.sub, icon: "layers", off: !decks.on },
						1,
						() => decky(),
						decks.known && toggle("Decky plugins", decks.on, on => changeDecky(on, bar.querySelector(".fyh-said"))),
					),
					row({ name: "Advanced", sub: "Add from a link, tools, checks", icon: "sliders" }, 2, () => advanced()),
					row(
						{
							name: "Help",
							icon: "ask",
							...(steamNews() ? { sub: "Something in Steam has changed", tone: "ask" } : { sub: "Report a problem" }),
						},
						3,
						() => help(),
					),
				),
				bar,
			]);
			watchDecky(turn, wrong => settings(result, wrong, "bad"));
		};
		const home = () => tab("settings");
		/* Whoever turns this on also gets the versions of Framey that are still being tried. Plugins are not touched by it. */
		const testVersions = redraw => {
			const on = prefs().test_versions === true;
			const change = next =>
				savePrefs({ test_versions: next }, (error, kind) =>
					redraw(error || ((prefs().test_versions === true) === next && "Now check for updates"), kind),
				);
			/* The older way, for makers. This switch does not change it, so it does not say "off" either. */
			const byFile = prefs().channel === "prerelease" && obj(prefs().dev).enabled === true;
			const off = byFile ? "Already on in loader.json" : "Off. Finished versions only";
			const line = row(
				{ name: "Test versions", sub: on ? "On, for Framey itself" : off, icon: "sliders", byHand: true },
				0,
				() => change(!on),
				toggle("Test versions", on, change, false, "fyh-hand"),
			);
			return [
				rows(line),
				add(
					node("fyh-about"),
					node(
						"fyh-long",
						"A test version has new things early, but it is tried less and can go wrong. Turn this off and check for updates to go back to the finished version.",
					),
				),
			];
		};
		const updates = (result, message, tone, page = 0) => {
			at("updates");
			const redraw = (error, kind) => updates(result, error, kind, page);
			if (!readable()) {
				show(
					[
						top(home, "Updates"),
						node("fyh-none", UNREAD),
						foot(act("Try again", () => tab("settings", "updates"), "fyh-go")),
					],
					home,
				);
				return null;
			}
			const setting = (name, sub, icon, index, key, waits) => {
				const on = prefs()[key] === true,
					change = next => savePrefs({ [key]: next }, redraw);
				return row(
					{ name, sub: waits ? "Needs the daily check" : sub, icon },
					index,
					() => (waits ? redraw("Turn on the daily check first", "ask") : change(!on)),
					toggle(name, on, change, waits),
				);
			};
			const bar = updateBar(result, message, tone, (found, said, kind) => updates(found, said, kind, page), !page);
			if (page) {
				/* One step further in, so Back leads to Updates and the message has the whole room beside the button. */
				const first = () => updates(result);
				show([top(first, "Updates"), ...testVersions((error, kind) => updates(null, error, kind, page)), bar], first);
				return bar;
			}
			bar.append(pager(0, 2, to => updates(result, "", "", to), true));
			const byHand = prefs().autocheck !== true,
				ready = "Tell me when one is ready",
				waiting = Array.isArray(obj(data.found).plugins) ? data.found.plugins.length : 0;
			show(
				[
					top(home, "Updates"),
					rows(
						setting("Check every day", "Looks for new versions", "clock", 0, "autocheck"),
						setting(
							"Framey updates",
							obj(data.found).loader ? "One is ready" : ready,
							"framey",
							1,
							"notify_loader",
							byHand,
						),
						setting(
							"Plugin updates",
							waiting ? waiting + " ready, under Plugins" : ready,
							"plugin",
							2,
							"notify_plugins",
							byHand,
						),
						row(
							{
								name: "Versions and notes",
								sub:
									kept() || obj(data.loader).first
										? "What's new, or go back a version"
										: "What's new, and older versions",
								icon: "undo",
								plain: true,
							},
							3,
							() => framey.open("#settings:updates"),
						),
					),
					bar,
				],
				home,
			);
			return bar;
		};
		const lookNow = () => {
			const bar = updates();
			if (bar) bar.check();
		};
		/* The service keeps one older Framey, and replaces it only once an update is in place. Never delete it from here:
		   an update that fails or is cancelled would then leave no way back. */
		const kept = () => obj(data.loader).kept === true;
		const upgrade = (loader, back, redraw) => {
			const run = () => install(loader, back, redraw);
			if (!kept()) return run();
			show(
				[
					top(back, "Updates"),
					add(
						node("fyh-about"),
						node(
							"fyh-long",
							"Framey keeps one older version to go back to. After this" +
								(loader.downgrade ? "" : " update") +
								", that is the Framey you use now, and the older one kept today goes. If Framey " +
								text(loader.latest, 40) +
								" cannot be installed, nothing changes.",
						),
					),
					foot(act("Cancel", back), offer(loader, true, run)),
				],
				back,
			);
		};
		const install = (loader, back, redraw, sure = false) => {
			const candidate = { tag: obj(loader.candidate).tag, commit: obj(loader.candidate).commit };
			const { at } = working(
				"Updates",
				{ name: "Framey " + text(loader.latest, 40), icon: "down" },
				0,
				loader.downgrade ? "Changing…" : "Updating",
				back,
			);
			return call("loader_update", { confirm: sure, candidate }).then(reply => {
				if (!alive(at)) {
					const wrong = reply.confirm
						? "It has a question for you first. Update it again."
						: reply.error && failure(reply);
					return wrong && tell("Framey was not updated", wrong);
				}
				if (reply.confirm)
					return show(
						[
							top(back, "Updates"),
							add(node("fyh-about"), node("fyh-long", text(String(reply.confirm), 420))),
							foot(
								act("Cancel", back),
								act("Continue", () => install(loader, back, redraw, true), "fyh-stop"),
							),
						],
						back,
					);
				if (reply.error)
					return problem(
						"Updates",
						plain(text(String(reply.error), 600)),
						back,
						() => install(loader, back, redraw),
						null,
						"loader_update_failed",
					);
				const done = loader.downgrade ? T("ease.older_in_place") : "Updated. Framey is restarting.";
				redraw(null, reply.current ? "You have the latest version" : done);
			});
		};
		const deckyNow = () => {
			const on = obj(data.runtime).enabled;
			return turning === null
				? { on: on === true, known: typeof on === "boolean", sub: on === true ? "On" : "Off" }
				: { on: on === true, known: false, sub: turning ? "Turning on…" : "Turning off…" };
		};
		/* The screen that shows the Decky switch now. Any other screen is left alone when the news comes. */
		const watchDecky = (turn, redraw) => {
			decksChanged = (reply, wrong) => {
				const here = alive(turn);
				data.runtime = reply;
				if (here) redraw(wrong);
				return here;
			};
		};
		const changeDecky = (next, note) => {
			note.textContent = next ? "Turning on. The first time can take a minute." : "Turning off…";
			hold();
			turning = next;
			call("decky_runtime_enable", { enabled: next }).then(reply => {
				turning = null;
				const failed = reply.error && failure(reply),
					wrong = failed || (reply.enabled === next ? "" : UNCHANGED);
				if (core.optionalRuntime) core.optionalRuntime.invalidate(reply);
				if (typeof reply.enabled !== "boolean") reply = { ...obj(data.runtime), error: reply.error };
				if (!decksChanged(reply, wrong) && wrong) tell("Decky plugins did not turn " + (next ? "on" : "off"), wrong);
			});
		};
		const decky = (message, tone) => {
			at("decky");
			const state = obj(data.runtime),
				{ on, known, sub } = deckyNow(),
				change = next => changeDecky(next, note);
			const wrong = message || text(obj(state.error).message) || text(state.error);
			const note = said(wrong || " ", tone || (wrong ? "bad" : "soft"));
			const turn = show(
				[
					top(home, "Decky plugins"),
					rows(
						row(
							{ name: "Use Decky plugins", sub, icon: "layers", off: !on },
							1,
							() => known && change(!on),
							known && toggle("Use Decky plugins", on, change),
						),
						row(
							{ name: "Decky support package", sub: "Version, cancel or remove", icon: "sliders", plain: true },
							2,
							() => framey.open("#settings:decky"),
						),
					),
					add(
						node("fyh-about"),
						card({
							status: "ask",
							label: "Some work here, some don't",
							lines: [
								["ask", "Most were made for the Steam Deck"],
								["ask", "Read a plugin's page before you add it"],
								["bad", "Plugins built for PC chips won't run"],
							],
						}),
					),
					foot(on && act("Decky Store", () => framey.open("#decky-store"), "fyh-go"), note),
				],
				home,
			);
			watchDecky(turn, error => decky(error, "bad"));
		};
		const advanced = (page = 0, message = "") => {
			at("advanced", page);
			const link = (name, sub, icon, route, i) => row({ name, sub, icon, plain: true }, i, () => framey.open(route));
			const change = (name, sub, on, i, icon) =>
				row(
					{ name, sub, icon, off: !on },
					i,
					() => aboutSwitch(name),
					toggle(name, on, next => turn(name, next), !readable(), "fyh-hand"),
				);
			const own = core.homeFile && core.homeFile(ui);
			const all = [
				change(
					"Start without plugins",
					plainNow() ? "On. No plugin runs" : "When one gets in the way",
					plainNow(),
					0,
					"undo",
				),
				change("Developer mode", devNow() ? "On" : "For makers: tools and web links", devNow(), 1, "code"),
				/* Makers tell people to paste their link in Settings, so the way there starts here too. */
				own &&
					row({ name: "Add a plugin", sub: "From a file or a link", icon: "link", plain: true }, 2, () =>
						own.start(() => advanced()),
					),
				link("Plugin tools", "Versions, order and repair", "sliders", "#modules", 3),
				link("Memory", "How many plugins run at once", "memory", "#settings:worker", 0),
				link("Upkeep checks", "Is a plugin still looked after?", "clock", "#settings:maintenance", 1),
				link("More settings", "News, language and tools", "sliders", "#settings:preferences", 2),
			].filter(Boolean);
			show(
				[
					top(home, "Advanced"),
					rows(...all.slice(page * PER_PAGE, page * PER_PAGE + PER_PAGE)),
					foot(
						said(message || " ", "bad"),
						pager(page, Math.ceil(all.length / PER_PAGE), to => advanced(to), !!message),
					),
				],
				home,
			);
		};
		const plainNow = () => obj(data.state).safe === true;
		const devNow = () => obj(prefs().dev).enabled === true;
		/* What each switch does, and what it opens, before anybody turns it. */
		const SWITCHES = {
			"Start without plugins": {
				method: "start_plain",
				now: plainNow,
				lines: [
					["good", "Framey starts, and no plugin runs"],
					["good", "Then remove the one in the way"],
					["good", "Nothing is deleted"],
					["ask", T("ease.window_closes")],
				],
				doing: "Framey is starting again…",
				after: T("ease.window_closes"),
			},
			"Developer mode": {
				method: "dev_mode",
				now: devNow,
				lines: [
					["good", "A page to look inside Framey and Steam"],
					["ask", "Plugins may use simple web links (http)"],
					["ask", "Its file opens more of Steam to plugins"],
					["bad", "You can try builds nobody has checked yet"],
					["ask", "You can show Valve's unfinished menus"],
				],
				doing: "Changing…",
			},
		};
		const aboutSwitch = (name, wrong = "") => {
			const { lines, now } = SWITCHES[name],
				on = now(),
				back = () => advanced();
			show(
				[
					top(back, name),
					add(
						node("fyh-about"),
						card({ status: on ? "good" : "soft", label: on ? "It is on" : "It is off", lines }),
						name === "Developer mode" &&
							node(
								"fyh-text fyh-soft",
								"Others can read or change what comes over a simple link. You do not need this to make a plugin.",
							),
					),
					foot(
						act(on ? "Turn off" : "Turn on", () => turn(name, !on), "fyh-hand"),
						wrong && said(wrong, "bad"),
					),
				],
				back,
			);
		};
		const turn = (name, on) => {
			const { method, doing, after } = SWITCHES[name];
			const item = { name, icon: "sliders" },
				back = () => advanced();
			const here = after
				? show([top(back, "Advanced"), about(item, 0, doing, "soft", node("fyh-text fyh-soft", after)), foot()], back)
				: working("Advanced", item, 0, doing, back).at;
			return call(method, on).then(reply => {
				if (reply.error) {
					const wrong = failure(reply);
					return alive(here)
						? problem(
								name,
								wrong,
								() => advanced(),
								() => turn(name, on),
							)
						: tell(name, wrong);
				}
				/* Framey loads this window again now. If it does not, the page shows what is really so. */
				if (alive(here) && !reply.restart) openSettings("advanced");
			});
		};
		const help = () => {
			at("help");
			show(
				[
					top(home, "Help"),
					add(
						node("fyh-about"),
						node("fyh-long", "Framey writes the report for you."),
						node("fyh-text fyh-soft", "You can read and change it first. Nothing is sent until you send it."),
						steamNews() && node("fyh-text fyh-why fyh-ask", steamNews()),
					),
					foot(
						act("Report a problem", () => reportProblem("", "settings_support"), "fyh-go"),
						act("Status", () => framey.open("#settings:support")),
					),
				],
				home,
			);
		};

		return { open: openSettings };
	};
})();
