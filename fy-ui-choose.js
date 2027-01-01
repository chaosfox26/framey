/* Controls to choose with: dropdown, check box and tabs. Fetched by fy-ui.js when a plugin or a page first asks for one. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.controls) return;
	const css = `
.fy-ck{gap:14px;background:none}
.fy-ck .fy-l{flex:1}
.fy-ck-m{flex:none;box-sizing:border-box;width:36px;height:36px;border:3px solid #6a6a85;border-radius:11px;color:#0000}
.fy-ck-m svg{display:block;width:30px;height:30px}
[aria-checked=true]>.fy-ck-m{border-color:#0000;background:linear-gradient(115deg,#5585ff,#d940b8);background-origin:border-box;color:#fff}
.fy-tb{display:flex;flex-wrap:wrap;gap:4px;padding:4px;border-radius:26px;background:#1d1d2b}
.fy-tb .fy-c{flex:1 1 auto;min-width:96px;padding:8px 14px;background:#1d1d2b;color:#a9a9bd;font-size:20px}
.fy-tb [aria-selected=true]{background:#33334a;color:#fff}
.fy-tb [aria-selected=true]:is(:hover,:focus-visible){background:linear-gradient(#33334a,#33334a) padding-box,linear-gradient(115deg,#5585ff,#ff66c4) border-box}
.fy-tb-in{padding-top:12px}`;

	/* A thing with items of its own is a group. What is in it stands in the one list, with the group's name under it. */
	const ungrouped = given => {
		if (!Array.isArray(given)) return given;
		const within = group => x =>
			x && typeof x === "object" ? { sub: group.label, ...x } : { id: x, label: x, sub: group.label };
		return given.flatMap(x => (Array.isArray(x?.items) ? x.items.map(within(x)) : [x]));
	};

	const dropdown = (e, o, t) => {
		const items = t.itemsOf(ungrouped(o.items)),
			chosen = () => items.find(x => x.id === o.value);
		if (!chosen()) o.value = null;
		let mark = () => {};
		const opener = t.part("layer").opener(o, t, screen => {
			const pick = id => {
				const changed = id !== o.value;
				o.value = id;
				draw();
				if (changed) t.invoke(o, "onchange", e, id);
			};
			mark = t.part("layer").choices(screen, { items, value: o.value, pick }, t);
		});
		const draw = () => {
			const now = chosen();
			opener.say(
				now ? now.label : items.length ? t.txt(o.placeholder) || core.say("Choose") : core.say("Nothing to choose"),
			);
			opener.button.disabled = !!o.disabled || !items.length;
		};
		opener.button.setAttribute("aria-haspopup", "listbox");
		draw();
		e.replaceChildren(opener.button);
		return {
			value: () => {
				if (!chosen()) o.value = null;
				draw();
				mark(o.value);
			},
			disabled: () => {
				if (o.disabled) opener.end();
				draw();
			},
			label: draw,
			placeholder: draw,
			end: opener.end,
		};
	};

	const check = (e, o, t) => {
		const box = t.ui.button({
			label: o.label,
			onclick: () => {
				o.value = !o.value;
				show();
				t.invoke(o, "onchange", e, o.value);
			},
		});
		const show = () => {
			o.value = !!o.value;
			box.setAttribute("aria-checked", String(o.value));
			box.disabled = !!o.disabled;
		};
		const mark = t.node("fy-ck-m");
		mark.append(t.icon("good", 3.4));
		box.className = "fy-c fy-ck";
		box.setAttribute("role", "checkbox");
		box.replaceChildren(mark, t.node("fy-l", t.txt(o.label)));
		show();
		e.replaceChildren(box);
		return { value: show, disabled: show };
	};

	const tabs = (e, o, t) => {
		const items = t.partsOf(o.items, "tab");
		const row = t.node("fy-tb"),
			usable = items.filter(x => !x.disabled);
		let inside = null,
			open = null;
		row.setAttribute("role", "tablist");
		row.setAttribute("aria-label", t.txt(o.label) || core.say("Tabs"));
		const buttons = items.map(item => {
			const button = t.ui.button({
				label: item.label,
				disabled: item.disabled,
				onclick: () => {
					if (open === item) return;
					show(item);
					t.invoke(o, "onchange", e, item.id);
				},
			});
			button.setAttribute("role", "tab");
			t.dress(button, item);
			button.addEventListener("focus", () => rove(item));
			return button;
		});
		/* One tab is reached with the Tab key; arrows lead to the others. */
		const rove = item => buttons.forEach((b, i) => (b.tabIndex = items[i] === item ? 0 : -1));
		const show = item => {
			open = item;
			o.value = item.id;
			buttons.forEach((b, i) => b.setAttribute("aria-selected", String(items[i] === item)));
			rove(item);
			/* The row stays where it is, or it would lose the focus. */
			inside = t.drawPart(item, box => {
				box.className = "fy-tb-in";
				if (inside) inside.replaceWith(box);
				else e.replaceChildren(row, box);
			});
		};
		const controls = () =>
			[...inside.querySelectorAll("[tabindex='0'],input,textarea,button")].filter(x => !x.disabled);
		const go = event => {
			const at = buttons.indexOf(event.target),
				key = core.tools.keyOf(event);
			if (at < 0) return key === "ArrowUp" && event.target === controls()[0] ? buttons[items.indexOf(open)] : null;
			if (key === "ArrowDown") return controls()[0];
			const way = key === "ArrowRight" ? 1 : key === "ArrowLeft" ? -1 : 0;
			return way ? buttons[items.indexOf(usable[usable.indexOf(items[at]) + way])] : null;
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
		row.append(...buttons);
		show(items.find(x => x.id === o.value) || usable[0] || items[0]);
		return {
			value: id => {
				const item = items.find(x => x.id === id);
				if (item && item !== open) show(item);
				else o.value = open.id;
			},
			end: () => gone.abort(),
		};
	};

	core.controls.add("choose", { css, draw: { dropdown, check, tabs } });
})();
