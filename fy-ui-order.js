/* A list that can be put in another order, on a screen of its own. Its rows may have small buttons of the plugin's too.
   Fetched by fy-ui.js when one is first used. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.controls) return;
	const css = `
.fy-od{display:flex;align-items:center;gap:6px;height:64px;margin-bottom:6px;padding-left:16px;border-radius:22px;background:#1d1d2b;font-size:22px;font-weight:600;line-height:1.3}
.fy-od>.fy-od-l{flex:1;min-width:0;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.fy-od .fy-c{flex:none;width:64px;padding:0;background:none}
.fy-od .fy-c[aria-disabled=true]{opacity:.25}
.fy-od svg{width:30px}
.fy-od-u svg{transform:rotate(90deg)}
.fy-od-d svg{transform:rotate(-90deg)}
.fy-od-two{flex-wrap:wrap;align-content:center;justify-content:flex-end;row-gap:0;height:100px}
.fy-od-two>.fy-od-l{flex:1 0 100%;-webkit-line-clamp:1}`;
	const ROW = 70,
		TWO = 106, // In the small layout four buttons leave no room for the name, so it stands above them.
		NAMED = 3,
		MOST = 2; // With the two arrows, more would leave no room for the name.

	const order = (e, o, t) => {
		const buttonsOf = given => {
			if (given === undefined) return [];
			if (!Array.isArray(given)) t.wrong(core.word("uo.needs_a_list"));
			if (given.length > MOST) t.wrong(core.word("uo.too_many", { most: MOST }));
			given.forEach((x, i) => {
				if (!t.txt(x?.label)) t.wrong(core.word("uo.needs_a_label", { n: i + 1 }));
				if (!x.icon) t.wrong(core.word("uo.needs_an_icon", { label: t.txt(x.label) }));
			});
			return given;
		};
		/* A row may have buttons of its own instead. */
		const take = () => {
			const all = buttonsOf(o.buttons);
			return t.itemsOf(o.items).map(x => ({ ...x, buttons: x.buttons ? buttonsOf(x.buttons) : all }));
		};
		let items = take(),
			now = [];
		/* A saved order may be older than the items: what is gone is left out, what is new goes to the end. */
		const sort = () => {
			const first = (Array.isArray(o.value) ? o.value : []).map(id => items.find(x => x.id === id)).filter(Boolean);
			now = [...new Set([...first, ...items])];
			o.value = now.map(x => x.id);
		};
		let redraw = () => {};
		const opener = t.part("layer").opener(o, t, screen => {
			let pages = null;
			const tall = () => screen.small && now.some(x => x.buttons.length);
			const row = item => {
				const at = now.indexOf(item),
					line = t.node(tall() ? "fy-od fy-od-two" : "fy-od");
				const arrow = (words, cls, way) => {
					const button = t.ui.button({
						label: item.label + " " + words,
						disabled: at + way < 0 || at + way >= now.length,
						onclick: () => {
							now.splice(at, 1);
							now.splice(at + way, 0, item);
							o.value = now.map(x => x.id);
							moved = { of: item.id, does: words };
							show();
							turnTo(at + way);
							t.invoke(o, "onchange", e, [...o.value]);
						},
					});
					button.replaceChildren(t.icon("back"));
					button.classList.add(cls);
					return Object.assign(button, { of: item.id, does: words });
				};
				const own = (given, i) => {
					const button = t.ui.button({
						label: item.label + " " + t.txt(given.label),
						disabled: !!given.disabled,
						onclick: () => t.invoke(given, "onclick", e, item.id),
					});
					const drawing = given.icon instanceof Node ? given.icon.cloneNode(true) : t.icon(String(given.icon));
					button.replaceChildren(drawing);
					return Object.assign(button, { of: item.id, does: i });
				};
				/* The arrows stand at the end, so they are in one line with those of rows without such buttons. */
				line.append(t.node("fy-od-l", item.label), ...item.buttons.map(own));
				line.append(arrow("up", "fy-od-u", -1), arrow("down", "fy-od-d", 1));
				return line;
			};
			/* The row and its button that get the focus next, and the first row that is on the screen. */
			let moved = null,
				first = 0;
			const turnTo = index => {
				pages = screen.paged({
					items: now,
					size: tall() ? TWO : ROW,
					draw: part => {
						const list = t.node("");
						list.append(...part.map(row));
						first = Math.max(0, now.indexOf(part[0]));
						const buttons = [...list.querySelectorAll("[role='button']")].filter(x => !x.disabled),
							/* Of its own accord the focus goes to an arrow, never to what may remove something. */
							arrows = buttons.filter(x => typeof x.does === "string"),
							there = moved ? buttons.filter(x => x.of === moved.of) : [],
							same = there.find(x => x.does === moved.does),
							other = arrows.find(x => there.includes(x));
						moved = null;
						return { show: list, focus: same || other || arrows[0] || screen.back };
					},
				});
				pages.to(index);
			};
			/* Another order or other things from the plugin: the person stays at the same one, wherever it is now. If it
			   has gone, they are at the one that took its place. */
			redraw = before => {
				const held = document.activeElement?.closest(".fy-od .fy-c"),
					was = held ? before.findIndex(x => x.id === held.of) : -1,
					is = held ? now.findIndex(x => x.id === held.of) : -1,
					at = Math.min(is < 0 ? was : is, now.length - 1);
				if (at >= 0) moved = { of: now[at].id, does: held.does };
				turnTo(at >= 0 ? at : Math.min(first, Math.max(0, now.length - 1)));
			};
			turnTo(0);
		});
		const show = () => {
			const names = now.slice(0, NAMED).map(x => x.label),
				more = now.length - names.length;
			opener.say(
				now.length ? names.join(", ") + (more ? core.say(` and ${more} more`) : "") : core.say("Nothing here"),
			);
			opener.button.disabled = !!o.disabled || (now.length < 2 && !now.some(x => x.buttons.length));
		};
		sort();
		show();
		e.replaceChildren(opener.button);
		const anew = () => {
			const before = now;
			sort();
			show();
			if (opener.open() && (before.length !== now.length || now.some((item, i) => item !== before[i]))) redraw(before);
		};
		return {
			value: anew,
			items: () => {
				items = take();
				anew();
			},
			disabled: () => {
				if (o.disabled) opener.end();
				show();
			},
			label: show,
			end: opener.end,
		};
	};
	core.controls.add("order", { css, draw: { order } });
})();
