/* The messages that Framey shows in its window: its own, and those of plugins through api.notify.
   Front door: core.notes, with notify(plugin or null, id, what, from) -> { id, dismiss }, forget(plugin) for one that
   ends, count(plugin or nothing), and place(id, act), an empty place on a plugin's page for what goes on there just now.
   fy-api.js gives plugins their part of it. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.notes) return;
	const noop = () => {};
	/* A mistake in what somebody wants to hear about a message is noted and stops nothing, also one that comes later. */
	const FAILED = "api.notification_failed";
	const safe = fn => {
		const result = core.tools.safe(fn, FAILED);
		if (typeof result?.then === "function") Promise.resolve(result).catch(() => core.diagnostic(FAILED));
	};
	const cut = (v, n) => String(v == null ? "" : v).slice(0, n);
	const OPEN = new Map([
		["open:modules", "#modules"],
		["open:settings", "#settings"],
	]);
	const ns = { vis: [], q: [], n: 0, host: null };
	const mk = (tag, css, text) => {
		const e = document.createElement(tag);
		e.style.cssText = css;
		if (text) e.textContent = text;
		return e;
	};
	const btn = (label, fn) => {
		const b = mk("button", "", label);
		b.className = "fy-note-b";
		b.type = "button";
		b.tabIndex = 0;
		b.addEventListener("click", fn);
		return b;
	};
	/* The Framey window begins at the top and has room under it, so a message goes there: it covers neither the title
	   nor Close. Newer ones go on top of older ones. The small menu has no such room: one at a time stands over it. */
	const SETTLE = 500;
	const NOTES = "position:fixed;z-index:100000;display:flex;gap:8px;";
	const UNDER =
		"bottom:11px;left:50%;transform:translateX(-50%);width:560px;max-width:calc(100vw - 22px);max-height:calc(100vh - 100px);overflow:hidden;flex-direction:column-reverse";
	const CORNER = "top:11px;left:11px;width:460px;max-width:90vw;flex-direction:column";
	const MENU = "inset:6px;flex-direction:column";
	const LOOK = `.fy-note{background:#101018;color:#fff;border-radius:22px;padding:10px 18px;font:20px/26px ${core.FONT};box-shadow:0 4px 18px rgba(0,0,0,.5)}
.fy-note-from{font-size:16px;line-height:20px;color:#a9a9bd;overflow-wrap:anywhere}
.fy-note-t{display:flex;gap:10px;align-items:center;font-weight:700;font-size:22px}
.fy-note-t>span{word-break:break-word}
.fy-note-t>img{width:48px;height:48px;flex:none;object-fit:contain;border-radius:8px}
.fy-note-m{margin-top:6px;font-size:19px;white-space:pre-wrap;word-break:break-word;color:#d0d0e0}
.fy-note-a{display:flex;flex-wrap:wrap;gap:10px;margin-top:8px}
.fy-note-b{font:inherit;font-weight:700;color:#fff;border:3px solid transparent;border-radius:14px;padding:7px 18px;min-height:48px;background:#2a2a3a}
.fy-note-b:is(:hover,:focus-visible){outline:0;background:linear-gradient(#2a2a3a,#2a2a3a) padding-box,linear-gradient(135deg,#5585ff,#d940b8) border-box}
[data-fy-small] .fy-note{flex:1;min-height:0;box-sizing:border-box;display:flex;flex-direction:column;justify-content:space-between;position:relative;padding:4px 140px 6px 14px}
[data-fy-small] :is(.fy-note-from,.fy-note-t>span:last-child){white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
[data-fy-small] .fy-note-t{font-size:18px;line-height:22px}
[data-fy-small] .fy-note-t>img{width:22px;height:22px;border-radius:4px}
[data-fy-small] .fy-note-m{margin:0;font-size:16px;line-height:20px;white-space:normal;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:1;overflow:hidden}
[data-fy-small] .fy-note-m:has(+.fy-note-a>:only-child){-webkit-line-clamp:3}
[data-fy-small] .fy-note-a{flex-wrap:nowrap;gap:6px;margin:0 -132px 0 -6px}
[data-fy-small] .fy-note-b{min-width:0;padding:4px;font-size:18px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
[data-fy-small] .fy-note-b:last-child{position:absolute;top:6px;right:8px;width:124px}`;
	/* The menu in a window of its own, also just before it is drawn: plugins speak as they start. Inside Steam's page there
	   is room beside it. */
	const small = () =>
		window.FY_RUNTIME?.panel_navigation === "launcher" &&
		core.panelLayout() === "compact" &&
		["", "#launcher"].includes(core.tab());
	const stack = () => {
		if (!ns.host || !ns.host.isConnected) {
			const under = core.singleWindow && core.singleWindow();
			ns.host = mk("div", NOTES + (small() ? MENU : under ? UNDER : CORNER));
			if (small()) ns.host.dataset.fySmall = "";
			ns.host.dataset.fy = "core";
			ns.host.append(mk("style", "", LOOK));
			document.body.append(ns.host);
		}
		return ns.host;
	};
	const room = r =>
		ns.vis.length < (small() ? 1 : 4) &&
		(r.p === null || (ns.vis.filter(x => x.p !== null).length < 3 && ns.vis.filter(x => x.p === r.p).length < 2));
	const pump = () => {
		for (let i = 0; i < ns.q.length;) {
			if (room(ns.q[i])) show(ns.q.splice(i, 1)[0]);
			else i++;
		}
	};
	const close = (r, reason, silent, byHand) => {
		const i = ns.vis.indexOf(r);
		const j = ns.q.indexOf(r);
		if (i < 0 && j < 0) return;
		if (i >= 0) ns.vis.splice(i, 1);
		else ns.q.splice(j, 1);
		clearTimeout(r.t);
		if (r.el) r.el.remove();
		pump();
		if (!ns.vis.length && ns.host) {
			ns.host.remove();
			ns.host = null;
		}
		if (!silent && r.onclose) {
			safe(() => (r.p === null ? r.onclose(reason, byHand === true) : r.onclose(reason)));
		}
	};
	const pick = (r, a, byHand) => {
		/* Framey's own message is about a new Framey, so it leads to the button that updates it. */
		const place = { "open:settings": { tab: "settings", section: "check" }, "open:modules": { tab: "plugins" } }[a.id];
		const home = r.pid === "_core" && place && core.openHome;
		if (home) safe(() => home(place));
		else if (OPEN.has(a.id)) safe(() => framey.open(OPEN.get(a.id)));
		if (r.onaction) {
			safe(() => r.onaction(a.id));
		}
		close(r, "action", false, byHand);
	};
	/* The logo of a Decky plugin's message (decky-toasts.js), which may be ready a moment after the words. A small picture
	   in itself, never an address. */
	const PICTURE = /^data:image\/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$/;
	const addPicture = (r, line) =>
		Promise.resolve(r.picture).then(
			url => {
				if (typeof url !== "string" || url.length > 400000 || !PICTURE.test(url)) return;
				const image = mk("img", "");
				image.alt = "";
				image.src = url;
				line.prepend(image);
				if (!line.isConnected && r.el) r.el.prepend(line);
			},
			() => {},
		);
	const draw = r => {
		const part = (name, text) => Object.assign(mk("div", "", text), { className: name });
		const b = part("fy-note"),
			since = performance.now();
		b.dataset.fy = r.pid;
		b.setAttribute("role", "status");
		if (r.from) b.append(part("fy-note-from", core.say("From your plugin: " + r.from)));
		const h = part("fy-note-t");
		if (r.icon) h.append(mk("span", "", r.icon));
		if (r.title) h.append(mk("span", "", r.title));
		if (h.childNodes.length) b.append(h);
		if (r.picture) addPicture(r, h);
		if (r.body) b.append(part("fy-note-m", r.body));
		const row = part("fy-note-a");
		/* Over the small menu it comes under somebody's finger, and that press was meant for a tile. */
		b.addEventListener(
			"click",
			ev => {
				if (small() && ev.detail > 0 && performance.now() - since < SETTLE) ev.stopPropagation();
			},
			true,
		);
		r.acts.forEach(a =>
			row.append(
				btn(a.label, ev => {
					if (__trusted(ev)) pick(r, a, __trusted(ev, true));
				}),
			),
		);
		row.append(btn(core.word("notify.dismiss"), ev => close(r, "dismiss", false, __trusted(ev, true))));
		b.append(row);
		return b;
	};
	const show = r => {
		r.el = draw(r);
		stack().append(r.el);
		ns.vis.push(r);
		if (r.ms) r.t = setTimeout(() => close(r, "timeout"), r.ms);
	};
	const notify = (p, pid, o, from) => {
		o = o && typeof o === "object" ? o : {};
		const say = words => (pid === "_core" ? core.say(words) : words);
		const title = cut(say(o.title), 80);
		const body = cut(say(o.body), 400);
		if (!title && !body) return { id: 0, dismiss: noop };
		const acts = (Array.isArray(o.actions) ? o.actions.slice(0, 16) : [])
			.map(a => (a && typeof a === "object" ? { id: cut(a.id, 40), label: cut(say(a.label), 40) } : null))
			.filter(a => a && a.id && a.label)
			.slice(0, 3);
		const d = Number(o.duration);
		const r = {
			id: ++ns.n,
			p,
			pid,
			title,
			from: p ? from || pid : "",
			body,
			acts,
			icon: cut(o.icon, 8),
			picture: o.picture,
			ms: o.duration == null || !isFinite(d) || d < 0 ? 4000 : Math.min(d, 60000),
			onaction: typeof o.onaction === "function" ? o.onaction : null,
			onclose: typeof o.onclose === "function" ? o.onclose : null,
		};
		if (room(r)) show(r);
		else {
			ns.q.push(r);
			const mine = ns.q.filter(x => x.p === p);
			/* Fewer are on show over the small menu, so more may wait: none is lost there that the window would keep. */
			const [one, all] = small() ? [4, 11] : [3, 8];
			if (p !== null && mine.length > one) close(mine[0], "dropped");
			else if (ns.q.length > all) close(ns.q.find(x => x.p !== null) || ns.q[0], "dropped");
		}
		return { id: r.id, dismiss: () => close(r, "dismiss") };
	};
	const mine = p => ns.vis.concat(ns.q).filter(r => p === undefined || r.p === p);
	core.notes = Object.freeze({
		notify,
		forget: p => mine(p).forEach(r => close(r, "dispose", true)),
		count: p => mine(p).length,
		/* fy-work.js fills it. That file only comes when something goes on, so the page may be there first. */
		place(id, act) {
			const e = Object.assign(document.createElement("div"), { act });
			e.dataset.loads = id;
			core.work?.fill(e);
			return e;
		},
	});
})();
