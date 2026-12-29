/* The one plugin that is being tried, on the window's side: a card, or somebody's own plugin in the test room.
   Front door: core.guest = {start, stop, is, draw}. The service's side is fy_guest.py. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || !core.homeKit || core.guest) return;
	const { call, obj, text } = core.homeKit;
	const LATE = 8000;
	/* {id, key, page}: key is what the window calls it, page is what it registered. */
	let now = null,
		arrived = null,
		early = null,
		screen = null;

	const stop = () => {
		screen = arrived = early = null;
		core.guestShown = "";
		if (!now) return;
		const { id } = now;
		now = null;
		core.dispose(id);
		core.post("try_stop");
	};
	/* The page of a plugin comes a moment before the service's answer, or after it. */
	const start = (key, method, arg) => {
		stop();
		const pages = [];
		let look = () => {};
		const mine = page => {
			pages.push(page);
			look();
		};
		arrived = mine;
		return call(method, arg).then(reply => {
			if (reply.error) return reply;
			if (arrived !== mine) {
				/* Nobody waits for it any more. A newer start ends it by itself. */
				if (!arrived) {
					core.dispose(reply.id);
					core.post("try_stop");
				}
				return { ...reply, left: true };
			}
			return new Promise(done => {
				const end = answer => {
					clearTimeout(late);
					now = { id: reply.id, key, page: null };
					arrived = page => {
						if (!now || page.id !== now.id) return;
						now.page = page;
						if (screen) screen.again();
					};
					early = null;
					done(answer);
				};
				const late = setTimeout(
					() => end({ ...reply, error: "It did not start. Its page never called Framey.register." }),
					LATE,
				);
				look = () => {
					const page = pages.find(x => x.id === reply.id && !x.dead);
					if (!page) return;
					end(reply);
					now.page = page;
				};
				/* A mistake that keeps its page from ever arriving. */
				early = news => news.id === reply.id && news.msg && end({ ...reply, ...news, error: text(news.msg) });
				look();
			});
		});
	};
	if (core.onRegister) core.onRegister(page => arrived && arrived(page));

	const LINE = /\bmain\.js:(\d+)/;
	const mistake = error => {
		const found = LINE.exec(String((error && error.stack) || ""));
		return { error: text(String(error)), ...(found && { file: "main.js", line: Number(found[1]) }) };
	};
	core.listen("guest", raw => {
		const news = obj(raw);
		if (early) return early(news);
		if (now && news.id === now.id && news.msg && screen) screen.failed({ ...news, error: text(news.msg) });
	});
	/* A mistake in something it does later, such as a button's onclick. Only a guest's script is called main.js. */
	const heard = (file, error, fallback) => {
		if (!screen || !now) return;
		const found = mistake(error || fallback);
		if (file === "main.js" || found.line) screen.noticed(found);
	};
	const onError = ev => heard(ev.filename, ev.error, ev.message);
	const onReject = ev => heard("", ev.reason, "");
	window.addEventListener("error", onError);
	window.addEventListener("unhandledrejection", onReject);
	core.onEnd(() => {
		window.removeEventListener("error", onError);
		window.removeEventListener("unhandledrejection", onReject);
	});

	/* Draws its page into box. ui.failed(what) when it cannot go on, ui.noticed(what) for a mistake it survives,
	   ui.again() when it was loaded anew. what is {error, file, line}. */
	const draw = (box, ui) => {
		screen = ui;
		const { id, page } = now;
		core.guestShown = id;
		const failed = error => screen === ui && ui.failed(mistake(error));
		try {
			const result = core.tools.as(id, () => page.render(box, core.apiOf(page)));
			if (result && result.catch) result.catch(failed);
		} catch (error) {
			failed(error);
		}
		if (core.shownChanged) core.shownChanged();
	};
	/* The screen goes, the plugin stays: nothing is drawn, and it knows that nobody looks. */
	const hide = () => {
		screen = null;
		core.guestShown = "";
		if (core.shownChanged) core.shownChanged();
	};
	const is = key => !!now && !!now.page && now.key === key;
	const id = () => (now ? now.id : "");
	core.guest = Object.freeze({ start, stop, hide, is, id, draw });
})();
