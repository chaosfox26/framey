/* A list that can be put in another order, on a screen of its own. Fetched by fy-ui.js when one is first used. */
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
.fy-od-d svg{transform:rotate(-90deg)}`;
	const ROW = 70,
		NAMED = 3;

	const order = (e, o, t) => {
		const items = t.itemsOf(o.items);
		let now = [];
		/* A saved order may be older than the items: what is gone is left out, what is new goes to the end. */
		const sort = () => {
			const first = (Array.isArray(o.value) ? o.value : []).map(id => items.find(x => x.id === id)).filter(Boolean);
			now = [...new Set([...first, ...items])];
			o.value = now.map(x => x.id);
		};
		let redraw = () => {};
		const opener = t.part("layer").opener(o, t, screen => {
			let pages = null;
			const row = item => {
				const at = now.indexOf(item),
					line = t.node("fy-od");
				const arrow = (words, cls, way) => {
					const button = t.ui.button({
						label: item.label + " " + words,
						disabled: at + way < 0 || at + way >= now.length,
						onclick: () => {
							now.splice(at, 1);
							now.splice(at + way, 0, item);
							o.value = now.map(x => x.id);
							moved = { item, words };
							show();
							turnTo(at + way);
							t.invoke(o, "onchange", e, [...o.value]);
						},
					});
					button.replaceChildren(t.icon("back"));
					button.classList.add(cls);
					return button;
				};
				line.append(t.node("fy-od-l", item.label), arrow("up", "fy-od-u", -1), arrow("down", "fy-od-d", 1));
				return line;
			};
			let moved = null;
			const turnTo = index => {
				pages = screen.paged({
					items: now,
					size: ROW,
					draw: part => {
						const list = t.node("");
						list.append(...part.map(row));
						const buttons = [...list.querySelectorAll("[role='button']")].filter(x => !x.disabled),
							name = moved ? moved.item.label + " " : "",
							same = buttons.find(x => moved && x.getAttribute("aria-label") === name + moved.words),
							other = buttons.find(x => moved && x.getAttribute("aria-label").startsWith(name));
						moved = null;
						return { show: list, focus: same || other || buttons[0] };
					},
				});
				pages.to(index);
			};
			/* Another order from the plugin: the person stays at the same thing, wherever it is now. */
			redraw = () => {
				const held = document.activeElement?.closest(".fy-od .fy-c")?.getAttribute("aria-label") || "",
					item = now.find(x => held.startsWith(x.label + " "));
				if (item) moved = { item, words: held.slice(item.label.length + 1) };
				turnTo(item ? now.indexOf(item) : 0);
			};
			turnTo(0);
		});
		const show = () => {
			const names = now.slice(0, NAMED).map(x => x.label),
				more = now.length - names.length;
			opener.say(
				now.length ? names.join(", ") + (more ? core.say(` and ${more} more`) : "") : core.say("Nothing here"),
			);
			opener.button.disabled = !!o.disabled || now.length < 2;
		};
		sort();
		show();
		e.replaceChildren(opener.button);
		return {
			value: () => {
				const before = now;
				sort();
				show();
				if (opener.open() && now.some((item, i) => item !== before[i])) redraw();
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
