/* The building blocks of the Framey window: its look, its rows and buttons, and how one screen follows another.
   Front door: core.homeKit.make(box) gives the tools for one opened window. The pages use only these tools. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.homeKit) return;
	const T = core.word;
	const PER_PAGE = 4,
		UNCHANGED = T("h.that_did_not_change");
	const { icon, signs } = core.tools;
	/* How many letters fit depends on the language and the font, so what is on screen is measured. */
	const cutOff = e => e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1;

	/* Taken before any plugin starts, because a script can replace what all texts share. */
	const { apply } = Reflect,
		{ includes } = String.prototype,
		has = (words, word) => apply(includes, words, [word]);

	const obj = value => (value && typeof value === "object" && !Array.isArray(value) ? value : {});
	const list = value => (Array.isArray(value) ? value.filter(x => x && typeof x === "object") : []);
	const text = (value, max = 300) => (typeof value === "string" ? value.trim().slice(0, max) : "");
	const plain = words => (core.plain ? core.plain(words) : words);
	/* Without fy-fit.js the pages still work. They only say that nothing was checked. */
	const fit = (plugin, installed) =>
		core.fit
			? core.fit(plugin, installed)
			: { status: "ask", label: T("h.could_not_check"), short: T("f.not_checked"), lines: [] };
	/* Above an Install that says what it means there is less room, and the card's title already says what the line left out says. */
	const brief = result => {
		const leave = { ask: 2, likely: 0 }[result.status];
		return { ...result, lines: result.lines.filter((_, at) => at !== leave) };
	};
	/* The English word for this one, or nothing when it is English already. Somebody who is lost in a language can read it. */
	const inEnglish = key => {
		const english = core.listIn("en").get(key);
		return english === T(key) ? "" : english;
	};
	const failure = reply =>
		plain(text(reply.error, 600) || text(obj(reply.error).message, 600)) || T("h.that_did_not_work");
	const call = (method, arg) =>
		core.call(method, arg).then(
			reply => (reply && typeof reply === "object" ? reply : {}),
			error => ({ error: text(error && error.message) || T("h.framey_did_not_answer") }),
		);

	const style = document.createElement("style");
	style.dataset.fy = "core";
	const P = '.fy-panel[data-fy-home="true"]';
	style.textContent = `
${P}{background:#101018!important;border-radius:32px!important;box-shadow:0 12px 36px #0006!important;padding:12px!important}
${P}>.fy-panel-header,${P}>[role="tablist"],${P}>.fy-turn{display:none!important}
${P}>[role="tabpanel"]{padding:0!important;overflow:hidden!important;display:flex}
${P}>[role="tabpanel"]>div{flex:1;min-width:0;display:flex;flex-direction:column;font:400 20px/1.3 ${core.FONT};color:#fff}
.fyh svg{display:block;flex:none}
.fyh-b{position:relative;box-sizing:border-box;display:flex;align-items:center;border-radius:22px;border:3px solid transparent;outline:0!important;color:inherit;text-align:left;min-width:64px!important;min-height:64px!important;filter:none!important}
.fyh-b:hover,[data-by="keys"] .fyh-b:focus{background:linear-gradient(#1d1d2b,#1d1d2b) padding-box,linear-gradient(135deg,#5585ff,#d940b8) border-box}
[data-by="keys"] .fyh-b:hover:not(:focus){background:none}
.fyh-b:active{transform:scale(.985)}
.fyh-b[data-busy]{border-color:#7565dd!important;animation:fyh-busy .7s .15s ease-in-out infinite alternate}
.fyh[aria-busy="true"] .fyh-b:not([data-busy],.fyh-way){opacity:.5;transition:opacity .1s .25s}
@keyframes fyh-busy{to{border-color:#d940b8;opacity:.75}}
.fyh-b[aria-disabled="true"]{opacity:.45;cursor:default}
.fyh-b[hidden]{display:flex;visibility:hidden}
.fyh-top{display:flex;align-items:center;flex:none;height:72px;padding-left:14px}
.fyh-logo{width:56px;height:56px;flex:none;margin-right:5px}
.fyh-tab{flex:none;padding:0 13px;font-size:24px;font-weight:600;white-space:nowrap;color:#a9a9bd}
.fyh-tab[aria-selected="true"]{color:#fff}
.fyh-tight>.fyh-logo{display:none}
.fyh-tight>.fyh-tab{padding:0 8px;font-size:19px}
.fyh-tab[aria-selected="true"]::after{content:"";position:absolute;left:13px;right:13px;bottom:6px;height:4px;border-radius:2px;background:linear-gradient(135deg,#5585ff,#d940b8)}
.fyh-named{flex:1;min-width:0}
.fyh-named .fyh-sub{font-size:18px;line-height:22px}
.fyh-icon{width:72px;flex:none;justify-content:center;color:#a9a9bd}
.fyh-icon svg{width:28px}
.fyh-globe{width:auto;min-width:72px;gap:8px;padding:0 10px;font-size:19px}
.fyh-back{margin:0 4px 0 -8px}
.fyh-end{margin-left:auto}
.fyh-title{flex:1;min-width:0;font-size:24px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fyh-rows{flex:none;padding-top:4px}
.fyh-row{display:flex;height:84px;align-items:center}
/* Everything that can be done to a plugin: wide rows, then two buttons on a line. All give way a little when there are many. */
.fyh-options{flex:1;min-height:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));grid-auto-rows:minmax(64px,84px);column-gap:8px}
.fyh-options>.fyh-row{grid-column:1/-1;height:auto}
.fyh-options .fyh-open{height:100%}
.fyh-half{width:auto;height:auto;gap:12px;padding:0 0 0 23px;font-size:20px;line-height:24px;font-weight:600}
.fyh-half:last-child{grid-column:2}
.fyh-half svg{width:28px;color:#a9a9bd}
.fyh-half>div:not(.fyh-track){min-width:0;overflow-wrap:anywhere}
.fyh-half.fyh-sw{width:auto;height:auto;justify-content:space-between;gap:8px;padding-left:14px;font-size:18px;line-height:22px}
.fyh-half>.fyh-track{flex:none}
.fyh-open{flex:1;min-width:0;height:84px;gap:18px;padding:0 11px}
.fyh-tile{flex:none;width:56px;height:56px;border-radius:17px;display:grid;place-items:center;font-size:26px;font-weight:700;color:#fff}
.fyh-tile svg{width:36px}
.fyh-words{flex:1;min-width:0}
.fyh-name,.fyh-sub{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fyh-name{font-size:24px;line-height:31px;font-weight:600}
.fyh-sub,.fyh-soft{color:#a9a9bd}
/* On a page of its own the line may take a second one, so that nothing it says is lost. */
.fyh-head .fyh-sub{white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
/* With a maker there are three lines. A long name or maker takes the line of the description, so that it is whole. */
.fyh-made{max-height:76px;overflow:hidden}
.fyh-made .fyh-name{font-size:23px;line-height:26px;padding-bottom:6px;margin-bottom:-6px;white-space:normal;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow-wrap:anywhere}
.fyh-made :is(.fyh-maker,.fyh-sub){font-size:19px;line-height:24px}
.fyh-made .fyh-sub{white-space:normal;display:-webkit-box;-webkit-line-clamp:1;-webkit-box-orient:vertical}
.fyh-maker{color:#c9c9d8;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.fyh-head .fyh-made{max-height:none}
.fyh-head .fyh-made .fyh-name{font-size:26px;line-height:28px}
.fyh-good{color:#7adf9a}.fyh-bad{color:#ff9a9a}.fyh-ask{color:#ffc56b}
.fyh-off .fyh-name{color:#a9a9bd}
.fyh-tag{flex:none;padding-right:3px}
.fyh-sw{flex:none;width:112px;height:76px;justify-content:center}
.fyh-track{box-sizing:border-box;width:72px;height:40px;border-radius:20px;padding:5px;background:#33334a;display:flex}
.fyh-track i{width:30px;height:30px;border-radius:15px;background:#8f8fa6}
.fyh-sw[aria-checked="true"] .fyh-track{background:#41569c;justify-content:flex-end}
.fyh-sw[aria-checked="true"] .fyh-track i{background:#fff}
.fyh-sw[data-busy] .fyh-track{justify-content:center}
.fyh-foot{margin-top:auto;flex:none;height:68px;display:flex;align-items:center;gap:12px;padding:0 2px 0 14px}
.fyh-act{flex:none;padding:0 23px;font-size:22px;font-weight:600;background:#1d1d2b;white-space:nowrap}
.fyh-foot>.fyh-icon~.fyh-act{padding:0 13px}
.fyh-foot.fyh-tight{gap:8px}
.fyh-foot>.fyh-act.fyh-slim{padding:0 10px}
.fyh-tight>.fyh-act{padding:0 11px;font-size:19px}
/* Still too wide: the letters stay as they are, the room between them goes. */
.fyh-tighter>.fyh-tab,.fyh-tighter>.fyh-act{padding:0 4px}
.fyh-tighter>.fyh-tab[aria-selected="true"]::after{left:4px;right:4px}
.fyh-tighter>.fyh-icon{width:64px}
.fyh-foot.fyh-tighter{gap:4px;padding:0}
/* Three buttons with long words: a label takes a second line before one of them leaves the window. */
.fyh-foot.fyh-tight:not(:has(.fyh-said))>.fyh-act{flex:0 1 auto;min-width:0;white-space:normal;line-height:23px}
[data-by] .fyh-act:hover,[data-by] .fyh-act:focus{background-color:#1d1d2b}
[data-by] .fyh-b.fyh-go{background:#4168d8}
[data-by] .fyh-b.fyh-stop{background:#b93449}
.fyh-go:hover,.fyh-stop:hover,[data-by="keys"] :is(.fyh-go,.fyh-stop):focus{border-color:#fff}
.fyh-said{flex:1;min-width:0;max-height:52px;overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.fyh-pages{margin-left:auto;flex:none;display:flex;align-items:center;color:#a9a9bd;white-space:nowrap}
.fyh-said+.fyh-pages>.fyh-b[hidden]:first-child{display:none}
.fyh-about{flex:1;min-height:0;padding:10px 14px 0;overflow:hidden}
.fyh-head{display:flex;align-items:center;gap:20px}
.fyh-head .fyh-tile{width:76px;height:76px;border-radius:23px;font-size:36px}
.fyh-head .fyh-tile svg{width:48px}
.fyh-head .fyh-name{font-size:28px;line-height:36px}
.fyh-text{margin:14px 0 0;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.fyh-close>.fyh-text{margin-top:10px;font-size:17px;line-height:23px}.fyh-close>.fyh-card{margin-top:10px}
.fyh-closer>.fyh-card{padding:10px 18px;font-size:18px;line-height:24px}.fyh-closer>.fyh-card b{font-size:19px;line-height:26px}
.fyh-closest .fyh-made .fyh-name{display:block;white-space:nowrap}
.fyh-why{-webkit-line-clamp:7}
.fyh-whole{-webkit-line-clamp:6}
.fyh-long{margin:0;font-size:22px;line-height:1.45;white-space:pre-line;overflow-wrap:anywhere}
.fyh-card{margin-top:14px;padding:12px 18px 14px;border-radius:22px;background:#1d1d2b}
.fyh-bare{margin-top:4px;padding:0;background:none}
.fyh-bare .fyh-line{margin-top:0;line-height:26px}
.fyh-card b{display:block;font-size:22px;line-height:30px;font-weight:600}
.fyh-bare b{line-height:26px}
/* Where all of it does not fit, a size smaller. */
.fyh-dense{padding-top:4px;font-size:18px;line-height:24px}
.fyh-dense .fyh-tile{width:48px;height:48px;border-radius:15px;font-size:24px}
.fyh-dense .fyh-name{font-size:22px;line-height:26px}
.fyh-dense :is(.fyh-sub,.fyh-line,b){font-size:18px;line-height:24px}
.fyh-dense>.fyh-text{margin-top:8px}
/* What a person says yes to is never cut off. */
.fyh-about:has(.fyh-bare)>.fyh-text{-webkit-line-clamp:4}
.fyh-line{display:flex;align-items:center;gap:12px;margin-top:4px;line-height:28px}
.fyh-line svg{width:22px}
.fyh-line span{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fyh-bar{height:10px;margin-top:28px;border-radius:5px;background:#33334a;overflow:hidden}
.fyh-bar i{display:block;width:35%;height:100%;border-radius:5px;background:linear-gradient(135deg,#5585ff,#d940b8);animation:fyh-wait 1.4s ease-in-out infinite alternate}
@keyframes fyh-wait{from{transform:translateX(0)}to{transform:translateX(186%)}}
.fyh-bar[data-part] i{animation:none;transition:width .25s}
.fyh-field{flex:1;min-width:0;height:64px;box-sizing:border-box;padding:0 22px;border:3px solid transparent;border-radius:22px;outline:0;background:#1d1d2b;color:#fff;font-family:inherit;font-size:24px;font-weight:600}
.fyh-field:focus{border-color:#5585ff}
.fyh-by-hand>.fyh-text{margin-top:0;font-size:18px;line-height:24px;-webkit-line-clamp:6}
.fyh-by-hand>.fyh-field{display:block;width:100%;height:calc(100% - 70px);margin:8px 0 4px;padding:14px 18px;resize:none;font-size:21px;font-weight:400;line-height:27px}
.fyh-late{animation:fyh-late .1s .25s both}
@keyframes fyh-late{from{opacity:0}}
.fyh-none{padding:36px 14px;font-size:22px;color:#a9a9bd}
@media(prefers-reduced-motion:reduce){.fyh-bar i{animation:none;width:100%}.fyh-b[data-busy]{animation:none}}`;
	document.head.append(style);

	const node = (cls, value) => {
		const e = framey.el("", value);
		e.className = cls;
		return e;
	};
	const add = (parent, ...kids) => {
		parent.append(...kids.filter(Boolean));
		return parent;
	};
	/* Beside a question about trust or rights: the maker's name first, so that no plugin hides behind another one. */
	const trustedName = x => text(core.trustedName(x.id), 160) || text(x.name, 80) || x.id;
	/* Colours step through Framey's ring from top to bottom. Grey means off. */
	const RING = ["#4f79ea", "#7565dd", "#9b52cc", "#bb41b0"];
	const tile = (item, index, grey) => {
		const e = node("fyh-tile");
		e.setAttribute("aria-hidden", "true");
		e.style.background = grey ? "#33334a" : RING[index % 4];
		if (grey) e.style.color = "#a9a9bd";
		if (item.icon) e.append(icon(item.icon, 2.2));
		else e.textContent = signs(text(item.name) || "?")[0].toUpperCase();
		if (!item.icon && item.id && core.pictures)
			core.pictures.dress(e, {
				id: item.id,
				version: item.version,
				icon: item.picture,
				store: item.store,
				off: !!grey,
			});
		return e;
	};

	/* Whose it is. On a card, what must not be lost there stands before it: the line below is the first to go. */
	const madeBy = (item, above) => [above, item.maker && T("h.by", { maker: item.maker })].filter(Boolean).join(" · ");
	/* The lines beside a tile: the name, the maker when it is said, and one more. */
	const words = (item, sub, tone, above) =>
		add(
			node("fyh-words" + (above || item.maker ? " fyh-made" : "")),
			node("fyh-name", item.name),
			(above || item.maker) && node("fyh-maker", madeBy(item, above)),
			sub && node("fyh-sub " + (tone ? "fyh-" + tone : ""), sub),
		);

	/* Results that came when their screen was gone. One that nobody can see now is kept until Framey is on screen, also in
	   the next window. One that is on screen is shown again if the service loads the window again within that time. */
	const LATE = "fyHomeLate",
		DAY = 24 * 3600000,
		SHOWN = 8000,
		born = Math.random();
	const late = () => {
		try {
			return list(JSON.parse(localStorage.getItem(LATE) || "[]")).filter(
				x => text(obj(x).message) && Date.now() - x.at < (x.shown ? SHOWN : DAY),
			);
		} catch (error) {
			return [];
		}
	};
	const keep = items => {
		try {
			if (items.length) localStorage.setItem(LATE, JSON.stringify(items.slice(-3)));
			else localStorage.removeItem(LATE);
			return true;
		} catch (error) {
			core.diagnostic("core.storage_failed");
			return false;
		}
	};
	const say = ({ message, why }, lasting) => {
		/* A long reason, and one that waited, stays until it is dismissed, so it can be read to its end. */
		if (why && framey.notify && (lasting || why.length > 90)) framey.notify({ title: message, body: why, duration: 0 });
		else framey.toast(why ? T("h.because", { message, why }) : message, SHOWN);
		setTimeout(() => keep(late()), SHOWN + 100);
	};
	/* The strip of tiles is no place for news: it would cover the tiles, and nobody would read it there. */
	const onScreen = () => framey.panelOpen !== false && core.tab() !== "#launcher";
	/* For news about something that finished after the person moved on to another screen. */
	const tell = (message, why = "") => {
		/* A window that ends answers its own open requests. Those did not fail. */
		if (core.ended()) return;
		const item = { message, why, at: Date.now(), by: born, shown: onScreen() };
		if (!keep([...late(), item]) || item.shown) say(item);
	};
	/* Also called by the shell each time it shows a full page. */
	const tellLate = () => {
		if (!onScreen()) return;
		const due = late().filter(x => !x.shown || x.by !== born);
		if (!due.length) return;
		keep(late().map(x => ({ ...x, at: x.shown ? x.at : Date.now(), by: born, shown: true })));
		due.forEach(x => say(x, true));
	};
	if (framey.onPanel) framey.onPanel(open => open && tellLate());

	/* line(), if there is one, gives what belongs under every screen. */
	const make = (box, line = () => null) => {
		let turn = 0,
			open = true,
			busy = false,
			goBack = null,
			pressed = null;
		/* The ring follows whatever is used to point: the pointer, or the keys and the stick. fy-move.js says which. */
		box.dataset.by = core.move?.by() || "pointer";
		const setBusy = on => {
			busy = on;
			if (on) box.setAttribute("aria-busy", "true");
			else box.removeAttribute("aria-busy");
			if (on && pressed) pressed.dataset.busy = "true";
		};
		const alive = at => open && box.isConnected && at === turn;
		/* What the screen on show wants stopped when it goes. */
		const endings = [],
			closings = [];
		const left = () => {
			turn++;
			endings.splice(0).forEach(stop => stop());
		};
		/* Each screen gets a turn. A reply for an older screen is dropped. */
		/* In other languages the names of tabs and buttons can be longer. A row that is too wide gets smaller letters. */
		const tighten = () =>
			box.querySelectorAll(".fyh-top,.fyh-foot").forEach(e => {
				/* A text in it gives way before the row itself is too wide. */
				if ([e, ...e.querySelectorAll(".fyh-said")].some(x => x.scrollWidth > x.clientWidth))
					e.classList.add("fyh-tight");
				if (e.scrollWidth > e.clientWidth) e.classList.add("fyh-tighter");
			});
		const show = (nodes, back = null) => {
			left();
			goBack = back;
			pressed = null;
			setBusy(false);
			keepFocus(() => box.replaceChildren(...[...nodes, line()].filter(Boolean)));
			tighten();
			return turn;
		};
		/* Runs change, which draws a part again. The focus goes to the same control, or to the first if that is gone. */
		const keepFocus = change => {
			const had = box.contains(document.activeElement) && document.activeElement;
			change();
			core.kit?.fillLines(box, ".fyh-maker");
			if (!had || box.contains(had)) return;
			const same = name => e => e.getAttribute(name) === had.getAttribute(name);
			/* The line of a plugin also says how it is, so it is known by its plugin. */
			const line = e => had.dataset.of && had.dataset.of === e.dataset.of;
			/* Never to a red button: the key that opened a question with the same word would answer it as well. */
			const again = controls().find(
				e => (line(e) || same("aria-label")(e)) && same("role")(e) && !e.classList.contains("fyh-stop"),
			);
			if (again) again.focus({ preventScroll: true });
			else focusFirst();
		};
		const controls = () =>
			[...box.querySelectorAll('.fyh-b,.fyh-field,.fyh-live :is([tabindex="0"],button,input,select)')].filter(
				x => !x.hidden && x.getAttribute("aria-disabled") !== "true",
			);
		const focusFirst = () => {
			const target =
				box.querySelector(".fyh-rows .fyh-b:not([hidden])") || box.querySelector(".fyh-foot .fyh-b") || controls()[0];
			if (target) target.focus({ preventScroll: true });
		};
		const button = (cls, label, run, ...kids) => {
			/* Read now: a script can change the class of a finished button. */
			const since = performance.now(),
				forPerson = has(cls, "fyh-hand"),
				once = has(cls, "fyh-stop") || has(cls, "fyh-slow");
			const e = framey.button("", "", event => {
				/* Some choices only a person may make: "fyh-hand" takes no press that a script made up, not even before the
				   first real one was seen. Only somebody who turned the check off in loader.json has it otherwise. */
				if (forPerson && !__byPerson(event, framey.toast)) return;
				/* Ways out (Close, Back and the tabs) work even while the service is busy. */
				if ((busy && !e.classList.contains("fyh-way")) || e.hidden || e.getAttribute("aria-disabled") === "true")
					return;
				/* The second half of a double press must not answer the question that the first half opened. */
				if (once && core.kit?.tooSoon(event, since)) return;
				pressed = e;
				run();
			});
			e.removeAttribute("style");
			e.className = "fyh-b " + cls;
			e.setAttribute("aria-label", label);
			return add(e, ...kids);
		};
		const iconButton = (kind, label, run, cls = "") => button("fyh-icon " + cls, label, run, icon(kind));
		const act = (label, run, kind = "") => button("fyh-act " + kind, label, run, node("", label));
		const toggle = (label, on, run, disabled, kind = "") => {
			const track = node("fyh-track");
			track.append(document.createElement("i"));
			/* It shows what is really on. While the service works the knob waits in the middle. */
			const e = button("fyh-sw " + kind, label, () => run(!on), track);
			e.setAttribute("role", "switch");
			e.setAttribute("aria-checked", String(!!on));
			if (disabled) e.setAttribute("aria-disabled", "true");
			return e;
		};
		const closer = () => iconButton("close", T("c.close"), () => core.closePanel(), "fyh-end fyh-way");
		const top = (back, title, extra) =>
			add(
				node("fyh-top"),
				iconButton("back", T("c.back"), back, "fyh-back fyh-way"),
				typeof title === "string" ? node("fyh-title", title) : title,
				extra,
				closer(),
			);
		const foot = (...kids) => add(node("fyh-foot"), ...kids);
		const said = (value, kind = "soft") => {
			if (!value) return null;
			const e = node("fyh-said fyh-" + kind, value);
			e.setAttribute("role", "status");
			return e;
		};
		const row = (item, index, run, extra) => {
			const e = add(
				node("fyh-row" + (item.off ? " fyh-off" : "")),
				button(
					"fyh-open" + (item.byHand ? " fyh-hand" : ""),
					[item.name, madeBy(item, item.above), item.sub, item.tag].filter(Boolean).join(", "),
					run,
					tile(item, index, item.off || item.plain),
					words(item, item.sub, item.tone, item.above),
					item.tag && node("fyh-tag fyh-" + (item.tagTone || "soft"), item.tag),
				),
				extra,
			);
			if (item.id) e.firstChild.dataset.of = item.id;
			/* While the plugin works, fy-work.js says so here. Whatever needs the person comes before that. */
			if (item.id && !item.off && !item.tone) {
				e.dataset.works = item.id;
				core.work?.row(e);
			}
			return e;
		};
		const rows = (...kids) => add(node("fyh-rows"), ...kids);
		const about = (item, index, sub, tone, ...kids) =>
			add(
				node("fyh-about"),
				add(node("fyh-head"), tile(item, index, item.off), words(item, sub, tone || "soft")),
				...kids,
			);
		const card = result => {
			const tone = result.status === "likely" ? "good" : result.status;
			const e = add(node("fyh-card"), Object.assign(document.createElement("b"), { textContent: result.label }));
			e.firstChild.className = "fyh-" + tone;
			result.lines.forEach(([kind, line]) => {
				const mark = node("fyh-" + kind);
				mark.append(icon(kind, 2.8));
				e.append(add(node("fyh-line"), mark, node("", line)));
			});
			return e;
		};
		/* quiet leaves out "1 of 2", to give a message that room. */
		const pager = (at, count, go, quiet) => {
			if (count < 2) return null;
			const before = iconButton("back", T("h.previous_page"), () => go(at - 1)),
				after = iconButton("next", T("h.next_page"), () => go(at + 1));
			before.hidden = at === 0;
			after.hidden = at === count - 1;
			core.move?.pager(before, after, by => busy || go(at + by));
			return add(node("fyh-pages"), before, !quiet && node("", T("h.page_of", { page: at + 1, total: count })), after);
		};
		/* Long text turns pages, because nothing in Framey scrolls. */
		const reader = (title, value, back, more = null, at = 0) => {
			const pieces = [];
			let rest = text(value, 20000);
			/* A page holds ten lines. English fills them with 380 letters, others with fewer. */
			const probe = node("fyh-long"),
				room = add(node("fyh-about"), probe);
			room.style.cssText = "position:absolute;visibility:hidden;box-sizing:border-box;width:" + box.clientWidth + "px";
			box.append(room);
			const tooTall = end => {
				probe.textContent = rest.slice(0, end).trim();
				return probe.offsetHeight > 320;
			};
			const upTo = most => {
				const space = rest.lastIndexOf(" ", most);
				return space < most / 2 ? most : space;
			};
			while (rest) {
				let end = rest.length <= 380 ? rest.length : upTo(380);
				while (end > 40 && tooTall(end)) end = upTo(Math.floor(end * 0.9));
				const lines = rest.slice(0, end).split("\n");
				if (lines.length > 10) end = lines.slice(0, 10).join("\n").length;
				pieces.push(rest.slice(0, end).trim());
				rest = rest.slice(end).trim();
			}
			room.remove();
			const page = pieces[at] || T("h.nothing_to_show");
			show(
				[
					top(back, title),
					add(node("fyh-about"), node("fyh-long", page)),
					foot(
						/* In a narrow window the buttons need the room of "1 of 3". */
						pager(
							at,
							pieces.length,
							to => reader(title, value, back, more, to),
							more && box.clientWidth > 0 && box.clientWidth < 500,
						),
						more && more(),
					),
				],
				back,
			);
		};
		/* Copies a text and says whether that worked. Where it does not, the whole text stands in one field, already
		   selected, and back leads from there. Unless the person has gone on meanwhile. */
		const copy = async (value, back) => {
			const at = turn;
			try {
				await window.navigator.clipboard.writeText(value);
				return true;
			} catch (error) {
				if (alive(at)) byHand(value, back);
				return false;
			}
		};
		const byHand = (value, back) => {
			const field = document.createElement("textarea");
			field.className = "fyh-field";
			field.dataset.fy = "";
			field.readOnly = true;
			field.value = value;
			field.setAttribute("aria-label", T("hv.copy_it_yourself"));
			show(
				[
					top(back, T("hv.copy_it_yourself")),
					add(node("fyh-about fyh-by-hand"), node("fyh-text fyh-soft", T("hv.the_text_is_selected")), field),
				],
				back,
			);
			field.focus({ preventScroll: true });
			field.select();
		};
		const working = (title, item, index, line, back) => {
			const bar = node("fyh-bar"),
				said = node("fyh-text fyh-soft", T("h.you_can_close_framey")),
				under = foot();
			bar.append(document.createElement("i"));
			bar.setAttribute("role", "progressbar");
			bar.setAttribute("aria-label", line);
			const page = about(item, index, line, "soft", bar, said);
			const at = show([top(back, title), page, under], back);
			/* For work that says how far it is: part is 0 to 1, and more is said under the bar. The button is the same one
			   every time, so it keeps the focus; usable says whether it is there now. */
			const progress = (words, part, more, control, usable) => {
				page.querySelector(".fyh-sub").textContent = words;
				bar.dataset.part = "";
				bar.firstChild.style.width = part * 100 + "%";
				bar.setAttribute("aria-valuenow", String(Math.round(part * 100)));
				said.textContent = more;
				if (usable !== under.contains(control)) keepFocus(() => (usable ? under.append(control) : control.remove()));
			};
			return { at, progress };
		};
		/* Holds every control while the service works, then shows a failure where the person is looking. If the person has
		   left that screen, missed says what did not work, and warning(reply) gives any news in a good answer. */
		const wait = (request, done, failed, missed, warning = () => null) => {
			const at = turn;
			setBusy(true);
			return request.then(reply => {
				if (!alive(at)) {
					const news = reply.error ? [missed, failure(reply)] : warning(reply);
					return news && tell(...news);
				}
				setBusy(false);
				if (reply.error) failed(failure(reply));
				else done(reply);
			});
		};
		const reportProblem = (error, code, plugin) => {
			if (typeof core.report !== "function") return framey.open("#settings:support");
			/* A report leaves the headset, so it has the maker's name, never the person's own one. */
			const maker = plugin && text(plugin.maker_name, 120);
			if (maker && plugin.why) error = T("hp.update_failed_for", { name: maker, why: plugin.why });
			const context = { error: text(error, 600), code };
			if (plugin)
				context.plugin = { name: maker || text(plugin.name, 120), version: text(plugin.version, 120), source: "local" };
			return core.report(context);
		};
		const problem = (title, message, back, again, plugin, code = "home_action_failed") => {
			const why = node("fyh-text fyh-why", message),
				report = act(T("h.report"), () => reportProblem(message, code, plugin));
			const at = show(
				[
					top(back, title),
					add(node("fyh-about"), node("fyh-long fyh-bad", T("h.that_did_not_work")), why),
					foot(again && act(T("h.try_again"), again, "fyh-go"), report),
				],
				back,
			);
			const all = () => reader(title, message, () => problem(title, message, back, again, plugin, code));
			if (cutOff(why)) report.before(act(T("h.read_all"), all));
			tighten();
			return at;
		};

		/* A message must be readable to its end. If it is cut off, these controls give it their room, one after the other. */
		const makeRoom = (line, ...others) =>
			others.filter(Boolean).forEach(e => cutOff(line) && keepFocus(() => e.remove()));
		/* On the page of one plugin no text is cut in half. Where they do not all fit, the line about Steam's pages says fewer
		   of them. Then these go, one after another: the lines of its checks when all is well, the box of its checks if
		   nothing is wrong, all but the first thing below its name, all but the first sentence beside the switch for the
		   background, the others as they are given. Its switches and buttons never go. */
		const wholeLines = (x, status, checks, changes, runs, ...others) => {
			const lines = checks && status === "good" && [...checks.querySelectorAll(".fyh-line")],
				sub = box.querySelector(".fyh-head .fyh-sub"),
				why = box.querySelector(".fyh-goes .fyh-soft");
			if (changes) shorter(changes, x);
			makeRoom(
				box.querySelector(".fyh-about"),
				lines && { remove: () => lines.forEach(e => e.remove()) },
				status !== "bad" && checks,
				runs,
				changes,
				sub && { remove: () => (sub.textContent = sub.textContent.split(" · ")[0]) },
				why && { remove: () => (why.textContent = /^.+?[.!。](?=\s|$)|.*/.exec(why.textContent)[0]) },
				...others,
			);
		};

		/* Where the message is cut off beside a button that has a shorter word for itself, the button says that. */
		const shorten = (line, button, label) => {
			if (cutOff(line)) button.classList.add("fyh-slim");
			if (!cutOff(line)) return;
			button.setAttribute("aria-label", label);
			button.lastChild.textContent = label;
		};

		/* A failure is said where the person is looking. One that is cut off there gets a screen of its own. redraw gives a
		   promise if it has to ask the service first. */
		/* The line that shows this failure now, or only its beginning. */
		const failedLine = error =>
			[...box.querySelectorAll(".fyh-said,.fyh-text,.fyh-who")].find(
				e => e.textContent && error.startsWith(e.textContent),
			);
		const failedOn =
			(title, redraw, back, plugin, again = null, code) =>
			error =>
				Promise.resolve(redraw(error)).then(() => {
					const line = failedLine(error);
					if (line && (cutOff(line) || line.textContent !== error)) problem(title, error, back, again, plugin, code);
				});

		/* The arrow keys are fy-move.js's. */
		box.onkeydown = ev => {
			if (core.tools.keyOf(ev) !== "Escape" || !goBack) return;
			ev.preventDefault();
			ev.stopPropagation();
			if (__trusted(ev)) goBack();
		};
		return {
			close() {
				open = false;
				left();
				closings.splice(0).forEach(stop => stop());
			},
			/* Stops every control while a screen is being fetched again. Gives the screen's turn. */
			hold() {
				setBusy(true);
				return turn;
			},
			release: () => setBusy(false),
			busy: () => busy,
			alive,
			now: () => turn,
			onLeave: stop => endings.push(stop),
			onClose: stop => closings.push(stop),
			show,
			keepFocus,
			button,
			iconButton,
			act,
			toggle,
			closer,
			top,
			foot,
			said,
			row,
			rows,
			about,
			card,
			pager,
			reader,
			copy,
			working,
			wait,
			report: reportProblem,
			problem,
			failedOn,
			failedLine,
			makeRoom,
			wholeLines,
			shorten,
			tell,
			onScreen,
		};
	};
	/* Which of Steam's pages a plugin changes, and which it wanted and this Steam does not have; or that something of it did
	 * not end there. The service sends these
	 * names, and an address of Steam's for a page without a name. */
	const PAGES = {
		home: "hp.steam_home",
		library: "hp.steam_library",
		game: "hp.steam_game",
		achievements: "hp.steam_achievements",
		downloads: "hp.steam_downloads",
		properties: "hp.steam_properties",
		controls: "hp.steam_controls",
		search: "hp.steam_search",
		settings: "hp.steam_settings",
		media: "hp.steam_media",
		running: "hp.steam_running",
		overlay: "hp.steam_overlay",
		keyboard: "hp.steam_keyboard",
		menu: "hp.steam_menu",
	};
	/* With at most so many names in each of the two lists, and how many more there are. An address may be cut to `long`. */
	const pagesInWords = (x, most, long = 40) => {
		const say = (key, all) => {
			const named = (Array.isArray(all) ? all : []).map(it =>
					Object.hasOwn(PAGES, it) ? T(PAGES[it]) : short(text(it, 40), long),
				),
				list = named.slice(0, most).join(", "),
				n = named.length - most;
			return named.length ? T(key, { list: n > 0 ? T("hp.and_more", { list, n }) : list }) : "";
		};
		const { changes, lacks, goes_on: goesOn } = obj(x.in_steam);
		if (goesOn === true) return T("hp.goes_on_in_steam"); // It has the room to itself: it is what the person can act on.
		return [say("hp.changes_in_steam", changes), say("hp.not_in_this_steam", lacks)].filter(Boolean).join(" ");
	};
	const MOST_PAGES = 12;
	const short = (it, long) => (it.length > long ? it.slice(0, long - 1) + "…" : it);
	const steamPages = x => {
		const words = pagesInWords(x, MOST_PAGES);
		return words && node("fyh-text fyh-soft", words);
	};
	/* Once it is on the screen: fewer names, until its end is seen too. What this Steam lacks stands there. */
	const shorter = (line, x) => {
		for (let most = MOST_PAGES; most > 1 && cutOff(line);) line.textContent = pagesInWords(x, --most);
		for (const long of [14, 11]) if (cutOff(line)) line.textContent = pagesInWords(x, 1, long);
	};
	core.homeKit = Object.freeze({
		tellLate,
		PER_PAGE,
		UNCHANGED,
		cutOff,
		obj,
		list,
		text,
		plain,
		fit,
		brief,
		inEnglish,
		failure,
		call,
		node,
		add,
		trustedName,
		steamPages,
		make,
	});
})();
