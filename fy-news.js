/* News about updates in the window. It never looks for any: the service does that once a day, if the person said yes.
   Front door: core.homeNews(ui, name, go) asks once, after a plugin was added, whether to look, and then goes on;
   core.newsDot(tile, fresh) puts a dot on Framey's tile above the bar while something is ready. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.homeNews) return;
	const LOOK = { autocheck: true, notify_loader: true, notify_plugins: true };
	core.homeNews = (ui, name, go) => {
		const { node } = core.homeKit;
		const { about, act, alive, failedOn, foot, show, tabsBar, wait } = ui;
		const at = ui.hold();
		const answered = () => {
			core.homeKit.call("update_ask", { answered: true });
			go();
		};
		const question = (message, tone) =>
			show(
				[
					tabsBar("plugins"),
					about(
						{ name: "Look for updates?", icon: "update" },
						0,
						name + " is ready",
						"soft",
						node("fyh-text", "Once a day. It tells you when there is one, and never installs it by itself."),
						node("fyh-text fyh-soft", "You can change this in Settings, under Updates."),
						message && node("fyh-text fyh-" + tone, message),
					),
					foot(
						act(
							"Yes, look",
							() =>
								wait(
									core.homeKit.call("prefs_set", LOOK),
									answered,
									failedOn("Plugins", error => question(error, "bad"), answered),
									"Your choice was not kept",
								),
							"fyh-go",
						),
						act("Not now", answered),
					),
				],
				answered,
			);
		return core.homeKit.call("update_ask").then(reply => {
			if (!alive(at)) return;
			if (reply.ask === true) question();
			else go();
		});
	};

	const style = document.createElement("style");
	style.dataset.fy = "core";
	style.textContent =
		".fy-news-dot{position:absolute;top:3px;right:3px;width:14px;height:14px;box-sizing:border-box;border-radius:50%;background:#ff35c8;border:2px solid #101018}";
	document.head.append(style);
	let ready = 0;
	const paint = tile => {
		const dot = tile.querySelector(".fy-news-dot");
		if (dot) dot.remove();
		tile.setAttribute("aria-label", "Framey" + (ready ? ", " + ready + (ready === 1 ? " update" : " updates") : ""));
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
