/* The page on which a person chooses a file or folder for a plugin. Framey brings this file when a plugin asks, and it
   lies over that plugin's page, which stays as it is underneath.
   Front door: core.chooseFiles(asked, framey), with the event "files" of fy_choose.py and the window it is shown in. That
   part lists the folders and decides what may be chosen; this one only shows and asks. */
(() => {
	const core = __FY._k(typeof __fyt === "string" ? __fyt : "");
	const kit = core && core.homeKit;
	if (!kit || core.chooseFiles) return;
	const { add, call, list, node, text } = kit;
	const { icon } = core.tools;
	const T = core.word;
	const ROW = 64,
		MOST = 200; // Files at once: NAMES in fy_picked.py.
	const LANG = core.dates?.();
	const byName = new Intl.Collator(LANG, { numeric: true, sensitivity: "base" });
	const SORTS = ["name", "newest", "largest"];
	const style = document.createElement("style");
	style.dataset.fy = "core";
	style.textContent = `
.fyh-choose{position:absolute;inset:0;z-index:3;box-sizing:border-box;padding:12px;display:flex;flex-direction:column;background:#101018;font:400 20px/1.3 ${core.FONT};color:#fff}
.fyh-choose .fyh-who{margin:0 14px 4px;font-size:19px;line-height:24px}
.fyh-choose .fyh-note.fyh-ask{color:#ffc56b}
.fyh-choose .fyh-note.fyh-bad{color:#ff9a9a}
.fyh-choose .fyh-open{height:64px}
.fyh-choose .fyh-open[aria-pressed="true"]{border-color:#7565dd}
.fyh-choose .fyh-open>svg{width:28px}
.fyh-choose .fyh-title{line-height:30px}
.fyh-choose .fyh-title .fyh-sub{font-size:17px;line-height:22px;font-weight:400}
.fyh-chips{flex:none;display:flex;gap:8px;padding:0 4px}
.fyh-chips .fyh-b{flex:1 0 auto;min-width:64px!important;justify-content:center;padding:0 10px;font-size:19px;font-weight:600;background:#1d1d2b}
.fyh-chips .fyh-b>div{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fyh-chips .fyh-named{flex-shrink:1}
.fyh-chips.fyh-tight .fyh-b{padding:0 6px;font-size:17px}
.fyh-chips .fyh-b[aria-pressed="true"]{border-color:#7565dd}
.fyh-file{display:flex;flex:1;min-width:0;font-size:22px;font-weight:600;white-space:pre}
.fyh-file span:first-child{overflow:hidden;text-overflow:ellipsis}
.fyh-set{display:flex;align-items:center;height:72px;padding-left:14px;font-size:22px}
.fyh-set>div:first-child{flex:1;min-width:0}
.fyh-set>.fyh-sw{height:64px}`;
	document.head.append(style);

	/* Signs that cannot be shown, or that turn the reading direction to make "exe.png" out of another name. */
	const HIDDEN = /(?!\u200d)[\p{C}\p{Zl}\p{Zp}]/gu;
	const shown = name => String(name).replace(HIDDEN, "\ufffd");
	const brief = (name, most = 26) => (name.length > most ? name.slice(0, most - 1).trim() + "…" : name);
	/* A long name loses its middle, so that its end and its kind can be read. */
	const named = name => {
		const all = [...shown(name)],
			end = all.length > 24 ? 10 : 0;
		return add(
			node("fyh-file"),
			Object.assign(document.createElement("span"), { textContent: all.slice(0, all.length - end).join("") }),
			end && Object.assign(document.createElement("span"), { textContent: all.slice(-end).join("") }),
		);
	};
	const sized = bytes => {
		if (typeof bytes !== "number") return "";
		const step = Math.min(4, Math.floor(Math.log(Math.max(bytes, 1)) / Math.log(1000)));
		const unit = ["byte", "kilobyte", "megabyte", "gigabyte", "terabyte"][step];
		return new Intl.NumberFormat(LANG, {
			style: "unit",
			unit,
			unitDisplay: step ? "short" : "long",
			maximumFractionDigits: step > 1 ? 1 : 0,
		}).format(bytes / 1000 ** step);
	};
	const dated = seconds =>
		typeof seconds === "number" ? new Date(seconds * 1000).toLocaleDateString(LANG, { dateStyle: "medium" }) : "";
	const sorted = (entries, how) => {
		const value = { newest: x => x.mtime || 0, largest: x => x.size || 0 }[how];
		return entries.sort(
			(a, b) =>
				(b.type === "dir") - (a.type === "dir") || (value ? value(b) - value(a) : 0) || byName.compare(a.name, b.name),
		);
	};
	/* Why a folder cannot be shown, or cannot be chosen. */
	const WHY = {
		gone: "fc.not_there",
		not_there: "fc.not_there",
		not_dir: "fc.not_there",
		unreadable: "fc.not_yours",
		denied: "fc.not_yours",
		not_to_change: "fc.not_to_change",
		private: "fc.kept_closed",
		too_wide: "fc.too_wide",
		home_to_change: "fc.home_to_change",
		system: "fc.system_to_change",
	};
	const why = reply => (WHY[reply.code] ? T(WHY[reply.code]) : kit.failure(reply));
	const patternOf = pair => {
		try {
			return Array.isArray(pair) ? new RegExp(pair[0], pair[1].replace(/[gy]/g, "")) : null;
		} catch {
			return null; // A broken pattern hides nothing.
		}
	};

	let leaveOld = null;
	core.chooseFiles = (asked, framey) => {
		if (leaveOld) leaveOld();
		const { panel } = core.shell,
			page = panel.querySelector('[role="tabpanel"]'),
			under = [...panel.children],
			had = document.activeElement;
		const box = node("fyh fyh-choose");
		box.dataset.fy = "core";
		box.setAttribute("role", "dialog");
		box.setAttribute("aria-modal", "true");
		const ui = kit.make(box);
		const { act, alive, button, foot, iconButton, pager, toggle } = ui;
		const pattern = patternOf(asked.pattern),
			types = Array.isArray(asked.types) ? asked.types : [];
		const how = { hidden: asked.hidden === true, every: false, find: "", sort: "name" };
		let seen = {},
			picked = new Set(),
			again = asked.again === true,
			open = true;

		const over = () => {
			if (!open) return;
			open = false;
			leaveOld = null;
			watcher.disconnect();
			offPanel();
			ui.close();
			box.remove();
			under.forEach(e => (e.inert = false));
			if (had && had.isConnected) had.focus({ preventScroll: true });
		};
		const leave = () => {
			if (!open) return;
			over();
			call("choose_leave", { ticket: asked.ticket });
		};
		leaveOld = leave;
		/* The plugin's page went: another page was opened, or it was loaded again. */
		const watcher = new MutationObserver(leave);
		if (!asked.aside) watcher.observe(page, { childList: true }); // Or it lies over a page of Framey's own.
		const offPanel = framey.onPanel(on => !on && leave());

		const title = asked.folder ? T("fc.choose_a_folder") : T(asked.several ? "fc.choose_files" : "fc.choose_a_file");
		box.setAttribute("aria-label", title);
		const who = () => {
			const name = brief(shown(asked.plugin));
			if (asked.decky) return T(asked.folder ? "fc.asks_folder" : "fc.asks_file", { name });
			return T(asked.write ? "fc.may_change" : "fc.may_read", { name });
		};
		const cancel = () => iconButton("close", T("c.cancel"), leave, "fyh-end fyh-way");

		/* ---------- going and taking ---------- */

		const go = (at, more = {}) => {
			const turn = ui.hold();
			Object.assign(how, more);
			return call("choose_look", {
				ticket: asked.ticket,
				aside: asked.aside,
				at,
				hidden: how.hidden,
				every: how.every,
				find: how.find,
			}).then(reply => {
				if (!alive(turn)) return;
				if (reply.code === "late") return over();
				picked = new Set();
				if (reply.error) {
					const up = typeof at === "string" && at !== "/" ? at.replace(/\/[^/]*\/?$/, "") || "/" : null;
					seen = {
						home: seen.home,
						places: seen.places,
						at: at || "/",
						name: (at || "/").split("/").pop() || "/",
						up,
						entries: [],
						fault: why(reply),
					};
				} else {
					seen = { ...reply, entries: list(reply.entries), fault: "" };
					if (pattern && !how.every) {
						const all = seen.entries.length;
						seen.entries = seen.entries.filter(x => x.type === "dir" || pattern.test(x.name));
						seen.left += all - seen.entries.length;
					}
				}
				sorted(seen.entries, how.sort);
				draw(0);
			});
		};
		/* Another folder is seen from its beginning, and without the word that was looked for in the last one. */
		const enter = at => {
			again = false;
			return go(at, { find: "" });
		};
		const take = names => {
			const turn = ui.hold();
			return call("choose_take", { ticket: asked.ticket, at: seen.at, names }).then(reply => {
				if (!alive(turn)) return;
				if (!reply.error || reply.code === "late") return over();
				draw(0, why(reply));
			});
		};

		/* ---------- the folder ---------- */

		const heading = () => {
			const home = text(seen.home, 4096),
				at = String(seen.at || "");
			const where = home && at.startsWith(home + "/") ? "~" + at.slice(home.length) : at;
			const names = add(
				node("fyh-title"),
				node("fyh-name", at && at === home ? T("fc.home") : shown(seen.name || title)),
				at !== home && at !== "/" && node("fyh-sub", shown(where)),
			);
			const up = iconButton("up", T("fc.up"), () => enter(seen.up), "fyh-back fyh-slow");
			up.hidden = !seen.up;
			return add(node("fyh-top"), up, names, iconButton("sliders", T("fc.view"), view), cancel());
		};
		const LABELS = {
			home: "fc.home",
			downloads: "fc.downloads",
			games: "fc.games",
			drives: "fc.drives",
			last: "fc.last",
		};
		const places = () => {
			const all = list(seen.places);
			return add(
				node("fyh-chips"),
				/* There is room for four. The last folder is where the page opens anyway. */
				...all
					.filter(x => all.length < 5 || x.id !== "last")
					.map(x => {
						const label = x.id === "drive" ? shown(x.name) : LABELS[x.id] ? T(LABELS[x.id]) : "";
						if (!label) return null;
						const e = button(
							"fyh-slow" + (x.id === "drive" ? " fyh-named" : ""),
							label,
							() => enter(x.at),
							node("", label),
						);
						e.setAttribute("aria-pressed", String(x.at === seen.at));
						return e;
					}),
			);
		};
		const line = (x, redraw) => {
			const folder = x.type === "dir";
			const press = () => {
				if (folder) return enter(seen.at.replace(/\/$/, "") + "/" + x.name);
				if (!asked.several) return take([x.name]);
				if (!picked.delete(x.name) && picked.size < MOST) picked.add(x.name);
				redraw();
			};
			const side = folder ? "" : how.sort === "newest" ? dated(x.mtime) : sized(x.size);
			const label = [folder ? T("fc.folder_named", { name: shown(x.name) }) : shown(x.name), side];
			const on = picked.has(x.name);
			const e = button(
				"fyh-open fyh-slow" + (folder ? "" : " fyh-hand"),
				label.filter(Boolean).join(", "),
				press,
				icon(folder ? "folder" : on ? "good" : "file"),
				named(x.name),
				side && node("fyh-tag fyh-soft", side),
			);
			if (asked.several && !folder) e.setAttribute("aria-pressed", String(on));
			return e;
		};
		/* A clear word where there is nothing to press. */
		const nothing = () => {
			if (seen.fault) return seen.fault;
			if (how.find) return T("fc.nothing_named", { text: brief(how.find) });
			if (!seen.left) return T("fc.empty");
			return asked.folder ? T("fc.no_folder_in_here") : T("fc.nothing_that_fits");
		};
		const notes = fault => {
			if (fault) return [fault, "bad"];
			if (seen.refusal) return [why({ code: seen.refusal }), "ask"];
			if (seen.missing) return [T("fc.start_is_gone", { name: brief(shown(seen.missing)) }), "ask"];
			if (again) return [T("fc.did_not_suit"), "ask"];
			if (seen.system) return [T("fc.system"), "ask"];
			return seen.more ? [T("fc.many", { count: seen.entries.length }), "soft"] : null;
		};
		/* All of it in one go, so that keys and stick stay on the button they were on, or go to the first row. */
		const draw = (at, fault) => ui.keepFocus(() => lay(at, fault));
		const lay = (at, fault = "") => {
			const note = notes(fault),
				head = [
					heading(),
					node("fyh-who", who()),
					note && node("fyh-who fyh-note fyh-" + note[1], note[0]),
					places(),
				].filter(Boolean),
				middle = node("fyh-rows"),
				end = foot();
			ui.show([...head, middle, end], leave);
			/* Only the name that somebody gave a card may lose its end, and only when smaller letters are not enough. */
			const chips = box.querySelector(".fyh-chips");
			if ([chips, ...chips.querySelectorAll(".fyh-b>div")].some(e => e.scrollWidth > e.clientWidth))
				chips.classList.add("fyh-tight");
			/* As many rows as there is room for: that depends on the window and on the lines above. */
			const under = parseFloat(getComputedStyle(box).paddingBottom) || 0,
				room = box.clientHeight - under - end.offsetHeight - middle.offsetTop - 4;
			const each = Math.max(2, Math.floor(room / ROW)),
				pages = Math.ceil(seen.entries.length / each),
				redraw = () => draw(at),
				rows = seen.entries.slice(at * each, (at + 1) * each);
			middle.append(...(rows.length ? rows.map(x => line(x, redraw)) : [node("fyh-none", nothing())]));
			const use = asked.folder
				? act(T("fc.use_this_folder"), () => take(null), "fyh-go fyh-slow fyh-hand")
				: asked.several &&
					act(
						picked.size ? T("fc.choose_count", { count: picked.size }) : title,
						() => take([...picked]),
						"fyh-go fyh-hand",
					);
			if (use && (asked.folder ? seen.fault || seen.refusal : !picked.size)) use.setAttribute("aria-disabled", "true");
			end.append(...[use, pager(at, pages, to => draw(to))].filter(Boolean));
			end.classList.toggle("fyh-tight", end.scrollWidth > end.clientWidth); // As the kit does for a foot it is given.
		};

		/* ---------- what is shown, and in which order ---------- */

		const view = () => {
			const field = document.createElement("input");
			field.className = "fyh-field";
			field.dataset.fy = "";
			field.maxLength = 80;
			field.value = how.find;
			field.placeholder = T("fc.part_of_a_name");
			field.setAttribute("aria-label", T("fc.part_of_a_name"));
			const wish = { ...how };
			const done = () => go(seen.at, { ...wish, find: field.value.trim() });
			field.onkeydown = ev => {
				if (ev.key === "Enter" && ev.isTrusted) done();
			};
			const orders = node("fyh-chips");
			const order = () =>
				orders.replaceChildren(
					...SORTS.map(x => {
						const name = T({ name: "fc.by_name", newest: "fc.newest_first", largest: "fc.largest_first" }[x]);
						const e = button("", name, () => ((wish.sort = x), ui.keepFocus(order)), node("", name));
						e.setAttribute("aria-pressed", String(wish.sort === x));
						return e;
					}),
				);
			const set = (label, key) => {
				const line = add(node("fyh-set"), node("", label));
				const put = () =>
					line.append(
						toggle(label, wish[key], on => ((wish[key] = on), ui.keepFocus(() => (line.lastChild.remove(), put())))),
					);
				put();
				return line;
			};
			order();
			ui.show(
				[
					add(node("fyh-top"), node("fyh-title", T("fc.view")), cancel()),
					orders,
					set(T("fc.hidden"), "hidden"),
					(types.length || pattern) && !asked.only && !asked.folder && set(T("fc.every_kind"), "every"),
					add(node("fyh-typed"), field),
					foot(act(T("fc.show"), done, "fyh-go")),
				].filter(Boolean),
				() => draw(0),
			);
		};

		under.forEach(e => (e.inert = true));
		panel.append(box);
		ui.show(
			[
				add(node("fyh-top"), node("fyh-title", title), cancel()),
				node("fyh-who", who()),
				node("fyh-none fyh-late", T("hv.one_moment")),
			],
			leave,
		);
		box.querySelector(".fyh-b").focus({ preventScroll: true });
		return go(null);
	};
	core.onEnd(() => leaveOld && leaveOld());
})();
