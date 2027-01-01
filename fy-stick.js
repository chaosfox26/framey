/* What is only needed while somebody uses the stick or the keys, and fetched when they first do: the line that says what
   the buttons do right here, and the ring's way back after a page was drawn anew. What a press means, fy-move.js says. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	const move = core && core.move;
	if (!move || core.stick) return;
	const { el, safe } = core.tools,
		T = core.word;
	const alone = (window.FY_RUNTIME || {}).panel_navigation === "launcher";

	/* The hints. The signs are plain letters in a frame of our own. What a press is called depends on what it came as. */
	const [pageUp, pageDown] = T("sk.page_keys").split(" ");
	/* The numbers are Steam's, for the buttons that a Decky plugin names itself (decky-buttons.js). */
	const SIGNS = {
		keys: {
			press: "Enter",
			back: "Esc",
			page: T("sk.page_keys"),
			3: "X",
			4: "Y",
			5: pageUp,
			6: pageDown,
			13: "V",
			14: "M",
		},
		steam: {
			press: "A",
			back: "B",
			page: "LB RB",
			3: "X",
			4: "Y",
			5: "LB",
			6: "RB",
			7: "LT",
			8: "RT",
			13: T("sk.view"),
			14: T("sk.menu"),
		},
	};
	const LONG = 28; // So many letters of a plugin's words fit beside those of the other buttons.
	const short = text => (text.length > LONG ? text.slice(0, LONG - 1).trimEnd() + "\u2026" : text);
	const style = document.createElement("style");
	style.dataset.fy = "core";
	style.textContent = `
.fy-hints{position:fixed;z-index:99999;box-sizing:border-box;display:flex;align-items:center;justify-content:center;gap:18px;height:32px;padding:0 14px;border-radius:16px;background:#101018;color:#c8c8d8;font:400 18px/32px ${core.FONT};white-space:nowrap;pointer-events:none;user-select:none}
.fy-hints[data-slim]{height:22px;gap:14px;border-radius:11px;font-size:15px;line-height:22px}
.fy-hints b{display:inline-block;box-sizing:border-box;margin-right:7px;padding:0 7px;border:1px solid #6a6a86;border-radius:7px;color:#fff;font-weight:600;line-height:1.3}
`;
	document.head.append(style);
	/* What a Decky plugin's page says of its buttons, right here: {number: words}. */
	let page = null,
		stopPage = () => {};
	const theirWords = e => {
		const now = e.ownerDocument.frameyButtons || null;
		if (now !== page) {
			stopPage();
			page = now;
			stopPage = page // What is drawn inside a frame is not seen from here.
				? page.watch(() => {
						bring();
						look();
					})
				: () => {};
		}
		return page
			? Object.fromEntries(page.named(e, move.via() !== "steam").map(({ number, label }) => [number, short(label)]))
			: {};
	};
	const wordsFor = () => {
		const e = move.active(),
			said = [];
		if (!e || move.lost()) return said;
		const theirs = theirWords(e),
			signs = SIGNS[move.via()] || SIGNS.keys;
		const role = e.getAttribute("role") || "",
			keys = move.via() === "keys", // With Steam's events the browser does nothing in a field.
			tick = e.type === "checkbox" || e.type === "radio",
			on = e.getAttribute("aria-checked") ?? (e.type === "checkbox" ? String(e.checked) : null),
			press = keys && tick ? T("sk.space") : "press"; // Enter does nothing on a plain one.
		if (move.dial(e) && move.keeps(e, "ArrowUp")) {
			if (keys) said.push(["\u2191 \u2193", T("sk.change")], ["Tab", T("sk.next")]);
		} else if (role === "slider" || e.matches("select,[type='range']"))
			keys && said.push(["\u2190 \u2192", T("sk.change")]);
		else if (e.isContentEditable || move.typed(e)) keys && !e.readOnly && said.push(["", T("sk.type")]);
		else if (on !== null && (role === "switch" || role === "checkbox" || e.type === "checkbox"))
			said.push([press, theirs[1] || (on === "true" ? T("sk.turn_off") : T("sk.turn_on"))]);
		else if (theirs[1] !== "") said.push([press, theirs[1] || T("sk.choose")]); // "": the plugin wants no words there.
		for (const [number, text] of Object.entries(theirs)) if (number > 2 && signs[number]) said.push([number, text]);
		if (move.turner(e, 1) || move.turner(e, -1)) said.push(["page", T("sk.page")]);
		/* Out of a question it always leads back. Elsewhere the way back is known by its mark. */
		const back = ".fyh-back.fyh-way,[data-fy-esc='back']",
			leads = core.tab() !== "#home" || move.asks() || move.controls().some(x => x.matches(back));
		said.push(["back", theirs[2] || (leads ? T("c.back") : T("c.close"))]);
		return said;
	};
	let line = null,
		drawn = "";
	const hide = () => {
		line?.remove();
		line = null;
		drawn = "";
	};
	/* Under the window where there is room, otherwise in its empty edge. Nothing moves for it. */
	const put = () => {
		const box = core.shell.panel.getBoundingClientRect(),
			free = innerHeight - box.bottom;
		line.toggleAttribute("data-slim", free < 44);
		/* Too much for one line: the last ones go first. What A and B do stays. */
		while (line.children.length > 2 && line.getBoundingClientRect().width > innerWidth - 4)
			line.children[line.children.length - 2].remove();
		const { width, height } = line.getBoundingClientRect(),
			left = Math.max(2, box.left + (box.width - width) / 2),
			top = free < 44 ? innerHeight - height : box.bottom + 6;
		line.style.left = left + "px";
		line.style.top = top + "px";
		/* Words or a control where the line would be: then there is no line. It takes no press, so it does not hide them. */
		const y = top + height / 2;
		for (let x = left + 4; x < left + width; x += 24) {
			const under = document.elementFromPoint(x, y);
			if (!under || under === document.body || under === document.documentElement) continue;
			if (under.closest("[tabindex='0'],button,input,textarea,select,iframe")) return false;
			if ([...under.childNodes].some(n => n.nodeType === 3 && n.data.trim())) return false;
		}
		return left + width <= innerWidth;
	};
	const draw = () => {
		if (move.by() !== "keys" || !core.shell.isOpen() || core.tab() === "#launcher") return hide();
		const words = wordsFor();
		if (!words.length) return hide();
		const signs = SIGNS[move.via()] || SIGNS.keys,
			now = JSON.stringify([signs, words]);
		if (!line) {
			line = el("");
			line.className = "fy-hints";
			line.dataset.fy = "core";
			line.setAttribute("aria-hidden", "true");
			document.body.append(line);
		}
		if (now !== drawn) {
			drawn = now;
			line.replaceChildren(
				...words.map(([sign, text]) => {
					const one = el("", text);
					if (sign) one.prepend(Object.assign(document.createElement("b"), { textContent: signs[sign] || sign }));
					return one;
				}),
			);
		}
		if (!put()) hide();
	};

	/* Working out the line takes a millisecond, so a page that moves all the time gets a new one five times a second. */
	const OFTEN = 200;
	let waiting = 0,
		asked = 0,
		drew = -OFTEN;
	const look = () => {
		if (waiting || asked) return;
		waiting = setTimeout(
			() => {
				waiting = 0;
				asked = requestAnimationFrame(() => {
					asked = 0;
					drew = performance.now();
					safe(draw, "core.panel_failed");
					seen.takeRecords(); // What the line itself changed.
				});
			},
			drew + OFTEN - performance.now(),
		);
	};
	const rest = () => {
		seen.disconnect();
		document.removeEventListener("change", look, true);
		stopPage();
		stopPage = () => {};
		page = null;
		clearTimeout(waiting);
		cancelAnimationFrame(asked);
		waiting = asked = 0;
		hide();
	};
	/* While the stick is used, a page that was drawn anew gets its ring back. It ends with the first move of the pointer. */
	const bring = () => alone && core.shell.isOpen() && move.bring();
	const seen = new MutationObserver(changes => {
		if (line && changes.every(x => line.contains(x.target))) return;
		bring();
		look();
	});
	const follow = by => {
		if (by !== "keys") rest();
		else {
			document.addEventListener("change", look, true); // A plain check box says it in no other way.
			seen.observe(document.body, {
				childList: true,
				subtree: true,
				attributes: true,
				attributeFilter: ["aria-checked", "aria-disabled", "style"],
			});
			look();
		}
	};

	const stop = move.watch(follow);
	core.onEnd(() => {
		rest();
		style.remove();
		stop();
	});
	core.stick = true;
	follow(move.by());
	if (move.by() === "keys") bring(); // The page may have been drawn anew while this file was on its way.
})();
