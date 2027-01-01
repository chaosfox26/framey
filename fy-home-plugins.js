/* The Plugins page: the list, and everything that can be done to one plugin.
   Front door: open(page, message), find(id, message, tone), menu(id), added(id), arrived(id, message), leftBehind(left),
   versions(x, back, where), and takeOff(id, from, back), which is Remove for the Store. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit) return;
	const { cutOff, PER_PAGE, UNCHANGED, add, call, failure, fit, list, node, obj, plain, text, trustedName } =
		core.homeKit;
	const T = core.word,
		{ icon } = core.tools;
	/* These two are carried by key and only become a word on the screen: the plugin's page asks which of them it was. */
	const STARTED = "hp.started",
		RESTARTED = "hp.restarted";
	/* The service says this at the beginning of why a helper waits, as fy_early.py writes it. */
	const WAITS = "Its helper waits for room";
	/* Two pictures that only this page needs, drawn like the others. */
	const drawn = path => {
		const e = icon("plugin");
		e.firstChild.setAttribute("d", path);
		return e;
	};
	const pinIcon = () => drawn("M8 4h8M10 4v6l-3 4h10l-3-4V4M12 14v6"),
		penIcon = () => drawn("M4 20l1-5L16 4l4 4L9 19l-5 1M14 6l4 4");
	const spoken = message => (message === STARTED || message === RESTARTED ? T(message) : message);
	const settingsStayed = reply => Array.isArray(reply.purge_failed) && reply.purge_failed.length > 0;
	core.homePages = core.homePages || {};
	core.homePages.plugins = ui => {
		const {
			act,
			about,
			alive,
			button,
			card,
			carry,
			failedOn,
			foot,
			forgetNews,
			hold,
			iconButton,
			loading,
			makeRoom,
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
		const rights = core.homeRights && core.homeRights(ui),
			goesOn = core.homeBackground && core.homeBackground(ui);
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
		let data = {},
			news = {},
			checked = ui.checked;
		const take = found => {
			const order = Array.isArray(data.state.order) ? data.state.order : [];
			const rank = x => (order.includes(x.id) ? order.indexOf(x.id) : order.length);
			data.plugins = list(found)
				.filter(x => typeof x.id === "string")
				.map(x => ({ ...x, paused: data.state.safe === true }))
				.map(x => ({ ...x, waiting: needsStart(x) }))
				.sort((a, b) => rank(a) - rank(b));
		};
		const { asks: asksForList, has, shows } = ui.follow({ plugins: () => list(data.plugins), take, waits: needsStart });
		const deckyList = x => obj(news.decky)[x.id];
		/* The list that updates it, when that is not Framey's own or one of Decky's. */
		const otherList = x => obj(news.lists)[x.id];
		/* Which list it came from, for its card, when that is not Framey's own. */
		const LISTS = {
			testing: "rights.from_test_list",
			decky_stable: "rights.from_decky_stable",
			decky_testing: "rights.from_decky_testing",
		};
		const cameFrom = x => {
			const where = otherList(x) || deckyList(x);
			return where ? T(LISTS[where.source || where] || "rights.from_own_list") : "";
		};
		const fromStore = x => !!deckyList(x) || (Array.isArray(news.store) && news.store.includes(x.id));
		const ways =
			core.homeBack &&
			core.homeBack(ui, {
				find: (...all) => find(...all),
				options: (x, index) => options(x, index),
				versions: (...all) => versions(...all),
				restart: (x, failed) =>
					wait(
						call("reload_one", x.id),
						() => find(x.id, RESTARTED),
						failed,
						T("hp.did_not_restart", { name: text(x.name, 80) || x.id }),
					),
				comes: x => fromStore(x) || !!otherList(x),
			});
		/* What the daily look found. What was found by hand in this window is newer, so that comes first. */
		const isReady = x =>
			checked[x.id]
				? obj(checked[x.id]).state === "update"
				: Array.isArray(news.plugins) && news.plugins.includes(x.id);
		const refresh = (at, message, tone) => {
			if (message) carry(message, tone, checked);
			asksForList();
			const asked = ["list", "state_get", "status", "update_news"].map(method => call(method));
			return Promise.all(asked).then(([found, state, status, latest]) => {
				if (!alive(at)) return false;
				news = latest;
				release();
				if (!Array.isArray(found)) {
					unavailable("plugins", found.error ? failure(found) : T("hp.the_plugin_list_did_not_load"));
					return false;
				}
				data = {
					state,
					settings: status.settings_state,
					setup: list(status.setup).filter(one => text(obj(one).text)),
				};
				has(found);
				return true;
			});
		};
		const openPlugins = (page = 0, message, tone) =>
			refresh(loading("plugins"), message, tone).then(ready => {
				if (!ready) return;
				const late = obj(news.batch);
				if (!list(late.results).length) return plugins(page, message, tone);
				heard(late.id);
				const { rest, done } = outcome(late.results);
				return rest.length ? notUpdated(rest, done) : plugins(page, message || done, tone);
			});
		/* One that is off is left out, as the service leaves it out. */
		const due = () => data.plugins.filter(x => isReady(x) && x.enabled && !obj(data.state.frozen)[x.id]);
		/* A plugin is only said to be turned on or off once the list says the same. */
		const stuck = (id, on) => (data.plugins.some(x => x.id === id && x.enabled !== on) ? UNCHANGED : "");
		const hidden = id => Array.isArray(data.state.hidden) && data.state.hidden.includes(id);
		const pinned = id => Array.isArray(data.state.pinned) && data.state.pinned.includes(id);
		/* A quiet mark on the corner of its tile, where it takes no room from the words. */
		const markPinned = line => {
			const open = line.firstChild,
				mark = node("");
			mark.dataset.pinned = "";
			mark.style.cssText =
				"position:absolute;left:50px;top:4px;width:24px;height:24px;border-radius:12px;display:grid;place-items:center;background:#101018;color:#c9c9d8";
			mark.append(pinIcon());
			mark.firstChild.style.width = "18px";
			open.append(mark);
			open.setAttribute("aria-label", open.getAttribute("aria-label") + ", " + T("hp.pinned"));
			return line;
		};
		const unfinished = id =>
			data.plugins.some(x => x.id === id && x.pending) ? T("hp.the_update_is_still_waiting") : "";
		const helperWaits = x => text(x.late, 160).startsWith(WAITS);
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
			if (!x.enabled) return { ...item, sub: x.question ? T("hp.off_until_you_answer") : T("hp.off") };
			if (x.pending) return { ...item, sub: T("hp.update_needs_finishing"), tone: "ask" };
			if (x.fail) return { ...item, sub: T("hp.stopped_working"), tone: "bad" };
			if (sure.status === "bad")
				return { ...item, sub: x.decky_runtime_available === false ? sure.lines.at(-1)[1] : sure.label, tone: "bad" };
			if (isStarting(x)) return { ...item, sub: T("hp.starting") };
			if (obj(x.scripts).state === "asked") return { ...item, sub: T("hp.has_a_question_for_you"), tone: "ask" };
			if (x.waiting) return { ...item, sub: T("hp.needs_starting"), tone: "ask" };
			const waits = { app: "rights.waits", setup: "rights.waits_setup" }[obj(x.administrator).waits];
			if (waits) return { ...item, sub: T(waits), tone: "ask" };
			if (isReady(x))
				return {
					...item,
					sub: T(obj(otherList(x) || deckyList(x)).url ? "hp.update_from_own_list" : "hp.update_ready"),
				};
			if (helperWaits(x)) return { ...item, helper: "waits", sub: T("hp.its_helper_waits_for_room") };
			if (x.background) return { ...item, helper: "runs", sub: T("hp.keeps_running_in_the_background") };
			return { ...item, sub: x.version ? T("hp.version", { v: text(x.version, 40) }) : T("hp.on") };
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
				T(on ? "hp.was_not_turned_on" : "hp.was_not_turned_off", { name }),
				reply => reply.ask && [T("hp.is_still_off", { name }), T("hp.framey_has_a_question_about_it_first")],
			);
		};
		const spokenLines = lines => list(lines).map(([mark, words]) => [mark, core.say(words)]);
		/* "Not now" comes first, under the button that led here, so a double press cannot say yes. */
		const question = (ask, index, back, yes, { title = T("hp.turn_on"), no = back } = {}) => {
			const bare = card({ status: "soft", label: T("hp.if_something_goes_wrong"), lines: spokenLines(ask.out) });
			bare.classList.add("fyh-bare");
			const at = show(
				[
					top(back, title),
					about(
						{ name: text(ask.title, 80) },
						index,
						core.say(text(ask.trust)),
						"soft",
						node("fyh-text", core.say(text(ask.may))),
						node("fyh-text fyh-soft", core.say(text(ask.more))),
						bare,
					),
					foot(act(core.say(text(ask.no)), no), act(core.say(text(ask.yes)), yes, "fyh-go fyh-slow fyh-hand")),
				],
				back,
			);
			const all = bare.closest(".fyh-about");
			if (cutOff(all)) all.classList.add("fyh-dense");
			return at;
		};
		/* Whether it may run its own code in Steam's windows: a question of its own, and one press takes the yes back. */
		const ownCode = (x, index, answer) => {
			const back = () => find(x.id),
				name = text(x.name, 80) || x.id;
			return wait(
				call("decky_scripts", { id: x.id, answer }),
				reply =>
					reply.ask
						? question(obj(reply.ask), index, back, () => ownCode(x, index, reply.ask.answer), {
								title: T("hp.steams_windows"),
								no: () => ownCode(x, index, false),
							})
						: find(x.id, answer === false ? T("hp.it_may_not_do_that") : T("hp.allowed_and_started_anew"), "soft"),
				failedOn(name, error => find(x.id, error, "bad"), back, x),
				T("hp.the_answer_was_not_kept", { name }),
			);
		};
		const plugins = (page = 0, message, tone) => {
			message = spoken(message);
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
			/* A yes for Steam can stay with the new version of a Decky plugin, so only a person starts that. */
			const mostOften = waiting.length
				? act(T("hp.update_number", { n: waiting.length }), () => updateAll(waiting), handed(waiting))
				: act(T("hp.check_for_updates"), () => {
						note.textContent = T("hp.checking");
						wait(
							call("check"),
							reply => {
								checked = obj(reply.checked);
								const failed = Object.values(checked).filter(x => obj(x).state === "error").length,
									n = due().length;
								plugins(
									page,
									failed ? T("hp.could_not_be_checked", { count: failed }) : n ? "" : T("hp.all_up_to_date"),
									failed ? "bad" : "soft",
								);
							},
							failedOn(T("h.plugins"), error => plugins(page, error, "bad"), again),
							T("hp.your_plugins_were_not_checked"),
						);
					});
			let main = mostOften;
			if (data.settings === "corrupt") {
				if (!message) tone = "bad";
				message = message || T("hp.frameys_settings_file_is_damaged");
				const repair = () =>
					wait(
						call("settings_repair"),
						() => again(T("hp.fixed")),
						error => problem(T("hp.settings_file"), error, () => again(), repair, null, "settings_repair_failed"),
						T("hp.the_settings_file_was_not_repaired"),
					);
				main = act(T("hp.fix_it"), repair, "fyh-go");
			} else if (data.state.safe === true && !message) {
				message = T("hp.no_plugin_runs_now");
				tone = "ask";
				const startAll = () => {
					note.textContent = T("hp.framey_is_starting_again");
					wait(
						call("start_plain", false),
						reply => reply.restart || again(T("hp.plugins_are_on")),
						error => problem(T("h.plugins"), error, () => again(), startAll),
						T("hp.the_plugins_were_not_started"),
					);
				};
				main = act(T("hp.start_plugins"), startAll, "fyh-go fyh-hand");
			}
			const lost = data.setup.some(one => one.key === "folder");
			if (data.setup.length && !message && data.state.safe !== true) {
				const inside = data.setup.some(one => one.key === "inside");
				message = lost
					? T("hp.framey_cannot_use_your_plugins_folder")
					: inside
						? T("hp.your_plugins_need_another_place")
						: T("press.setup_wrong");
				tone = "ask";
				const all = data.setup.map(one => core.say(text(one.text, 600))).join("\n\n");
				main = act(T("hp.what_is_wrong"), () => reader(T("hp.unusual_settings"), all, () => openPlugins(page)));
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
								const line = row(
									item,
									place,
									enter,
									toggle(item.name, x.enabled, on =>
										power(
											x,
											place,
											on,
											() => again(),
											() => again(on ? T("hp.turned_on") : T("hp.turned_off"), "soft", () => stuck(x.id, on)),
											failedOn(T("h.plugins"), error => again(error, "bad"), again),
										),
									),
								);
								return pinned(x.id) ? markPinned(line) : line;
							}),
						)
					: node("fyh-none", lost ? T("hp.your_plugins_come_back_with_their_folder") : T("hp.no_plugins_yet")),
				foot(
					all.length || data.setup.length ? main : act(T("hp.open_store"), () => tab("store"), "fyh-go"),
					note,
					pager(page, count, to => plugins(to), !!message),
				),
			]);
			/* A longer message gets the button's room. The button is back on the next screen. */
			if (message && !waiting.length && main === mostOften) makeRoom(note, main);
			return shows(at, all, changed => (changed ? plugins(page) : plugins(page, message, tone)));
		};
		/* The Store shows what is new in it, and its own button updates it. */
		const inStore = x =>
			deckyList(x)
				? core.openInDeckyStore
					? core.openInDeckyStore(x.id, deckyList(x))
					: framey.open("#decky-store")
				: otherList(x) && core.openInStore
					? core.openInStore(x.id, otherList(x))
					: ui.pages.store.open(0, "", false, x.id);
		const handed = targets => "fyh-go" + (targets.some(deckyList) ? " fyh-hand" : "");
		/* A window that was closed before the end did not hear how it ended. The service keeps that for the next one. */
		const heard = id => id && call("update_news", { heard: id });
		const outcome = found => {
			const results = list(found),
				rest = results
					.filter(x => x.state !== "ok" && x.state !== "current")
					.map(x => ({
						...data.plugins.find(one => one.id === x.id),
						id: x.id,
						name: text(x.name, 80) || x.id,
						ask: x.state === "ask",
						why: plain(text(x.error || x.reason, 600)) || T("hp.update_failed"),
					})),
				count = results.filter(x => x.state === "ok").length;
			results.forEach(x => rest.some(one => one.id === x.id) || delete checked[x.id]);
			return { rest, done: count ? T("decks.updated", { count }) : rest.length ? "" : T("hp.all_up_to_date") };
		};
		/* All of them with one press, wherever they came from. The service does one after the other and tells which. */
		const updateAll = targets => {
			const back = () => openPlugins(),
				again = () => updateAll(targets),
				item = { name: T("hp.updating_plugins"), icon: "down" },
				{ at, progress } = working(T("h.plugins"), item, 0, T("hp.to_update", { count: targets.length }), back);
			if (core.listen)
				ui.onLeave(
					core.listen("batch", raw => {
						const { name, at: place, of } = obj(raw);
						if (alive(at) && place >= 1 && of >= place)
							progress(
								T("decks.updating", { name: text(name, 80), at: place, of }),
								(place - 1) / of,
								T("h.you_can_close_framey"),
							);
					}),
				);
			return call("batch_apply", { ids: targets.map(x => x.id), keep: true }).then(reply => {
				if (reply.error || !Array.isArray(reply.results)) {
					const wrong = failure(reply);
					return alive(at)
						? problem(T("h.plugins"), wrong, back, again, null, "plugin_update_failed")
						: tell(T("decks.none_updated"), wrong);
				}
				heard(reply.batch);
				const { rest, done } = outcome(reply.results);
				const reasons = rest.map(x => T("hp.update_failed_for", { name: x.name, why: x.why })).join("\n");
				if (!alive(at)) return tell(done || T("decks.none_updated"), reasons);
				if (!rest.length) return openPlugins(0, done);
				if (rest.length === 1 && !done && !rest[0].ask)
					return problem(T("h.plugins"), reasons, back, again, rest[0], "plugin_update_failed");
				return notUpdated(rest, done);
			});
		};
		/* Each one that stayed as it was, with its reason. A press shows all of the reason, or the page that asks. */
		const notUpdated = (rest, done, page = 0) => {
			const back = () => openPlugins(),
				here = () => notUpdated(rest, done, page),
				failed = rest.filter(x => !x.ask);
			show(
				[
					top(back, T("decks.left_as_is", { count: rest.length })),
					rows(
						...rest.slice(page * PER_PAGE, page * PER_PAGE + PER_PAGE).map((x, i) =>
							row(
								{
									id: x.id,
									name: x.name,
									version: x.version,
									picture: x.icon,
									sub: x.why,
									tone: x.ask ? "ask" : "bad",
									tag: x.ask && T("decks.ask_first"),
									tagTone: "ask",
								},
								page * PER_PAGE + i,
								() =>
									x.ask
										? inStore(x)
										: problem(
												T("h.plugins"),
												T("hp.update_failed_for", { name: x.name, why: x.why }),
												here,
												null,
												x,
												"plugin_update_failed",
											),
							),
						),
					),
					foot(
						failed.length
							? act(T("h.try_again"), () => updateAll(failed), handed(failed))
							: act(T("hp.done"), back, "fyh-go"),
						said(done || " "),
						pager(page, Math.ceil(rest.length / PER_PAGE), to => notUpdated(rest, done, to), !!done),
					),
				],
				back,
			);
		};
		/* What a plugin asked for, devices at home, files or folders, in words; nothing when it asked for none. */
		const usesDevices = x => ui.pages.devices?.label(x);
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
					label || (on ? T("hp.turn_on") : T("hp.turn_off")),
					() =>
						power(
							x,
							index,
							on,
							() => again(),
							() => find(x.id, on ? T("hp.turned_on") : T("hp.turned_off"), "soft", undefined, () => stuck(x.id, on)),
							failed,
						),
					kind,
				);
			const start = () => wait(call("reload_one", x.id), () => again(STARTED), failed, T("hp.did_not_start", item));
			const drop = () => act(T("hp.remove"), () => remove(x, index, () => manage(x, index))),
				unfit = obj(x.compat).state === "incompatible",
				fine = x.enabled && !x.pending && !x.fail && !unfit && !x.paused,
				starting = isStarting(x),
				quiet = fine && !starting && !x.waiting && !pageOf(x.id),
				/* What was asked for is only said to be done once its page has come. */
				ran = message === STARTED || message === RESTARTED,
				told = !ran
					? message
					: x.fail
						? T("hp.it_stopped_right_away")
						: quiet && message === STARTED
							? T("hp.started_without_a_page")
							: spoken(message),
				word = starting && tone !== "bad" ? "" : told,
				/* What Framey's own list says about a Decky plugin whose code was read. It is why somebody comes here first. */
				noted = text(obj(x.decky_compat).note, 300),
				/* Why its helper did not start by itself. */
				known = item.helper === "waits" || (obj(x.administrator).right && obj(x.works).on), // Two switches need room.
				late =
					fine && !starting && !word && core.say(text(x.late, 160).slice(known && helperWaits(x) && WAITS.length + 2)),
				/* It stays hidden over a reinstall. Without a word, the install looks as if it had failed. */
				concealed =
					fine &&
					hidden(x.id) &&
					x.decky_runtime_available !== false &&
					x.has_page !== false &&
					!(x.page === "loaded" && !pageOf(x.id));
			/* A yes can be taken back whatever else is so. The question is only for a plugin that runs. */
			const scripts = obj(x.scripts),
				allowed = scripts.state === "yes",
				asksNow = scripts.state && (allowed || (fine && !starting)),
				code =
					asksNow &&
					(label =>
						allowed
							? act(T(label), () => ownCode(x, index, false))
							: act(T("hp.see_the_question"), () => ownCode(x, index)));
			let main, second;
			/* "retry" does the step that waits. "finish" would only throw the older copy away. */
			if (x.pending)
				main = act(
					T("hp.finish_update"),
					() =>
						wait(
							call("retry", x.id),
							() => find(x.id, T("hp.update_finished"), "soft", undefined, () => unfinished(x.id)),
							failed,
							T("hp.was_not_updated", item),
						),
					"fyh-go",
				);
			else if (x.decky_runtime_available === false)
				main = act(T("hp.decky_settings"), () => tab("settings", "decky"), "fyh-go");
			else if (unfit && sure.wantsNewer) {
				main = act(T("hp.update_framey"), () => tab("settings", "check"), "fyh-go");
				second = code ? code("hp.take_it_back") : x.enabled && turn(false); // Three do not fit; the list has a switch.
			} else if (unfit) {
				main = x.enabled ? turn(false, "fyh-go") : drop();
				second = x.enabled && drop();
			} else if (!x.enabled)
				main = turn(true, "fyh-go", x.question ? T("hp.see_the_question") : x.broke && T("h.try_again"));
			else if (x.paused) main = act(T("hp.safe_mode_settings"), () => framey.open("#settings:preferences"), "fyh-go");
			else if (x.fail)
				main = act(T("h.try_again"), () => go("reload_one", x.id, RESTARTED, T("hp.did_not_restart", item)), "fyh-go");
			else if (starting) main = turn(false);
			else if (x.waiting) main = act(T("hp.start"), start, "fyh-go");
			else if (pageOf(x.id)) main = act(T("hp.open"), () => framey.open(x.id), "fyh-go");
			else main = turn(false);
			/* A copy from before the last update is one press away, and so is taking updates again. */
			const stays = ways && ways.stays(x, data.state.frozen),
				earlier = ways && ways.earlier(x, failed);
			if (earlier && x.fail && !second) second = earlier;
			if (stays && fine && !starting) second = second || act(T("vs.let_it_update"), () => ways.goOn(x, failed));
			/* A plugin may have stopped because it lacks these rights, so the switch stands there then too. */
			const mayNeed = x.enabled && !x.pending && !!x.fail && !unfit && obj(x.administrator).right === "backend",
				showRights = (fine || mayNeed) && !starting && rights,
				/* It stands above the switch already, so it is not said twice. */
				switchCard = showRights && rights.card(x, error => again(error, error && "bad")),
				/* May it work without being opened? Only a plugin that wants to has this switch. */
				background =
					fine &&
					!starting &&
					goesOn &&
					goesOn.card(
						x,
						() => find(x.id),
						error => again(error, "bad"),
						late,
					),
				/* What went wrong with its rights needs the room, and the note is back when that is mended. */
				note = noted && !(switchCard && obj(x.administrator).wrong) && node("fyh-text fyh-why fyh-ask", noted),
				alone = fine && !starting && !background && x.background,
				runs =
					alone &&
					node(
						"fyh-text fyh-soft",
						[
							x.version && T("hp.version", { v: text(x.version, 40) }) + ".",
							!item.helper && T("hp.it_keeps_running_in_the_background"),
							T("hp.turn_it_off_to_end_all_of_it"),
						]
							.filter(Boolean)
							.join(" "),
					),
				changes = fine && !word && core.homeKit.steamPages(x),
				waits = late && !background && node("fyh-text fyh-soft fyh-whole", late),
				asks = asksNow && !word && node("fyh-text fyh-whole", core.say(text(scripts.text, 200))),
				checks = (!x.fail || unfit) && !starting && !(switchCard && sure.status !== "bad") && card(sure);
			if (switchCard && obj(x.administrator).update && isReady(x) && fromStore(x) && ui.pages.store)
				second = act(T("hp.update"), () => inStore(x));
			if (concealed)
				second = act(T("hp.show_it"), () =>
					go("mod_hide", { id: x.id, hidden: false }, T("hp.it_is_no_longer_hidden"), T("hp.is_still_hidden", item)),
				);
			if (code && !second) second = code("hp.take_it_back");
			const at = show(
				[
					top(
						back,
						T("h.plugins"),
						iconButton("more", T("hp.more_for", item), () => options(x, index), ""),
					),
					about(
						/* Beside the switch for administrator rights its maker's name stands first. */
						switchCard ? { ...item, name: trustedName(x) } : item,
						index,
						x.enabled && !x.fail && sure.status === "bad"
							? x.version && T("hp.version", { v: text(x.version, 40) })
							: item.tone
								? item.sub
								: [item.sub, x.archived && T("facts.closed"), x.supported && T("rights.supported"), cameFrom(x)]
										.filter(Boolean)
										.join(" · "),
						x.enabled && !x.fail && sure.status === "bad" ? "soft" : item.tone,
						core.notes?.place(x.id, act), // What it does just now, with Stop.
						word && node("fyh-text fyh-" + (tone || "soft"), word),
						/* A plugin that stopped has said so above. The rest is only worth reading if it holds a reason. */
						switchCard,
						checks,
						obj(x.compat).badge === "name" && !word && node("fyh-text", text(x.compat.msg, 200)),
						note,
						background,
						quiet &&
							!switchCard &&
							!background &&
							!x.background && // It says so below, or why it does not.
							!x.late &&
							!word &&
							!noted &&
							node(
								"fyh-text",
								x.has_backend === false
									? T("hp.this_plugin_has_no_page_and_runs_nothing_by_itself")
									: T("hp.this_plugin_works_in_the_background"),
							),
						runs,
						changes,
						waits,
						asks,
						x.waiting && !word && !noted && node("fyh-text", T("hp.press_start_to_load_it")),
						x.left && !word && node("fyh-text fyh-soft", core.say(text(x.left, 120))),
						stays && fine && !word && node("fyh-text fyh-soft", T("vs.stays", { v: text(x.version, 60) })),
						concealed && node("fyh-text", T("hp.it_is_hidden_from_the_launcher_as_you_chose")),
						(x.question || x.broke) && !message && node("fyh-text fyh-why", core.say(text(x.question || x.broke, 300))),
						text(x.aside) &&
							!word &&
							node("fyh-text fyh-soft fyh-whole", T("vs.settings_aside", { where: text(x.aside, 200) })),
						x.fail &&
							(ways && ways.clean(x) && !unfit
								? ways.again(x, 0, () => manage(x, index))
								: node("fyh-text fyh-soft", T("hp.try_again_or_send_a_report"))),
					),
					foot(
						main,
						second ||
							(usesDevices(x) &&
								!x.fail &&
								act(usesDevices(x), () => ui.pages.devices.manage(x, () => manage(x, index)))),
						unfit && x.enabled && !sure.wantsNewer && code && code("hp.take_it_back"),
						x.fail && act(T("h.report"), () => reportProblem(text(x.fail.msg, 600), "plugin_failed", x)),
						/* A line has room for three. Devices at home is also under the dots, and the log under Help. */
						x.fail &&
							!second &&
							ui.pages.settings?.logs &&
							act(T("ho.show_the_log"), () => ui.pages.settings.logs(() => manage(x, index), x.id)),
						concealed && code && code("hp.take_it_back"),
						/* Off is what a person makes it after a bad update, so it is there then too. */
						(fine ? !starting && !stays : !x.enabled) && second !== earlier && earlier,
					),
				],
				back,
			);
			ui.wholeLines(x, sure.status, checks, changes, runs, asks, waits, note);
			if (switchCard) ui.onLeave(rights.follow(x, () => again()));
			shows(at, [x], changed => {
				const now = data.plugins.findIndex(one => one.id === x.id);
				if (now < 0) return plugins(0, T("hp.that_plugin_is_no_longer_installed"));
				manage(data.plugins[now], now, ...(changed ? [] : [message, tone]));
			});
		};
		/* After an install: the list, or the plugin itself when it is hidden and that has to be said. */
		const arrived = (id, message) =>
			refresh(loading("plugins"), message).then(ready => {
				if (!ready) return;
				const index = data.plugins.findIndex(x => x.id === id);
				if (index < 0 || !hidden(id)) return plugins(0, message);
				/* The name is above it, and a long one would take the room. A window that comes next says the same. */
				carry(T("hp.ready_to_use"), "", checked);
				manage(data.plugins[index], index, T("hp.ready_to_use"));
			});
		/* Fetch the plugin again so a screen never shows what was true before an action. */
		const find = (id, message, tone, gone = message || T("hp.that_plugin_is_no_longer_installed"), wrong = () => "") =>
			refresh(hold(), message, tone).then(ready => {
				if (!ready) return;
				const index = data.plugins.findIndex(x => x.id === id);
				if (index < 0) return plugins(0, gone, tone);
				manage(data.plugins[index], index, wrong() || message, wrong() ? "bad" : tone);
			});
		/* From the dots on a plugin's own page: its list at once. */
		const menu = id =>
			refresh(hold()).then(ready => {
				if (!ready) return;
				const index = data.plugins.findIndex(x => x.id === id);
				if (index < 0) return plugins(0, T("hp.that_plugin_is_no_longer_installed"));
				remember({ tab: "plugins", plugin: id });
				options(data.plugins[index], index);
			});
		/* Where an install leads. It may still be running, or have failed, so only a plugin in the list is called ready. */
		const added = id =>
			refresh(hold()).then(there => {
				if (!there) return;
				if (data.plugins.some(one => one.id === id)) return find(id, T("hp.ready_to_use"), "soft");
				plugins();
				if (ui.pages.store) ui.pages.store.resume(id, ui.now());
			});
		/* A page whose file comes only when somebody opens it. */
		const brought = (asked, page, draw, failed, missed) =>
			wait(asked, found => (core[page] ? draw(core[page], found) : failed(T("h.that_did_not_work"))), failed, missed);
		/* "where" is the list of a plugin that is not installed. */
		const versions = (x, back, where, clean = false) => {
			const failed = failedOn(text(x.name, 80) || x.id, error => find(x.id, error, "bad"), back, x);
			return brought(
				call("versions_list", { page: true }),
				"homeVersions",
				draw => draw(ui, x, { back, where, failed, clean, goBack: ways && ways.goBack }),
				failed,
			);
		};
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
					T("hp.messages_not_changed", { name }),
				);
			/* The list comes next, open where the plugin stands now, so the person sees what the press did. */
			const on = pinned(x.id),
				pin = () =>
					wait(
						call("mod_order", { id: x.id, pinned: !on }),
						() => {
							const done = on ? "hp.no_longer_pinned" : hidden(x.id) ? "hp.pinned_but_hidden" : "hp.pinned_and_first";
							return refresh(hold(), T(done), "soft").then(there => {
								const at = there && data.plugins.findIndex(one => one.id === x.id);
								return there && plugins(Math.floor(Math.max(0, at) / PER_PAGE), T(done), "soft");
							});
						},
						failed,
						T(on ? "hp.is_still_pinned" : "hp.was_not_pinned", { name }),
					),
				pinWords = T(on ? "hp.unpin" : "hp.pin");
			const stays = ways && ways.stays(x, data.state.frozen);
			const update = () => {
				if (stays) return ways.goOn(x, failed);
				if (fromStore(x) && ui.pages.store) return inStore(x);
				const { at } = working(T("h.plugins"), { name }, index, T("hp.updating"), back);
				return call("update", x.id).then(reply => {
					if (!reply.error) delete checked[x.id];
					if (!alive(at)) return reply.error && tell(T("hp.was_not_updated", { name }), failure(reply));
					if (reply.code === "removed") return openPlugins(0, T("hp.removed_so_not_updated", { name }));
					if (reply.error)
						return problem(name, text(String(reply.error), 600), back, update, x, "plugin_update_failed");
					find(x.id, reply.current ? T("hp.already_up_to_date") : T("hp.updated"));
				});
			};
			const howItWent = () =>
				brought(
					call("report_draft", { tried: x.id }),
					"homeVerdict",
					(draw, found) => draw(ui, x, () => options(x, index), found),
					failed,
					T("hv.was_not_made", { name }),
				);
			const renamed = words => find(x.id, words, "soft");
			const rename = () =>
				brought(
					call("mod_name", { page: true }),
					"homeRename",
					draw => draw(ui, x, () => options(x, index), renamed),
					failed,
					T("hn.was_not_renamed", { name }),
				);
			const made = { name: text(x.maker_name, 80), maker: text(x.maker, 60) };
			const really = made.name && (made.maker ? T("hn.made", made) : made.name);
			const title = really ? add(node("fyh-named"), node("fyh-name", name), node("fyh-sub", really)) : name;
			/* Half as wide as a row, so that everything has its word and a large target, and nothing scrolls. */
			const half = (picture, label, run, spoken = label) => button("fyh-half", spoken, run, picture, node("", label));
			const more = () => framey.open("#modules");
			const messages = () => {
				const e = toggle(T("hp.messages_in_steam"), !quiet, hush, false, "fyh-half");
				e.prepend(node("", T("hp.messages_in_steam")));
				return e;
			};
			/* Remove is always the last one, at the bottom right. */
			const page = rows();
			page.classList.add("fyh-options");
			show(
				[
					/* The dots were there before, so the second half of a double press must not open it. */
					top(back, title, (!x.own_way || x.held) && iconButton("sliders", T("hp.more_tools"), more, "fyh-slow")),
					add(
						page,
						row(
							{
								name: T(stays ? "vs.let_it_update" : "hp.update"),
								sub: stays
									? T("vs.stays", { v: text(x.version, 60) })
									: ready
										? T("hp.a_new_version_is_ready")
										: T("hp.get_the_newest_version"),
								icon: "down",
								plain: !ready,
							},
							0,
							update,
						),
						...(ways ? ways.rows(x, index, failed, half) : []),
						half(pinIcon(), pinWords, pin),
						half(penIcon(), T("hn.rename"), rename, T("hn.rename_name", { name })),
						half(icon("support"), T("hv.how_did_it_go"), howItWent),
						usesDevices(x) &&
							half(icon("memory"), usesDevices(x), () => ui.pages.devices.manage(x, () => options(x, index))),
						(x.messages || quiet) && messages(),
						half(icon("bin"), T("hp.remove"), () => remove(x, index)),
					),
				],
				back,
			);
		};
		/* The plugin is gone, but part of the clean-up did not work. That is worth a screen, and not a failure. Removing a
		   plugin makes the service load the window again, so the screen is handed over to the next window. */
		const leftBehind = left => {
			const name = text(left.name, 80),
				from = left.from && obj(left.from),
				warning = text(left.warning, 600);
			/* Once it was read, no later window needs it. */
			const done = () => {
				forgetNews();
				return removed(from);
			};
			carry("", "", checked, left);
			if (!from) remember({ tab: "plugins" });
			show(
				[
					top(done, T("hp.remove")),
					add(
						node("fyh-about"),
						node("fyh-long", T("hp.left_behind_sentence", { name })),
						node("fyh-text fyh-why", plain(warning)),
					),
					foot(
						act(T("hp.done"), done, "fyh-go"),
						act(T("h.report"), () => reportProblem(warning, "plugin_remove_failed", left)),
					),
				],
				done,
			);
		};
		/* A removal that began in a Store ends there. "from" is plain facts, so that the next window can read it too. */
		const removed = (from, message, tone) => {
			if (!from || !ui.pages.store) return openPlugins(0, message, tone);
			if (message && !from.large) carry(message, tone, checked);
			return ui.pages.store.back(from, message);
		};
		const takeOff = (id, from, back) =>
			refresh(hold()).then(ready => {
				if (!ready) return;
				const index = data.plugins.findIndex(x => x.id === id);
				if (index < 0) return removed(from, T("hp.that_plugin_is_no_longer_installed"));
				remove(data.plugins[index], index, back, false, from);
			});
		/* Keep it comes first, so a double click cannot remove anything. */
		const remove = (x, index, back = () => options(x, index), purge = false, from = null) => {
			const name = text(x.name, 80) || x.id;
			const wipe = add(
				node("fyh-row"),
				add(
					node("fyh-words"),
					node("fyh-name", T("hp.delete_its_settings_too")),
					node("fyh-sub", purge ? T("hp.they_cannot_be_brought_back") : T("hp.kept_in_case_you_add_it_again")),
				),
				toggle(T("hp.delete_its_settings_too"), purge, on => remove(x, index, back, on, from)),
			);
			wipe.style.marginTop = "14px";
			show(
				[
					top(back, T("hp.remove")),
					about(
						{ name },
						index,
						T("hp.remove_this_plugin"),
						"soft",
						wipe,
						x.id === "fan" && node("fyh-text fyh-soft", T("hp.only_the_app_brings_it_back")),
					),
					foot(
						act(T("hp.keep_it"), back),
						act(
							T("hp.remove"),
							() =>
								wait(
									call("uninstall", { id: x.id, purge }),
									reply =>
										text(reply.warning)
											? leftBehind({ name, maker_name: x.maker_name, version: x.version, warning: reply.warning, from })
											: settingsStayed(reply)
												? removed(from, T("hp.removed_but_settings_stayed"), "bad")
												: removed(from, T("hp.was_removed", { name })),
									error =>
										problem(
											T("hp.remove"),
											error,
											back,
											() => remove(x, index, back, purge, from),
											x,
											"plugin_remove_failed",
										),
									T("hp.was_not_removed", { name }),
									reply =>
										text(reply.warning)
											? [T("hp.left_behind", { name }), text(reply.warning, 600)]
											: settingsStayed(reply) && [T("hp.settings_left_behind", { name })],
								),
							"fyh-stop",
						),
					),
				],
				back,
			);
		};

		return { open: openPlugins, find, menu, versions, added, arrived, leftBehind, takeOff };
	};
})();
