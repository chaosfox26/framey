/* Remote access in the window: whether computers in the network can sign in to this headset, turning that on, and the
   news when something else did. The service does the work, in fy_remote.py.
   Front door: core.homeRemote(ui) gives row(now, index, back) for Settings; core.remoteNews() says the news, if any. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit) return;
	const { add, call, node } = core.homeKit;
	const T = key => framey.i18n.t("core", "ra." + key);
	const NAMES = { on: "on", now: "on", later: "later", off: "off", turning: "turning" };
	/* The service's answer may be an error, or come from another version of Framey. */
	const kind = now => (Object.hasOwn(NAMES, now.state) ? now.state : "unknown");
	const short = now => T("is_" + (NAMES[kind(now)] || "unknown"));

	/* Whoever turns it off does so in Steam, with this page open behind it. So the page on show looks again when the
	   person comes back to the window. Nothing asks in between. */
	let onReturn = null;
	const returned = () => document.visibilityState !== "hidden" && onReturn && onReturn();
	window.addEventListener("focus", returned);
	document.addEventListener("visibilitychange", returned);

	core.homeRemote = ui => {
		const { about, act, alive, failedOn, foot, loading, row, said, show, top, wait } = ui;
		const item = now => ({ name: T("name"), icon: "terminal", plain: true, off: now.state === "off" });
		const page = (now, back) => {
			const state = kind(now);
			const more = state === "off" && !now.can ? T("no_way") : ["on", "now", "later"].includes(state) && T("how_off");
			const at = show(
				[
					top(back, T("name")),
					about(
						item(now),
						0,
						short(now),
						NAMES[state] === "on" ? "good" : "soft",
						node("fyh-text fyh-whole", T("means_" + state)),
						more && node("fyh-text fyh-whole fyh-soft", more),
					),
					foot(
						state === "off" && now.can && act(T("turn_on"), () => again(reply => ask(reply, back)), "fyh-go"),
						state === "turning" && act(T("look"), () => again(reply => page(reply, back)), "fyh-go"),
					),
				],
				back,
			);
			const again = then => wait(call("remote_state"), then, () => page({}, back), T("name"));
			onReturn = () => {
				if (!alive(at)) return (onReturn = null);
				call("remote_state").then(reply => alive(at) && kind(reply) !== state && page(reply, back));
			};
		};
		/* It may have been turned on since the page was drawn. Then there is nothing to ask. */
		const ask = (now, back) => (kind(now) === "off" ? question(now, back) : page(now, back));
		const question = (now, back, wrong = "") => {
			const leave = () => page(now, back);
			const yes = () =>
				wait(
					call("remote_on", { confirm: true }),
					reply => page(reply, back),
					failedOn(T("name"), error => question(now, back, error), leave),
					T("still_off"),
				);
			show(
				[
					top(leave, T("name")),
					add(node("fyh-about"), node("fyh-long", T("ask")), node("fyh-text fyh-whole", T("ask_means"))),
					foot(act(T("turn_on"), yes, "fyh-go fyh-hand"), act(T("leave_off"), leave), said(wrong, "bad")),
				],
				leave,
			);
		};
		const open = back => {
			const at = loading("settings");
			return call("remote_state").then(now => alive(at) && page(now, back));
		};
		return { row: (now, index, back) => row({ ...item(now), sub: short(now) }, index, () => open(back)) };
	};

	/* Kept by the service until it is said to be read, so closing the window early loses nothing. */
	let saying = false;
	core.remoteNews = () => {
		if (saying) return;
		saying = true;
		call("remote_state").then(now => {
			if (!["other", "steam"].includes(now.news)) return (saying = false);
			framey.notify({
				title: T("news"),
				body: T("news_" + now.news),
				duration: 0,
				onclose: (_why, byHand) => {
					saying = false;
					/* Only a person's press on Dismiss comes with byHand. Otherwise the news comes back at the next opening. */
					if (byHand) call("remote_seen");
				},
			});
		});
	};
})();
