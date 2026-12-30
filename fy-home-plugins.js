/* The Plugins page: the list, and everything that can be done to one plugin.
   Front door: open(page, message), find(id, message, tone), added(id), arrived(id, message) and leftBehind(left). */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit) return;
	const { BESIDE, PER_PAGE, UNCHANGED, add, call, failure, fit, list, node, obj, plain, text } = core.homeKit;
	const LEFT = " is gone, but something was left behind",
		READY = "Ready to use",
		KEPT = " some of its settings could not be deleted";
	const settingsStayed = reply => Array.isArray(reply.purge_failed) && reply.purge_failed.length > 0;
	core.homePages = core.homePages || {};
	core.homePages.plugins = ui => {
		const {
			act,
			about,
			alive,
			card,
			carry,
			failedOn,
			foot,
			forgetNews,
			hold,
			iconButton,
			loading,
			pager,
			problem,
			reader,
			release,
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
			unavailable,
			wait,
			working,
		} = ui;
		const pageOf = id => framey.plugins.find(p => p.id === id && !p.dead);
		/* On, with nothing wrong. */
		const well = x =>
			x.enabled &&
			!x.paused &&
			!x.pending &&
			!x.fail &&
			x.decky_runtime_available !== false &&
			obj(x.compat).state !== "incompatible";
		/* Never loaded: a plugin copied in by hand looks like this until it is started. Whether it was, only the service
		   knows. That its page is not here can also mean that it is on its way, or that the plugin has none. */
		const needsStart = x =>
			well(x) && x.has_page !== false && x.page !== "loaded" && x.page !== "coming" && !pageOf(x.id);
		/* The service answers before the page has run. Until then the page that is here is the old one, or none. */
		const isStarting = x => well(x) && x.page === "coming";
		const STARTED = "Started";
		/* A page has run or failed, or has come later than its script. The screen on show is drawn again if it says
		   anything else now. News that comes while the list is being fetched may be missing in that list. */
		let onShow = null;
		const pageNews = new Map();
		const signs = x => [x.page, !!x.fail, !!pageOf(x.id)].join();
		const learn = (x, news) => {
			Object.assign(x, { page: "loaded", fail: news.fail });
			x.waiting = needsStart(x);
		};
		const drawAgain = id => {
			if (!onShow || !alive(onShow.at) || ui.busy()) return;
			const { of, draw } = onShow;
			if (of.some(({ x, was }) => x.id === id && signs(x) !== was)) draw();
		};
		const shows = (at, plugins, draw) => {
			onShow = { at, draw, of: plugins.map(x => ({ x, was: signs(x) })) };
			return at;
		};
		if (core.listen)
			ui.onClose(
				core.listen("page", raw => {
					const news = obj(raw),
						x = list(data.plugins).find(one => one.id === news.id);
					pageNews.set(news.id, news);
					if (x) learn(x, news);
					drawAgain(news.id);
				}),
			);
		if (core.onRegister) ui.onClose(core.onRegister(page => drawAgain(page.id)));
		let data = {},
			news = {},
			checked = ui.checked;
		const deckyList = x => obj(news.decky)[x.id];
		const fromStore = x => !!deckyList(x) || (Array.isArray(news.store) && news.store.includes(x.id));
		/* What the daily look found. What was found by hand in this window is newer, so that comes first. */
		const isReady = x =>
			checked[x.id]
				? obj(checked[x.id]).state === "update"
				: Array.isArray(news.plugins) && news.plugins.includes(x.id);
		const refresh = (at, message, tone) => {
			if (message) carry(message, tone, checked);
			pageNews.clear();
			const asked = ["list", "state_get", "status", "update_news"].map(method => call(method));
			return Promise.all(asked).then(([found, state, status, latest]) => {
				if (!alive(at)) return false;
				news = latest;
				release();
				if (!Array.isArray(found)) {
					unavailable("plugins", found.error ? failure(found) : "The plugin list did not load.");
					return false;
				}
				const order = Array.isArray(state.order) ? state.order : [];
				const rank = x => (order.includes(x.id) ? order.indexOf(x.id) : order.length);
				data = {
					state,
					settings: status.settings_state,
					setup: list(status.setup).filter(one => text(obj(one).text)),
					plugins: list(found)
						.filter(x => typeof x.id === "string")
						.map(x => ({ ...x, paused: state.safe === true }))
						.map(x => ({ ...x, waiting: needsStart(x) }))
						.sort((a, b) => rank(a) - rank(b)),
				};
				pageNews.forEach((one, id) => data.plugins.filter(x => x.id === id).forEach(x => learn(x, one)));
				return true;
			});
		};
		const openPlugins = (page = 0, message, tone) =>
			refresh(loading("plugins"), message, tone).then(ready => ready && plugins(page, message, tone));
		const due = () => data.plugins.filter(x => isReady(x) && !obj(data.state.frozen)[x.id]);
		/* A plugin is only said to be turned on or off once the list says the same. */
		const stuck = (id, on) => (data.plugins.some(x => x.id === id && x.enabled !== on) ? UNCHANGED : "");
		const hidden = id => Array.isArray(data.state.hidden) && data.state.hidden.includes(id);
		const unfinished = id =>
			data.plugins.some(x => x.id === id && x.pending) ? "The update is still waiting. Try again." : "";
		const describe = x => {
			const sure = fit(x, true);
			const item = {
				id: x.id,
				name: text(x.name, 80) || x.id,
				icon: x.id === "fan" ? "fan" : "",
				picture: x.icon,
				version: x.version,
				off: !x.enabled,
			};
			if (!x.enabled) return { ...item, sub: x.question ? "Off until you answer" : "Off" };
			if (x.pending) return { ...item, sub: "Update needs finishing", tone: "ask" };
			if (x.fail) return { ...item, sub: "Stopped working", tone: "bad" };
			if (sure.status === "bad")
				return { ...item, sub: x.decky_runtime_available === false ? sure.lines.at(-1)[1] : sure.label, tone: "bad" };
			if (isStarting(x)) return { ...item, sub: "Starting…" };
			if (x.waiting) return { ...item, sub: "Needs starting", tone: "ask" };
			if (isReady(x)) return { ...item, sub: "Update ready" };
			return { ...item, sub: x.version ? "Version " + text(x.version, 40) : "On" };
		};
		/* Turns a plugin on or off. Framey may have a question first, and until the answer is yes nothing of it runs. */
		const power = (x, index, on, back, done, failed, yes) => {
			const name = text(x.name, 80) || x.id;
			return wait(
				call(on ? "enable" : "disable", yes === undefined ? x.id : { id: x.id, yes }).then(reply =>
					reply.ask ? { ask: obj(reply.ask) } : reply,
				),
				reply =>
					reply.ask
						? question(reply.ask, index, back, () => power(x, index, on, back, done, failed, reply.ask.answer))
						: done(),
				failed,
				name + (on ? " was not turned on" : " was not turned off"),
				reply => reply.ask && [name + " is still off", "Framey has a question about it first."],
			);
		};
		/* "Not now" comes first, under the button that led here, so a double press cannot say yes. */
		const question = (ask, index, back, yes) => {
			const bare = card({ status: "soft", label: "If something goes wrong", lines: ask.out });
			bare.classList.add("fyh-bare");
			return show(
				[
					top(back, "Turn on"),
					about(
						{ name: text(ask.title, 80) },
						index,
						text(ask.trust),
						"soft",
						node("fyh-text", text(ask.may)),
						node("fyh-text fyh-soft", text(ask.more)),
						bare,
					),
					foot(act(text(ask.no), back), act(text(ask.yes), yes, "fyh-go fyh-slow fyh-hand")),
				],
				back,
			);
		};
		const plugins = (page = 0, message, tone) => {
			const all = data.plugins,
				count = Math.max(1, Math.ceil(all.length / PER_PAGE));
			page = Math.max(0, Math.min(page, count - 1));
			remember({ tab: "plugins", ...(page && { page }) });
			/* The list stays on screen while it is fetched again. */
			const again = (value, kind, wrong = () => "") =>
				refresh(hold(), value, kind).then(
					ready => ready && (wrong() ? plugins(page, wrong(), "bad") : plugins(page, value, kind)),
				);
			const waiting = due();
			const others = waiting.filter(x => !fromStore(x));
			let main = waiting.length
				? act(
						"Update " + (others.length || waiting.length),
						() => (others.length ? updateAll(others) : inStore(waiting[0])),
						"fyh-go",
					)
				: act("Check for updates", () => {
						note.textContent = "Checking…";
						wait(
							call("check"),
							reply => {
								checked = obj(reply.checked);
								const failed = Object.values(checked).filter(x => obj(x).state === "error").length,
									n = due().length;
								plugins(
									page,
									failed ? failed + " could not be checked" : n ? "" : "All up to date",
									failed ? "bad" : "soft",
								);
							},
							failedOn("Plugins", error => plugins(page, error, "bad"), again),
							"Your plugins were not checked",
						);
					});
			/* A longer message needs the button's room. The button is back on the next screen. */
			if (text(message).length > (count > 1 ? 20 : BESIDE) && !waiting.length) main = null;
			if (data.settings === "corrupt") {
				if (!message) tone = "bad";
				message = message || "Framey's settings file is damaged";
				const repair = () =>
					wait(
						call("settings_repair"),
						() => again("Fixed"),
						error => problem("Settings file", error, () => again(), repair, null, "settings_repair_failed"),
						"The settings file was not repaired",
					);
				main = act("Fix it", repair, "fyh-go");
			} else if (data.state.safe === true && !message) {
				message = "No plugin runs now";
				tone = "ask";
				const startAll = () => {
					note.textContent = "Framey is starting again…";
					wait(
						call("start_plain", false),
						reply => reply.restart || again("Plugins are on"),
						error => problem("Plugins", error, () => again(), startAll),
						"The plugins were not started",
					);
				};
				main = act("Start plugins", startAll, "fyh-go fyh-hand");
			}
			const lost = data.setup.some(one => one.key === "folder");
			if (data.setup.length && !message && data.state.safe !== true) {
				const inside = data.setup.some(one => one.key === "inside");
				message = lost
					? "Framey cannot use your plugins folder"
					: inside
						? "Your plugins need another place"
						: "A setting in loader.json is wrong";
				tone = "ask";
				const all = data.setup.map(one => text(one.text, 600)).join("\n\n");
				main = act("What is wrong", () => reader("Unusual settings", all, () => openPlugins(page)));
			}
			const note = said(message || " ", tone);
			const at = show([
				tabsBar("plugins"),
				all.length
					? rows(
							...all.slice(page * PER_PAGE, page * PER_PAGE + PER_PAGE).map((x, i) => {
								const item = describe(x),
									place = page * PER_PAGE + i;
								const enter = () => {
									const good = x.enabled && !x.pending && !x.fail && pageOf(x.id);
									if (good) framey.open(x.id);
									else manage(x, place);
								};
								return row(
									item,
									place,
									enter,
									toggle(item.name, x.enabled, on =>
										power(
											x,
											place,
											on,
											() => again(),
											() => again(on ? "Turned on" : "Turned off", "soft", () => stuck(x.id, on)),
											failedOn("Plugins", error => again(error, "bad"), again),
										),
									),
								);
							}),
						)
					: node(
							"fyh-none",
							lost ? "Your plugins come back with their folder." : "No plugins yet. Find some in the Store.",
						),
				foot(
					all.length || data.setup.length ? main : act("Open Store", () => tab("store"), "fyh-go"),
					note,
					pager(page, count, to => plugins(to), !!message),
				),
			]);
			return shows(at, all, () => plugins(page, message, tone));
		};
		/* The Store shows what is new in it, and its own button updates it. */
		const inStore = x =>
			deckyList(x)
				? core.openInDeckyStore
					? core.openInDeckyStore(x.id, deckyList(x))
					: framey.open("#decky-store")
				: ui.pages.store.open(0, "", false, x.id);
		const updateAll = targets => {
			const { at } = working(
				"Plugins",
				{ name: "Updating plugins", icon: "down" },
				0,
				targets.length + " to update",
				() => openPlugins(),
			);
			return call("batch_plan", {})
				.then(plan => {
					if (plan.error) return plan;
					const wanted = targets.map(x => x.id);
					const ids = list(plan.items)
						.filter(x => x.eligible === true && wanted.includes(x.id))
						.map(x => x.id);
					if (!ids.length)
						return { error: text(obj(list(plan.items)[0]).reason) || "Nothing can be updated right now." };
					return call("batch_apply", { ids });
				})
				.then(reply => {
					list(reply.results).forEach(x => {
						if (x.state === "ok" || x.state === "current") delete checked[x.id];
					});
					if (!alive(at)) return reply.error && tell("Your plugins were not updated", failure(reply));
					const failed = list(reply.results).filter(x => x.state !== "ok" && x.state !== "current");
					const back = () => openPlugins();
					if (reply.error || !Array.isArray(reply.results))
						return problem("Plugins", text(String(reply.error || "")) || "Framey did not answer.", back, () =>
							updateAll(targets),
						);
					if (failed.length)
						return problem(
							"Plugins",
							failed
								.map(x => (text(x.name) || x.id) + ": " + (text(x.error || x.reason, 600) || "update failed"))
								.join("\n"),
							back,
							() => updateAll(targets),
							null,
							"plugin_update_failed",
						);
					return openPlugins(
						0,
						reply.results.length === 1 ? "1 plugin updated" : reply.results.length + " plugins updated",
					);
				});
		};
		/* For a plugin that asks for devices at home: which it may use, and taking them back. */
		const devicesOf = (x, back) =>
			ui.pages.devices &&
			Object.keys(obj(x.home)).length > 0 &&
			act("Devices at home", () => ui.pages.devices.manage(x, back));
		const manage = (x, index, message, tone) => {
			remember({ tab: "plugins", plugin: x.id });
			const item = describe(x),
				back = () => openPlugins(Math.floor(index / PER_PAGE)),
				again = (value, kind) => find(x.id, value, kind),
				failed = failedOn(item.name, error => again(error, "bad"), again, x);
			const sure = fit(x, true);
			const go = (method, arg, done, missed) => wait(call(method, arg), () => again(done), failed, missed);
			const turn = (on, kind, label) =>
				act(
					label || (on ? "Turn on" : "Turn off"),
					() =>
						power(
							x,
							index,
							on,
							() => again(),
							() => find(x.id, on ? "Turned on" : "Turned off", "soft", undefined, () => stuck(x.id, on)),
							failed,
						),
					kind,
				);
			const start = () => wait(call("reload_one", x.id), () => again(STARTED), failed, item.name + " did not start");
			const drop = () => act("Remove", () => remove(x, index, () => manage(x, index))),
				unfit = obj(x.compat).state === "incompatible",
				fine = x.enabled && !x.pending && !x.fail && !unfit && !x.paused,
				starting = isStarting(x),
				quiet = fine && !starting && !x.waiting && !pageOf(x.id),
				/* What was asked for is only said to be done once its page has come. */
				ran = message === STARTED || message === "Restarted",
				told = !ran
					? message
					: x.fail
						? "It stopped right away."
						: quiet && message === STARTED
							? STARTED + ". It has no page to open."
							: message,
				word = starting && tone !== "bad" ? "" : told,
				/* What Framey's own list says about a Decky plugin whose code was read. It is why somebody comes here first. */
				noted = text(obj(x.decky_compat).note, 300),
				/* It stays hidden over a reinstall. Without a word, the install looks as if it had failed. */
				concealed =
					fine &&
					hidden(x.id) &&
					x.decky_runtime_available !== false &&
					x.has_page !== false &&
					!(x.page === "loaded" && !pageOf(x.id));
			let main, second;
			/* "retry" does the step that waits. "finish" would only throw the older copy away. */
			if (x.pending)
				main = act(
					"Finish update",
					() =>
						wait(
							call("retry", x.id),
							() => find(x.id, "Update finished", "soft", undefined, () => unfinished(x.id)),
							failed,
							item.name + " was not updated",
						),
					"fyh-go",
				);
			else if (x.decky_runtime_available === false)
				main = act("Decky settings", () => tab("settings", "decky"), "fyh-go");
			else if (unfit && sure.wantsNewer) {
				main = act("Update Framey", () => tab("settings", "check"), "fyh-go");
				second = x.enabled && turn(false);
			} else if (unfit) {
				main = x.enabled ? turn(false, "fyh-go") : drop();
				second = x.enabled && drop();
			} else if (!x.enabled) main = turn(true, "fyh-go", x.question && "See the question");
			else if (x.paused) main = act("Safe mode settings", () => framey.open("#settings:preferences"), "fyh-go");
			else if (x.fail)
				main = act("Try again", () => go("reload_one", x.id, "Restarted", item.name + " did not restart"), "fyh-go");
			else if (starting) main = turn(false);
			else if (x.waiting) main = act("Start", start, "fyh-go");
			else if (pageOf(x.id)) main = act("Open", () => framey.open(x.id), "fyh-go");
			else main = turn(false);
			if (concealed)
				second = act("Show it", () =>
					go("mod_hide", { id: x.id, hidden: false }, "It is no longer hidden", item.name + " is still hidden"),
				);
			const at = show(
				[
					top(
						back,
						"Plugins",
						iconButton("more", "More for " + item.name, () => options(x, index), ""),
					),
					about(
						item,
						index,
						x.enabled && !x.fail && sure.status === "bad" ? x.version && "Version " + text(x.version, 40) : item.sub,
						x.enabled && !x.fail && sure.status === "bad" ? "soft" : item.tone,
						word && node("fyh-text fyh-" + (tone || "soft"), word),
						/* A plugin that stopped has said so above. The rest is only worth reading if it holds a reason. */
						(!x.fail || unfit) && !starting && card(sure),
						obj(x.compat).badge === "name" && !word && node("fyh-text", text(x.compat.msg, 200)),
						noted && node("fyh-text fyh-why fyh-ask", noted),
						quiet &&
							!word &&
							!noted &&
							node(
								"fyh-text",
								x.has_backend === false
									? "This plugin has no page and runs nothing by itself. Another plugin can use it."
									: "This plugin works in the background.",
							),
						x.waiting && !word && !noted && node("fyh-text", "Press Start to load it."),
						x.left && !word && node("fyh-text fyh-soft", text(x.left, 120)),
						concealed && node("fyh-text", "It is hidden from the launcher, as you chose."),
						x.question && !message && node("fyh-text fyh-why", text(x.question, 300)),
						x.fail && node("fyh-text fyh-soft", "Try again, or send a report."),
					),
					foot(
						main,
						second || devicesOf(x, () => manage(x, index)),
						x.fail && act("Report", () => reportProblem(text(x.fail.msg, 600), "plugin_failed", x)),
					),
				],
				back,
			);
			shows(at, [x], () => manage(x, index, message, tone));
		};
		/* After an install: the list, or the plugin itself when it is hidden and that has to be said. */
		const arrived = (id, message) =>
			refresh(loading("plugins"), message).then(ready => {
				if (!ready) return;
				const index = data.plugins.findIndex(x => x.id === id);
				if (index < 0 || !hidden(id)) return plugins(0, message);
				/* The name is above it, and a long one would take the room. A window that comes next says the same. */
				carry(READY, "", checked);
				manage(data.plugins[index], index, READY);
			});
		/* Fetch the plugin again so a screen never shows what was true before an action. */
		const find = (id, message, tone, gone = message || "That plugin is no longer installed", wrong = () => "") =>
			refresh(hold(), message, tone).then(ready => {
				if (!ready) return;
				const index = data.plugins.findIndex(x => x.id === id);
				if (index < 0) return plugins(0, gone, tone);
				manage(data.plugins[index], index, wrong() || message, wrong() ? "bad" : tone);
			});
		/* Where an install leads. It may still be running, or have failed, so only a plugin in the list is called ready. */
		const added = id =>
			refresh(hold()).then(there => {
				if (!there) return;
				const x = data.plugins.find(one => one.id === id),
					go = () => find(id, READY, "soft");
				if (x) return core.homeNews ? core.homeNews(ui, text(x.name, 80) || id, go) : go();
				plugins();
				if (ui.pages.store) ui.pages.store.resume(id, ui.now());
			});
		const options = (x, index) => {
			const name = text(x.name, 80) || x.id,
				back = () => manage(x, index),
				failed = failedOn(
					name,
					error => find(x.id, error, "bad"),
					() => find(x.id),
					x,
				),
				ready = isReady(x),
				quiet = (data.state.quiet || []).includes(x.id);
			/* Only there once the plugin has sent a message through Steam, so most plugins keep four choices. */
			const hush = () =>
				wait(
					call("mod_quiet", { id: x.id, quiet: !quiet }),
					reply => {
						data.state = reply;
						options(x, index);
					},
					failed,
					"Messages of " + name + " were not changed",
				);
			const update = () => {
				if (fromStore(x) && ui.pages.store) return inStore(x);
				const { at } = working("Plugins", { name }, index, "Updating", back);
				return call("update", x.id).then(reply => {
					if (!reply.error) delete checked[x.id];
					if (!alive(at)) return reply.error && tell(name + " was not updated", failure(reply));
					if (reply.code === "removed") return openPlugins(0, name + " was removed, so it was not updated");
					if (reply.error)
						return problem(name, text(String(reply.error), 600), back, update, x, "plugin_update_failed");
					find(x.id, reply.current ? "Already up to date" : "Updated");
				});
			};
			show(
				[
					top(back, name),
					rows(
						row(
							{
								name: "Update",
								sub: ready ? "A new version is ready" : "Get the newest version",
								icon: "down",
								plain: !ready,
							},
							0,
							update,
						),
						row({ name: "Restart", sub: "If it is acting up", icon: "update", plain: true }, 1, () =>
							wait(call("reload_one", x.id), () => find(x.id, "Restarted"), failed, name + " did not restart"),
						),
						x.held
							? row({ name: "Go back a version", sub: "Undo the last update", icon: "undo", plain: true }, 2, () =>
									confirm(
										x,
										index,
										"Go back a version?",
										"This puts back the version you had before the last update.",
										"Go back",
										() =>
											wait(
												call("rollback", x.id),
												() => find(x.id, "The older version is back"),
												failed,
												name + " did not go back a version",
											),
									),
								)
							: row({ name: "More tools", sub: "Versions, order and repair", icon: "sliders", plain: true }, 2, () =>
									framey.open("#modules"),
								),
						row({ name: "Remove", sub: "Take it off Framey", icon: "bin", plain: true, tone: "" }, 3, () =>
							remove(x, index),
						),
						(x.messages || quiet) &&
							row(
								{
									name: "Messages in Steam",
									sub: quiet ? "Off for this plugin" : "Shown while Framey is closed",
									plain: true,
								},
								4,
								hush,
								toggle(name + ", messages in Steam", !quiet, hush),
							),
					),
					devicesOf(x) && foot(devicesOf(x, () => options(x, index))),
				],
				back,
			);
		};
		const confirm = (x, index, question, detail, label, run) => {
			const back = () => options(x, index);
			show(
				[
					top(back, text(x.name, 80) || x.id),
					about({ name: text(x.name, 80) || x.id }, index, question, "soft", node("fyh-text", detail)),
					foot(act("Cancel", back), act(label, run, "fyh-stop")),
				],
				back,
			);
		};
		/* The plugin is gone, but part of the clean-up did not work. That is worth a screen, and not a failure. Removing a
		   plugin makes the service load the window again, so the screen is handed over to the next window. */
		const leftBehind = left => {
			const name = text(left.name, 80),
				warning = text(left.warning, 600);
			/* Once it was read, no later window needs it. */
			const done = () => {
				forgetNews();
				return openPlugins();
			};
			carry("", "", checked, left);
			remember({ tab: "plugins" });
			show(
				[
					top(done, "Remove"),
					add(node("fyh-about"), node("fyh-long", name + LEFT + "."), node("fyh-text fyh-why", plain(warning))),
					foot(
						act("Done", done, "fyh-go"),
						act("Report", () => reportProblem(warning, "plugin_remove_failed", left)),
					),
				],
				done,
			);
		};
		/* Keep it comes first, so a double click cannot remove anything. */
		const remove = (x, index, back = () => options(x, index), purge = false) => {
			const name = text(x.name, 80) || x.id;
			const wipe = add(
				node("fyh-row"),
				add(
					node("fyh-words"),
					node("fyh-name", "Delete its settings too"),
					node("fyh-sub", purge ? "They cannot be brought back" : "Kept, in case you add it again"),
				),
				toggle("Delete its settings too", purge, on => remove(x, index, back, on)),
			);
			wipe.style.marginTop = "14px";
			show(
				[
					top(back, "Remove"),
					about({ name }, index, "Remove this plugin?", "soft", wipe),
					foot(
						act("Keep it", back),
						act(
							"Remove",
							() =>
								wait(
									call("uninstall", { id: x.id, purge }),
									reply =>
										text(reply.warning)
											? leftBehind({ name, version: x.version, warning: reply.warning })
											: settingsStayed(reply)
												? openPlugins(0, "Removed, but" + KEPT, "bad")
												: openPlugins(0, name + " was removed"),
									error =>
										problem("Remove", error, back, () => remove(x, index, back, purge), x, "plugin_remove_failed"),
									name + " was not removed",
									reply =>
										text(reply.warning)
											? [name + LEFT, text(reply.warning, 600)]
											: settingsStayed(reply) && [name + " is gone, but" + KEPT],
								),
							"fyh-stop",
						),
					),
				],
				back,
			);
		};

		return { open: openPlugins, find, added, arrived, leftBehind };
	};
})();
