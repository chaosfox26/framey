/* A question on top of a plugin's page, answered with yes or no. Fetched by fy-ui.js when one is first asked. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.controls) return;
	const css = `
.fy-ak{overflow:hidden;font-size:22px;line-height:30px;color:#d5d5e2}
.fy-ak>div{white-space:pre-line;overflow-wrap:anywhere}
.fy-ly-foot.fy-ak-f{flex-wrap:wrap;justify-content:flex-end}
.fy-ak-f .fy-b{display:grid;grid-template-columns:minmax(0,1fr);align-content:center;flex:1 1 0;min-width:auto;max-width:100%;padding:0 12px;overflow-wrap:break-word}
.fy-ak-f .fy-ly-i{flex:none;min-width:72px;padding:0}
.fy-ly[data-fy-small] .fy-ak-f>.fy-ly-pages{flex:1 0 100%}
.fy-ly[data-fy-small] .fy-ak-f{row-gap:0}
.fy-ak-f .fy-ak-no{background:#b93449}`;
	const LINE = 30,
		LONGEST = 2000,
		ANSWER = 40;

	/* What stands on a button: the usual word if there is none, and dots for what is too long. */
	const answer = (given, usual, t) => {
		const words = t.txt(given).trim() || usual;
		return words.length > ANSWER ? words.slice(0, ANSWER - 1).trimEnd() + "…" : words;
	};
	/* Resolves to true only for a press on yes. Everything else that ends the question is no. */
	const ask = (o, t) => {
		const title = t.txt(o.title),
			layer = t.part("layer");
		if (!title) t.wrong("title needs the question, in a few words.");
		const { page, from } = layer.here(t, title, "Ask while it is open.");
		return new Promise(resolve => {
			const screen = layer.open(from, title, { role: "alertdialog", page, onclose: resolve }, t);
			const words = t.node("fy-ak"),
				text = t.node(""),
				no = t.ui.button({ label: answer(o.no, core.say("No"), t), onclick: () => screen.leave() }),
				yes = t.ui.button({
					label: answer(o.yes, core.say("Yes"), t),
					primary: !o.danger,
					onclick: () => screen.close(true),
				});
			text.textContent = o.text == null ? "" : String(o.text).slice(0, LONGEST);
			if (o.danger) yes.classList.add("fy-ak-no");
			words.append(text);
			screen.body.append(words);
			screen.foot.classList.add("fy-ak-f");
			screen.foot.append(no, yes);
			/* A text that does not fit is turned in whole lines. */
			let lines = 0,
				count = 1;
			const measure = () => {
				words.style.height = "";
				lines = Math.max(1, Math.floor(screen.body.clientHeight / LINE));
				count = Math.max(1, Math.ceil(text.offsetHeight / LINE / lines));
			};
			const turn = at => {
				const pages = layer.pager(t, at, count, turn),
					had = document.activeElement?.getAttribute("aria-label");
				screen.foot.querySelector(".fy-ly-pages")?.remove();
				if (count > 1) {
					screen.foot.prepend(pages);
					words.style.height = lines * LINE + "px";
					text.style.marginTop = -at * lines * LINE + "px";
				}
				[...pages.querySelectorAll("[tabindex='0']")].find(e => e.getAttribute("aria-label") === had)?.focus();
			};
			measure();
			turn(0);
			/* The arrows need room of their own, so there are fewer lines now. */
			if (count > 1) {
				measure();
				turn(0);
			}
			t.ui.focus(o.danger ? no : yes);
		});
	};
	core.controls.add("ask", { css, ask });
})();
