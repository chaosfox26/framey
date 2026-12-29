/* One's own plugins in Framey's window: give one a name, see it run in the test room, find its files and its mistakes,
   and move it to the others when it is ready. Front door: core.homeOwn(ui, {show, back, live}) gives load(), make(card,
   back) and page(plugin). The service's side is fy_own.py. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit || !core.guest) return;
	const { BESIDE, add, call, failure, list, node, text } = core.homeKit;
	const { guest } = core;
	core.homeOwn = (ui, { show, back: home, live: liveBox }) => {
		const { act, alive, foot, pager, problem, remember, row, rows, said, tell, toggle, top, wait } = ui;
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
			field.setAttribute("aria-label", "Its name");
			field.maxLength = 40;
			field.value = text(card.make) || "My plugin";
			const note = said(" ");
			const go = () =>
				wait(
					call("own_make", { card: card.id, name: field.value }).then(reply => {
						if (reply.code === "taken") return { taken: reply };
						return reply;
					}),
					reply => {
						if (!reply.taken) return start(reply, "own_start", "It is yours now, and it runs.");
						field.value = text(reply.taken.try) || field.value;
						note.textContent = "That name is taken. How about this one?";
						field.focus();
					},
					error =>
						error.length > BESIDE
							? problem("Make a plugin", error, () => make(card, back))
							: (note.textContent = error),
					"Your plugin was not made",
				);
			field.onkeydown = ev => ev.key === "Enter" && __trusted(ev, true) && go();
			show(
				[
					top(back, "Make a plugin"),
					node("fyh-hi", "Give it a name, or keep this one."),
					add(node("fyh-form"), field),
					add(
						node("fyh-about"),
						node(
							"fyh-text fyh-soft",
							"A copy of what you just tried, in a test room with its own settings. Change it a little at a time.",
						),
					),
					foot(act("Make it", go, "fyh-go fyh-hand"), note),
				],
				back,
			);
		};

		const where = what => (what.line ? "Line " + what.line + " of " + what.file : what.file || "");
		/* It starts only by a press, never because its page is shown: a plugin that hangs would otherwise hold up Framey
		   each time it is opened, and could be neither changed nor removed. */
		const rest = plugin =>
			show(
				[
					top(home, plugin.name),
					node("fyh-hi", "Yours, in the test room"),
					liveBox(
						inside
							? "Framey is inside Steam right now. If your plugin gets stuck, Steam gets stuck too, until the headset restarts."
							: "It starts when you press Try it.",
					),
					foot(
						act("Try it", () => start(plugin, "own_start"), "fyh-go"),
						act("Change it", () => change(plugin)),
					),
				],
				home,
			);
		/* message: news in the line on top. wrong: {error, file, line} when it could not go on. */
		const page = (plugin, message = "", wrong = null) => {
			remember({ tab: "dev", own: plugin.id });
			if (!wrong && !guest.is(plugin.id)) return rest(plugin);
			const says = node(
				"fyh-hi" + (wrong ? " fyh-bad" : ""),
				wrong ? where(wrong) || "It stopped" : message || "Running in the test room",
			);
			const live = liveBox("");
			show(
				[
					top(home, plugin.name),
					says,
					live,
					wrong
						? foot(
								act("Try again", () => start(plugin, "own_start"), "fyh-go"),
								act("Show the log", () => log(plugin, () => page(plugin, "", wrong))),
							)
						: foot(
								act("It's ready", () => ready(plugin), "fyh-go"),
								act("Change it", () => change(plugin)),
							),
				],
				home,
			);
			if (wrong) {
				const line = node("fyh-path");
				live.append(
					line,
					node("fyh-why", wrong.error),
					node(
						"fyh-soft",
						wrong.line
							? "Mistakes are part of it. Fix that line, save, and try again. Your other plugins carry on."
							: "Your other plugins carry on.",
					),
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
				again: () => page(plugin, "Loaded again"),
			});
		};
		const start = (plugin, method, message = "") => {
			const at = show([top(home, plugin.name), node("fyh-none", "Starting…")], home);
			return guest.start(plugin.id, method, plugin.id).then(reply => {
				if (!alive(at)) return guest.is(plugin.id) && guest.stop();
				if (watching) call("own_watch", true);
				page(plugin, message, reply.error ? { ...reply, error: failure(reply) } : null);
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
					"Reload when I save was not changed",
				);
			};
			show(
				[
					top(back, plugin.name),
					rows(
						row({ name: "Where its files are", sub: "And how to change them", icon: "code" }, 0, () => files(plugin)),
						row(
							{ name: "Reload when I save", sub: "See a change at once", icon: "update", off: !watching },
							1,
							() => watch(!watching),
							toggle("Reload when I save", watching, watch),
						),
						row({ name: "Show the log", sub: "All it wrote, and every mistake", icon: "support" }, 2, () =>
							log(plugin, again),
						),
						row({ name: "Start fresh", sub: "Empty its settings, keep its files", icon: "undo" }, 3, () =>
							start(plugin, "own_fresh", "Started fresh"),
						),
					),
					foot(
						act("Remove", () => remove(plugin), "fyh-hand"),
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
						node("fyh-text fyh-soft", "Its files are in this folder on the headset:"),
						node("fyh-path", plugin.path),
						node("fyh-text", "main.js is what you see. backend.py is the Python part, if it has one."),
						node("fyh-text", "On the headset's desktop, open one with any text editor."),
						node("fyh-text", "From a computer, the guide “Make your first plugin” shows how."),
						node(
							"fyh-text fyh-soft",
							"The test room is no wall: a plugin there can do what all can. Only run what you wrote or trust.",
						),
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
						show([top(back, "The log"), box, foot(pager(to, count, turn))], back);
					};
				turn(at || count - 1);
			});

		const ready = plugin => {
			let keep = true;
			const back = () => page(plugin);
			const draw = () =>
				show(
					[
						top(back, "It's ready"),
						add(
							node("fyh-about"),
							node("fyh-long", "Well done! " + plugin.name + " moves to your other plugins."),
							node("fyh-text fyh-soft", "From then on it starts with Framey, and has a tile like the others."),
						),
						rows(
							row(
								{
									name: "Keep its settings",
									sub: keep ? "As they are now" : "It starts fresh",
									icon: "sliders",
									off: !keep,
								},
								0,
								flip,
								toggle("Keep its settings", keep, flip),
							),
						),
						foot(act("Move it", move, "fyh-go fyh-hand"), act("Not yet", back)),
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
					() => tell(plugin.name + " is one of your plugins now", "You find it on the first screen."),
					error => problem("It's ready", error, back, move),
					plugin.name + " was not moved",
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
					error => problem("Remove", error, back, gone),
					plugin.name + " was not removed",
				);
			show(
				[
					top(back, plugin.name),
					add(
						node("fyh-about"),
						node("fyh-long", "Remove " + plugin.name + "?"),
						node("fyh-text", "Its folder is deleted, with everything you wrote in it. It cannot be brought back."),
					),
					foot(act("Keep it", back), act("Remove", gone, "fyh-stop fyh-hand")),
				],
				back,
			);
		};
		return { load, make, page };
	};
})();
