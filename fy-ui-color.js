/* A colour, chosen from a set or mixed. Its value is written as "#5585ff". Fetched by fy-ui.js when one is first used. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.controls) return;
	const css = `
.fy-co-s{display:inline-block;flex:none;box-sizing:border-box;width:28px;height:28px;margin-right:10px;border:2px solid #fff6;border-radius:9px;vertical-align:middle}
.fy-co{display:flex;flex-wrap:wrap;gap:8px}
.fy-co .fy-c{flex:none;width:64px;height:64px;padding:9px}
.fy-co .fy-co-s{display:block;width:100%;height:100%;margin:0;border-radius:13px}
.fy-co [aria-selected=true] .fy-co-s{border:5px solid #fff}
.fy-ly-foot>.fy-co-f{margin-left:auto;padding:0 14px}
.fy-co-m>.fy-sl{height:64px;margin-bottom:6px}
.fy-co-2>.fy-sl{height:100px;padding-top:6px;align-content:center}
.fy-co-m .fy-v{display:none}`;
	const TILE = 72,
		ACROSS = 6;

	const toHex = (h, s, l) => {
		const part = n => {
			const k = (n + h / 30) % 12,
				a = (s / 100) * Math.min(l / 100, 1 - l / 100);
			return Math.round(255 * (l / 100 - a * Math.max(-1, Math.min(k - 3, 9 - k, 1))));
		};
		return "#" + [0, 8, 4].map(n => part(n).toString(16).padStart(2, "0")).join("");
	};
	const fromHex = hex => {
		const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255),
			high = Math.max(r, g, b),
			low = Math.min(r, g, b),
			gap = high - low,
			l = (high + low) / 2;
		const turn = !gap ? 0 : high === r ? ((g - b) / gap + 6) % 6 : high === g ? (b - r) / gap + 2 : (r - g) / gap + 4;
		const s = gap ? gap / (1 - Math.abs(2 * l - 1)) : 0;
		return [turn * 60, s * 100, l * 100].map(Math.round);
	};
	const HUES = { red: 0, orange: 25, yellow: 48, green: 135, teal: 178, blue: 223, purple: 268, pink: 325 };
	const shade = (before, light) =>
		Object.entries(HUES).map(([name, hue]) => {
			const words = before + name;
			return { id: toHex(hue, 85, light), label: words[0].toUpperCase() + words.slice(1) };
		});
	const SET = [
		...shade("", 58),
		...shade("light ", 78),
		...shade("dark ", 34),
		{ id: "#ffffff", label: core.say("White") },
		{ id: "#b8b8c4", label: core.say("Light grey") },
		{ id: "#6a6a7a", label: core.say("Grey") },
		{ id: "#000000", label: core.say("Black") },
	];

	const color = (e, o, t) => {
		const right = given => {
			const hex = String(given).toLowerCase();
			return (o.alpha ? /^#[0-9a-f]{6}([0-9a-f]{2})?$/ : /^#[0-9a-f]{6}$/).test(hex)
				? hex
				: t.wrong(`"${t.txt(given)}" is not a colour such as "#5585ff".`);
		};
		const own = o.items !== undefined,
			items = own ? t.itemsOf(o.items).map(x => ({ ...x, id: right(x.id) })) : SET;
		o.value = o.value === null || o.value === undefined ? null : right(o.value);
		const swatch = hex => {
			const s = t.node("fy-co-s");
			s.style.background = hex;
			return s;
		};
		const take = (screen, hex) => {
			const changed = hex !== o.value;
			o.value = hex;
			screen.close(true);
			show();
			if (changed) t.invoke(o, "onchange", e, hex);
		};
		/* The small window has room for one word beside the arrows. The whole name is still read out. */
		const foot = (screen, label, short, onclick, primary) => {
			const button = t.ui.button({ label: core.say(label), onclick, primary });
			if (screen.small) button.textContent = core.say(short);
			button.classList.add("fy-co-f");
			return button;
		};
		const mix = screen => {
			/* The fourth is how much of it is there, in the two last digits. */
			const from = o.value || "#5585ff",
				parts = [...fromHex(from), Math.round(parseInt(from.slice(7) || "ff", 16) / 2.55)];
			const mixed = () =>
				toHex(...parts) +
				(o.alpha
					? Math.round(parts[3] * 2.55)
							.toString(16)
							.padStart(2, "0")
					: "");
			const use = foot(screen, "Use this colour", "Use", () => take(screen, mixed()), true),
				seen = swatch(mixed());
			const sliders = [
				["Colour", 359],
				["Strength", 100],
				["Brightness", 100],
				...(o.alpha ? [["Opacity", 100]] : []),
			].map(([label, max], i) =>
				t.ui.slider({
					label: core.say(label),
					max,
					value: parts[i],
					oninput: value => {
						parts[i] = value;
						seen.style.background = mixed();
					},
				}),
			);
			use.prepend(seen);
			screen
				.paged({
					items: sliders,
					size: screen.small ? 106 : 70, // Too narrow for a name beside its slider, so the name stands above it.
					draw: part => {
						const box = t.node(screen.small ? "fy-co-m fy-co-2" : "fy-co-m");
						box.append(...part);
						return { show: box, focus: part[0] };
					},
					beside: () => [use],
				})
				.to(0);
		};
		let mark = () => {};
		const opener = t.part("layer").opener(o, t, screen => {
			const pages = screen.paged({
				items,
				size: TILE,
				across: Math.floor((screen.body.clientWidth + 8) / TILE) || ACROSS,
				draw: part => {
					const box = t.node("fy-co");
					box.setAttribute("role", "listbox");
					box.setAttribute("aria-label", screen.title);
					box.append(
						...part.map(item => {
							const tile = t.ui.button({ label: item.label, onclick: () => take(screen, item.id) });
							tile.setAttribute("role", "option");
							tile.replaceChildren(swatch(item.id));
							return tile;
						}),
					);
					mark = () =>
						[...box.children].forEach((tile, i) => tile.setAttribute("aria-selected", String(part[i].id === o.value)));
					mark();
					return { show: box, focus: box.querySelector("[aria-selected=true]") || box.firstChild };
				},
				beside: () => (own ? [] : [foot(screen, "Mix your own", "Mix", () => mix(screen))]),
			});
			pages.to(items.findIndex(x => x.id === o.value));
		});
		const show = () => {
			const named = items.find(x => x.id === o.value);
			if (o.value) opener.say(named ? named.label : o.value, swatch(o.value));
			else opener.say(core.say(items.length ? "Choose" : "Nothing to choose"));
			opener.button.disabled = !!o.disabled || !items.length;
		};
		show();
		e.replaceChildren(opener.button);
		return {
			value: given => {
				o.value = given === null || given === undefined ? null : right(given);
				show();
				mark();
			},
			disabled: () => {
				if (o.disabled) opener.end();
				show();
			},
			label: show,
			end: opener.end,
		};
	};
	core.controls.add("color", { css, draw: { color } });
})();
