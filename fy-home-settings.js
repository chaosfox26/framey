/* The Settings page: updates, Decky plugins, the advanced pages and help.
   Front door: open(section), where section may be "updates", "check" (which also looks for a new Framey), "decky",
   "advanced" or "help". */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit) return;
	const { BESIDE, UNCHANGED, add, call, failure, list, node, obj, plain, text } = core.homeKit;
	const UNREAD = "Could not read your settings";
	/* Turning Decky plugins on can take a minute, and the person may leave and come back meanwhile. So this is kept here
	   and not on one screen: which way it is turning, and how to show the news on the Settings page that is open now. */
	let turning = null,
		decksChanged = () => {};
	core.homePages = core.homePages || {};
	core.homePages.settings = ui => {
		const {
			act,
			alive,
			card,
			failedOn,
			foot,
			hold,
			loading,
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
		const openSettings = section => {
			const at = loading("settings");
			return Promise.all([
				call("state_get"),
				call("decky_runtime_status", {}),
				call("loader"),
				call("panel_status"),
			]).then(([state, runtime, loader, panel]) => {
				if (!alive(at)) return;
				data = { state, runtime, loader, panel };
				const page = { updates, check: lookNow, decky, advanced, help }[section] || settings;
				page();
			});
		};
		const at = section => remember({ tab: "settings", ...(section && { section }) });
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
		/* The one button for Framey's own updates. It checks, then turns into the update. */
		const updateBar = (result, message, tone, redraw) => {
			const loader = obj(obj(result).loader),
				ready = loader.state === "update";
			const news = ready
				? "Framey " + text(loader.latest, 40) + (loader.downgrade ? " is older than yours" : " is ready")
				: loader.state === "current"
					? "You have the latest version"
					: version() && "Framey " + version();
			const note = said(message || news || " ", tone);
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
					? act("Update Framey", () => upgrade(loader, () => redraw(result), redraw), "fyh-go")
					: act("Check for updates", check),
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
					row({ name: "Advanced", sub: "Tools, memory and checks", icon: "sliders" }, 2, () => advanced()),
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
		const updates = (result, message, tone) => {
			at("updates");
			const redraw = (error, kind) => updates(result, error, kind);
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
			const bar = updateBar(result, message, tone, updates);
			const byHand = prefs().autocheck !== true,
				ready = "Tell me when one is ready";
			show(
				[
					top(home, "Updates"),
					rows(
						setting("Check every day", "Looks for new versions", "clock", 0, "autocheck"),
						setting("Framey updates", ready, "framey", 1, "notify_loader", byHand),
						setting("Plugin updates", ready, "plugin", 2, "notify_plugins", byHand),
						row(
							{
								name: "Versions and notes",
								sub: kept() ? "Finish the last update, or go back" : "What's new, and older versions",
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
		/* The service keeps the Framey from before the last update, and updates again only once that copy is gone. */
		const kept = () => obj(data.loader).kept === true;
		const upgrade = (loader, back, redraw) => {
			const run = () => install(loader, back, redraw);
			if (!kept()) return run();
			const letGo = () =>
				wait(
					call("loader_done"),
					() => {
						data.loader = { ...obj(data.loader), kept: false };
						run();
					},
					error => problem("Updates", error, back, null, null, "loader_done_failed"),
					"Framey was not updated",
				);
			show(
				[
					top(back, "Updates"),
					add(
						node("fyh-about"),
						node(
							"fyh-long",
							"This deletes the copy of the Framey you had before the last update. You cannot go back to that one any more.",
						),
					),
					foot(act("Cancel", back), act("Update", letGo, "fyh-stop")),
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
				"Updating",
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
				redraw(null, reply.current ? "You have the latest version" : "Updated. Framey is restarting.");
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
		const advanced = () => {
			at("advanced");
			const link = (name, sub, icon, route, i) => row({ name, sub, icon, plain: true }, i, () => framey.open(route));
			show(
				[
					top(home, "Advanced"),
					rows(
						link("Plugin tools", "Versions, order and repair", "sliders", "#modules", 0),
						link("Memory", "How many plugins run at once", "memory", "#settings:worker", 1),
						link("Upkeep checks", "Is a plugin still looked after?", "clock", "#settings:maintenance", 2),
						link("More settings", "Safe mode and tools", "code", "#settings:preferences", 3),
					),
				],
				home,
			);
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
