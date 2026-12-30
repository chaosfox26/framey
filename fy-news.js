/* News about updates in the window. It never looks for any: the service does that once a day, unless it is turned off.
   Front door: core.newsDot(tile, fresh) puts a dot on Framey's tile above the bar while something is ready. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.newsDot) return;
	const T = core.word;
	const style = document.createElement("style");
	style.dataset.fy = "core";
	style.textContent =
		".fy-news-dot{position:absolute;top:3px;right:3px;width:14px;height:14px;box-sizing:border-box;border-radius:50%;background:#ff35c8;border:2px solid #101018}";
	document.head.append(style);
	let ready = 0;
	const paint = tile => {
		const dot = tile.querySelector(".fy-news-dot");
		if (dot) dot.remove();
		tile.setAttribute("aria-label", ready ? T("n.framey_updates", { count: ready }) : "Framey");
		if (!ready) return;
		const mark = framey.el("");
		mark.className = "fy-news-dot";
		mark.setAttribute("aria-hidden", "true");
		tile.append(mark);
	};
	/* "fresh" is the strip being opened. Turning its pages asks nothing. */
	core.newsDot = (tile, fresh) => {
		paint(tile);
		if (!fresh) return;
		core.call("update_news").then(
			reply => {
				ready = reply && reply.n > 0 ? Math.min(99, Math.floor(reply.n)) : 0;
				paint(document.querySelector('[data-fy-launch="#home"]') || tile);
			},
			() => {},
		);
	};
})();
