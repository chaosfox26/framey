/* How the built-in pages look in the Framey window: quiet rows, one filled button, and pages instead of scrolling. */
(() => {
	const framey = __FY;
	const privateApi = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!privateApi || !privateApi.kit || privateApi.windowKit) return;
	const { T, tx, put, ui, cutAt, GREY, GOOD, BAD, UP, WARN } = privateApi.kit;
	const ROW = 84,
		BODY = 504,
		LINE = 30;
	const RING = "linear-gradient(135deg,#5585ff,#d940b8)";
	const PANEL = '.fy-panel[data-fy-navigation="single"]:not([data-fy-home="true"])';
	/* Said three times so these rules also win over the plainer look the window gives every other page. */
	const P = PANEL + " .fyp.fyp.fyp ";
	const SHELL = PANEL + ":has(.fyp)";
	const style = document.createElement("style");
	style.dataset.fy = "core";
	style.textContent = `
${SHELL}{background:#101018!important;border-radius:32px!important;box-shadow:0 12px 36px #0006!important}
${SHELL}>.fy-panel-header:not(:has(.fy-hd)){border:0!important;padding:0 2px 0 6px!important;min-height:64px}
${SHELL}>.fy-panel-header>div:not([role],.fy-title){font-size:26px!important}
${SHELL}>.fy-panel-header>[role="button"]:not(.fy-hd){min-height:64px!important;min-width:64px!important;padding:0 18px!important;border:3px solid transparent!important;border-radius:22px!important;background:none!important;box-shadow:none!important;filter:none!important;color:#a9a9bd!important;font-size:20px!important;outline:0!important}
${SHELL}>.fy-panel-header>[aria-label="Back"]:not(.fy-hd,[style*="display: none"]){display:flex!important}
${SHELL}>.fy-panel-header>[role="button"]:not(.fy-hd):is(:hover,:focus-visible){background:linear-gradient(#1d1d2b,#1d1d2b) padding-box,${RING} border-box!important}
${PANEL} .fyp{display:flex!important;flex-direction:column;height:100%;min-height:0;overflow:hidden;opacity:1!important;font:400 20px/1.35 "Motiva Sans","Noto Sans",system-ui,sans-serif;color:#fff}
${P}.fyp-body{flex:1;min-height:0;overflow:hidden}
${P}.fyp-b{box-sizing:border-box;display:flex;align-items:center;gap:16px;margin:0;min-width:64px!important;min-height:64px!important;border:3px solid transparent!important;border-radius:22px!important;background:none!important;box-shadow:none!important;filter:none!important;outline:0!important;color:#fff;font:600 22px/1.2 "Motiva Sans","Noto Sans",system-ui,sans-serif!important;text-align:left;transition:none}
${P}.fyp-b:is(:hover,:focus-visible){background:linear-gradient(#1d1d2b,#1d1d2b) padding-box,${RING} border-box!important}
${P}.fyp-b[aria-disabled="true"]{opacity:.45;cursor:default}
${P}.fyp-row{flex:none;width:100%;height:${ROW}px;padding:0 11px!important;justify-content:flex-start}
${P}.fyp-line{display:flex;align-items:center;height:${ROW}px}
${P}.fyp-line>.fyp-row{flex:1;min-width:0;width:auto}
${P}.fyp-line>[role="switch"]{flex:none;width:112px!important;height:76px;padding:0!important;justify-content:center}
${P}.fyp-line>[role="switch"]>.fy-l{display:none}
${P}.fyp-tile{flex:none;width:56px;height:56px;border-radius:17px;display:grid;place-items:center;font-size:26px;font-weight:700;color:#fff}
${P}.fyp-words{flex:1;min-width:0}
${P}:is(.fyp-name,.fyp-sub){display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
${P}:is(.fyp-name,.fy-l){font-size:24px;line-height:31px;font-weight:600}
${P}.fyp-sub{font-size:20px;line-height:27px;font-weight:400;color:#a9a9bd}
${P}.fy-tr{flex:none;width:72px;height:40px;padding:5px;border-radius:20px;background:#33334a}
${P}.fy-kn{width:30px;height:30px;border-radius:15px;background:#8f8fa6}
${P}[aria-checked="true"] .fy-tr{background:#41569c}
${P}[aria-checked="true"] .fy-kn{background:#fff}
${P}[role="slider"]{width:100%;height:auto;min-height:${ROW}px;box-sizing:border-box;margin:0;padding:8px 11px!important;border:3px solid transparent;border-radius:22px;background:none;flex-wrap:wrap!important;row-gap:0!important}
${P}[role="slider"]:is(:hover,:focus-visible){background:linear-gradient(#1d1d2b,#1d1d2b) padding-box,${RING} border-box;outline:0}
${P}[role="slider"] .fy-l{flex:1 0 100%!important}
${P}[role="slider"] .fy-ra{background:#33334a}
${P}.fyp-field{box-sizing:border-box;width:calc(100% - 22px)!important;height:64px!important;margin:10px 11px;padding:0 20px!important;border:3px solid transparent!important;border-radius:22px!important;outline:0;background:#1d1d2b!important;color:#fff;font:600 22px "Motiva Sans","Noto Sans",system-ui,sans-serif!important}
${P}.fyp-field:focus{border-color:#5585ff!important}
${P}.fyp-text{margin:0;padding:8px 14px;font-size:22px;line-height:${LINE}px;white-space:pre-wrap;overflow-wrap:anywhere}
${P}.fyp-strong{font-weight:600}
${P}.fyp-live{padding:16px 14px}
${P}.fyp-foot{flex:none;display:flex;flex-wrap:wrap;align-items:center;gap:4px 12px;min-height:72px;padding:0 2px 0 8px}
${P}.fyp-act{flex:none;justify-content:center;max-width:340px;padding:0 23px!important;background:#1d1d2b!important}
${P}.fyp-go,${P}.fyp-go:is(:hover,:focus-visible){background:#4168d8!important}
${P}.fyp-stop,${P}.fyp-stop:is(:hover,:focus-visible){background:#b93449!important}
${P}:is(.fyp-go,.fyp-stop):is(:hover,:focus-visible){border-color:#fff!important}
${P}.fyp-said:empty{display:none}
${P}.fyp-said{flex:1 1 120px;min-width:120px;max-height:54px;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
${P}.fyp-pages{margin-left:auto;flex:none;display:flex;align-items:center;color:#a9a9bd;white-space:nowrap}
${P}.fyp-turn{width:64px;justify-content:center;padding:0!important}
${P}.fyp-turn[aria-disabled="true"]{visibility:hidden}
${P}.fyp-soft{color:#a9a9bd}${P}.fyp-good{color:#7adf9a}${P}.fyp-bad{color:#ff9a9a}${P}.fyp-warn{color:#ffc56b}`;
	document.head.append(style);

	const TONE = new Map(
		[
			[GREY, "soft"],
			[GOOD, "good"],
			[BAD, "bad"],
			[WARN, "warn"],
			[UP, "good"],
		].map(([color, tone]) => [tx("color:" + color).style.color, tone]),
	);
	const node = (cls, text) => {
		const e = tx("", text);
		e.className = cls;
		return e;
	};
	const label = e => e.getAttribute("aria-label") || e.textContent;
	/* What a control is called, without the line under it: that line changes with what the control does. */
	const called = e => e.querySelector(".fyp-name")?.textContent || label(e);
	const dress = (e, cls) => {
		e.removeAttribute("style");
		e.classList.add("fyp-b", ...cls.split(" ").filter(Boolean));
		return e;
	};
	const arrow = (name, path, turn) => {
		const e = dress(ui().button({ label: name, nav: true, onclick: turn }), "fyp-turn");
		const ns = "http://www.w3.org/2000/svg",
			svg = document.createElementNS(ns, "svg"),
			line = document.createElementNS(ns, "path");
		svg.setAttribute("viewBox", "0 0 24 24");
		svg.setAttribute("width", "30");
		svg.setAttribute("aria-hidden", "true");
		for (const [key, value] of [
			["d", path],
			["fill", "none"],
			["stroke", "currentColor"],
			["stroke-width", "2.4"],
			["stroke-linecap", "round"],
			["stroke-linejoin", "round"],
		])
			line.setAttribute(key, value);
		svg.append(line);
		e.replaceChildren(svg);
		return e;
	};

	/* Puts these in, in this order. What is in its place already is not touched, so a field keeps the focus and a word that is still being written. */
	const fill = (parent, nodes) => {
		nodes.forEach((e, i) => {
			if (parent.childNodes[i] !== e) parent.insertBefore(e, parent.childNodes[i] || null);
		});
		while (parent.childNodes.length > nodes.length) parent.lastChild.remove();
	};

	/* Sorts what a page was given into the parts of a screen. */
	const sort = (k, nodes) => {
		const screen = { items: [], acts: [], back: null, said: null };
		const add = e => {
			if (!e) return;
			if (e.nodeType === 3) {
				if (e.textContent.trim()) screen.items.push(node("fyp-text", e.textContent));
			} else if (e.matches(".fyp-said")) screen.said = e;
			else if (e.matches(".fyp-row,.fyp-line,[data-fy-live-work]")) {
				if (e.hasAttribute("data-fy-live-work")) e.classList.add("fyp-live");
				screen.items.push(e);
			} else if (e.matches("input,textarea,select")) {
				e.removeAttribute("style");
				e.classList.add("fyp-field");
				if (!e.getAttribute("aria-label")) e.setAttribute("aria-label", e.placeholder || "Value");
				screen.items.push(e);
			} else if (e.matches("[role='switch']")) screen.items.push(dress(e, "fyp-row"));
			else if (e.matches("[role='slider']")) screen.items.push(e);
			else if (e.matches("[data-fy-esc]") && label(e) === T("c.back")) screen.back = e;
			else if (e.matches("[role='button']")) screen.acts.push(e);
			else if (e.childElementCount) [...e.childNodes].forEach(add);
			else if (e.textContent.trim()) {
				const text = node("fyp-text fyp-" + (TONE.get(e.style.color) || "plain"), e.textContent);
				if (e.style.fontWeight === "700") text.classList.add("fyp-strong");
				if (e.hasAttribute("role")) text.setAttribute("role", e.getAttribute("role"));
				screen.items.push(text);
			}
		};
		nodes.forEach(add);
		return screen;
	};
	/* Up to three short actions sit in the foot. More become rows, and only the main one stays in the foot. */
	const place = screen => {
		const cancel = screen.acts.filter(e => e.hasAttribute("data-fy-esc")),
			rest = screen.acts.filter(e => !cancel.includes(e));
		const main =
			rest.find(e => e.classList.contains("fy-p")) || (cancel.length ? rest.find(e => e.dataset.fyDanger) : null);
		const all = cancel.concat(rest);
		const fits = all.length <= 3 && all.reduce((sum, e) => sum + label(e).length, 0) <= (cancel.length ? 46 : 40);
		const foot = fits ? all : cancel.concat(main || []);
		rest.forEach(e => {
			const danger = !!e.dataset.fyDanger;
			e.classList.remove("fy-p", "fy-b");
			if (foot.includes(e))
				dress(e, "fyp-act " + (e === main ? (danger ? "fyp-stop" : "fyp-go") : danger ? "fyp-bad" : ""));
			else {
				const name = label(e);
				dress(e, "fyp-row" + (danger ? " fyp-bad" : ""));
				e.replaceChildren(put(node("fyp-words"), node("fyp-name", name)));
				screen.items.push(e);
			}
		});
		cancel.forEach(e => {
			e.classList.remove("fy-b");
			dress(e, "fyp-act");
		});
		return foot;
	};

	privateApi.windowKit = (k, box) => {
		let settled = false,
			resumed = false,
			index = 0,
			screen = null,
			pages = [],
			body = null,
			foot = null,
			status = null;
		const cutFrom = new WeakMap();
		/* The screens on the way to this one, each with the page and the control you left it at. */
		const trail = [];
		box.removeAttribute("style");
		box.classList.add("fyp");
		const room = () => body.clientHeight || BODY;
		const height = e => {
			if (!e.offsetHeight) return e.matches(".fyp-text,.fyp-live") ? 0 : ROW;
			const style = getComputedStyle(e);
			return e.offsetHeight + (parseFloat(style.marginTop) || 0) + (parseFloat(style.marginBottom) || 0);
		};
		/* Splits a long text where a page ends, at a space or a new line when there is one. */
		const cut = (e, space) => {
			const text = e.textContent,
				probe = e.cloneNode(false);
			body.append(probe);
			const end = cutAt(text, part => {
				probe.textContent = part;
				return probe.offsetHeight <= space;
			});
			probe.remove();
			const rest = e.cloneNode(false);
			cutFrom.set(rest, cutFrom.get(e) || e);
			e.textContent = text.slice(0, end);
			rest.textContent = text.slice(end);
			body.append(rest);
			return rest;
		};
		/* Puts a text that was cut for an earlier page size back together. */
		const whole = items => {
			const result = [];
			for (const item of items) {
				const start = cutFrom.get(item);
				if (start && result[result.length - 1] === start) start.textContent += item.textContent;
				else result.push(item);
			}
			return result;
		};
		const split = () => {
			screen.items = whole(screen.items);
			fill(body, screen.items);
			const space = room(),
				queue = screen.items.slice();
			pages = [[]];
			let left = space;
			while (queue.length) {
				const item = queue.shift(),
					tall = height(item),
					page = pages[pages.length - 1];
				if (tall <= left) {
					page.push(item);
					left -= tall;
				} else if (item.matches(".fyp-text") && (tall > space || !page.length) && (left > 4 * LINE || !page.length)) {
					const rest = cut(item, left);
					page.push(item);
					pages.push([]);
					left = space;
					if (rest.textContent.length) queue.unshift(rest);
				} else if (!page.length) {
					page.push(item);
					left = 0;
				} else {
					pages.push([]);
					left = space;
					queue.unshift(item);
				}
			}
			if (pages.length > 1 && !pages[pages.length - 1].length) pages.pop();
			screen.items = pages.flat();
			return space;
		};
		const paint = () => {
			index = Math.max(0, Math.min(index, pages.length - 1));
			fill(body, pages[index]);
			foot.querySelector(".fyp-pages")?.remove();
			if (pages.length < 2) return;
			const before = arrow("Previous page", "m15 5-7 7 7 7", () => turn(-1)),
				after = arrow("Next page", "m9 5 7 7-7 7", () => turn(1));
			before.disabled = index === 0;
			after.disabled = index === pages.length - 1;
			const count = node("", index + 1 + " of " + pages.length);
			count.setAttribute("role", "status");
			count.style.minWidth = String(pages.length).length * 2 + 4 + "ch";
			count.style.textAlign = "right";
			foot.append(put(node("fyp-pages"), before, count, after));
		};
		const usable = e => e.tabIndex >= 0 && e.getAttribute("aria-disabled") !== "true";
		/* The page arrow with this name, or the other one when this one leads nowhere. */
		const arrowAt = name =>
			[name, "Next page", "Previous page"]
				.map(x => foot.querySelector('[aria-label="' + x + '"]'))
				.find(e => e && !e.disabled);
		/* The page buttons can make the foot taller on a narrow window, so the page is measured again after them. */
		/* The control in use stays in view and keeps the focus, also when its row moved to another page. */
		const layout = () => {
			const active = document.activeElement,
				held = active !== box && box.contains(active);
			const fit = () => {
				const space = split();
				const at = held ? pages.findIndex(page => page.some(e => e.contains(active))) : -1;
				if (at >= 0) index = at;
				paint();
				return space;
			};
			if (fit() > room()) fit();
			if (!held || active === document.activeElement) return;
			const next = box.contains(active)
				? active
				: arrowAt(label(active)) || [...box.querySelectorAll("[tabindex]")].find(usable);
			(next || box).focus({ preventScroll: true });
		};
		const turn = by => {
			index += by;
			paint();
			arrowAt(by > 0 ? "Next page" : "Previous page")?.focus({ preventScroll: true });
		};
		/* Notes where the last screen was left, and returns the place on this one: new, or as you left it. */
		const visit = (key, name) => {
			const last = trail[trail.length - 1],
				known = trail.findIndex(place => place.key === key);
			if (last && !resumed) Object.assign(last, { index, name });
			resumed = false;
			if (known < 0) trail.push({ key, index: 0, name: "" });
			else trail.length = known + 1;
			return trail[trail.length - 1];
		};
		const show = (title, nodes, options = {}) => {
			if (!k.alive()) return;
			const active = document.activeElement,
				inside = active !== box && box.contains(active),
				waiting =
					!settled && (!active || active === document.body || !!active.closest?.(".fy-panel-header") || active === box),
				left = inside ? called(active) : active === box ? label(active) : "",
				at = inside ? [...box.querySelectorAll("[tabindex]")].indexOf(active) : 0;
			screen = sort(k, nodes.filter(Boolean));
			const acts = place(screen);
			/* On a question, Back does what Cancel does. */
			const leave = screen.back || acts.find(e => e.hasAttribute("data-fy-esc"));
			const back = options.back || (leave && k.backOf(leave));
			if (
				!acts.length &&
				screen.back &&
				!screen.items.some(e => e.matches("[tabindex]") || e.querySelector("[tabindex]"))
			) {
				screen.back.classList.remove("fy-b");
				acts.push(dress(screen.back, "fyp-act"));
			}
			/* The same screen with other rows, such as after a letter in the search field: everything else stays in place. */
			const same = options.same && !!body && body.parentNode === box,
				oldFoot = foot;
			if (!same) body = node("fyp-body");
			foot = put(node("fyp-foot"), ...acts);
			status = screen.said || node("fyp-said fyp-soft");
			status.setAttribute("role", "status");
			foot.append(status);
			if (same) oldFoot.replaceWith(foot);
			else if (options.preserve) box.replaceChildren(body, foot);
			else k.rawShow(body, foot);
			box.classList.add("fyp");
			const spot = visit(options.key || title, left),
				name = left ? spot.name || left : waiting ? spot.name : "";
			index = options.first ? 0 : spot.index;
			if (typeof privateApi.setPageNavigation === "function")
				privateApi.setPageNavigation({
					index: 0,
					count: 1,
					title,
					onLayout: layout,
					onBack:
						back &&
						(() => {
							if (!k.alive()) return;
							if (!options.preserveBack) k.cancel();
							return back();
						}),
				});
			layout();
			if (!inside && !waiting && active !== box) return;
			if (same && active === document.activeElement) return;
			const all = [...box.querySelectorAll("[tabindex]")].filter(usable);
			const target =
				(name && all.find(e => called(e) === name)) ||
				(inside && all[Math.min(at, all.length - 1)]) ||
				all.find(e => e.matches(".fyp-b"));
			settled = !!target;
			(target || box).focus({ preventScroll: true });
		};
		k.rows = true;
		k.pages = show;
		k.show = (...nodes) => {
			const all = nodes.filter(Boolean);
			const head = all[0] && all[0].style && all[0].style.fontSize === "28px" ? all.shift() : null;
			show(head ? head.textContent : "", all, { key: head && head.dataset.fyScreen });
		};
		const hold = k.hold;
		k.hold = (on, text) => {
			hold(on);
			if (!status || !status.isConnected) return;
			if (on) {
				status.className = "fyp-said fyp-soft";
				status.textContent = text || T("c.working");
			} else status.textContent = "";
			if (body.scrollHeight > body.clientHeight + 1) layout();
		};
		/* A line in the foot that says what just happened. */
		const said = (text, color) =>
			text && node("fyp-said fyp-" + (TONE.get(tx("color:" + color).style.color) || "soft"), text);
		/* A row with a name, a line under it, and an optional control beside it. */
		const row = (name, sub, onclick, { color = GREY, extra, mark } = {}) => {
			const e = dress(k.btn(name, onclick), "fyp-row");
			e.classList.remove("fy-b");
			e.setAttribute("aria-label", name + (sub ? ", " + sub : ""));
			if (mark) mark.classList.add("fyp-tile");
			e.replaceChildren(
				...(mark ? [mark] : []),
				put(
					node("fyp-words"),
					node("fyp-name", name),
					sub && node("fyp-sub fyp-" + (TONE.get(tx("color:" + color).style.color) || "soft"), sub),
				),
			);
			if (!extra) return e;
			extra.classList.add("fyp-b");
			return put(node("fyp-line"), e, extra);
		};
		k.row = row;
		/* Where each screen was left, to hand to the next window when this one is about to be built anew. */
		const places = () => {
			const active = document.activeElement,
				last = trail.length - 1;
			return trail.map((spot, i) =>
				i < last ? spot : { ...spot, index, name: box.contains(active) && active !== box ? called(active) : "" },
			);
		};
		const resume = spots => {
			const good = spot => spot && typeof spot.key === "string" && typeof spot.name === "string" && spot.index >= 0;
			if (!Array.isArray(spots) || !spots.length || !spots.every(good)) return;
			trail.splice(0, trail.length, ...spots);
			resumed = true;
		};
		return Object.freeze({ row, said, show, places, resume });
	};
})();
