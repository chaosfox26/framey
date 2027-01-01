/* What a page is laid out with: a row with something at its end, a titled part, a name too long for its place, and the line
   that says what the buttons do. Fetched by fy-ui.js when one is first used. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.controls) return;
	const css = `
.fy-ro{display:flex;flex-wrap:wrap;align-items:center;gap:10px 14px;min-height:64px;color:#fff;font:600 22px/1.25 ${core.FONT}}
.fy-ro>.fy-ro-t{display:flex;align-items:center;justify-content:flex-start;gap:14px;flex:1 1 180px;min-width:0;box-sizing:border-box;text-align:left}
.fy-ro>div.fy-ro-t:not(.fy-c){padding:0 0 0 20px}
.fy-ro-w{flex:1;min-width:0;overflow-wrap:anywhere}
.fy-ro-n{color:#a9a9bd;font-size:19px;font-weight:400}
.fy-ro-n:empty,.fy-ro-e:empty{display:none}
.fy-ro-e{display:flex;flex-wrap:wrap;align-items:center;justify-content:flex-end;gap:10px;margin-left:auto;max-width:100%;color:#a9a9bd;font-weight:400}
.fy-ro-e>:only-child:is(.fy-sw){background:none}
.fy-pt{padding:16px 0 4px}
.fy-pt-t{display:flex;align-items:center;gap:12px;color:#fff;font-size:20px;font-weight:600;line-height:1.3;overflow-wrap:anywhere}
.fy-pt-t>:first-child{min-width:0}
.fy-pt-n{color:#a9a9bd;font-size:19px;line-height:1.35;overflow-wrap:anywhere}
.fy-pt-n:empty{display:none}
.fy-pt-in{margin-top:10px;display:flow-root}
.fy-pt-in>*+*{margin-top:10px}
.fy-pt-b{flex:none;width:22px;height:22px;border-radius:50%;background:conic-gradient(#33334a 10%,#5585ff 55%,#ff66c4);-webkit-mask:radial-gradient(closest-side,#0000 calc(100% - 5px),#000 calc(100% - 4px));animation:fy-pt-b 1s linear infinite}
@keyframes fy-pt-b{to{transform:rotate(1turn)}}
.fy-tk{overflow:hidden;white-space:nowrap;text-overflow:ellipsis;border-radius:8px;outline:0!important}
.fy-tk:focus-visible{box-shadow:0 0 0 3px #7565dd}
.fy-tk[data-long]:is(:hover,:focus),:is(.fy-c,.fy-ro):is(:hover,:focus-within) .fy-tk[data-long]{text-overflow:clip}
.fy-tk[data-long]:is(:hover,:focus)>span,:is(.fy-c,.fy-ro):is(:hover,:focus-within) .fy-tk[data-long]>span{display:inline-block;animation:fy-tk var(--fy-took) .3s linear infinite alternate}
@keyframes fy-tk{0%,12%{transform:none}88%,to{transform:translateX(var(--fy-far))}}
.fy-hn{display:flex;flex-wrap:wrap;align-items:center;gap:6px 18px;min-height:64px;color:#c8c8d8;font:400 20px/1.3 ${core.FONT}}
.fy-hn b{display:inline-block;box-sizing:border-box;min-width:30px;margin-right:9px;padding:0 7px;border:1px solid #6a6a86;border-radius:8px;color:#fff;font-weight:600;text-align:center}
.fy-hn .fy-c{gap:0;padding:0 16px;font:inherit}
@media(prefers-reduced-motion:reduce){.fy-tk{white-space:normal;overflow-wrap:anywhere}.fy-tk[data-long]>span{animation:none!important}.fy-pt-b{animation-duration:6s}}`;

	const row = (e, o, t) => {
		const box = t.node("fy-ro"),
			words = t.node("fy-ro-w"),
			label = t.node(""),
			note = t.node("fy-ro-n"),
			end = t.node("fy-ro-e"),
			pressed = typeof o.onclick === "function";
		const main = pressed ? t.ui.button({ label: o.label, onclick: ev => o.onclick(ev) }) : t.node("fy-ro-t");
		if (pressed) main.className = "fy-c fy-ro-t";
		else box.setAttribute("role", "group");
		const show = () => {
			label.textContent = t.txt(o.label);
			note.textContent = t.txt(o.note);
			/* The name covers what stands in it, so words at the end of a row that is pressed belong to the name. */
			const heard = [label, note, ...(main.contains(end) ? [end] : [])];
			(pressed ? main : box).setAttribute("aria-label", heard.flatMap(x => x.textContent || []).join(", "));
			if (pressed) main.disabled = !!o.disabled;
			else box.style.opacity = o.disabled ? ".45" : "";
			main.replaceChildren(t.sign(o.icon), words, ...(main.contains(end) ? [end] : []));
		};
		/* Words at the end of a row that can be pressed belong to it. A control there is one of its own. */
		const last = () => {
			const given = [o.end ?? []].flat();
			end.replaceChildren(...given.map(x => (x instanceof Node ? x : t.txt(x))));
			(pressed && !given.some(x => x instanceof Node) ? main : box).append(end);
			show();
		};
		words.append(label, note);
		box.append(main);
		last();
		e.replaceChildren(box);
		return { label: show, note: show, icon: show, disabled: show, end: last };
	};

	const part = (e, o, t) => {
		if (typeof o.render !== "function")
			t.wrong('needs render(box), a function, such as render: box => box.append("Words").');
		const box = t.node("fy-pt"),
			top = t.node("fy-pt-t"),
			label = t.node(""),
			busy = t.node("fy-pt-b"),
			note = t.node("fy-pt-n");
		label.setAttribute("role", "heading");
		label.setAttribute("aria-level", "2");
		busy.setAttribute("aria-hidden", "true");
		box.setAttribute("role", "region");
		let inside = null;
		const show = () => {
			label.textContent = t.txt(o.label);
			note.textContent = t.txt(o.note);
			box.setAttribute("aria-label", label.textContent);
			top.hidden = !label.textContent && !o.busy;
			top.replaceChildren(label, ...(o.busy ? [busy] : []));
			if (o.busy) box.setAttribute("aria-busy", "true");
			else box.removeAttribute("aria-busy");
		};
		const draw = () => {
			const had = inside?.contains(document.activeElement);
			const place = next => {
				next.className = "fy-pt-in";
				if (inside) inside.replaceWith(next);
				else box.append(next);
				inside = next;
			};
			t.drawPart({ label: "", render: o.render }, place, { role: "", again: draw });
			if (had) inside.querySelector("[tabindex='0'],input,textarea")?.focus();
		};
		box.append(top, note);
		show();
		e.replaceChildren(box);
		draw();
		return { label: show, note: show, busy: show };
	};

	/* A name that is too long for its place. It moves while somebody points at it or at what it stands on. */
	const SPEED = 60; // Points a second.
	const ticker = (e, o, t) => {
		const box = t.node("fy-tk"),
			words = document.createElement("span");
		const measure = () => {
			const far = words.offsetWidth - box.clientWidth,
				long = box.clientWidth > 0 && far > 0;
			if (long) {
				box.style.setProperty("--fy-far", -far + "px");
				box.style.setProperty("--fy-took", (2 + far / SPEED).toFixed(1) + "s");
			}
			box.toggleAttribute("data-long", long);
			/* On something that can be pressed, the ring is there already. */
			if (long && !box.closest(".fy-c")) box.tabIndex = 0;
			else box.removeAttribute("tabindex");
		};
		const show = () => {
			words.textContent = o.label == null ? "" : String(o.label).slice(0, 2000);
			measure();
		};
		box.append(words);
		e.replaceChildren(box);
		show();
		const watch = window.ResizeObserver && new ResizeObserver(measure);
		watch?.observe(box);
		return { label: show, end: () => watch?.disconnect() };
	};

	/* Steam's own numbers for the buttons that Framey has no use for itself. The others can only be named. */
	const BUTTONS = { x: 3, y: 4, view: 13, menu: 14 },
		NAMED = ["a", "b", "lb", "rb"];
	const hintsOf = new WeakMap(); // The line -> what it listens for.
	const TYPED = "input,textarea,select,[contenteditable]:not([contenteditable='false'])";
	/* A closed window keeps its page, and a press in a game must not reach it. */
	const inSight = line =>
		document.visibilityState !== "hidden" &&
		!line.closest("[inert]") &&
		(!core.shell?.panel.contains(line) || core.shell.isOpen());
	const TWICE = 250;
	let last = {};
	/* One press may come as Steam's event and as a key. It counts once. */
	const heard = (by, fits) => {
		for (const line of document.querySelectorAll(".fy-hn")) {
			const one = inSight(line) && hintsOf.get(line),
				item = one && one.on() && one.items.find(x => typeof x.onpress === "function" && fits(x));
			if (!item) continue;
			const now = performance.now(),
				again = last.item === item && last.by !== by && now - last.at < TWICE;
			last = { item, by, at: now };
			return again || one.press(item);
		}
		return false;
	};
	let listening = false;
	const listen = trusted => {
		if (listening) return;
		listening = true;
		const key = ev => {
			if (ev.defaultPrevented || ev.repeat || ev.ctrlKey || ev.altKey || ev.metaKey || ev.target.closest?.(TYPED))
				return;
			if (!trusted(ev)) return;
			const pressed = core.tools.keyOf(ev).toLowerCase();
			if (heard("key", x => String(x.key || "").toLowerCase() === pressed)) ev.preventDefault();
		};
		/* While somebody types, X and Y belong to Steam's keyboard. */
		const typing = () => document.activeElement?.matches(TYPED);
		const steam = ev =>
			!ev.detail?.is_repeat && !typing() && heard("steam", x => BUTTONS[x.button] === ev.detail?.button);
		document.addEventListener("keydown", key);
		document.addEventListener("vgp_onbuttondown", steam);
		core.onEnd?.(() => {
			document.removeEventListener("keydown", key);
			document.removeEventListener("vgp_onbuttondown", steam);
		});
	};
	const hints = (e, o, t) => {
		const line = t.node("fy-hn"),
			items = t.itemsOf(o.items);
		const known = [...Object.keys(BUTTONS), ...NAMED];
		for (const x of items)
			if (x.button !== undefined && !known.includes(x.button)) t.wrong(`button can be ${known.join(", ")}.`);
		const press = item => {
			t.invoke(item, "onpress", e);
			return true;
		};
		line.setAttribute("role", "group");
		line.setAttribute("aria-label", t.txt(o.label) || core.say("What the buttons do"));
		line.append(
			...items.map(item => {
				const sign = document.createElement("b"),
					can = typeof item.onpress === "function",
					one = can ? t.ui.button({ label: item.label, onclick: () => item.onpress() }) : t.node("");
				sign.textContent = item.button ? item.button.toUpperCase() : t.txt(item.key);
				one.replaceChildren(...(sign.textContent ? [sign] : []), item.label);
				return one;
			}),
		);
		hintsOf.set(line, { items, press, on: () => t.active(e) });
		listen(t.trusted);
		e.replaceChildren(line);
		return {};
	};

	core.controls.add("rows", { css, draw: { row, part, ticker, hints } });
})();
