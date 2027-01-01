/* One's own plugins in Framey's window: give one a name, see it run in the test room, find its files and its mistakes,
   and move it to the others when it is ready. Front door: core.homeOwn(ui, {show, back, live}) gives load(), make(card,
   back) and page(plugin). The service's side is fy_own.py. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit || !core.guest) return;
	const { add, call, failure, list, node, text } = core.homeKit;
	const T = core.word;
	const { guest } = core;
	core.homeOwn = (ui, { show, back: home, live: liveBox }) => {
		const { act, alive, failedOn, foot, pager, problem, remember, row, rows, said, tell, toggle, top, wait } = ui;
		let watching = false,
			inside = false;
		const load = () =>
			call("own_list").then(reply => {
				inside = reply.inside === true;
				return list(reply.plugins);
			});

		const make = (card, back) => {
			const field = document.createElement("input");
			field.className = "fyh-field";
			field.dataset.fy = "";
			field.setAttribute("aria-label", T("ho.its_name"));
			field.maxLength = 40;
			field.value = text(card.make) || T("ho.my_plugin");
			const note = said(" ");
			const go = () =>
				wait(
					call("own_make", { card: card.id, name: field.value }).then(reply => {
						if (reply.code === "taken") return { taken: reply };
						return reply;
					}),
					reply => {
						if (!reply.taken) return start(reply, "own_start", T("ho.it_is_yours_now_and_it_runs"));
						field.value = text(reply.taken.try) || field.value;
						note.textContent = T("ho.that_name_is_taken");
						field.focus();
					},
					failedOn(
						T("ho.make_a_plugin"),
						error => void (note.textContent = error),
						() => make(card, back),
					),
					T("ho.your_plugin_was_not_made"),
				);
			/* In braces: a handler that gives back false makes the browser drop the letter. */
			field.onkeydown = ev => {
				if (ev.key === "Enter" && __trusted(ev, true)) go();
			};
			show(
				[
					top(back, T("ho.make_a_plugin")),
					node("fyh-hi", T("ho.give_it_a_name")),
					add(node("fyh-form"), field),
					add(node("fyh-about"), node("fyh-text fyh-soft", T("ho.a_copy_of_what_you_just_tried_in_a_test"))),
					foot(act(T("ho.make_it"), go, "fyh-go fyh-hand"), note),
				],
				back,
			);
		};

		const STORE = {
			name: T("ho.get_it_into_the_store"),
			sub: T("ho.so_that_other_people_find_it"),
			icon: "link",
			byHand: true,
		};
		/* The page is long, so it opens in Steam or in a browser. A browser does not say whether it really did. */
		const guide = back =>
			wait(
				call("own_guide"),
				reply =>
					show(
						[
							top(back, STORE.name),
							add(
								node("fyh-about"),
								node(
									"fyh-long",
									reply.in_steam
										? T("ho.the_page_that_shows_how_is_open_in_steam")
										: reply.opened
											? T("ho.framey_asked_the_headsets_browser_to_open_the_page_that_shows_how")
											: T("ho.framey_could_not_ask_the_headsets_browser_just_now"),
								),
								node("fyh-text fyh-soft", T("ho.if_no_page_opens_read_it_on_a_computer_or_phone")),
								node("fyh-path", text(reply.address)),
							),
						],
						back,
					),
				error => problem(STORE.name, error, back, () => guide(back)),
				T("ho.the_page_about_the_store_was_not_opened"),
			);

		const where = what => (what.line ? T("ho.line_of_file", what) : what.file || "");
		/* It starts only by a press, never because its page is shown: a plugin that hangs would otherwise hold up Framey
		   each time it is opened, and could be neither changed nor removed. */
		const rest = plugin =>
			show(
				[
					top(home, plugin.name),
					node("fyh-hi", T("ho.yours_in_the_test_room")),
					liveBox(inside ? T("ho.framey_is_inside_steam_right_now") : T("ho.it_starts_when_you_press_try_it")),
					foot(
						act(T("ho.try_it"), () => start(plugin, "own_start"), "fyh-go"),
						act(T("ho.change_it"), () => change(plugin)),
					),
				],
				home,
			);
		/* Pretended for the plugin that is on the screen, so that one sees what it does. The headset stays awake. */
		const sleep = says => {
			const tellThem = (words, bad = false) =>
				Object.assign(says, { textContent: words, className: "fyh-hi" + (bad ? " fyh-bad" : "") });
			const heard = reply => {
				if (reply.code === "nothing_there") return tellThem(T("ho.it_has_nothing_for_sleep"), true);
				if (reply.error) return tellThem(failure(reply), true);
				if (reply.sleep.late) return tellThem(T("ho.before_sleep_it_took_too_long"), true);
				const [part, word] = reply.sleep.error
					? [reply.sleep, "ho.before_sleep_it_failed"]
					: [reply.wake, "ho.after_waking_it_failed"];
				if (part.error) return tellThem(T(word, { error: text(part.error, 90) }), true);
				return tellThem(T("ho.it_slept_and_woke_up"));
			};
			tellThem(T("ho.only_your_plugin_falls_asleep"));
			/* A moment for the page to say what it wants to hear. */
			setTimeout(() => says.isConnected && call("headset_play", guest.id()).then(heard), 600);
		};
		/* message: news in the line on top. wrong: {error, file, line} when it could not go on. sleeps: play that, too. */
		const page = (plugin, message = "", wrong = null, sleeps = false) => {
			remember({ tab: "dev", own: plugin.id });
			if (!wrong && !guest.is(plugin.id)) return rest(plugin);
			const says = node(
				"fyh-hi" + (wrong ? " fyh-bad" : ""),
				wrong ? where(wrong) || T("ho.it_stopped") : message || T("ho.running_in_the_test_room"),
			);
			const live = liveBox("");
			show(
				[
					top(home, plugin.name),
					says,
					live,
					wrong
						? foot(
								act(T("h.try_again"), () => start(plugin, "own_start"), "fyh-go"),
								act(T("ho.show_the_log"), () => log(plugin, () => page(plugin, "", wrong))),
							)
						: foot(
								act(T("ho.its_ready"), () => ready(plugin), "fyh-go"),
								act(T("ho.change_it"), () => change(plugin)),
							),
				],
				home,
			);
			if (wrong) {
				const line = node("fyh-path");
				live.append(
					line,
					node("fyh-why", wrong.error),
					node("fyh-soft", wrong.line ? T("ho.mistakes_are_part_of_it") : T("ho.your_other_plugins_carry_on")),
				);
				if (wrong.line)
					call("own_line", { id: plugin.id, file: wrong.file, line: wrong.line }).then(
						reply => (line.textContent = text(reply.text, 90)),
					);
				return;
			}
			guest.draw(live, {
				failed: what => page(plugin, "", what),
				noticed: what =>
					Object.assign(says, {
						textContent: [where(what), what.error].filter(Boolean).join(": "),
						className: "fyh-hi fyh-bad",
					}),
				again: () => page(plugin, T("ho.loaded_again")),
			});
			if (sleeps) sleep(says);
		};
		const start = (plugin, method, message = "", sleeps = false) => {
			const at = show([top(home, plugin.name), node("fyh-none", T("ho.starting"))], home);
			return guest.start(plugin.id, method, plugin.id).then(reply => {
				if (!alive(at)) return guest.is(plugin.id) && guest.stop();
				if (watching) call("own_watch", true);
				page(plugin, message, reply.error ? { ...reply, error: failure(reply) } : null, sleeps);
			});
		};

		/* Everything about changing it: where the files are, and what helps while one works on them. */
		const change = (plugin, message = "") => {
			const back = () => page(plugin),
				again = words => change(plugin, words);
			const watch = on => {
				if (!guest.is(plugin.id)) {
					watching = on; // The next start sees to it.
					return again();
				}
				return wait(
					call("own_watch", on),
					() => {
						watching = on;
						again();
					},
					error => again(error),
					T("ho.reload_when_i_save_was_not_changed"),
				);
			};
			show(
				[
					top(back, plugin.name),
					rows(
						row({ name: T("ho.where_its_files_are"), sub: T("ho.and_how_to_change_them"), icon: "code" }, 0, () =>
							files(plugin),
						),
						row(
							{ name: T("ho.reload_when_i_save"), sub: T("ho.see_a_change_at_once"), icon: "update", off: !watching },
							1,
							() => watch(!watching),
							toggle(T("ho.reload_when_i_save"), watching, watch),
						),
						row({ name: T("ho.show_the_log"), sub: T("ho.all_it_wrote_and_every_mistake"), icon: "support" }, 2, () =>
							log(plugin, again),
						),
						row({ name: T("ho.start_fresh"), sub: T("ho.empty_its_settings_keep_its_files"), icon: "undo" }, 3, () =>
							start(plugin, "own_fresh", T("ho.started_fresh")),
						),
					),
					foot(
						act(T("ho.play_sleep"), () =>
							guest.is(plugin.id) ? page(plugin, "", null, true) : start(plugin, "own_start", "", true),
						),
						act(T("ho.remove"), () => remove(plugin), "fyh-hand"),
						message && said(message, "bad"),
					),
				],
				back,
			);
		};
		const files = plugin =>
			show(
				[
					top(() => change(plugin), plugin.name),
					add(
						node("fyh-about"),
						node("fyh-text fyh-soft", T("ho.its_files_are_in_this_folder_on_the_headset")),
						node("fyh-path", plugin.path),
						node("fyh-text", T("ho.main_js_is_what_you_see")),
						node("fyh-text", T("ho.on_the_headsets_desktop_open_one_with_any_text_editor")),
						node("fyh-text", T("ho.from_a_computer_the_guide_make_your_first_plugin_shows")),
						node("fyh-text fyh-soft", T("ho.the_test_room_is_no_wall_a_plugin_there_can")),
					),
				],
				() => change(plugin),
			);
		const log = (plugin, back, at = 0) =>
			call("own_log", plugin.id).then(reply => {
				const lines = (reply.error ? failure(reply) : text(reply.text, 20000))
					.split("\n")
					.flatMap(x => x.match(/.{1,52}/g) || [""]);
				/* The newest is what one looks for, so the last page opens first. */
				const count = Math.ceil(lines.length / 18),
					turn = to => {
						const box = node("fyh-code");
						lines.slice(to * 18, to * 18 + 18).forEach(x => box.append(node("", x)));
						show([top(back, T("ho.the_log")), box, foot(pager(to, count, turn))], back);
					};
				turn(at || count - 1);
			});

		const ready = plugin => {
			let keep = true;
			const back = () => page(plugin);
			const draw = () =>
				show(
					[
						top(back, T("ho.its_ready")),
						add(
							node("fyh-about"),
							node("fyh-long", T("ho.well_done", plugin)),
							node("fyh-text fyh-soft", T("ho.from_then_on_it_starts_with_framey_and_has_a")),
						),
						rows(
							row(
								{
									name: T("ho.keep_its_settings"),
									sub: keep ? T("ho.as_they_are_now") : T("ho.it_starts_fresh"),
									icon: "sliders",
									off: !keep,
								},
								0,
								flip,
								toggle(T("ho.keep_its_settings"), keep, flip),
							),
							row(STORE, 1, () => guide(draw)),
						),
						foot(act(T("ho.move_it"), move, "fyh-go fyh-hand"), act(T("ho.not_yet"), back)),
					],
					back,
				);
			const flip = () => {
				keep = !keep;
				draw();
			};
			const move = () => {
				remember({ tab: "plugins" });
				wait(
					call("own_ready", { id: plugin.id, keep }),
					() => tell(T("ho.is_one_of_your_plugins_now", plugin), T("ho.you_find_it_on_the_first_screen")),
					error => problem(T("ho.its_ready"), error, back, move),
					T("ho.was_not_moved", plugin),
				);
			};
			draw();
		};
		const remove = plugin => {
			const back = () => change(plugin);
			const gone = () =>
				wait(
					call("own_remove", plugin.id),
					() => home(),
					error => problem(T("ho.remove"), error, back, gone),
					T("ho.was_not_removed", plugin),
				);
			show(
				[
					top(back, plugin.name),
					add(
						node("fyh-about"),
						node("fyh-long", T("ho.remove_name", plugin)),
						node("fyh-text", T("ho.its_folder_is_deleted_with_everything_you_wrote_in_it")),
					),
					foot(act(T("ho.keep_it"), back), act(T("ho.remove"), gone, "fyh-stop fyh-hand")),
				],
				back,
			);
		};
		return { load, make, page, guide, STORE };
	};
})();
