/* "Make your own": the line at the bottom of Framey's window, and the pages behind it, where anybody can try what a
   plugin can do and read the code that does it. One's own plugins are in fy-home-own.js.
   Front door: core.homeLine is the height the line needs; core.homePages.dev(ui) gives open(place) and line(). */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit || !core.guest) return;
	const { PER_PAGE, add, call, failure, list, node, obj, text } = core.homeKit;
	const { guest } = core;
	const T = core.word;
	const CODE_LINES = 18;
	const style = document.createElement("style");
	style.dataset.fy = "core";
	style.textContent = `
.fyh-line-dev{flex:none;height:65px;box-sizing:border-box;margin-top:0;border-top:1px solid #26263a}
.fyh-line-dev .fyh-b{width:100%;height:64px;min-height:64px!important;gap:14px;padding:0 14px;font-size:20px;color:#a9a9bd}
.fyh-line-dev svg{width:24px}
.fyh-line-dev svg:last-child{margin-left:auto}
.fyh-line-dev b{font-weight:600;color:#fff}
.fyh-hi{flex:none;padding:8px 14px 0;color:#a9a9bd}
.fyh-hi.fyh-bad{color:#ff8a8a}
.fyh-live{flex:1;min-height:0;box-sizing:border-box;margin:14px 14px 10px;padding:18px;border:2px solid #26263a;border-radius:22px;overflow:hidden;display:flex;flex-direction:column;gap:16px}
.fyh-live>.fyh-soft{margin:auto;text-align:center;max-width:400px}
.fyh-live>.fyh-why{margin:auto auto 0;text-align:center;overflow-wrap:anywhere}
.fyh-code{flex:1;min-height:0;margin:4px 14px 0;overflow:hidden;font:16px/22px "DejaVu Sans Mono","Noto Sans Mono",monospace;white-space:pre;tab-size:2}
.fyh-code div{min-height:22px}
.fyh-form{flex:none;display:flex;padding:14px 14px 0}
.fyh-path{font:18px/26px "DejaVu Sans Mono","Noto Sans Mono",monospace;overflow-wrap:anywhere}
/* A question about trust gets all the room. */
.fyh:has(.fyh-bare) .fyh-line-dev{display:none}
@media(max-height:606px){.fyh-line-dev{display:none}}`;
	document.head.append(style);
	core.homeLine = 65;

	core.homePages = core.homePages || {};
	core.homePages.dev = ui => {
		const { act, alive, button, foot, loading, pager, remember, row, rows, tab, top } = ui;
		const { icon } = core.tools;
		let cards = [],
			inside = false;
		/* The line is on every screen but these, which use its room. Leaving them ends what was being tried, except when it
		   opened a page of its own: that one leads back here. */
		const show = (nodes, back) => {
			inside = true;
			const at = ui.show(nodes, back);
			inside = false;
			ui.onLeave(() => {
				if (inside) return guest.hide();
				guest.hide();
				setTimeout(() => {
					const full = core.fullPage && core.fullPage();
					if (![core.shell.owner(), full].includes(guest.id())) guest.stop();
				}, 0);
			});
			return at;
		};
		const line = () => {
			if (inside) return null;
			const words = add(
				node("", ""),
				T("hd.addon_dev") + " ",
				Object.assign(document.createElement("b"), { textContent: T("hd.check_here") }),
			);
			return add(
				node("fyh-line-dev"),
				button("", T("hd.addon_dev_check_here"), () => open(), icon("code"), words, icon("next")),
			);
		};
		const own = core.homeOwn && core.homeOwn(ui, { show, back: () => open(), live: message => liveBox(message) });
		/* place: {card} or {own}, the page that was open before the window was loaded again. */
		const open = (place = {}, page = 0) => {
			const at = loading("plugins");
			return Promise.all([call("try_cards"), own ? own.load() : []]).then(([reply, mine]) => {
				if (!alive(at)) return;
				cards = list(reply.cards);
				if (!cards.length && !mine.length)
					return ui.problem(
						T("hd.make_your_own"),
						reply.error ? failure(reply) : T("hd.the_examples_did_not_load"),
						() => tab("plugins"),
						() => open(),
					);
				const known = cards.find(x => x.id === place.card),
					mineNow = mine.find(x => x.id === place.own);
				if (known) return one(known);
				if (mineNow) return own.page(mineNow);
				all(mine, page);
			});
		};
		const all = (mine, page = 0) => {
			guest.stop();
			remember({ tab: "dev" });
			const back = () => tab("plugins");
			const items = [
				...mine.map(x => [{ name: x.name, sub: T("hd.yours_in_the_test_room"), icon: "wrench" }, () => own.page(x)]),
				...cards.map(x => [{ name: text(x.title), sub: text(x.says), icon: text(x.icon) }, () => one(x)]),
				...(own ? [[own.STORE, () => own.guide(() => all(mine, page))]] : []),
			];
			show(
				[
					top(back, T("hd.make_your_own")),
					node(
						"fyh-hi",
						T(!cards.length ? "hd.the_examples_did_not_load" : mine.length ? "hd.welcome_back" : "hd.welcome"),
					),
					rows(
						...items.slice(page * PER_PAGE, page * PER_PAGE + PER_PAGE).map(([item, enter], i) => row(item, i, enter)),
					),
					foot(pager(page, Math.ceil(items.length / PER_PAGE), to => all(mine, to))),
				],
				back,
			);
		};
		const liveBox = message => add(node("fyh-live"), message && node("fyh-soft", message));
		const one = (card, wrong = "") => {
			const place = { card: card.id };
			remember({ tab: "dev", ...place });
			const back = () => open({}, Math.floor(cards.indexOf(card) / PER_PAGE));
			const running = !wrong && guest.is(card.id);
			const says = node("fyh-hi", text(card.says));
			const live = liveBox(running ? "" : wrong || text(card.not_run) || T("hd.press_try_it"));
			const tryIt = act(
				wrong ? T("h.try_again") : T("hd.try_it"),
				() => {
					const at = ui.hold();
					guest.start(card.id, "try_start", card.id).then(reply => {
						if (alive(at)) one(card, reply.error ? failure(reply) : "");
						else if (guest.is(card.id)) guest.stop();
					});
				},
				"fyh-go",
			);
			const code = act(T("hd.show_the_code"), () => source(card, 0));
			const make = own && act(T("hd.make_a_plugin"), () => own.make(card, () => one(card)), "fyh-go");
			show([top(back, text(card.title)), says, live, foot(running ? make : !card.not_run && tryIt, code)], back);
			if (!running) return;
			guest.draw(live, {
				failed: what => one(card, T("hd.it_stopped_why", { why: what.error })),
				noticed: what => Object.assign(says, { textContent: what.error, className: "fyh-hi fyh-bad" }),
				again: () => one(card),
			});
		};
		/* The very files that ran, a screenful at a time. */
		const source = (card, at) => {
			const back = () => one(card);
			const screens = Object.entries(obj(card.code)).flatMap(([name, body]) => {
				const lines = String(body).trimEnd().split("\n"),
					out = [];
				for (let i = 0; i < lines.length; i += CODE_LINES) out.push([name, lines.slice(i, i + CODE_LINES)]);
				return out;
			});
			const [name, lines] = screens[at];
			const box = node("fyh-code");
			lines.forEach(value => box.append(node(/^\s*(\/\/|#)/.test(value) ? "fyh-soft" : "", value)));
			show([top(back, name), box, foot(pager(at, screens.length, to => source(card, to)))], back);
		};
		return { open, line };
	};
})();
