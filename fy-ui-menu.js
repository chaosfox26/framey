/* A short list of things to do, at the button or row that was pressed. Fetched by fy-ui.js when one is first opened. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.controls) return;
	const css = `
.fy-mn .fy-c{flex-direction:column;align-items:flex-start;justify-content:center;gap:0;height:64px;margin-bottom:6px;padding:0 20px;text-align:left}
.fy-mn .fy-c>div{max-width:100%;overflow-wrap:anywhere;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.fy-mn .fy-c>div:not(:only-child){-webkit-line-clamp:1}
.fy-mn .fy-mn-no>div:first-child{color:#ff9a9a}
.fy-mn .fy-c>svg{position:absolute;right:16px;width:24px;color:#a9a9bd}
.fy-mn [aria-haspopup]{padding-right:52px}`;
	const open = new Set(); // The plugins whose menu is on the screen. One each, so that a second press opens nothing.

	/* Resolves to the id that was pressed, or to null however else the menu ends. A thing with items of its own opens
	   those, and Back leads from them to where they were. */
	const menu = async (o, t, inside = false) => {
		/* Back leads here only while the page is there. Left from an inner menu, nothing was picked. */
		let gone = error => {
			throw error;
		};
		for (;;) {
			const id = await one(o, t, inside).catch(gone),
				inner = id !== null && t.itemsOf(o.items).find(x => x.id === id);
			if (!inner || !inner.items) return id;
			const chosen = await menu({ title: inner.label, items: inner.items }, t, true);
			if (chosen !== null) return chosen;
			gone = () => null;
		}
	};
	const one = async (o, t, inside) => {
		const items = t.itemsOf(o.items),
			layer = t.part("layer"),
			title = t.txt(o.title) || core.say("Choose"),
			{ page, from } = layer.here(t, title, "Open the menu while it is.");
		if (!items.length) t.wrong("items needs at least one thing to choose.");
		if (open.has(t.id)) return t.later(null);
		return new Promise(resolve => {
			let chosen = null;
			const onclose = () => {
				open.delete(t.id);
				resolve(chosen);
			};
			open.add(t.id);
			const screen = layer.open(from, title, { page, onclose, room: items.length * layer.ROW, counts: !inside }, t);
			const row = item => {
				const pick = () => {
					chosen = item.id;
					screen.close(true);
				};
				const button = t.ui.button({ label: item.label, disabled: item.disabled, onclick: pick });
				button.setAttribute("role", "menuitem");
				button.classList.toggle("fy-mn-no", !!item.danger);
				button.replaceChildren(t.node("", item.label), ...(item.sub ? [t.node("fy-sub", item.sub)] : []));
				if (item.items) {
					button.setAttribute("aria-haspopup", "menu");
					button.append(t.icon("next"));
				}
				return button;
			};
			screen
				.paged({
					items,
					size: layer.ROW,
					draw: part => {
						const list = t.node("fy-mn");
						list.setAttribute("role", "menu");
						list.append(...part.map(row));
						return { show: list, focus: [...list.children].find(x => !x.disabled) || screen.back };
					},
				})
				.to(0);
		});
	};
	core.controls.add("menu", { css, menu });
})();
