/* A page with a list of names on its left and the open one's content beside it. In the small window the list is one line
   that opens. Fetched by fy-ui.js when one is first used. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.controls) return;
	const css = `
.fy-sc{display:flex;align-items:flex-start;gap:16px}
.fy-sc-s{flex:none;width:196px}
.fy-sc-l{display:flex;flex-direction:column;gap:6px}
.fy-sc-l .fy-c{height:64px;padding:0 16px;justify-content:flex-start;text-align:left;background:none;color:#a9a9bd;font-size:20px;line-height:1.25}
.fy-sc-l .fy-c>div:not(.fy-bg,.fy-ui-i){overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.fy-sc-l [aria-selected=true]{background:#33334a;color:#fff}
.fy-sc-l .fy-c:is(:hover,:focus-visible){color:#fff}
.fy-sc-s .fy-ly-pages .fy-ly-i{width:64px}
.fy-sc-in{flex:1;min-width:0}
.fy-sc-in.fy-sc-u{padding-top:12px}`;
	/* What stands beside a page's content without scrolling. With arrows under them there is room for one less. */
	const MOST = 6;

	const sections = (e, o, t) => {
		const items = t.partsOf(o.items, "section"),
			layer = t.part("layer"),
			small = core.panelLayout() === "compact";
		let inside = null,
			open = null;
		const show = item => {
			open = item;
			o.value = item.id;
			inside = t.drawPart(item, box => {
				box.classList.add("fy-sc-in");
				box.classList.toggle("fy-sc-u", small);
				if (inside) inside.replaceWith(box);
				else frame.append(box);
			});
			names.mark();
		};
		const choose = item => {
			if (item === open) return;
			show(item);
			t.invoke(o, "onchange", e, item.id);
		};

		const line = () => {
			let chosen = () => {};
			const pick = id => choose(items.find(x => x.id === id)),
				opener = layer.opener(o, t, screen => {
					chosen = layer.choices(screen, { items, value: o.value, pick }, t);
				});
			const mark = () => {
				opener.say(open.label);
				chosen(open.id);
			};
			return { show: opener.button, mark, end: opener.end };
		};
		const column = () => {
			const side = t.node("fy-sc-s"),
				list = t.node("fy-sc-l"),
				foot = t.node(""),
				each = items.length > MOST ? MOST - 1 : MOST,
				count = Math.ceil(items.length / each);
			let at = 0,
				here = [];
			list.setAttribute("role", "tablist");
			list.setAttribute("aria-orientation", "vertical");
			list.setAttribute("aria-label", t.txt(o.label) || core.say("Sections"));
			const buttons = items.map(item => {
				const button = t.ui.button({ label: item.label, disabled: item.disabled, onclick: () => choose(item) });
				button.replaceChildren(t.node("", item.label));
				t.dress(button, item);
				button.setAttribute("role", "tab");
				button.addEventListener("focus", () => rove(button));
				return button;
			});
			/* Asked of the item: a button is off as well for the moment its own press runs. */
			const on = () => here.filter(b => !items[buttons.indexOf(b)].disabled),
				arrows = () => [...foot.querySelectorAll("[tabindex='0']")];
			/* One name is reached with the Tab key; arrows lead to the others. */
			const rove = to => here.forEach(b => (b.tabIndex = b === to ? 0 : -1));
			const current = () => on().find(b => items[buttons.indexOf(b)] === open) || on()[0];
			const turn = to => {
				const pressed = foot.contains(document.activeElement) && document.activeElement.getAttribute("aria-label");
				at = to;
				here = buttons.slice(at * each, (at + 1) * each);
				list.replaceChildren(...here);
				rove(current());
				if (count > 1) foot.replaceChildren(layer.pager(t, at, count, turn));
				if (pressed) (arrows().find(x => x.getAttribute("aria-label") === pressed) || current())?.focus();
			};
			const controls = () =>
				[...inside.querySelectorAll("[tabindex='0'],input,textarea,button")].filter(x => !x.disabled);
			const go = ev => {
				const key = core.tools.keyOf(ev),
					{ target } = ev,
					names = on(),
					i = names.indexOf(target),
					j = arrows().indexOf(target);
				if (inside.contains(target)) return key === "ArrowLeft" && !target.matches("input,textarea") ? current() : null;
				/* A section with nothing to press keeps the focus on its name. */
				if (key === "ArrowRight") return (j >= 0 && arrows()[j + 1]) || controls()[0] || target;
				if (key === "ArrowLeft") return arrows()[j - 1];
				if (key === "ArrowDown") return i < 0 ? null : names[i + 1] || arrows()[0];
				if (key === "ArrowUp") return i < 0 ? names[names.length - 1] : names[i - 1];
				return null;
			};
			const gone = new AbortController();
			const move = event => {
				if (event.defaultPrevented) return;
				const to = go(event);
				if (!to) return;
				event.preventDefault();
				event.stopPropagation();
				to.focus();
			};
			e.addEventListener("keydown", move, { signal: gone.signal });
			side.append(list, foot);
			const mark = () => {
				buttons.forEach((b, i) => b.setAttribute("aria-selected", String(items[i] === open)));
				const page = Math.floor(items.indexOf(open) / each);
				if (page !== at || !here.length) turn(page);
				else rove(current());
			};
			return { show: side, mark, end: () => gone.abort() };
		};

		const frame = t.node(small ? "" : "fy-sc"),
			names = small ? line() : column();
		frame.append(names.show);
		e.replaceChildren(frame);
		show(items.find(x => x.id === o.value) || items.find(x => !x.disabled) || items[0]);
		return {
			value: id => {
				const item = items.find(x => x.id === id);
				if (item && item !== open) show(item);
				else o.value = open.id;
			},
			end: names.end,
		};
	};
	core.controls.add("sections", { css, draw: { sections } });
})();
