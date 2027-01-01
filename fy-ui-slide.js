/* What a slider learns beside its rail: names at places, the way back to its usual value, and typing the exact one.
   Fetched by fy-ui.js for a slider with marks, reset or exact. The slider itself works without this file. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.controls) return;
	const css = `
.fy-sl[data-more]{padding-top:6px;padding-bottom:6px}
.fy-sl[data-more]>.fy-v{order:1}
.fy-sl[data-more]>.fy-rs{order:2}
.fy-sl[data-more]>.fy-l~:not(.fy-v,.fy-rs){order:3;flex-basis:100%}
.fy-sl .fy-rw[data-marks]{margin-bottom:22px}
.fy-mk{position:absolute;top:50px;height:34px;transform:translateX(-50%);padding-top:4px;box-sizing:border-box;color:#a9a9bd;font-size:17px;font-weight:400;line-height:26px;white-space:nowrap}
.fy-mk::before{content:"";position:absolute;left:50%;top:-30px;width:3px;height:18px;margin-left:-1.5px;border-radius:2px;background:#6a6a86;pointer-events:none}
.fy-mk:hover{color:#fff}
.fy-mk[data-first]{transform:none;margin-left:-20px}
.fy-mk[data-last]{transform:translateX(-100%);margin-left:20px}
.fy-mk[data-first]::before{left:20px}
.fy-mk[data-last]::before{left:calc(100% - 20px)}
.fy-rw>.fy-th{z-index:1}
.fy-rs svg{display:block;width:26px;height:26px}
.fy-sl .fy-v[data-exact]{padding:0 8px;text-decoration:underline dotted #6a6a86;text-underline-offset:6px}`;

	const dress = (e, o, { rail, value, put, min, max }, t) => {
		e.dataset.more = "";
		const real = (node, run) => {
			node.addEventListener("pointerdown", ev => ev.stopPropagation());
			node.addEventListener("click", ev => {
				ev.stopPropagation();
				if (t.trusted(ev)) run();
			});
			node.setAttribute("aria-hidden", "true"); // The slider says all of it itself, and has a key for each.
		};
		const marks = (Array.isArray(o.marks) ? o.marks : [])
			.map(x =>
				x && typeof x === "object" ? { value: t.num(x.value, NaN), label: t.txt(x.label) } : { value: +x, label: "" },
			)
			.filter(x => x.value >= min && x.value <= max && max > min);
		for (const mark of marks) {
			const one = t.node("fy-mk", mark.label),
				part = ((mark.value - min) / (max - min)) * 100;
			one.style.left = part + "%";
			one.toggleAttribute("data-first", part === 0);
			one.toggleAttribute("data-last", part === 100);
			real(one, () => put(mark.value));
			rail.append(one);
		}
		rail.toggleAttribute(
			"data-marks",
			marks.some(x => x.label),
		);

		const usual = o.reset === undefined ? null : t.num(o.reset, null);
		const back = usual !== null && t.node("fy-st fy-rs");
		if (back) {
			back.dataset.reset = "";
			back.append(t.icon("undo"));
			real(back, () => put(usual));
			value.after(back);
		}
		/* The exact value on a screen of its own, and the way back for whoever has no pointer. */
		const type = () =>
			t.ui
				.screen({
					title: t.txt(o.label) || core.say("Value"),
					render: (box, close) => {
						const field = t.ui.text({ kind: "number", label: core.say("Value"), value: e.value, min, max });
						const row = t.node("fy-g");
						if (usual !== null)
							row.append(t.ui.button({ label: core.say(`Back to ${usual}`), onclick: () => close(usual) }));
						row.append(
							t.ui.button({
								label: core.say("Done"),
								primary: true,
								onclick: () => close(typeof field.value === "number" ? field.value : null),
							}),
						);
						box.append(field, row);
					},
				})
				.then(given => given !== null && put(given), t.failed);
		if (o.exact) {
			value.dataset.exact = "";
			real(value, type);
		}
		e.addEventListener("keydown", ev => {
			const key = core.tools.keyOf(ev);
			if (ev.target !== e || ev.repeat || !t.active(e) || e.disabled || !t.trusted(ev)) return;
			if (key === "Enter" && o.exact) type();
			else if ((key === "Backspace" || key === "Delete") && usual !== null) put(usual);
			else return;
			ev.preventDefault();
		});
		const look = () => {
			const at = marks.find(x => x.value === e.value && x.label);
			if (at && !value.textContent.includes(at.label))
				e.setAttribute("aria-valuetext", value.textContent + ", " + at.label);
			back && back.toggleAttribute("data-end", e.value === usual);
		};
		look();
		/* The slider writes its value there each time it changes, whoever changes it. */
		new MutationObserver(look).observe(value, { childList: true });
	};
	core.controls.add("slide", { css, dress });
})();
