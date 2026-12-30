/* Controls that only show something: progress, spinner and a label with a value. Fetched by fy-ui.js when one is first used.
   All movement is in the style sheet, so nothing runs while the page is not on the screen. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.controls) return;
	const css = `
.fy-pg{padding:14px 20px;border-radius:22px;background:#1d1d2b;font-size:20px;line-height:1.3}
.fy-pg-t{display:flex;justify-content:space-between;gap:14px;font-size:22px;font-weight:600}
.fy-pg-t>:first-child{min-width:0;overflow-wrap:anywhere}
.fy-pg-b{height:12px;margin-top:10px;border-radius:6px;background:#33334a;overflow:hidden}
.fy-pg-b>div{width:100%;height:100%;border-radius:6px;background:linear-gradient(115deg,#5585ff,#ff66c4);transform-origin:left;transition:transform .25s}
.fy-pg-b[data-working]>div{width:35%;transition:none;animation:fy-pg 1.4s ease-in-out infinite alternate}
.fy-pg-n{margin-top:8px;color:#a9a9bd;overflow-wrap:anywhere}
.fy-pg-n:empty{display:none}
@keyframes fy-pg{from{transform:none}to{transform:translateX(186%)}}
.fy-sp{display:flex;align-items:center;gap:14px;min-height:64px;font-size:22px;color:#a9a9bd}
.fy-sp-r{flex:none;width:36px;height:36px;border-radius:50%;background:conic-gradient(#33334a 10%,#5585ff 55%,#ff66c4);-webkit-mask:radial-gradient(closest-side,#0000 calc(100% - 6px),#000 calc(100% - 5px));animation:fy-sp 1s linear infinite}
.fy-sp>:last-child{min-width:0;overflow-wrap:anywhere}
.fy-vl{display:flex;align-items:center;justify-content:space-between;gap:16px;min-height:48px;padding:0 20px;font-size:22px;line-height:1.25}
.fy-vl>div{min-width:0;overflow-wrap:anywhere}
.fy-vl>:last-child{color:#a9a9bd;text-align:right}
@keyframes fy-sp{to{transform:rotate(1turn)}}
@media(prefers-reduced-motion:reduce){.fy-pg-b[data-working]>div{width:100%;animation:none;opacity:.5}.fy-sp-r{animation-duration:6s}}`;

	const progress = (e, o, t) => {
		const box = t.node("fy-pg"),
			top = t.node("fy-pg-t"),
			label = t.node(""),
			share = t.node(""),
			bar = t.node("fy-pg-b"),
			fill = t.node(""),
			note = t.node("fy-pg-n");
		bar.setAttribute("role", "progressbar");
		bar.setAttribute("aria-valuemin", "0");
		bar.setAttribute("aria-valuemax", "100");
		const show = () => {
			label.textContent = t.txt(o.label);
			bar.setAttribute("aria-label", t.txt(o.label) || core.say("Progress"));
			note.textContent = t.txt(o.note);
			const max = t.num(o.max, 100),
				value = max > 0 ? t.num(o.value, null) : null;
			bar.toggleAttribute("data-working", value === null);
			if (value === null) {
				share.textContent = "";
				fill.style.transform = "";
				bar.removeAttribute("aria-valuenow");
				return;
			}
			const part = Math.min(1, Math.max(0, value / max)),
				/* 100% only when it is really done. */
				percent = String(Math.floor(part * 100));
			share.textContent = percent + "%";
			bar.setAttribute("aria-valuenow", percent);
			fill.style.transform = `scaleX(${part})`;
		};
		bar.append(fill);
		top.append(label, share);
		box.append(top, bar, note);
		show();
		e.replaceChildren(box);
		return { label: show, value: show, max: show, note: show };
	};

	const spinner = (e, o, t) => {
		const box = t.node("fy-sp"),
			words = t.node("");
		box.setAttribute("role", "status");
		const show = () => {
			words.textContent = t.txt(o.label);
			if (words.textContent) box.removeAttribute("aria-label");
			else box.setAttribute("aria-label", core.say("Working"));
		};
		box.append(t.node("fy-sp-r"), words);
		show();
		e.replaceChildren(box);
		return { label: show };
	};

	const value = (e, o, t) => {
		const row = t.node("fy-vl"),
			label = t.node(""),
			words = t.node("");
		row.setAttribute("role", "group");
		const show = () => {
			label.textContent = t.txt(o.label);
			words.textContent = t.txt(o.value) || "\u2013";
			row.setAttribute("aria-label", label.textContent + ": " + words.textContent);
		};
		row.append(label, words);
		show();
		e.replaceChildren(row);
		return { label: show, value: show };
	};

	core.controls.add("show", { css, draw: { progress, spinner, value } });
})();
