/* The switch "Works in the background" of a plugin that starts with the headset. The service does the work, in fy_early.py.
   Front door: core.homeBackground(ui) gives card(x, again, failed, late) for the plugin's own screen. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit) return;
	const { add, call, node, obj, trustedName } = core.homeKit;
	const T = core.word;

	const style = document.createElement("style");
	style.dataset.fy = "core";
	style.textContent = `
.fyh-goes{display:flex;align-items:center;margin-top:12px;padding:0 6px 0 18px;border-radius:22px;background:#1d1d2b}
.fyh-goes>div{flex:1;min-width:0;padding:8px 0;font-size:19px;line-height:24px}
.fyh-goes b{display:block;font-size:21px;line-height:28px;font-weight:600}
.fyh-goes>.fyh-sw{flex:none;height:64px}
`;
	document.head.append(style);

	core.homeBackground = ui => ({
		/* Nothing for a plugin that only works while it is used. late: why its program does not run now, if it should. */
		card(x, again, failed, late) {
			const works = obj(x.works);
			if (typeof works.on !== "boolean") return null;
			const press = on =>
				ui.wait(call("mod_background", { id: x.id, on }), again, failed, T("bg.not_changed", { name: trustedName(x) }));
			const costs = works.on && works.mb > 0 && T("bg.takes", { mb: Math.round(works.mb) });
			const says = [(works.on && late) || T(!works.on ? "bg.off" : works.wakes ? "bg.wakes" : "bg.on"), !late && costs]
				.filter(Boolean)
				.join(" ");
			const title = Object.assign(document.createElement("b"), { textContent: T("bg.title") });
			return add(
				node("fyh-goes"),
				add(node(""), title, node("fyh-soft", says)),
				ui.toggle(T("bg.title"), works.on, press),
			);
		},
	});
})();
