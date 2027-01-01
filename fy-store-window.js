/* Draws a store inside the Framey window, in the version 4 look. What it says comes from fy-store-view.js. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.storeView || core.storeWindow) return;
	const { text } = core.storeView;
	const T = (key, vars) => framey.i18n.t("core", key, vars);
	/* What the Store's files and the service say is English inside, because screens and buttons are found by it. It is put
	   into the chosen language here, where it is drawn. What a plugin's maker wrote stays as it is: raw(). */
	const say = words => core.say(words);
	const ROWS = 4;
	/* What stands under these is the maker's own. */
	const THEIRS = ["Name", "Description", "Tags"];
	/* Why the list was not changed, where there is room for a few words only. The page before says it whole. */
	const SOURCE_ERRORS = { "": "lists.no_address", bad_source: "lists.bad_address" };
	const LINE = 30;
	const RING = ["#4f79ea", "#7565dd", "#9b52cc", "#bb41b0"];
	const ICONS = {
		back: "m15 5-7 7 7 7",
		next: "m9 5 7 7-7 7",
		close: "M6 6l12 12M18 6L6 18",
		more: "M5 12v.1M12 12v.1M19 12v.1",
		good: "M5 13l4 4 10-10",
		bad: "M7 7l10 10M17 7L7 17",
		ask: "M8 8.500a4 4 0 1 1 5.500 3.700c-1.200.5-1.500 1.200-1.500 2.300M12 19v.1",
		update: "M20 7a8 8 0 1 0 0 10M20 3v5h-5",
		list: "M5 6h14M5 12h14M5 18h9",
		sliders: "M5 4v16M12 4v16M19 4v16M2 8h6m1 8h6m1-8h6",
		sort: "M7 5v14m-4-4 4 4 4-4M17 19V5m-4 4 4-4 4 4",
		search: "M4 10.500a6.500 6.500 0 1 0 13 0a6.500 6.500 0 1 0-13 0M15.500 15.500 20 20",
		flag: "M6 21V4h12l-3 4 3 4H6",
	};

	/* fy-ui.js and the shell give every page their own plainer buttons with !important. The shell's rule weighs seven
	   while a button is pointed at, so these rules have to count for more. */
	const S = ".fys".repeat(7),
		W = ".fy-panel.fy-panel.fy-panel.fy-panel:has(.fys)",
		/* Only one thing has the ring: what is pointed at, or the control the keys last reached. */
		ringed = cls => `[data-by="pointer"] ${S} .${cls}:hover,[data-by="keys"] ${S} .${cls}:focus`,
		LIFT = "#1d1d2b",
		GLOW = "linear-gradient(135deg,#5585ff,#d940b8)";
	const style = document.createElement("style");
	style.dataset.fy = "core";
	style.textContent = `
${W}{background:#101018!important;border-radius:32px!important;box-shadow:0 12px 36px #0006!important;padding:12px!important;box-sizing:border-box!important}
${W}>.fy-panel-header,${W}>[role="tablist"],${W}>.fy-turn{display:none!important}
${W}>[role="tabpanel"]{padding:0!important;overflow:hidden!important;display:flex}
${W}>[role="tabpanel"]>div{flex:1;min-width:0}
.fys{height:100%;max-width:100%;box-sizing:border-box;overflow:hidden;display:flex;flex-direction:column;background:#101018;font:400 20px/1.3 ${core.FONT};color:#fff}
.fys svg{display:block;flex:none}
${S} .fys-b{position:relative;box-sizing:border-box;display:flex;align-items:center;min-width:64px!important;min-height:64px!important;padding:0;margin:0;border-radius:22px!important;border:3px solid transparent!important;outline:0!important;background:none!important;box-shadow:none!important;filter:none!important;transform:none;color:inherit;text-align:left;font-size:20px!important;font-weight:400;cursor:pointer}
${ringed("fys-b")}{background:linear-gradient(${LIFT},${LIFT}) padding-box,${GLOW} border-box!important}
${S} .fys-b:active{transform:scale(.985)}
${S} .fys-b[aria-disabled="true"]{opacity:.45;cursor:default}
${S} .fys-b[hidden]{display:flex;visibility:hidden}
.fys-top{display:flex;align-items:center;flex:none;height:72px}
${S} .fys-icon{width:72px;flex:none;justify-content:center;color:#a9a9bd}
.fys-icon svg{width:28px}
${S} .fys-tools .fys-icon{width:64px}
.fys-snug .fys-title{font-size:19px;line-height:26px;white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.fys-title{flex:1;min-width:0;padding-left:6px;font-size:24px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fys-rows{flex:none;padding-top:4px}
${S} .fys-row{width:100%;height:84px;gap:18px;padding:0 11px}
.fys-pairs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;padding:8px 6px 0}
${S} .fys-pairs .fys-b{height:84px;gap:10px;padding:0 14px;font-weight:600;line-height:24px;background:${LIFT}!important}
${ringed("fys-pair")}{background:linear-gradient(${LIFT},${LIFT}) padding-box,${GLOW} border-box!important}
${S} .fys-pairs .fys-b:first-child:nth-last-child(odd){grid-column:1/-1}
.fys-pairs svg{width:24px;margin-left:auto}
.fys-tile{flex:none;width:56px;height:56px;border-radius:17px;display:grid;place-items:center;font-size:26px;font-weight:700;color:#fff}
.fys-tile svg{width:30px}
.fys-plain{background:#33334a;color:#a9a9bd}
.fys-wide{width:90px}
${S} .fys-slim .fys-row{gap:12px}.fys-slim .fys-wide{width:68px}
.fys-words{flex:1;min-width:0}
.fys-name,.fys-sub{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fys-name{font-size:24px;line-height:31px;font-weight:600}
.fys-sub,.fys-soft{color:#a9a9bd}
/* With a maker there are three lines. A long name or maker takes the line of the description, so that it is whole. */
.fys-made{max-height:76px;overflow:hidden}
.fys-made .fys-name{font-size:23px;line-height:26px;padding-bottom:6px;margin-bottom:-6px;white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow-wrap:anywhere}
.fys-made :is(.fys-maker,.fys-sub){font-size:19px;line-height:24px}
.fys-made .fys-sub{white-space:normal;display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical}
.fys-maker{color:#c9c9d8;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.fys-good{color:#7adf9a}.fys-bad{color:#ff9a9a}.fys-ask{color:#ffc56b}
.fys-tag{flex:none;padding-right:3px}
.fys-foot{margin-top:auto;flex:none;height:68px;display:flex;align-items:center;gap:12px;padding:0 2px 0 14px}
${S} .fys-act{flex:none;justify-content:center;padding:0 22px;font-size:22px!important;font-weight:600;background:${LIFT}!important;white-space:nowrap}
${S} .fys-go,${ringed("fys-go")}{background:#4168d8!important}
${ringed("fys-go")}{border-color:#fff!important}
.fys-said{flex:1;min-width:0;max-height:52px;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow-wrap:anywhere}
${S} .fys-count{padding:0 10px;color:#a9a9bd;white-space:nowrap}
.fys-full{gap:4px}
${S} .fys-full .fys-act{padding:0 10px}
${S} .fys-full .fys-count{padding:0 4px}
${S} .fys-full.fys-small .fys-act{padding:0 5px;font-size:20px!important}
.fys-pages{margin-left:auto;flex:none;display:flex;align-items:center;color:#a9a9bd;white-space:nowrap}
.fys-about{flex:1;min-height:0;padding:10px 14px 0;overflow:hidden}
.fys-head{display:flex;align-items:center;gap:20px}
.fys-head .fys-tile{width:76px;height:76px;border-radius:23px;font-size:36px}
.fys-head .fys-wide{width:122px}
.fys-head .fys-name{font-size:28px;line-height:36px}
.fys-head .fys-made{max-height:none}
.fys-head .fys-made .fys-name{font-size:26px;line-height:28px}.fys-head .fys-words .fys-sub{white-space:normal;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical}
${S} .fys-look{flex:none;margin:-3px}
.fys-shot{display:block;max-width:100%;max-height:100%;margin:auto;border-radius:18px}
.fys-tight .fys-head .fys-tile{width:56px;height:56px;border-radius:17px;font-size:28px}
.fys-tight .fys-head .fys-wide{width:90px}
.fys-tight .fys-head .fys-name{font-size:24px;line-height:28px}
.fys-text{margin:14px 0 0;height:52px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.fys-from{margin-top:6px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fys-from.fys-long{white-space:normal}
.fys-near{margin:14px 14px 0}
.fys-whole{height:auto;-webkit-line-clamp:4}
.fys-full{height:auto;max-height:234px;-webkit-line-clamp:9}
.fys-card{margin-top:14px;padding:12px 18px 14px;border-radius:22px;background:${LIFT}}
.fys-card b{display:block;font-size:22px;line-height:30px;font-weight:600}
.fys-tight .fys-text{margin-top:6px}
.fys-tight .fys-card{margin-top:8px;padding:6px 18px 8px}
.fys-close.fys-about{padding-top:0}
.fys-close .fys-text,.fys-close .fys-line{margin-top:2px}
.fys-close .fys-card{margin-top:4px;padding:2px 18px 4px}
.fys-line{display:flex;align-items:center;gap:12px;margin-top:4px;line-height:28px;color:#fff}
.fys-line svg{width:22px}
.fys-line span{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fys-wrap .fys-line{align-items:flex-start;margin-top:8px;line-height:26px}
.fys-wrap .fys-line svg{margin-top:2px}
.fys-wrap .fys-line span{white-space:normal;overflow-wrap:anywhere}
.fys-about .fys-bar{margin:28px 0 0}
.fys-read{height:${LINE * 11}px;margin:10px 14px 0;overflow:hidden;font-size:21px;line-height:${LINE}px;white-space:pre-wrap;overflow-wrap:anywhere}
.fys-bar{height:10px;margin:28px 14px 0;border-radius:5px;background:#33334a;overflow:hidden}
.fys-bar i{display:block;width:35%;height:100%;border-radius:5px;background:${GLOW};animation:fys-wait 1.4s ease-in-out infinite alternate}
.fys-bar[data-part] i{animation:none;transition:width .25s}
@keyframes fys-wait{from{transform:translateX(0)}to{transform:translateX(186%)}}
${S} .fys-field{display:block;width:calc(100% - 28px);margin:10px 14px 0;height:64px;box-sizing:border-box;padding:0 22px;border:3px solid transparent;border-radius:22px;outline:0;background:${LIFT};color:#fff;font:600 24px ${core.FONT}}
${S} .fys-field:focus{border-color:#5585ff}
.fys-none{padding:28px 14px;font-size:22px;color:#a9a9bd;overflow-wrap:anywhere}
@media(prefers-reduced-motion:reduce){.fys-bar i{animation:none;width:100%}}`;
	document.head.append(style);

	const node = (cls, value) => raw(cls, say(value));
	const raw = (cls, value) => {
		const e = framey.el("", value);
		e.className = cls;
		return e;
	};
	const add = (parent, ...kids) => {
		parent.append(...kids.filter(Boolean));
		return parent;
	};
	const icon = kind => {
		const ns = "http://www.w3.org/2000/svg",
			svg = document.createElementNS(ns, "svg"),
			path = document.createElementNS(ns, "path");
		svg.setAttribute("viewBox", "0 0 24 24");
		svg.setAttribute("aria-hidden", "true");
		for (const [key, value] of Object.entries({
			d: ICONS[kind],
			fill: "none",
			stroke: "currentColor",
			"stroke-width": kind === "more" ? "3.6" : "2.4",
			"stroke-linecap": "round",
			"stroke-linejoin": "round",
		}))
			path.setAttribute(key, value);
		svg.append(path);
		return svg;
	};
	const tile = (name, index, kind) => {
		const e = node("fys-tile" + (kind ? " fys-plain" : ""));
		e.setAttribute("aria-hidden", "true");
		if (kind) e.append(icon(kind));
		else {
			e.style.background = RING[index % RING.length];
			e.textContent = (core.tools.signs(name.trim())[0] || "?").toUpperCase();
		}
		return e;
	};
	/* Decky's pictures are wide screenshots, so every tile in its list is wide. */
	const wide = item => /^decky_/.test(item._catalogSource);
	const madeBy = item => text(item.maker || item.author, 120);
	const plugin = (item, index, env) => {
		const e = tile(item.name, index),
			store = item.picture === true && { ...env.sourceArgs(item), id: item.id };
		if (wide(item)) e.classList.add("fys-wide");
		return core.pictures ? core.pictures.dress(e, { id: item.id, version: item.version, store }) : e;
	};
	const status = (cls, message) => {
		const e = node(cls, message);
		e.setAttribute("role", "status");
		return e;
	};
	const bar = share => {
		const e = node("fys-bar");
		e.setAttribute("role", "progressbar");
		e.setAttribute("aria-label", say("Working"));
		e.append(document.createElement("i"));
		fill(e, share);
		return e;
	};
	/* Without a share nobody knows how far it is, so the bar only moves to and fro. */
	const fill = (e, share) => {
		const known = share !== undefined;
		e.toggleAttribute("data-part", known);
		e.firstChild.style.width = known ? share * 100 + "%" : "";
		if (known) e.setAttribute("aria-valuenow", String(Math.round(share * 100)));
		else e.removeAttribute("aria-valuenow");
	};
	const card = ({ tone, label, lines, whole }) => {
		const title = document.createElement("b");
		title.className = "fys-" + tone;
		title.textContent = say(label);
		return add(
			node("fys-card" + (whole ? " fys-wrap" : "")),
			title,
			...lines.map(([kind, line]) => {
				const mark = node("fys-" + kind);
				mark.append(icon(kind));
				const words = document.createElement("span");
				words.textContent = say(line);
				return add(node("fys-line"), mark, words);
			}),
		);
	};

	/* The lines beside a tile: the name, whose it is when that is known, and one more. */
	const lines = (name, by, sub, theirs) =>
		add(
			node("fys-words" + (by ? " fys-made" : "")),
			(theirs ? raw : node)("fys-name", name),
			by && node("fys-maker", by),
			sub && (theirs ? raw : node)("fys-sub", sub),
		);

	const create = (view, env) => {
		const { box } = env,
			{ page, data } = view;
		let start = 0,
			closed = false,
			waited = false,
			/* Which screen is there, and since when: a new one can open right under the pointer. */
			shown = "",
			since = 0;
		/* Screens opened on top of the list or the details, newest last. "typing" ones are never redrawn under the person. */
		const above = [];

		const button = (cls, name, run, ...kids) => make(false, cls, name, run, ...kids);
		/* A button for a person knows it from its making: a script can change the class of a finished one. */
		const make = (forPerson, cls, name, run, ...kids) => {
			const e = framey.button("", "", event => {
				if (forPerson && !__byPerson(event, framey.toast)) return;
				if (e.dataset.fySlow && core.kit?.tooSoon(event, since)) return;
				if (view.alive() && !e.hidden && e.getAttribute("aria-disabled") !== "true") run();
			});
			e.removeAttribute("style");
			e.className = "fys-b " + cls;
			e.setAttribute("aria-label", say(name));
			return add(e, ...kids);
		};
		const iconButton = (kind, name, run) => button("fys-icon", name, run, icon(kind));
		const act = (name, run, { short = name, go, disabled = false, hand, slow, first } = {}) => {
			const e = make(!!hand, "fys-act" + (go ? " fys-go" : ""), name, run, node("", short));
			e.setAttribute("aria-disabled", String(disabled));
			if (slow) e.dataset.fySlow = "1";
			if (first) e.style.order = "-1";
			return e;
		};
		const row = (name, sub, run, { tag, mark, maker, first, label = name, theirs } = {}) => {
			/* What must not be lost stands before the maker: the line below is the first to go. */
			const by = [first, maker && say("By " + maker)].filter(Boolean).join(" · ");
			const e = button(
				"fys-row",
				label,
				run,
				mark,
				lines(name, by, sub, theirs),
				tag && node("fys-tag fys-" + tag[0], tag[1]),
			);
			const more = [by, theirs ? sub : say(sub), tag && say(tag[1])].filter(Boolean).join(", ");
			if (more) e.setAttribute("aria-description", more);
			return e;
		};
		const top = (title, back, ...extra) =>
			add(
				node("fys-top"),
				iconButton("back", "Back", back),
				(view.selected && title === view.selected.name ? raw : node)("fys-title", title),
				...extra,
				core.closePanel && iconButton("close", "Close", () => core.closePanel()),
			);
		const pager = (at, count, turn, pick = false) => {
			if (count < 2) return null;
			const before = iconButton("back", "Previous page", () => turn(at - 1)),
				after = iconButton("next", "Next page", () => turn(at + 1));
			before.hidden = at <= 0;
			after.hidden = at >= count - 1;
			core.move?.pager(before, after, by => turn(at + by));
			const place = at + 1 + " of " + count;
			const middle =
				pick && count > 3
					? button(
							"fys-count",
							"Page " + place + ". Choose a page",
							() => push(pagePicker(at, count, turn)),
							node("", place),
						)
					: node("", place);
			return add(node("fys-pages"), before, middle, after);
		};
		const foot = (...kids) => add(node("fys-foot"), ...kids);
		const full = (...kids) => add(node("fys-foot fys-full"), ...kids);

		const controls = () =>
			[...box.querySelectorAll(".fys-b,.fys-field")].filter(
				e => !e.hidden && e.getAttribute("aria-disabled") !== "true",
			);
		const named = name => controls().find(e => [name, say(name)].includes(e.getAttribute("aria-label")));
		const paint = (focus = "", keep = true) => {
			if (closed || !view.alive()) return;
			const held = box.contains(document.activeElement),
				was = held && keep && document.activeElement.getAttribute("aria-label");
			const screen = above.length
				? above.at(-1).draw()
				: view.at === "browse"
					? list()
					: view.at === "confirm"
						? review()
						: details();
			const now = [view.at, view.opening, above.length].join();
			if (now !== shown) [shown, since] = [now, performance.now()];
			const root = add(node("fys"), ...screen);
			root.dataset.catalogWindow = "true";
			box.replaceChildren(root);
			core.kit?.fillLines(box, ".fys-maker");
			/* What stands under a name is read whole: narrow windows with wide letters take the room from the pictures. */
			const low = e => e.getBoundingClientRect().bottom;
			if ([...box.querySelectorAll(".fys-row .fys-maker")].some(e => low(e) > low(e.parentNode) + 1))
				root.classList.add("fys-slim");
			if (screen.after) screen.after();
			const tools = box.querySelector(".fys-tools"),
				title = tools && tools.querySelector(".fys-title");
			if (title && title.scrollWidth > title.clientWidth) tools.classList.add("fys-snug");
			/* While the details loaded there was only Back to hold on to. Now the main button is there. */
			const loaded = waited && !view.opening && was === say("Back");
			waited = view.opening && view.at === "details";
			const target =
				(focus && named(focus)) ||
				(loaded && box.querySelector(".fys-foot .fys-b:not([aria-disabled='true'])")) ||
				(was && named(was)) ||
				(held &&
					(box.querySelector(".fys-rows .fys-b,.fys-field,.fys-foot .fys-b:not([aria-disabled='true'])") ||
						controls()[0]));
			if (target) target.focus({ preventScroll: true });
		};
		const push = (draw, options = {}) => {
			const from = document.activeElement && document.activeElement.getAttribute("aria-label");
			above.push(Object.assign({ draw, from }, options));
			paint(options.focus, false);
		};
		const pop = () => {
			const gone = above.pop();
			paint(gone && gone.from, false);
		};
		const goBack = () => {
			if (above.length) pop();
			else if (view.at === "confirm") view.details();
			else if (view.at === "details") view.back();
			else framey.open("#home");
		};
		const turnTo = (state, at) => {
			state.at = at;
			paint();
		};

		/* A list of anything, four rows to a page. */
		const menu = (title, rowsOf, note) => {
			const state = { at: 0 };
			return () => {
				const all = rowsOf(),
					count = Math.max(1, Math.ceil(all.length / ROWS));
				state.at = Math.min(state.at, count - 1);
				const message = note && note();
				return [
					top(title, goBack),
					add(node("fys-rows"), ...all.slice(state.at * ROWS, (state.at + 1) * ROWS).map(make => make())),
					foot(
						message && status("fys-said fys-" + (message.tone || "soft"), message.copy),
						pager(state.at, count, to => turnTo(state, to)),
					),
				];
			};
		};
		/* A long list is a long way with Next alone, so this offers up to eight pages spread over it, with the last. */
		const pagePicker = (at, count, turn) => {
			const step = Math.ceil((count - 1) / 7),
				pages = [];
			for (let n = 0; n < count - 1; n += step) pages.push(n);
			return menu("Choose a page", () =>
				[...pages, count - 1].map(
					n => () =>
						row(
							"Page " + (n + 1),
							n === count - 1 ? "The end of the list" : "",
							() => {
								above.pop();
								turn(n);
							},
							{ tag: n === at && ["good", "Now"] },
						),
				),
			);
		};
		/* The whole text is always there. A page shows eleven lines of it, so nothing has to be scrolled. */
		const reader = (title, words) => {
			const state = { at: 0 };
			return () => {
				const full = raw("fys-read", words),
					end = foot();
				full.tabIndex = -1;
				full.dataset.catalogReader = "true";
				full.setAttribute("role", "document");
				full.setAttribute("aria-label", say(title));
				const screen = [top(title, goBack), full, end];
				screen.after = () => {
					const height = LINE * 11,
						count = Math.max(1, Math.ceil((full.scrollHeight - 1) / height));
					state.at = Math.min(state.at, count - 1);
					const last = full.scrollHeight - (count - 1) * height;
					/* An empty block below the last lines, so the last page starts where the one before it stopped. */
					if (count > 1 && last < height) {
						const space = node("");
						space.style.height = height - last + "px";
						full.append(space);
					}
					full.scrollTop = state.at * height;
					const turning = pager(state.at, count, to => turnTo(state, to));
					if (turning) end.append(turning);
				};
				return screen;
			};
		};
		const sections = pieces => {
			const found = new Map();
			for (const piece of pieces)
				if (piece && piece.copy) {
					const words = THEIRS.includes(piece.label) ? piece.copy : say(piece.copy);
					found.set(piece.label, (found.has(piece.label) ? found.get(piece.label) + "\n\n" : "") + words);
				}
			return found;
		};
		const sectionRows = pieces =>
			[...sections(pieces)].map(
				([name, words]) =>
					() =>
						row(
							name,
							words.trim().replace(/\n\n/g, " · ").replace(/\s+/g, " ").slice(0, 90),
							() => push(reader(name, words)),
							{
								label: "Read: " + name,
								mark: tile(name, 0, "list"),
							},
						),
			);
		const actionRow =
			(piece, sub, kind, run = piece.run) =>
			() => {
				const e = row(piece.button, sub, run, { mark: tile("", 0, kind) });
				if (piece.report ? view.reportPending : piece.disabled) e.setAttribute("aria-disabled", "true");
				return e;
			};
		const reportNote = () => view.reportError && { tone: "bad", copy: view.reportError };

		const choose = piece => {
			const state = { at: Math.max(0, Math.floor(piece.options.findIndex(([value]) => value === piece.value) / ROWS)) };
			return () => {
				const count = Math.ceil(piece.options.length / ROWS);
				const shown = piece.options.slice(state.at * ROWS, (state.at + 1) * ROWS).map(([value, name, about]) => {
					const chosen = value === piece.value;
					const e = row(
						name,
						about,
						() => {
							/* A new version changes the details page, so go and look at it. Filters say what they are doing. */
							above.length = view.at === "details" ? 0 : above.length - 1;
							if (chosen) paint(piece.choice, false);
							else piece.pick(value);
						},
						{ tag: chosen && ["good", "Chosen"] },
					);
					e.setAttribute("aria-pressed", String(chosen));
					return e;
				});
				return [
					top(piece.choice, goBack),
					add(node("fys-rows"), ...shown),
					foot(pager(state.at, count, to => turnTo(state, to))),
				];
			};
		};
		/* Every order on one page, each with its own press, two of a kind side by side. Then the list is there again. */
		const sorting = () => {
			const piece = view.sortPiece();
			const each = ([value, name]) => {
				const chosen = value === piece.value,
					mark = chosen && node("fys-good");
				if (mark) mark.append(icon("good"));
				const e = button(
					"fys-pair",
					name,
					() => {
						above.length = 0;
						if (chosen) paint(piece.choice, false);
						else piece.pick(value);
					},
					node("", name),
					mark,
				);
				e.setAttribute("aria-pressed", String(chosen));
				return e;
			};
			return [top(piece.choice, goBack), add(node("fys-pairs"), ...piece.options.map(each))];
		};
		const choiceRow = piece => () => {
			const now = piece.options.find(([value]) => value === piece.value);
			return row(piece.choice, now ? now[1] : "", () => push(choose(piece)), { mark: tile("", 0, "sliders") });
		};
		/* One field on its own screen. What is typed is only used when the button is pressed. */
		const typing = ({ title, name, type, value, max, hint, go, run }) => {
			let draft = value;
			return () => {
				const field = document.createElement("input");
				field.type = type;
				field.className = "fys-field";
				field.dataset.fy = "core";
				field.setAttribute("aria-label", say(name));
				field.placeholder = say(name);
				field.maxLength = max;
				field.value = draft;
				field.addEventListener("input", () => {
					draft = field.value;
				});
				const done = () => {
					above.length = 0;
					run(draft);
				};
				field.addEventListener("keydown", event => {
					if (event.key !== "Enter" || event.isComposing) return;
					event.preventDefault();
					done();
				});
				return [top(title, goBack), field, node("fys-none", hint), foot(act(go, done, { go: true }))];
			};
		};
		const search = () =>
			push(
				typing({
					title: "Search",
					name: "Search " + page.noun,
					type: "search",
					value: data.draft,
					max: 120,
					hint: "Type part of a name or what it does.",
					go: "Search",
					run(words) {
						data.type(words);
						data.submit();
					},
				}),
				{ typing: true, focus: "Search " + page.noun },
			);

		const filters = menu(
			"Filters",
			() => {
				const pieces = view.filterPieces();
				const address = pieces.find(piece => piece.input);
				return [
					...pieces.filter(piece => piece.choice).map(choiceRow),
					address &&
						(() =>
							row(
								address.input,
								address.value || "Not set",
								() =>
									push(
										typing({
											title: "Custom catalog",
											name: address.input,
											type: address.type,
											value: address.value,
											max: address.max,
											hint: address.about,
											go: "Apply source",
											run(value) {
												data.editURL(value);
												data.saveSource();
											},
										}),
										{ typing: true, focus: address.input },
									),
								{ mark: tile("", 0, "list") },
							)),
					data.filtered && (() => row("Reset filters", "", data.reset, { mark: tile("", 0, "update") })),
					...pieces
						.filter(piece => piece.button && piece.button !== "Apply source")
						.map(piece => actionRow(piece, "", piece.report ? "flag" : "update")),
				].filter(Boolean);
			},
			() =>
				reportNote() ||
				(data.saving
					? { copy: "Saving catalog source…" }
					: data.sourceError && {
							tone: "bad",
							copy: core.word(SOURCE_ERRORS[data.sourceError.code] || "lists.not_changed"),
						}),
		);
		const catalogMenu = menu(
			"About this list",
			() => [
				actionRow({ button: "Refresh", run: data.refresh }, "Look for new and updated " + page.noun, "update"),
				...sectionRows([
					...(data.error ? [{ label: "Catalog error", copy: data.error.message }] : []),
					...view.catalogPieces(),
				]),
				actionRow(
					view.reportPiece(
						"Report",
						null,
						data.error ? data.error.message : text(data.facts.fetch_error, 600),
						data.error ? data.error.code : "",
					),
					"Tell Framey what went wrong. You see it before it is sent.",
					"flag",
				),
			],
			reportNote,
		);

		const sourceShort = id => (page.sources.find(source => source.id === id) || { short: "" }).short;
		const savedOn = () => {
			const at = Number(data.facts.downloaded_at);
			return at > 0
				? T("decks.seen_on", { date: new Date(at * 1000).toLocaleDateString(core.dates && core.dates()) })
				: "It may be out of date. Refresh to look again.";
		};
		const list = () => {
			const heading = top(
				data.form.source === page.sources[0].id
					? page.title
					: say(page.titleShort || page.title) + ": " + say(sourceShort(data.form.source)),
				goBack,
				iconButton("sort", T("ht.sort"), () => push(sorting)),
				iconButton("sliders", "Filters", () => push(filters)),
				iconButton("more", "Catalog details", () => push(catalogMenu)),
			);
			heading.classList.add("fys-tools");
			/* Beside the count of hidden ones and the page number there is no room for the word. */
			const both = data.hidden > 0 && data.rows.length > 0;
			const find = both ? iconButton("search", "Search", search) : act("Search", search);
			/* While another list than Framey's own is in use: the one press back. */
			const home = !data.saving && view.homeward();
			const homeRow = () => home && row(home.button, "", home.run, { mark: tile("", 0, "back") });
			const leaveOr = (other, beside) => (home ? act(home.button, home.run, beside && { short: home.short }) : other);
			const seeAll =
				data.hidden > 0 &&
				act(T("ease.show_hidden", { count: data.hidden }), () => data.showAll(true), {
					short: T(data.rows.length ? "ease.hidden" : "ease.show_them", { count: data.hidden }),
				});
			if (data.loading) return [heading, bar(), status("fys-none", "Loading " + page.noun + "…"), foot(leaveOr(find))];
			if (data.sourceError || data.saving)
				return [
					heading,
					status("fys-none", data.saving ? "Saving catalog source…" : data.sourceError.message),
					foot(
						leaveOr(find, true),
						act("Filters", () => push(filters)),
					),
				];
			if (data.error)
				return [
					heading,
					status("fys-none fys-bad", "The list could not be loaded."),
					node("fys-text fys-about fys-full", data.error.message),
					foot(act("Retry", data.retry, { go: true }), leaveOr(find, true)),
				];
			if (!data.rows.length)
				return [
					heading,
					home && add(node("fys-rows"), homeRow()),
					status(
						"fys-none",
						data.waiting
							? "Press Search to find " + page.noun + "."
							: data.hidden
								? T(data.filtered ? "ease.only_hidden_match" : "ease.only_hidden", { count: data.hidden })
								: data.filtered && !data.facts.empty
									? "Nothing matches. Try another search or reset the filters."
									: text(data.facts.empty) || "Nothing is available. Refresh to look again.",
					),
					foot(find, seeAll || (data.filtered ? act("Reset filters", data.reset) : act("Refresh", data.refresh))),
				];
			const old = data.offline || !!text(data.facts.fetch_error, 600),
				said = !old && text(data.facts.notice, 600),
				size = ROWS - [old || said, home, data.close].filter(Boolean).length,
				count = Math.max(1, Math.ceil(data.total / size));
			start = Math.max(0, Math.min(Math.floor(start / size) * size, (count - 1) * size));
			const from = Math.max(0, start - data.offset);
			const shown = data.rows.slice(from, from + size).map((item, index) => {
				const known = page.card(item, view),
					now = [].concat((page.state && page.state(item, view)) || []).find(Boolean);
				const e = row(item.name, view.teaser(item) || say(view.summary(item)), () => view.open(item), {
					label: "Details: " + item.name,
					mark: plugin(item, index, data),
					maker: data.why(item) ? "" : madeBy(item),
					first: [data.why(item), core.storeData.facts.closed(item)].filter(Boolean).join(" · "),
					theirs: true,
					tag: now ? [now.tone === "up" ? "good" : now.tone, now.copy] : [known.tone, known.short],
				});
				e.dataset.catalogResult = "true";
				return e;
			});
			return [
				heading,
				add(
					node("fys-rows"),
					old &&
						row("Saved list", savedOn(), data.refresh, {
							label: "Refresh",
							mark: tile("", 0, "update"),
						}),
					said &&
						row("About this list", said, () => push(reader("About this list", say(said))), {
							label: "Read: About this list",
							mark: tile("", 0, "list"),
						}),
					homeRow(),
					data.close && status("fys-text fys-soft fys-near", T("w.did_you_mean")),
					...shown,
				),
				(both ? full : foot)(
					find,
					seeAll,
					pager(
						Math.floor(start / size),
						count,
						to => {
							start = to * size;
							data.reach(start, size);
						},
						true,
					),
				),
			];
		};

		const shot = item => {
			const frame = add(node("fys-about"), status("fys-none", "Loading the picture…"));
			core.pictures.large({ ...data.sourceArgs(item), id: item.id }).then(address => {
				if (!address) return frame.replaceChildren(status("fys-none", "The picture could not be loaded."));
				const image = document.createElement("img");
				image.className = "fys-shot";
				image.alt = say("Picture of " + item.name);
				image.src = address;
				frame.replaceChildren(image);
			});
			return () => [top(item.name, goBack), frame];
		};
		const details = () => {
			const item = view.selected;
			if (view.opening) return [top(item.name, goBack), bar(), status("fys-none", "Loading details…"), foot()];
			const pieces = view.detailPieces(),
				trouble = view.detailError || page.trouble(item, view),
				known = page.card(item, view),
				notice = page.notice(item, view) || page.why(item, view),
				actions = pieces.filter(piece => piece.button),
				main = !(notice && notice.busy) && actions.find(piece => piece.primary),
				/* What is seldom needed stands under "All details", above everything else that is known. */
				extra = actions.filter(piece => piece !== main && !piece.primary && !piece.report && !piece.aside),
				trust =
					!(notice && notice.busy) &&
					actions.some(piece => piece.trust) &&
					node("fys-text fys-whole fys-soft", T("press.trust"));
			/* A long reason gets the room of the card. All of it, however long, is under "All details". */
			const said = trouble
					? (notice ? say(notice.copy) + " " : "") + say(trouble.message)
					: notice
						? say(notice.copy)
						: "",
				/* What a person has to know before the press, such as keys written into a log, never goes for a sentence. */
				warns = !trouble && known.warns === true,
				long = said.length > 95 && !warns,
				room = long ? " fys-full" : " fys-whole";
			const words =
				notice && notice.busy
					? [
							bar(notice.share),
							status("fys-text fys-step", notice.copy),
							node("fys-text fys-whole fys-soft fys-more", notice.more),
						]
					: trouble
						? [status("fys-text fys-" + (view.detailError || !notice ? "bad" : notice.tone) + room, said)]
						: notice
							? [status("fys-text fys-" + notice.tone + room, said)]
							: known.whole
								? []
								: [
										raw(
											"fys-text",
											text(item.description, 400).replace(/\s+/g, " ") || say("No description is available."),
										),
									];
			const more = menu(
				item.name,
				() => {
					const now = view.detailPieces();
					return [
						...now.filter(piece => piece.choice).map(choiceRow),
						...now
							.filter(piece => piece.button && piece.aside)
							.map(piece =>
								actionRow(piece, "", "next", () => {
									above.length = 0;
									piece.run();
								}),
							),
						...sectionRows(now),
						...now
							.filter(piece => piece.report)
							.map(piece => actionRow(piece, "You see it before it is sent.", "flag")),
					];
				},
				reportNote,
			);
			const mark = plugin(item, (data.rows.findIndex(each => each === item) % ROWS) + ROWS, data);
			const head = add(
				node("fys-head"),
				wide(item) && item.picture === true && core.pictures
					? button("fys-look", "See the picture", () => push(shot(item)), mark)
					: mark,
				lines(
					item.name,
					madeBy(item) && "By " + madeBy(item),
					[!madeBy(item) && say(page.maker), view.headline(item)].filter(Boolean).join(" · "),
					true,
				),
			);
			const verdict = !(notice && notice.busy) && !long && card(known);
			const about = add(node("fys-about"), head, ...words, verdict, trust);
			const screen = [
				top("", goBack),
				about,
				foot(
					...(main ? [main] : []).concat(extra).map(piece => {
						const { button: name, short = name, run, trust: slow } = piece;
						return act(name, run, { ...piece, short, go: piece === main, slow });
					}),
					act(T("decks.details"), () => push(more)),
				),
			];
			/* No line of the card is cut off: it wraps, and the description, also under "All details", makes room. Below a
			   message it has none to give, so the lines between the first reason and the last one, who tried it, go. */
			screen.after = () => {
				const under = about.nextSibling;
				for (const closer of ["fys-full", "fys-small"])
					if (under.scrollWidth > under.clientWidth) under.classList.add(closer);
				const lines = [...about.querySelectorAll(".fys-line")],
					tooTall = () => about.scrollHeight > about.clientHeight + 1;
				if (lines.some(line => line.lastChild.scrollWidth > line.lastChild.clientWidth))
					verdict.classList.add("fys-wrap");
				if (!said && tooTall()) words.forEach(each => each.remove());
				while (lines.length > 2 && tooTall()) lines.splice(-2, 1)[0].remove();
				/* Two long reasons can still be too much. Then the page moves closer together. */
				if (tooTall()) about.classList.add("fys-tight");
				/* After a failed install, so that what one press means is still there before the next one. */
				if (tooTall()) about.classList.add("fys-close");
				/* What is still too much is the sentence above the warning. All of it is under "All details". */
				if (warns && said && tooTall()) words.forEach(each => each.classList.remove("fys-whole"));
				if (trust && tooTall()) trust.textContent = T("press.trust_short");
			};
			return screen;
		};
		const review = () => {
			const { plan } = view;
			const pieces = view.confirmPieces(),
				go = pieces.find(piece => piece.primary),
				cancel = pieces.find(piece => piece.button === "Cancel"),
				still = (plan.still || []).slice(),
				line = still.length && node("fys-text fys-whole", still.shift()),
				fetches = (plan.fetches || []).slice(),
				fetched = fetches.length && node("fys-text fys-full fys-ask", fetches.shift()),
				warning = plan.warning && node("fys-text fys-full fys-ask", plan.warning),
				risk = node("fys-text fys-whole", core.storeView.RISK),
				from = node("fys-from fys-soft", plan.from);
			const about = add(
				node("fys-about"),
				node("fys-text fys-whole", plan.subtitle),
				from,
				fetched,
				warning,
				line,
				risk,
			);
			const screen = [
				top(
					plan.question,
					goBack,
					iconButton("more", T("decks.details"), () => push(menu(plan.title, () => sectionRows(pieces)))),
				),
				about,
				foot(
					act(cancel.button, cancel.run),
					act(go.button, go.run, { short: plan.confirmShort || go.button, go: true, hand: go.hand, slow: true }),
				),
			];
			/* The longest sentence that has room about what stays allowed; all of it is under All details. Everything moves
			   closer together before the last one, which no longer names it all. Then the warning gives way, shorter each
			   time, and last the size. What is fetched and that a plugin can do anything are always there to their end. */
			screen.after = () => {
				const tooTall = () => about.scrollHeight > about.clientHeight + 1;
				const shorter = left => {
					while (still.length > left && tooTall()) line.textContent = say(still.shift());
				};
				shorter(1);
				/* What is fetched from elsewhere stays named to its end. The page before said the rest already. */
				if (fetches.length && (tooTall() || fetched.scrollHeight > fetched.clientHeight + 1))
					fetched.textContent = say(fetches.shift());
				if (tooTall()) about.classList.add("fys-tight");
				const briefs = (plan.briefs || (fetched ? [plan.brief] : [])).slice();
				const warnLess = () => {
					const brief = briefs.shift();
					if (brief) warning.textContent = say(brief);
					else if (warning) warning.remove();
				};
				if (briefs.length && tooTall()) warnLess();
				if (tooTall()) risk.textContent = say(core.storeView.RISK_BRIEF);
				if (tooTall()) about.classList.add("fys-close");
				while (briefs.length && tooTall()) warnLess();
				if (tooTall()) from.remove();
				shorter(0);
				/* Where it comes from is read to its end where a second line has room. */
				from.classList.toggle("fys-long", from.scrollWidth > from.clientWidth);
				if (tooTall()) from.classList.remove("fys-long");
			};
			return screen;
		};

		box.tabIndex = -1;
		box.style.outline = "none";
		box.dataset.by = core.move?.by() || "pointer";
		box.onkeydown = event => {
			if (event.key !== "Escape" || (!above.length && view.at === "browse")) return;
			event.preventDefault();
			event.stopPropagation();
			if (__trusted(event)) goBack();
		};
		return {
			show({ fresh = false, focus = "" }) {
				if (view.at === "browse" && above.length && above.at(-1).typing) {
					if (fresh) start = 0;
					return;
				}
				if (fresh) {
					above.length = 0;
					if (view.at === "browse" && !focus) start = 0;
				}
				paint(focus, !fresh);
			},
			moveTo: name => paint(name),
			/* The first plugin on the list's page, kept for when the window is loaded again. */
			get start() {
				return start;
			},
			set start(value) {
				start = Number.isSafeInteger(value) && value > 0 ? value : 0;
			},
			separateFilters: true,
			tick(notice) {
				const step = box.querySelector(".fys-step");
				if (!step || !notice || !notice.busy) return;
				step.textContent = say(notice.copy);
				box.querySelector(".fys-more").textContent = say(notice.more || "");
				fill(box.querySelector(".fys-bar"), notice.share);
			},
			say() {},
			enable() {},
			reporting: () => paint(),
			close() {
				closed = true;
				box.onkeydown = null;
				delete box.dataset.by;
			},
		};
	};
	Object.defineProperty(core, "storeWindow", { value: Object.freeze({ create }) });
})();
