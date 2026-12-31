/* The logs of Framey and of each plugin, newest first, with mistakes in red and a button to copy them. Framey brings
   this file only when the page is opened. Front door: core.homeLogs(ui, back, found, id) shows the list, where found is
   the service's answer to log_list, or at once the log of the plugin called id. The service's side is fy_logs.py. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit || core.homeLogs) return;
	const { PER_PAGE, call, failure, list, node, text } = core.homeKit,
		T = core.word;
	const COPY_MAX = 30000; // Letters. More than this no chat and no issue takes in one piece.
	const style = document.createElement("style");
	style.dataset.fy = "core";
	style.textContent = `
.fyh-says{flex:none;box-sizing:border-box;height:60px;padding:8px 14px 0;overflow:hidden;color:#a9a9bd}
.fyh-log{flex:1;min-height:0;margin:8px 14px 0;overflow:hidden;font:16px/22px "DejaVu Sans Mono","Noto Sans Mono",monospace;white-space:pre}
.fyh-log div{height:22px;padding-left:10px;border-left:3px solid transparent}
.fyh-log .fyh-bad{border-color:#ff9a9a}
.fyh-log .fyh-ask{border-color:#ffc56b}
.fyh-log .fyh-soft{padding-left:0;border:0}`;
	document.head.append(style);

	const written = (at, options) => new Date(at * 1000).toLocaleString(core.dates && core.dates(), options);
	const CLOCK = { hour: "2-digit", minute: "2-digit", hourCycle: "h23" };
	const when = at => {
		const today = new Date(at * 1000).toDateString() === new Date().toDateString();
		return written(at, today ? CLOCK : { day: "numeric", month: "short", ...CLOCK });
	};
	const entriesOf = (part, only) => list(part.entries).filter(x => !only || x.tone);
	/* In the order it was written and with times that mean the same everywhere, for whoever helps. */
	const forOthers = (found, only) => {
		const stamp = at => (at ? new Date(at * 1000).toISOString().slice(0, 19) + "Z " : "");
		const all = list(found.parts)
			.reverse()
			.flatMap(part => ["\n== " + part.title, ...entriesOf(part, only).map(x => stamp(x.at) + x.lines.join("\n"))])
			.join("\n");
		const from = all.length > COPY_MAX ? all.indexOf("\n", all.length - COPY_MAX) : 0;
		return found.about + (from ? "\n[...]" : "") + all.slice(from) + "\n";
	};

	core.homeLogs = (ui, back, found, id) => {
		const { act, alive, copy, foot, hold, pager, problem, row, rows, show, top } = ui;
		const logs = list(found.logs);
		let size = null;
		const sub = x => {
			if (x.failed) return { sub: T("hp.stopped_working"), tone: "bad" };
			if (!x.id) return { sub: T("lo.starting_updates_and_steam") };
			return { sub: x.at ? T("lo.last_wrote", { when: when(x.at) }) : T("lo.nothing_written_yet") };
		};
		const choose = (page = 0) =>
			show(
				[
					top(back, T("hs.logs")),
					rows(
						...logs.slice(page * PER_PAGE, page * PER_PAGE + PER_PAGE).map((x, i) => {
							const item = { id: x.id, name: text(x.name, 80) || x.id, version: x.version, ...sub(x) };
							return row({ ...item, icon: x.id ? "" : "framey" }, page * PER_PAGE + i, () =>
								open(x, () => choose(page)),
							);
						}),
					),
					foot(pager(page, Math.ceil(logs.length / PER_PAGE), choose)),
				],
				back,
			);
		const open = (x, leave) => {
			const here = hold();
			return call("log_read", { id: x.id }).then(reply => {
				if (!alive(here)) return;
				const name = text(x.name, 80) || x.id;
				if (reply.error) return problem(name, failure(reply), leave, () => open(x, leave));
				read({ ...reply, name, framey: !x.id }, leave);
			});
		};

		/* What stands on the screen, one item for each line: its look, and its words. */
		const linesOf = (log, only, letters) => {
			const out = [];
			const say = (look, words) =>
				(words.match(new RegExp(`.{1,${letters}}`, "gu")) || [""]).forEach(piece => out.push([look, piece]));
			if (log.short) say("soft", T("lo.only_since_framey_started"));
			list(log.parts).forEach(part => {
				const entries = entriesOf(part, only);
				if (part.code) return say("bad", T("lo.cannot_be_read_" + part.kind));
				if (!log.framey && entries.length) say("soft", T("lo.part_" + part.kind, { when: when(part.at) }));
				[...entries]
					.reverse()
					.forEach(x => x.lines.forEach((line, i) => say(x.tone, (i || !x.at ? "" : when(x.at) + " ") + line)));
			});
			return out;
		};
		/* Nothing scrolls, so one page is as much as there is room for. */
		const measure = box => {
			const probe = node("", "0".repeat(20));
			probe.style.cssText = "display:inline-block;padding:0;border:0";
			box.append(probe);
			const letter = probe.getBoundingClientRect().width / 20;
			probe.remove();
			return {
				letters: letter ? Math.floor((box.clientWidth - 13) / letter) : 50,
				room: Math.floor(box.clientHeight / 22) || 14,
				/* Then "3 of 4" gives its room to the buttons. */
				narrow: letter > 0 && box.clientWidth < 480,
			};
		};
		const read = (log, leave, only = false, at = 0) => {
			const parts = list(log.parts),
				all = parts.flatMap(part => entriesOf(part)),
				mistakes = all.filter(x => x.tone).length;
			if (!parts.length) {
				const words = T(log.framey ? "lo.framey_wrote_nothing" : "lo.wrote_nothing", log);
				return show([top(leave, log.name), node("fyh-none", words), foot()], leave);
			}
			const says = node("fyh-says", all.length ? T("lo.look_through_it_first") : " ");
			says.setAttribute("role", "status");
			const press = async () => {
				if (await copy(forOthers(log, only), () => read(log, leave, only, at))) says.textContent = T("lo.copied");
			};
			const draw = pages => {
				const box = node("fyh-log");
				const under = foot(
					all.length > 0 && act(T("lo.copy"), press, "fyh-go"),
					mistakes > 0 &&
						mistakes < all.length &&
						act(T(only ? "lo.show_all" : "lo.mistakes_only"), () => read(log, leave, !only)),
					pages,
				);
				show([top(leave, log.name), says, box, under], leave);
				return box;
			};
			size = size || measure(draw());
			const { letters, room, narrow } = size;
			const lines = linesOf(log, only, letters);
			const box = draw(pager(at, Math.ceil(lines.length / room), to => read(log, leave, only, to), narrow));
			lines
				.slice(at * room, at * room + room)
				.forEach(([look, words]) => box.append(node(look && "fyh-" + look, words)));
		};
		const chosen = id && logs.find(x => x.id === id);
		return chosen ? open(chosen, back) : choose();
	};
})();
