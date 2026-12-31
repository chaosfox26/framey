/* The Settings page: updates, Decky plugins, the advanced pages and help.
   Front door: open(section), where section may be "updates", "check" (which also looks for a new Framey), "decky",
   "advanced" or "help", and logs(back, id), which shows the log of one plugin, or the list of all. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit) return;
	const { PER_PAGE, UNCHANGED, add, call, cutOff, failure, inEnglish, list, node, obj, plain, text } = core.homeKit;
	const T = core.word;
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
			iconButton,
			makeRoom,
			pager,
			problem,
			remember,
			report: reportProblem,
			row,
			rows,
			said,
			shorten,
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
				core.homeRemote ? call("remote_state") : {},
			]).then(([state, runtime, loader, panel, found, remote]) => {
				if (!alive(at)) return;
				data = { state, runtime, loader, panel, found, remote };
				if (section === "advanced") return advanced(turned);
				const page = { updates, check: lookNow, decky, help, language }[section] || settings;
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
				obj(data.panel).inside_steam === true && T("hs.framey_opened_inside_steam_because_its_own_window_did_not"),
				found[0],
				found.length > 1 && T("hs.and_more", { count: found.length - 1 }),
			]
				.filter(Boolean)
				.join(" ");
		};
		const readable = () => !!obj(data.state).prefs;
		/* Without the daily check Framey only looks when a button is pressed, whatever else was chosen. */
		const news = () =>
			!readable()
				? { sub: T("hs.could_not_read_your_settings"), tone: "bad" }
				: obj(data.found).n > 0
					? { sub: T("hs.updates_ready", { count: data.found.n }) }
					: prefs().autocheck !== true
						? { sub: T("hs.only_when_you_check") }
						: {
								sub:
									prefs().notify_loader || prefs().notify_plugins
										? T("hs.tells_you_when_one_is_ready")
										: T("hs.checks_daily_wont_tell_you"),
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
					T("h.settings"),
					error => redraw(error, "bad"),
					() => redraw(),
				),
				T("hs.your_settings_were_not_saved"),
			);
		const briefly = loader => (loader.downgrade ? T("ease.use_older") : T("hs.update"));
		/* An older version is no update: it is there for whoever wants it, and does not ask to be pressed. */
		const offer = (loader, run) =>
			loader.downgrade ? act(T("ease.use_the_older_one"), run) : act(T("hs.update_framey"), run, "fyh-go");
		/* The one button for Framey's own updates. It checks, then turns into the update. */
		const updateBar = (result, message, tone, redraw) => {
			const loader = obj(obj(result).loader),
				ready = loader.state === "update",
				/* One line instead of a question: an update costs nobody the way back. */
				named = { version: text(loader.latest, 40) };
			const news = ready
				? loader.downgrade
					? T("hs.is_older_than_yours", { v: named.version })
					: T("press.ready_kept", named)
				: loader.state === "current"
					? T("hs.you_have_the_latest_version")
					: obj(data.loader).trying > 0
						? T("hs.you_are_trying_build", { n: data.loader.trying })
						: version() && T("hs.framey_version", { v: version() });
			const note = said(message || news || " ", tone);
			const check = () => {
				note.textContent = T("hs.checking");
				wait(
					call("loader_check"),
					reply => {
						const found = obj(reply.loader);
						if (found.state !== "error") return redraw(reply);
						/* Only the service knows whether it could really look. Any other error is a check that failed. */
						if (found.code === "no_release") return redraw(null, T("hs.no_newer_version_yet"));
						const wrong = plain(text(found.msg)) || T("hs.the_check_did_not_work");
						failedOn(
							T("hs.updates"),
							error => redraw(null, error, "bad"),
							() => redraw(),
							null,
							check,
							"update_check_failed",
						)(wrong);
					},
					failedOn(
						T("hs.updates"),
						error => redraw(null, error, "bad"),
						() => redraw(),
					),
					T("hs.framey_could_not_check_for_updates"),
				);
			};
			const main = ready
				? offer(loader, () => install(loader, () => redraw(result), redraw))
				: act(T("hs.check_for_updates"), check);
			const brief = ready ? briefly(loader) : T("hs.check_again");
			/* To be called once it is on the screen. A long name first takes the room of the line, then of the button. */
			const settle = () => {
				shorten(note, main, brief);
				if (!message && ready && !loader.downgrade && cutOff(note)) note.textContent = T("press.ready", named);
			};
			return Object.assign(foot(main, note), { check, settle });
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
			/* A picture on the first page of Settings, so that somebody who cannot read the words finds it too. */
			const languageWord = inEnglish("hs.language") && node("", inEnglish("hs.language")),
				named = [T("hs.language"), inEnglish("hs.language")].filter(Boolean).join(", "),
				globe = add(iconButton("globe", named, language, "fyh-globe"), languageWord);
			bar.append(globe);
			const turn = show([
				tabsBar("settings"),
				rows(
					row(
						{ name: T("hs.updates"), ...news(), icon: "update" },
						0,
						() => updates(result),
						readable() && toggle(T("hs.updates"), prefs().autocheck === true, daily),
					),
					row(
						{ name: T("hs.decky_plugins"), sub: decks.sub, icon: "layers", off: !decks.on },
						1,
						() => decky(),
						decks.known &&
							toggle(T("hs.decky_plugins"), decks.on, on => changeDecky(on, bar.querySelector(".fyh-said"))),
					),
					row({ name: T("hs.advanced"), sub: T("hs.add_from_a_link_tools_checks"), icon: "sliders" }, 2, () =>
						advanced(),
					),
					row(
						{
							name: T("hs.help"),
							icon: "ask",
							...(steamNews()
								? { sub: T("hs.something_in_steam_has_changed"), tone: "ask" }
								: { sub: T("hs.report_a_problem") }),
						},
						3,
						() => help(),
					),
				),
				bar,
			]);
			bar.settle();
			makeRoom(bar.querySelector(".fyh-said"), languageWord, message && globe);
			watchDecky(turn, wrong => settings(result, wrong, "bad"));
		};
		const home = () => tab("settings");
		/* Whoever turns these on also gets versions that are still being tried: of Framey itself, or of the plugins. */
		const testVersions = redraw => {
			const on = prefs().test_versions === true;
			const change = next =>
				savePrefs({ test_versions: next }, (error, kind) =>
					redraw(error || ((prefs().test_versions === true) === next && T("hs.now_check_for_updates")), kind),
				);
			/* The older way, for makers. This switch does not change it, so it does not say "off" either. */
			const byFile = prefs().channel === "prerelease" && obj(prefs().dev).enabled === true;
			const off = byFile ? T("press.by_file") : T("hs.off_finished_versions_only");
			const early = prefs().test_plugins === true;
			const forPlugins = next =>
				savePrefs({ test_plugins: next }, (error, kind) =>
					redraw(error || (next && prefs().test_plugins === true && T("press.plugin_tests_next")), kind),
				);
			const line = row(
				{ name: T("hs.test_versions"), sub: on ? T("hs.on_for_framey_itself") : off, icon: "sliders", byHand: true },
				0,
				() => change(!on),
				toggle(T("hs.test_versions"), on, change, false, "fyh-hand"),
			);
			return [
				rows(
					line,
					row(
						{
							name: T("press.plugin_tests"),
							sub: early
								? T("press.plugin_tests_on")
								: byFile
									? T("press.by_file")
									: T("hs.off_finished_versions_only"),
							icon: "plugin",
							byHand: true,
						},
						1,
						() => forPlugins(!early),
						toggle(T("press.plugin_tests"), early, forPlugins, false, "fyh-hand"),
					),
				),
				add(node("fyh-about"), node("fyh-long", T("hs.a_test_version_has_new_things_early_but_it_is"))),
			];
		};
		const updates = (result, message, tone, page = 0) => {
			at("updates");
			const redraw = (error, kind) => updates(result, error, kind, page);
			if (!readable()) {
				show(
					[
						top(home, T("hs.updates")),
						node("fyh-none", T("hs.could_not_read_your_settings")),
						foot(act(T("h.try_again"), () => tab("settings", "updates"), "fyh-go")),
					],
					home,
				);
				return null;
			}
			const setting = (name, sub, icon, index, key, waits) => {
				const on = prefs()[key] === true,
					change = next => savePrefs({ [key]: next }, redraw);
				return row(
					{ name, sub: waits ? T("hs.needs_the_daily_check") : sub, icon },
					index,
					() => (waits ? redraw(T("hs.turn_on_the_daily_check_first"), "ask") : change(!on)),
					toggle(name, on, change, waits),
				);
			};
			const bar = updateBar(result, message, tone, (found, said, kind) => updates(found, said, kind, page));
			if (page) {
				/* One step further in, so Back leads to Updates and the message has the whole room beside the button. */
				const first = () => updates(result);
				show(
					[top(first, T("hs.updates")), ...testVersions((error, kind) => updates(null, error, kind, page)), bar],
					first,
				);
				bar.settle();
				return bar;
			}
			bar.append(pager(0, 2, to => updates(result, "", "", to), true));
			const byHand = prefs().autocheck !== true,
				ready = T("hs.tell_me_when_one_is_ready"),
				waiting = Array.isArray(obj(data.found).plugins) ? data.found.plugins.length : 0;
			show(
				[
					top(home, T("hs.updates")),
					rows(
						setting(T("hs.check_every_day"), T("press.asks_github"), "clock", 0, "autocheck"),
						setting(
							T("hs.framey_updates"),
							obj(data.found).loader ? T("hs.one_is_ready") : ready,
							"framey",
							1,
							"notify_loader",
							byHand,
						),
						setting(
							T("hs.plugin_updates"),
							waiting ? T("hs.ready_under_plugins", { n: waiting }) : ready,
							"plugin",
							2,
							"notify_plugins",
							byHand,
						),
						row(
							{
								name: T("hs.versions_and_notes"),
								sub:
									kept() || obj(data.loader).first
										? T("hs.whats_new_or_go_back_a_version")
										: T("hs.whats_new_and_older_versions"),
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
			bar.settle();
			return bar;
		};
		const lookNow = () => {
			const bar = updates();
			if (bar) bar.check();
		};
		/* The service keeps one older Framey, and replaces it only once an update is in place. Never delete it from here:
		   an update that fails or is cancelled would then leave no way back. */
		const kept = () => obj(data.loader).kept === true;
		const install = (loader, back, redraw, sure = false) => {
			const candidate = { tag: obj(loader.candidate).tag, commit: obj(loader.candidate).commit };
			const { at } = working(
				T("hs.updates"),
				{ name: T("hs.framey_version", { v: text(loader.latest, 40) }), icon: "down" },
				0,
				loader.downgrade ? T("hs.changing") : T("hs.updating"),
				back,
			);
			return call("loader_update", { confirm: sure, candidate }).then(reply => {
				if (!alive(at)) {
					const wrong = reply.confirm ? T("hs.it_has_a_question_for_you_first") : reply.error && failure(reply);
					return wrong && tell(T("hs.framey_was_not_updated"), wrong);
				}
				if (reply.confirm)
					return show(
						[
							top(back, T("hs.updates")),
							add(node("fyh-about"), node("fyh-long", text(String(reply.confirm), 420))),
							foot(
								act(T("c.cancel"), back),
								act(T("hs.continue"), () => install(loader, back, redraw, true), "fyh-stop"),
							),
						],
						back,
					);
				if (reply.error)
					return problem(
						T("hs.updates"),
						plain(text(String(reply.error), 600)),
						back,
						() => install(loader, back, redraw),
						null,
						"loader_update_failed",
					);
				redraw(null, reply.current ? T("hs.you_have_the_latest_version") : T("press.updated"));
			});
		};
		const deckyNow = () => {
			const { enabled, resting } = obj(data.runtime),
				/* Without a Decky plugin it is not loaded, although it is on. */
				on = enabled === false && resting === true ? true : enabled;
			return turning === null
				? { on: on === true, known: typeof on === "boolean", sub: on === true ? T("hs.on") : T("hs.off") }
				: { on: on === true, known: false, sub: turning ? T("hs.turning_on") : T("hs.turning_off") };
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
			note.textContent = next ? T("hs.turning_on_can_take_a_minute") : T("hs.turning_off");
			hold();
			turning = next;
			call("decky_runtime_enable", { enabled: next }).then(reply => {
				turning = null;
				const failed = reply.error && failure(reply),
					wrong = failed || (reply.enabled === next ? "" : UNCHANGED);
				if (core.optionalRuntime) core.optionalRuntime.invalidate(reply);
				if (typeof reply.enabled !== "boolean") reply = { ...obj(data.runtime), error: reply.error };
				if (!decksChanged(reply, wrong) && wrong)
					tell(T(next ? "hs.decky_did_not_turn_on" : "hs.decky_did_not_turn_off"), wrong);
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
					top(home, T("hs.decky_plugins")),
					rows(
						row(
							{ name: T("hs.use_decky_plugins"), sub, icon: "layers", off: !on },
							1,
							() => known && change(!on),
							known && toggle(T("hs.use_decky_plugins"), on, change),
						),
						row(
							{
								name: T("hs.decky_support_package"),
								sub: T("hs.version_cancel_or_remove"),
								icon: "sliders",
								plain: true,
							},
							2,
							() => framey.open("#settings:decky"),
						),
					),
					add(
						node("fyh-about"),
						card({
							status: "ask",
							label: T("hs.some_work_here_some_dont"),
							lines: [
								["ask", T("hs.most_were_made_for_the_steam_deck")],
								["ask", T("hs.read_a_plugins_page_before_you_add_it")],
								["bad", T("hs.plugins_built_for_pc_chips_wont_run")],
							],
						}),
					),
					foot(on && act(T("hs.decky_store"), () => framey.open("#decky-store"), "fyh-go"), note),
				],
				home,
			);
			watchDecky(turn, error => decky(error, "bad"));
		};
		const advanced = (from = 0, message = "") => {
			const link = (name, sub, icon, route, i) => row({ name, sub, icon, plain: true }, i, () => framey.open(route));
			const change = (which, sub, i, icon) => {
				const { name, now } = SWITCHES[which],
					on = now();
				return row(
					{ name, sub, icon, off: !on },
					i,
					() => aboutSwitch(which),
					toggle(name, on, next => turn(which, next), !readable(), "fyh-hand"),
				);
			};
			const own = core.homeFile && core.homeFile(ui);
			const all = [
				change("plain", plainNow() ? T("hs.on_no_plugin_runs") : T("hs.when_one_gets_in_the_way"), 0, "undo"),
				change("dev", devNow() ? T("hs.on") : T("hs.for_makers_tools_and_web_links"), 1, "code"),
				devNow() &&
					row(
						{ name: T("hs.developer_tools"), sub: T("hs.look_inside_and_reload"), icon: "code", plain: true },
						2,
						() => (framey.dev ? framey.open("#developer") : advanced(page, T("hs.restart_framey_to_open_them"))),
					),
				/* Makers tell people to paste their link in Settings, so the way there starts here too. */
				own &&
					row({ name: T("hs.add_a_plugin"), sub: T("hs.from_a_file_or_a_link"), icon: "link", plain: true }, 2, () =>
						own.start(() => advanced()),
					),
				core.homeRemote && core.homeRemote(ui).row(obj(data.remote), 3, () => openSettings("advanced")),
				link(T("hs.plugin_tools"), T("hs.versions_order_and_repair"), "sliders", "#modules", 0),
				link(T("hs.memory"), T("hs.how_many_plugins_run_at_once"), "memory", "#settings:worker", 1),
				link(T("hs.upkeep_checks"), T("hs.is_a_plugin_still_looked_after"), "clock", "#settings:maintenance", 2),
				link(T("hs.more_settings"), T("hs.news_about_updates"), "sliders", "#settings:preferences", 3),
			].filter(Boolean);
			const count = Math.ceil(all.length / PER_PAGE),
				page = Math.max(0, Math.min(Number(from) || 0, count - 1));
			at("advanced", page);
			show(
				[
					top(home, T("hs.advanced")),
					rows(...all.slice(page * PER_PAGE, page * PER_PAGE + PER_PAGE)),
					foot(
						said(message || " ", "bad"),
						pager(page, count, to => advanced(to), !!message),
					),
				],
				home,
			);
		};
		/* The page itself comes with the answer, because hardly anybody opens it twice. */
		const language = () => {
			const here = hold(),
				back = home;
			return call("language_list", { page: true }).then(found => {
				if (!alive(here)) return;
				if (found.error || !core.homeLanguage) return problem(T("hs.language"), failure(found), back, language);
				at("language");
				core.homeLanguage(ui, back, found);
			});
		};
		/* All of them, or the one of a plugin. This page also comes with the answer. */
		const logs = (back, id) => {
			const here = hold();
			return call("log_list", { page: true }).then(found => {
				if (!alive(here)) return;
				if (found.error || !core.homeLogs) return problem(T("hs.logs"), failure(found), back, () => logs(back, id));
				core.homeLogs(ui, back, found, id);
			});
		};
		const plainNow = () => obj(data.state).safe === true;
		const devNow = () => obj(prefs().dev).enabled === true;
		/* What each switch does, and what it opens, before anybody turns it. */
		const SWITCHES = {
			plain: {
				name: T("hs.start_without_plugins"),
				method: "start_plain",
				now: plainNow,
				lines: [
					["good", T("hs.framey_starts_and_no_plugin_runs")],
					["good", T("hs.then_remove_the_one_in_the_way")],
					["good", T("hs.nothing_is_deleted")],
					["ask", T("press.opens_again")],
				],
				doing: T("hs.framey_is_starting_again"),
				after: T("press.opens_again"),
			},
			dev: {
				name: T("hs.developer_mode"),
				method: "dev_mode",
				now: devNow,
				lines: [
					["good", T("hs.a_page_to_look_inside_framey_and_steam")],
					["ask", T("hs.plugins_may_use_simple_web_links_http")],
					["ask", T("hs.its_file_opens_more_of_steam_to_plugins")],
					["bad", T("hs.you_can_try_builds_nobody_has_checked_yet")],
					["ask", T("hs.you_can_show_valves_unfinished_menus")],
				],
				more: T("hs.others_can_read_or_change_what_comes_over_a_simple"),
				doing: T("hs.changing"),
			},
		};
		const aboutSwitch = which => {
			const { name, lines, more, now } = SWITCHES[which],
				on = now(),
				back = () => advanced();
			show(
				[
					top(back, name),
					add(
						node("fyh-about"),
						card({ status: on ? "good" : "soft", label: on ? T("hs.it_is_on") : T("hs.it_is_off"), lines }),
						more && node("fyh-text fyh-soft", more),
					),
					foot(act(on ? T("hs.turn_off") : T("hs.turn_on"), () => turn(which, !on), "fyh-hand")),
				],
				back,
			);
		};
		const turn = (which, on) => {
			const { name, method, doing, after } = SWITCHES[which];
			const item = { name, icon: "sliders" },
				back = () => advanced();
			const here = after
				? show(
						[top(back, T("hs.advanced")), about(item, 0, doing, "soft", node("fyh-text fyh-soft", after)), foot()],
						back,
					)
				: working(T("hs.advanced"), item, 0, doing, back).at;
			return call(method, on).then(reply => {
				if (reply.error) {
					const wrong = failure(reply);
					return alive(here)
						? problem(
								name,
								wrong,
								() => advanced(),
								() => turn(which, on),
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
					top(home, T("hs.help")),
					add(
						node("fyh-about"),
						node("fyh-long", T("hs.framey_writes_the_report_for_you")),
						node("fyh-text fyh-soft", T("hs.you_can_read_and_change_it_first")),
						steamNews() && node("fyh-text fyh-why fyh-ask", steamNews()),
					),
					foot(
						act(T("hs.report_a_problem"), () => reportProblem("", "settings_support"), "fyh-go"),
						act(T("hs.status"), () => framey.open("#settings:support")),
						act(T("hs.logs"), () => logs(help)),
					),
				],
				home,
			);
		};

		return { open: openSettings, logs };
	};
})();
