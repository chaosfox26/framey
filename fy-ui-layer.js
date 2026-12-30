/* A screen on top of a page, for a list or a question: a title with Back, room for its content, and a foot.
   Front door: open(from, title, options, tools), opener for the line that opens it, choices for a list in it,
   pager for arrows, here(tools, title, words) for the page it lies on. Fetched by fy-ui.js when a control needs it. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.controls) return;
	const css = `
.fy-ly{position:absolute;inset:0;z-index:3;box-sizing:border-box;display:flex;flex-direction:column;padding:12px 26px;background:#101018;color:#fff;font:400 20px/1.35 "Motiva Sans","Noto Sans",system-ui,sans-serif;overflow:hidden;outline:0!important}
.fy-ly[data-fy-small]{padding:8px 14px}
.fy-ly[data-fy-small] .fy-ly-i{width:64px}
.fy-ly[data-fy-alone]{position:fixed;left:max(0px,calc(50% - 280px));right:auto;top:11px;bottom:auto;width:min(560px,100%);height:min(520px,calc(100% - 22px));border-radius:32px;box-shadow:0 12px 36px #0006}
.fy-ly[data-fy-at]{padding:8px 12px;border-radius:28px;background:#181824;box-shadow:0 0 0 2000px #0009}
.fy-ly-top{flex:none;display:flex;align-items:center;min-height:72px;margin:0 -14px}
.fy-ly-by{color:#a9a9bd;font-size:16px;font-weight:400;line-height:20px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fy-ly-name{flex:1;min-width:0;padding-left:4px}
.fy-ly-title{font-size:24px;font-weight:600;line-height:1.35;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.fy-ly-body{flex:1;min-height:0;overflow:hidden}
.fy-ly-foot{flex:none;display:flex;align-items:center;gap:12px;min-height:72px}
.fy-ly-foot:empty{display:none}
.fy-c.fy-ly-i{flex:none;width:72px;padding:0;background:none;color:#a9a9bd}
.fy-c.fy-ly-i:is(:hover,:focus-visible){background:#1d1d2b;color:#fff}
.fy-op-w{flex:1;min-width:0;display:flex;flex-wrap:wrap;align-items:center;column-gap:14px;padding:4px 0}
.fy-op-w>*{max-width:100%;overflow-wrap:break-word}
.fy-op-w>.fy-l{flex:1 1 40%;min-width:auto}
.fy-op-v{color:#a9a9bd;font-weight:400;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.fy-op svg{flex:none;width:24px;color:#a9a9bd;transform:rotate(90deg)}
.fy-ly-pages{margin-right:auto;display:flex;align-items:center;color:#a9a9bd;white-space:nowrap}
.fy-ly-pages [aria-disabled=true]{visibility:hidden}
.fy-ly-ls{overflow:hidden}
.fy-ly-ls .fy-o{flex:none;height:64px;padding:0 20px;gap:0}
.fy-ly-ls .fy-o>div{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.fy-ly-ls .fy-o>div:not(:only-child){-webkit-line-clamp:1}`;

	/* The page a control is on: a page in Framey's window, a full page, or a small part in a corner of Steam's own.
	   A screen lies beside what the plugin draws, never in it, so that no style of the page can make it smaller. */
	const pageOf = from => {
		const tab = from.closest('.fy-panel>[role="tabpanel"]');
		if (tab) return { root: tab };
		return { root: from.closest('[role="dialog"]:not(.fy-ly)') || document.body, alone: true };
	};
	/* The page of a plugin that is on the screen now, or nothing. One that is being tried is inside a page of Framey. */
	const pageNow = id => {
		const full = [...document.querySelectorAll('body>[role="dialog"]')]
			.filter(e => e.dataset.fy === id && !e.inert)
			.pop();
		if (full) return { root: full, alone: true };
		const { shell } = core;
		if (!shell || !shell.isOpen() || ((shell.owner() || "core") !== id && core.guestShown !== id)) return null;
		const tab = shell.panel.querySelector(':scope>[role="tabpanel"]');
		return tab && tab.firstElementChild ? { root: tab } : null;
	};
	/* The person wants out: whatever the plugin has on the whole screen goes, and so does Framey's window. */
	const away = (id, page) => {
		core.closePanel();
		if (page.alone) core.leaveFull(id);
	};
	/* A plugin that asks the same after every no would hold the person there. After two noes in a row to one title its
	   page is left. Other questions, and the menus before this one, have a count of their own. */
	const SOON = 2000,
		NOES = 2,
		PRESSES = ["click", "keydown"],
		refused = new Map(); // Plugin -> when it last heard a no, and how many each title had.
	let trusted;
	const pressed = event => {
		/* A press on the question itself is its answer, and counts as that. */
		if (event.repeat || !trusted(event) || document.querySelector(".fy-ly")) return;
		refused.clear();
		PRESSES.forEach(name => document.removeEventListener(name, pressed, true));
	};
	const saidNo = (t, title) => {
		if (!t.from) return;
		({ trusted } = t);
		const noes = refused.get(t.id)?.noes || new Map();
		noes.set(title, (noes.get(title) || 0) + 1);
		refused.set(t.id, { noes, at: performance.now() });
		PRESSES.forEach(name => document.addEventListener(name, pressed, true));
	};
	const again = (t, page, title) => {
		const said = refused.get(t.id);
		if (!said) return;
		if (performance.now() - said.at >= SOON) refused.delete(t.id);
		if (!(said.noes.get(title) >= NOES) || !refused.has(t.id)) return;
		if (!page.alone && core.guestShown !== t.id && core.singleWindow() && core.shell.hasHome()) t.framey.open("#home");
		else away(t.id, page);
		t.framey.toast(core.say(t.from + " kept asking after you said no, so its page was closed."), 8000);
		t.wrong("the person has said no to this twice. Ask again after their next press.");
	};
	/* That page, and what was pressed on it: the control with the focus. For what a plugin opens by itself. */
	const here = (t, title, words) => {
		const page = pageNow(t.id),
			active = document.activeElement;
		if (!page) t.wrong("your page is not on the screen. " + words);
		again(t, page, title);
		return { page, from: page.root.contains(active) ? active : page.root };
	};
	/* One row with the gap under it. The last one has none. */
	const ROW = 70,
		GAP = 6;
	/* How wide a small screen at a control is, how far from it, and what its title and edges take in height. */
	const CARD = 340,
		APART = 8,
		EDGES = 88 - GAP,
		HEAD = 80; // The plugin's name and the X of the window stay in sight above it.
	/* Makes the screen a card under the control that opened it, or above. With no room for either it stands at the right
	   edge, over the control but not over its name. It stays the whole page when it does not fit at all. */
	const placeAt = (layer, from, room) => {
		const all = layer.getBoundingClientRect(),
			at = from.getBoundingClientRect(),
			height = room + EDGES,
			free = [at.bottom + APART, at.top - APART - height].find(
				y => y >= all.top + HEAD && y + height <= all.bottom - APART,
			);
		if (height > all.height - HEAD - APART || CARD > all.width - 2 * APART) return false;
		const top = free === undefined ? all.bottom - APART - height : free,
			most = all.right - APART - CARD,
			left = free === undefined ? most : Math.max(all.left + APART, Math.min(at.left, most));
		const px = { top: top - all.top, left: left - all.left, width: CARD, height };
		Object.entries(px).forEach(([side, much]) => (layer.style[side] = much + "px"));
		layer.dataset.fyAt = "";
		return true;
	};
	const WAYS = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
	const middle = r => [r.left + r.width / 2, r.top + r.height / 2];
	/* The nearest control that way. One that shares the row or column comes before one that is only close. */
	const nearest = (from, controls, [dx, dy]) => {
		const here = from.getBoundingClientRect(),
			[x, y] = middle(here);
		let best = null,
			least = Infinity;
		for (const e of controls) {
			if (e === from) continue;
			const r = e.getBoundingClientRect(),
				[cx, cy] = middle(r),
				along = dx ? (cx - x) * dx : (cy - y) * dy,
				beside = dx ? r.top < here.bottom && r.bottom > here.top : r.left < here.right && r.right > here.left;
			if (along < 8 || (dx && !beside)) continue;
			const far = along + (beside ? 0 : Math.abs(dx ? cy - y : cx - x) * 2);
			if (far < least) [least, best] = [far, e];
		}
		return best;
	};

	const called = e => e.getAttribute("aria-label") || e.textContent;
	const icon = (t, kind, label, run) => {
		const e = t.ui.button({ label, onclick: run });
		e.classList.add("fy-ly-i");
		e.replaceChildren(t.icon(kind));
		e.firstChild.setAttribute("width", "30");
		return e;
	};
	/* Arrows for more than one page: go(page) is told where to. */
	const pager = (t, at, count, go) => {
		const e = t.node("fy-ly-pages");
		if (count < 2) return e;
		const before = icon(t, "back", core.say("Previous page"), () => go(at - 1)),
			after = icon(t, "next", core.say("Next page"), () => go(at + 1));
		before.disabled = at === 0;
		after.disabled = at === count - 1;
		e.append(before, t.node("", at + 1 + " of " + count), after);
		return e;
	};
	/* onclose(answered) runs once, however the screen goes: false when the person or the page left it.
	   page: given by here(), when it is the plugin that opens it. The screen then says whose it is.
	   room: the height its content needs. With it, the screen is a card at `from` if there is space for one. */
	const open = (from, title, { onclose, role = "dialog", page, room }, t) => {
		const on = page || pageOf(from),
			{ root, alone } = on,
			since = performance.now(),
			layer = t.node("fy-ly"),
			top = t.node("fy-ly-top"),
			name = t.node("fy-ly-name"),
			body = t.node("fy-ly-body"),
			foot = t.node("fy-ly-foot");
		const was = called(from);
		const covered = [...root.children].filter(e => !e.hasAttribute("inert"));
		let there = true;
		const close = (answered = false) => {
			if (!there) return;
			there = false;
			document.removeEventListener("click", beside, true);
			watch.disconnect();
			const inside = layer.contains(document.activeElement) || document.activeElement === document.body;
			layer.remove();
			if (page && answered) refused.delete(t.id);
			covered.forEach(e => e.removeAttribute("inert"));
			/* The plugin may have drawn the row anew meanwhile. Then the one of that name is where the person was. */
			const to = from.isConnected ? from : [...root.querySelectorAll("[tabindex]")].find(e => called(e) === was);
			if (inside && to) {
				t.ui.focus(to);
				/* A button that waits for this answer is busy, and still where the person was. */
				if (!to.contains(document.activeElement)) to.focus();
			}
			onclose(answered);
		};
		/* The person left it, which is a no to whoever opened it. */
		const leave = () => {
			if (there && page) saidNo(t, title);
			close();
		};
		/* Only for a card: a press beside it leaves it. What lies under it takes no press meanwhile. */
		const beside = ev => layer.contains(ev.target) || core.kit.tooSoon(ev, since) || leave();
		/* The page may be drawn anew, left or taken away while this is open, and the window may be closed. */
		const watch = new MutationObserver(() => {
			const shown = layer.isConnected && (page || from.isConnected) && (alone || core.shell.isOpen());
			if (!shown) close();
		});
		const back = icon(t, "back", core.say("Back"), leave),
			out = icon(t, "close", core.say("Close"), () => {
				close();
				away(t.id, on);
			});
		name.append(t.node("fy-ly-title", title));
		top.append(back, name);
		layer.append(top, body, foot);
		/* A press beside the controls gives the focus to the screen itself, so that the keys go on working. */
		layer.tabIndex = -1;
		layer.setAttribute("role", role);
		layer.setAttribute("aria-modal", "true");
		layer.setAttribute("aria-label", title);
		if (alone) layer.dataset.fyAlone = "";
		else if (core.panelLayout() === "compact") layer.dataset.fySmall = "";
		layer.addEventListener(
			"click",
			ev => {
				if (top.contains(ev.target) || !core.kit.tooSoon(ev, since)) return;
				ev.stopPropagation();
				ev.preventDefault();
			},
			true,
		);
		/* A question may open under somebody's typing: a space or Enter meant for a field is no answer to it. */
		const early = ev => {
			if (
				role !== "alertdialog" ||
				top.contains(ev.target) ||
				(ev.key !== "Enter" && ev.key !== " ") ||
				performance.now() - since >= 500
			)
				return;
			ev.stopPropagation();
			ev.preventDefault();
		};
		layer.addEventListener("keydown", early, true);
		layer.addEventListener("keydown", ev => {
			if (ev.defaultPrevented && ev.key !== "Tab") return ev.stopPropagation();
			const controls = [...layer.querySelectorAll("[tabindex='0'],input,textarea")];
			const writing = ev.target.matches("textarea") || (ev.target.matches("input") && WAYS[ev.key]?.[0]);
			if (ev.key === "Escape") leave();
			else if (ev.key === "Tab") {
				const at = controls.indexOf(ev.target) + (ev.shiftKey ? -1 : 1);
				controls[(at + controls.length) % controls.length]?.focus();
			} else if (WAYS[ev.key] && ev.target === layer) (controls.find(e => body.contains(e)) || controls[0]).focus();
			else if (WAYS[ev.key] && !writing) nearest(ev.target, controls, WAYS[ev.key])?.focus();
			else return;
			ev.preventDefault();
			ev.stopPropagation();
		});
		/* Items over as many pages as they need. draw gets the ones for this page and gives what to show and to focus.
		   size is one row with the gap under it, across how many share a row, beside what else belongs in the foot. */
		const paged = ({ items, size, across = 1, draw, beside = () => [] }) => {
			const fit = () => (body.clientHeight ? Math.max(1, Math.floor((body.clientHeight + GAP) / size)) : 5) * across;
			foot.replaceChildren(...beside());
			let each = fit();
			/* The arrows need room of their own, so fewer may fit once they are there. */
			if (items.length > each) {
				foot.prepend(pager(t, 0, 2));
				each = fit();
			}
			const count = Math.max(1, Math.ceil(items.length / each));
			const turn = at => {
				const had = foot.contains(document.activeElement) && document.activeElement.getAttribute("aria-label");
				const drawn = draw(items.slice(at * each, (at + 1) * each));
				body.replaceChildren(drawn.show);
				foot.replaceChildren(...(count > 1 ? [pager(t, at, count, turn)] : []), ...beside());
				const same =
					had && [...foot.querySelectorAll("[tabindex='0']")].find(e => e.getAttribute("aria-label") === had);
				if (same) same.focus();
				else if (document.activeElement !== back && document.activeElement !== out) t.ui.focus(drawn.focus);
			};
			return { to: index => turn(Math.floor(Math.max(0, index) / each)) };
		};
		covered.forEach(e => e.setAttribute("inert", ""));
		root.append(layer);
		watch.observe(root, { childList: true, subtree: true });
		if (root.parentNode) watch.observe(root.parentNode, { childList: true });
		if (!alone) watch.observe(core.shell.panel, { attributes: true, attributeFilter: ["style"] });

		if (room && !alone && !("fySmall" in layer.dataset) && placeAt(layer, from, room))
			document.addEventListener("click", beside, true);
		else {
			/* It covers the name of the page and the X of the window, so it has both itself. */
			if (page && t.from) name.prepend(t.node("fy-ly-by", core.say("From your plugin: " + t.from)));
			if (root !== document.body) top.append(out);
		}
		return { title, body, foot, back, close, leave, paged, small: "fySmall" in layer.dataset };
	};
	/* The line on the page that opens a screen: its label, what is chosen now, and an arrow. fill puts the inside in. */
	const opener = (o, t, fill) => {
		const name = t.node("fy-l"),
			words = t.node("fy-op-v"),
			both = t.node("fy-op-w");
		let title = "",
			screen = null;
		const mark = () => button.setAttribute("aria-expanded", String(!!screen));
		const onclose = () => {
			screen = null;
			mark();
		};
		const button = t.ui.button({
			label: "",
			onclick: () => {
				screen = open(button, title, { onclose }, t);
				mark();
				fill(screen);
			},
		});
		button.className = "fy-c fy-op";
		button.setAttribute("aria-haspopup", "dialog");
		mark();
		const arrow = t.icon("next");
		const say = (text, ...before) => {
			title = t.txt(o.label) || core.say("Choose");
			name.textContent = title;
			both.replaceChildren(...(o.label ? [name] : []), words);
			button.replaceChildren(both, arrow);
			words.replaceChildren(...before, text);
			button.setAttribute("aria-label", (o.label ? title + ", " : "") + text);
		};
		return { button, say, open: () => !!screen, end: () => screen?.close() };
	};
	/* Fills a screen with items to pick one of. The screen is gone when pick(id) runs.
	   Gives a function that marks another one as chosen, while a person looks at the list. */
	const choices = (screen, { items, value, pick }, t) => {
		const taken = id => {
			screen.close(true);
			pick(id);
		};
		const pages = screen.paged({
			items,
			size: ROW,
			draw: part => {
				const list = t.ui.list({ items: part, selected: value, onselect: taken });
				list.classList.add("fy-ly-ls");
				list.setAttribute("aria-label", screen.title);
				mark = now => {
					value = now;
					[...list.children].forEach((row, i) => row.setAttribute("aria-selected", String(part[i].id === now)));
				};
				return { show: list, focus: list };
			},
		});
		let mark;
		pages.to(items.findIndex(x => x.id === value));
		return now => mark(now);
	};
	core.controls.add("layer", { css, ROW, open, opener, choices, pager, here });
})();
