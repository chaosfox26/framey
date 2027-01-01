/* What there is to look at: a picture that may take its time or not come, a row of pictures to go through, and an area that
   scrolls. Fetched by fy-ui.js when one is first used. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.controls) return;
	const css = `
.fy-pc{position:relative;box-sizing:border-box;display:grid;place-items:center;border-radius:22px;background:#1d1d2b;color:#a9a9bd;font-size:19px;line-height:1.3;text-align:center;overflow:hidden}
.fy-pc>img{grid-area:1/1;display:block;width:100%;height:100%;min-height:0;object-fit:contain}
.fy-pc>img[data-coming]{opacity:0}
.fy-pc-r{grid-area:1/1;width:36px;height:36px;border-radius:50%;background:conic-gradient(#33334a 10%,#5585ff 55%,#ff66c4);-webkit-mask:radial-gradient(closest-side,#0000 calc(100% - 6px),#000 calc(100% - 5px));animation:fy-pc 1s linear infinite}
.fy-pc-w{padding:10px 16px;overflow-wrap:anywhere}
.fy-pc-w .fy-c{display:inline-flex;margin-top:8px;background:#33334a}
@keyframes fy-pc{to{transform:rotate(1turn)}}
.fy-ps-l{padding:0 4px 8px;color:#a9a9bd;font-size:20px;line-height:1.25;overflow-wrap:anywhere}
.fy-ps{display:flex;gap:10px}
.fy-ps>.fy-c{flex:none;flex-direction:column;align-items:stretch;justify-content:flex-start;gap:6px;width:calc((100% + 10px)/var(--fy-each) - 10px);padding:4px;text-align:center;font-size:17px;font-weight:400;line-height:1.25}
.fy-ps .fy-pc{height:var(--fy-high);border-radius:14px;background:#33334a}
.fy-ps .fy-ps-n{height:2.5em;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow-wrap:anywhere}
.fy-ps>[aria-selected=true]{--fy-fill:#2b3a6e}
.fy-ps .fy-pc>svg{width:32px;color:#6a6a86}
.fy-ps-f{display:flex;align-items:center;justify-content:center;min-height:64px}
.fy-ps-f:empty{display:none}
.fy-ps-f>*{flex:none;margin:0}
.fy-sr{position:relative;box-sizing:border-box;padding:14px 20px;border:3px solid transparent;border-radius:22px;background:#1d1d2b;color:#d5d5e2;font-size:20px;line-height:1.4;overflow:auto;overflow-wrap:anywhere;scrollbar-width:thin;scrollbar-color:#6a6a86 transparent;outline:0!important}
.fy-sr:is(:hover,:focus-visible){border-color:#7565dd}
.fy-sr[data-text]{white-space:pre-wrap}
@media(prefers-reduced-motion:reduce){.fy-pc-r{animation-duration:6s}}`;

	const HEIGHT = 180;
	const high = (given, t) => Math.min(2000, Math.max(64, t.num(given, HEIGHT)));

	/* Fills a box with the picture of o.src: an address, a promise of one, or a function that gives either.
	   failed(retry) draws what stands there when none came. */
	const bring = (box, o, t, failed, begun = () => {}) => {
		let turn = 0;
		const load = () => {
			const mine = ++turn,
				img = document.createElement("img"),
				wait = t.node("fy-pc-r");
			const now = () => mine === turn;
			const gone = () => now() && failed(load);
			wait.setAttribute("role", "status");
			wait.setAttribute("aria-label", core.say("Loading the picture\u2026"));
			img.alt = t.txt(o.label);
			img.dataset.coming = "";
			img.dataset.fy = t.id;
			img.addEventListener("error", gone);
			img.addEventListener("load", () => {
				if (!now()) return;
				delete img.dataset.coming;
				wait.remove();
			});
			box.replaceChildren(wait);
			begun();
			const put = src => {
				if (!now()) return;
				if (typeof src !== "string" || !src) return gone();
				img.src = src;
				box.append(img);
			};
			if (typeof o.src === "string") return put(o.src);
			new Promise(done => done(typeof o.src === "function" ? o.src() : o.src)).then(put, error => {
				t.failed(error);
				gone();
			});
		};
		load();
		return { load, stop: () => turn++ };
	};

	const picture = (e, o, t) => {
		const box = t.node("fy-pc");
		/* Words that need more room than the picture get it; otherwise the place keeps its size. */
		const size = () => {
			box.style.minHeight = high(o.height, t) + "px";
			box.style.height = box.querySelector(".fy-pc-w") ? "" : box.style.minHeight;
		};
		const failed = retry => {
			const words = t.node("fy-pc-w"),
				had = box.contains(document.activeElement);
			const again = t.ui.button({ label: core.say("Try again"), onclick: retry });
			words.append(t.node("", t.txt(o.label)), t.node("", core.say("The picture did not load.")), again);
			box.replaceChildren(words);
			size();
			if (had) again.focus();
		};
		size();
		e.replaceChildren(box);
		const shown = bring(box, o, t, failed, size);
		return {
			src: shown.load,
			height: size,
			label: () => box.querySelector("img")?.setAttribute("alt", t.txt(o.label)),
			end: shown.stop,
		};
	};

	const GAP = 10;
	const pictures = (e, o, t) => {
		const items = t.itemsOf(o.items),
			tall = high(o.height === undefined ? 120 : o.height, t),
			wide = Math.max(120, tall + 10);
		const list = t.node("fy-ps"),
			label = t.node("fy-ps-l", t.txt(o.label)),
			foot = t.node("fy-ps-f");
		list.style.setProperty("--fy-high", tall + "px");
		list.setAttribute("role", "listbox");
		list.setAttribute("aria-orientation", "horizontal");
		list.setAttribute("aria-label", t.txt(o.label) || core.say("Pictures"));
		if (!items.some(x => x.id === o.value)) o.value = null;
		let each = 0,
			at = 0,
			tiles = [];
		const mark = () => tiles.forEach(([x, b]) => b.setAttribute("aria-selected", String(x.id === o.value)));
		const tile = item => {
			const b = t.ui.button({
				label: item.label,
				disabled: item.disabled,
				onclick: () => {
					o.value = item.id;
					mark();
					t.invoke(o, "onselect", e, item.id);
				},
			});
			const box = t.node("fy-pc"),
				name = t.node("fy-ps-n", item.label);
			b.className = "fy-c";
			b.setAttribute("role", "option");
			b.replaceChildren(box, name);
			if (typeof item.render === "function") t.drawPart(item, x => box.append(x), { role: "" });
			else bring(box, item, t, () => box.replaceChildren(t.icon("bad")));
			return [item, b];
		};
		const turn = to => {
			const had = foot.contains(document.activeElement) && document.activeElement.getAttribute("aria-label"),
				inside = list.contains(document.activeElement);
			at = to;
			tiles = items.slice(at * each, (at + 1) * each).map(tile);
			list.replaceChildren(...tiles.map(x => x[1]));
			const count = Math.ceil(items.length / each);
			foot.replaceChildren(...(count > 1 ? [t.part("layer").pager(t, at, count, turn)] : []));
			mark();
			const same = had && [...foot.querySelectorAll("[tabindex='0']")].find(x => x.getAttribute("aria-label") === had);
			if (same || had || inside) (same || tiles[0]?.[1])?.focus();
		};
		/* As many as stand beside each other. Before it is on the page nobody knows how many. */
		const fit = () => {
			const room = list.clientWidth,
				now = room ? Math.max(1, Math.floor((room + GAP) / (wide + GAP))) : each || 3;
			if (now === each) return;
			const first = each
				? at * each
				: Math.max(
						0,
						items.findIndex(x => x.id === o.value),
					);
			each = now;
			list.style.setProperty("--fy-each", each);
			turn(Math.floor(first / each));
		};
		const step = ev => {
			const key = core.tools.keyOf(ev),
				way = key === "ArrowRight" ? 1 : key === "ArrowLeft" ? -1 : 0,
				i = tiles.findIndex(x => x[1] === ev.target);
			if (!way || i < 0) return;
			const next = at * each + i + way;
			if (!items[next]) return;
			ev.preventDefault();
			ev.stopPropagation();
			if (!tiles[i + way]) turn(at + way);
			(tiles[next - at * each] || tiles[0])[1].focus();
		};
		const gone = new AbortController();
		list.addEventListener("keydown", step, { signal: gone.signal });
		e.replaceChildren(...(o.label ? [label] : []), list, foot);
		fit();
		const watch = window.ResizeObserver && new ResizeObserver(fit);
		watch?.observe(list);
		return {
			value: () => {
				const i = items.findIndex(x => x.id === o.value);
				if (i < 0) o.value = null;
				if (i >= 0 && Math.floor(i / each) !== at) turn(Math.floor(i / each));
				mark();
			},
			end: () => {
				gone.abort();
				watch?.disconnect();
			},
		};
	};

	const STEP = 60;
	const scroll = (e, o, t) => {
		if (typeof o.render !== "function" && o.text === undefined)
			t.wrong('needs render(box), a function, or text, such as text: "Many words".');
		const own = typeof o.render === "function",
			area = t.node("fy-sr");
		const describe = () => {
			area.style.maxHeight = high(o.height, t) + "px";
			area.setAttribute("aria-label", t.txt(o.label) || core.say("More to read"));
		};
		const write = () => (area.textContent = o.text == null ? "" : String(o.text));
		const move = ev => {
			if (ev.target !== area) return;
			const end = area.scrollHeight - area.clientHeight,
				page = area.clientHeight - STEP / 2;
			const by = { ArrowDown: STEP, ArrowUp: -STEP, PageDown: page, PageUp: -page, Home: -end, End: end }[
				core.tools.keyOf(ev)
			];
			/* At its end the arrow leads on to the next control. */
			if (!by || (by > 0 ? area.scrollTop >= end - 1 : area.scrollTop <= 0)) return;
			ev.preventDefault();
			ev.stopPropagation();
			area.scrollTop += by;
		};
		area.tabIndex = 0;
		area.setAttribute("role", "region");
		area.toggleAttribute("data-text", !own);
		area.addEventListener("keydown", move);
		describe();
		e.replaceChildren(area);
		const draw = () =>
			t.drawPart({ label: "", render: o.render }, x => area.replaceChildren(x), { role: "", again: draw });
		if (own) draw();
		else write();
		return { label: describe, height: describe, ...(own ? { render: draw } : { text: write }) };
	};

	core.controls.add("look", { css, draw: { picture, pictures, scroll } });
})();
