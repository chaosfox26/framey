/* Where the ring goes next, for every window, page and question of Framey, by where the controls are on the screen.
   Front door: core.move = {key, next, controls, keeps, pager, by, watch, ...}. A control or a plugin that uses an
   arrow key itself is left alone, whether it says so with preventDefault or not: this file listens last, and when in
   doubt the plugin keeps the key and Framey does nothing. It draws nothing and asks for nothing. It listens only while
   Framey's window is open, so a game keeps every press. The hints are in fy-stick.js, fetched the first time somebody
   needs them. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.move) return;
	const { keyOf, safe } = core.tools;
	/* The one table. Whatever a press comes in as, it goes on as one of these keys, which every control knows. */
	const KEYS = {
		up: "ArrowUp",
		down: "ArrowDown",
		left: "ArrowLeft",
		right: "ArrowRight",
		press: "Enter",
		back: "Escape",
		before: "PageUp",
		after: "PageDown",
	};
	const WAYS = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] },
		TURNS = { PageUp: -1, PageDown: 1 };
	const CONTROL =
		"button,a[href],input,select,textarea,summary,audio[controls],video[controls],[contenteditable]:not([contenteditable='false' i]),[tabindex]";
	const RED = ".fyh-stop,.fyp-stop,.fyp-bad,.fy-ak-no,.fy-mn-no,[data-fy-danger]";
	/* These draw and steer by themselves, so no arrow is taken from them. */
	const APART = "canvas,embed,object,[role='application']";
	/* What an arrow changes the value of, up and down as well as sideways. */
	const DIALS =
		"select,[type='range'],[type='number'],[type='time'],[type='date'],[type='datetime-local'],[type='month'],[type='week'],input[list],:is([role='slider'],[role='spinbutton'],[role='listbox'],[role='combobox']):not([class^='fy-'])";
	const TYPED =
		"textarea,input:not([type='button'],[type='checkbox'],[type='radio'],[type='submit'],[type='reset'],[type='image'],[type='color'],[type='file'])";
	const SHAKE = 24; // So many points a pointer may tremble while its hand uses the stick.
	/* A window of its own holds nothing but Framey. In Steam's page only what is marked as Framey's is touched. */
	const alone = (window.FY_RUNTIME || {}).panel_navigation === "launcher";
	const ours = e => !!e && (alone || e.ownerDocument !== document || !!e.closest?.("[data-fy]"));

	/* Pages of plugins made for Decky are drawn in a frame of the same window. */
	const inside = frame => {
		try {
			return frame.contentDocument;
		} catch {
			return null;
		}
	};
	const place = e => {
		const r = e.getBoundingClientRect(),
			frame = e.ownerDocument !== document && e.ownerDocument.defaultView?.frameElement;
		if (!frame) return r;
		const { left, top } = frame.getBoundingClientRect();
		return { left: r.left + left, right: r.right + left, top: r.top + top, bottom: r.bottom + top };
	};
	const middle = r => [(r.left + r.right) / 2, (r.top + r.bottom) / 2];
	const usable = e =>
		e.tabIndex >= 0 &&
		!e.matches(":disabled") &&
		e.getAttribute("aria-disabled") !== "true" &&
		!e.closest("[inert],[hidden],[aria-hidden='true']") &&
		e.getClientRects().length > 0 &&
		(!e.checkVisibility || e.checkVisibility({ visibilityProperty: true }));
	/* What can be used now: the question on top if there is one, otherwise everything. */
	const top = doc =>
		[...doc.querySelectorAll("[aria-modal='true'],dialog[open]")]
			.filter(e => ours(e) && !e.closest("[inert]") && e.getClientRects().length)
			.pop() || doc;
	const within = root =>
		[...root.querySelectorAll(CONTROL + ",iframe")].flatMap(e => {
			if (!ours(e)) return [];
			if (e.localName !== "iframe") return usable(e) ? [e] : [];
			const doc = e.getClientRects().length && !e.closest("[inert]") && inside(e);
			return doc ? within(top(doc)) : [];
		});
	const active = () => {
		let e = document.activeElement;
		while (e?.localName === "iframe" && inside(e)) e = inside(e).activeElement;
		return e;
	};
	/* A question inside a frame holds the arrows there, as one outside does. */
	const inFront = () => {
		const doc = active()?.ownerDocument,
			own = doc && doc !== document && top(doc);
		return own && own !== doc ? own : top(document);
	};
	const controls = () => within(inFront());
	const lost = () => {
		const e = active();
		return !e || ((e === e.ownerDocument.body || e === e.ownerDocument.documentElement) && !e.isContentEditable);
	};

	/* Whether this stands on a plugin's page. Fan Control is Framey's own, and so are its questions over a page. */
	const theirs = e => {
		if (e.ownerDocument !== document) return true;
		const owner = core.fullPage?.() || core.guestShown || core.shell?.owner();
		return !!owner && owner !== "fan" && !e.closest(".fy-ly,[aria-modal][data-fy='core']");
	};
	/* A plugin's page that draws by itself may be a game, and a game may listen on the whole page without saying so. So
	   while it is in front, no key is taken from it and no ring is put there, as in Framey 1.0. */
	const drawn = (doc = active()?.ownerDocument || document) =>
		theirs(doc.documentElement) && [...top(doc).querySelectorAll(APART)].some(e => e.getClientRects().length);

	/* Whether the plugin had a use for the arrow that is on its way, though it did not say so: 1.0 never asked it to. Its
	   own code read which key it is, or its page changed, or the focus moved. Framey's own controls read with keyOf. */
	const ASKS = ["key", "code", "keyCode", "which"];
	let onWay = null;
	const changes = new MutationObserver(() => onWay && (onWay.used = true));
	const forget = () => {
		changes.disconnect();
		onWay = null;
	};
	const follow = ev => {
		forget();
		const e = ev.target,
			doc = e?.ownerDocument;
		if ((!WAYS[ev.key] && !TURNS[ev.key]) || !doc || !ours(e) || !theirs(e)) return;
		const mine = (onWay = { ev, had: active(), used: false }),
			/* In Steam's page, Steam listens too. */
			part = alone || doc !== document ? doc : core.shell.panel;
		changes.observe(part, { attributes: true, characterData: true, childList: true, subtree: true });
		setTimeout(() => onWay === mine && ((rests ||= mine.used), forget())); // Some page keeps the key for itself, and it never comes back here.
		/* The controls of Decky support read every key, and say so when they use it. */
		if (doc !== document && doc.querySelector("style")?.textContent.includes(".fy-decky-")) return;
		const asked = () => {
			const at = ev.currentTarget;
			/* Framey's own first look at every press is on the window, on the way in. */
			if (at && (at.window !== at || ev.eventPhase !== 1) && (part === doc || (at.nodeType && part.contains(at))))
				mine.used = true;
		};
		for (const what of ASKS) {
			const value = ev[what];
			safe(
				() => Object.defineProperty(ev, what, { configurable: true, get: () => (asked(), value) }),
				"core.callback_failed",
			);
		}
	};
	const usedByPlugin = ev =>
		onWay?.ev === ev && (onWay.used || changes.takeRecords().length > 0 || active() !== onWay.had);

	/* The nearest one that way. One that shares the row or column comes before one that is only close. */
	const nearest = (from, all, [dx, dy]) => {
		const here = place(from),
			[x, y] = middle(here);
		let best = null,
			least = Infinity;
		for (const e of all) {
			if (e === from || e.contains(from)) continue;
			const r = place(e),
				[cx, cy] = middle(r),
				along = dx ? (cx - x) * dx : (cy - y) * dy,
				beside = dx ? r.top < here.bottom && r.bottom > here.top : r.left < here.right && r.right > here.left;
			if (along < 8 || (dx && !beside)) continue;
			const far = along + (beside ? 0 : Math.abs(dx ? cy - y : cx - x) * 2);
			if (far < least) [least, best] = [far, e];
		}
		return best;
	};
	const scrolls = e => {
		if (e.scrollHeight <= e.clientHeight + 1 || !e.clientHeight) return false;
		if (e === e.ownerDocument.documentElement) return e.ownerDocument !== document;
		return /auto|scroll/.test(e.ownerDocument.defaultView.getComputedStyle(e).overflowY);
	};
	/* The part of the page around a control that can scroll, or null. */
	const scroller = e => {
		let at = e.parentElement;
		while (at && !scrolls(at)) at = at.parentElement;
		return at;
	};
	/* Only there to be read, with more text than there is room. */
	const reads = e => e.matches("textarea:read-only") || (!e.matches("input,select,textarea") && scrolls(e));
	const next = (from, key, all = controls()) => {
		/* What scrolls is walked to its end first. Then comes what stands around it. */
		const area = scroller(from) || (from.ownerDocument !== document && from.ownerDocument.documentElement);
		return (
			(area &&
				nearest(
					from,
					all.filter(e => area.contains(e)),
					WAYS[key],
				)) ||
			nearest(from, all, WAYS[key])
		);
	};

	/* What has the focus, but may hold a field that nobody can see from outside, or be one: a web component, or text that
	   can be written in some other way. A web component that shows its inside, and has no focus in there, is a button. */
	const unknown = e => (e.shadowRoot ? !!e.shadowRoot.activeElement : e.localName.includes("-") || !e.matches(CONTROL));
	/* Whether a field still has a use for this arrow. Up and down lead out of what is one line high, so that walking past
	   a slider or a choice never changes it. Not on a plugin's page: there they change the value, as in Framey 1.0. Left
	   and right lead out of a text at its edge. */
	const keeps = (e, key) => {
		const [dx, dy] = WAYS[key] || [0, 0],
			forward = dx + dy > 0;
		if (e.matches(APART) || unknown(e)) return true;
		if (dy && e.matches(DIALS) && !e.readOnly && theirs(e)) return true;
		if (e.matches("select,[role='slider'],[type='range']")) return !!dx;
		if (e.matches("[type='radio']")) {
			const group = [...e.ownerDocument.getElementsByName(e.name)].filter(x => x.form === e.form && usable(x));
			return !!e.name && !!group[group.indexOf(e) + (forward ? 1 : -1)];
		}
		if (e.isContentEditable) {
			const chosen = e.ownerDocument.getSelection();
			if (!chosen.isCollapsed || !e.contains(chosen.anchorNode)) return true;
			const rest = e.ownerDocument.createRange();
			rest.selectNodeContents(e);
			rest[forward ? "setStart" : "setEnd"](chosen.anchorNode, chosen.anchorOffset);
			return rest.toString() !== "";
		}
		if (!e.matches(TYPED)) return false;
		if (e.readOnly || (dy && !e.matches("textarea"))) return false; // Nobody types there, so its cursor would never move.
		if (e.selectionStart === null) return true; // A number does not say where its cursor is.
		return e.selectionStart !== e.selectionEnd || e.selectionStart !== (forward ? e.value.length : 0);
	};

	const name = e => e.getAttribute("aria-label") || e.textContent.trim();
	const role = e => e.getAttribute("role") || e.localName;
	const red = e => e.matches(RED);
	let last = null, // Where the focus was: also when that control is gone.
		pointed = 0; // When the pointer came to something new.
	const note = ev => {
		const e = ev.target;
		coming = null; // Somebody has put the focus somewhere, so no ring is on its way back any more.
		if (!e?.matches || !ours(e) || !e.matches(CONTROL) || e.tabIndex < 0) return;
		last = {
			name: name(e),
			role: role(e),
			at: middle(place(e)),
			on: inFront(),
			part: e.closest("[role='tabpanel']"), // Framey's own header stays what it is, so the ring does not go there.
			when: performance.now(),
		};
		rests = false;
		tell();
	};
	const go = e => {
		e.focus({ preventScroll: true });
		if (scroller(e)) e.scrollIntoView({ block: "nearest", inline: "nearest" });
	};
	const far = ([x, y], e) => {
		const [cx, cy] = middle(place(e));
		return Math.hypot(cx - x, cy - y);
	};
	const closest = (at, all) => all.reduce((best, e) => (!best || far(at, e) < far(at, best) ? e : best), null);
	/* The control where the person was before the page was drawn anew, or what now stands there. Never a red one: the
	   press that opened a question would answer it as well. */
	const again = (all = controls()) => {
		let calm = all.filter(e => !red(e));
		if (!last) return calm[0] || null;
		if (calm.some(e => last.part?.contains(e))) calm = calm.filter(e => last.part.contains(e));
		/* A question came up since. Its yes is often called what the button was that asked. */
		const on = inFront(),
			asked = on !== last.on && on.nodeType === 1 && last.on.isConnected;
		const same = calm.filter(e => name(e) === last.name && (asked || role(e) === last.role)),
			others = calm.filter(e => !same.includes(e));
		return closest(last.at, (asked ? others : same).length ? (asked ? others : same) : calm);
	};
	/* The way back of the ring by itself, after a page was drawn anew under it. */
	const SEEN = 500, // So long a mark must stand somewhere new before a press can be meant for it.
		names = () => controls().map(name);
	let pressed = { when: -SEEN, name: "", at: [0, 0], names: [] }, // When and on what Enter or Space last counted.
		brought = {}, // Where the ring was brought to since.
		coming = null, // Set while it is on its way.
		rests = false; // The plugin used an arrow itself while nothing had the focus, so it gets no ring.
	/* Whether this is the control that was pressed, only drawn anew, such as a plus: the one of its name, in the same
	   place, on a page with the same controls. A list whose next row moved up has several of that name. */
	const samePressed = e => {
		const all = names();
		return (
			name(e) === pressed.name &&
			far(pressed.at, e) < 8 &&
			all.filter(x => x === pressed.name).length === 1 &&
			all.join("\n") === pressed.names.join("\n")
		);
	};
	const arrive = () => {
		coming = null;
		const mine = theirs(root),
			to = awake && lost() && !(rests && mine) && !drawn() && again();
		if (!to) return;
		const now = performance.now(),
			stays = !!last && name(to) === last.name && far(last.at, to) < 8,
			before = brought.press === pressed && brought.name === name(to);
		brought = {
			to,
			press: pressed,
			name: name(to),
			same: samePressed(to),
			/* Since when the person sees it there. Where nothing moved, and not because of a press, that was always so. */
			since: before ? brought.since : stays && now - pressed.when >= SEEN ? -SEEN : now,
		};
		delete to.focus;
		go(to);
		if (!theirs(to)) return;
		/* A plugin that comes later puts its focus where it is already. Nothing else tells that from doing nothing. */
		to.focus = (...how) => {
			delete to.focus;
			brought = {};
			to.focus(...how);
		};
	};
	/* A plugin that puts its focus back by itself goes first. It may do so with the next picture, or right after. */
	const bring = () => {
		if (coming || !lost()) return;
		if (!theirs(root)) return arrive();
		const mine = (coming = {});
		requestAnimationFrame(() => setTimeout(() => coming === mine && arrive()));
	};
	/* Enter and Space count for the control they began on, and for what the person can have seen marked. Where Framey
	   itself brought the ring to something else, the next row of a list or the yes of a question, a press right after the
	   last one was still meant for what is gone. Where the plugin put its focus, every press counts, as in Framey 1.0.
	   What a script makes up is kept apart, so that it cannot say where a person's press began. */
	const began = { true: {}, false: {} };
	const stray = ev => {
		const e = ev.target;
		if ((ev.key !== "Enter" && ev.key !== " ") || !e.matches || !ours(e) || drawn(e.ownerDocument)) return false;
		const known = e.matches(CONTROL) && e.tabIndex >= 0,
			on = inFront(),
			strange = e === brought.to && brought.press === pressed && !brought.same,
			first = began[ev.isTrusted];
		/* Held on, it goes over to another control only where the plugin itself put its focus there. */
		if (ev.repeat)
			return (
				known && e !== first.e && (e === brought.to ? !brought.same : !(first.on === on && first.theirs && theirs(e)))
			);
		const now = performance.now(),
			early = strange && now - brought.since < SEEN && !e.matches(TYPED);
		began[ev.isTrusted] = early ? {} : { e, on, theirs: theirs(e) };
		if (!early) pressed = { when: now, name: known ? name(e) : "", at: middle(place(e)), names: known ? names() : [] };
		return early;
	};

	/* The buttons that turn a page, and what turns it: go(-1) or go(1). It is called without any press, so a script that
	   makes up an arrow key gets a turned page and nothing that looks like a person's press. */
	const pagers = new WeakMap();
	const pager = (before, after, go) => {
		pagers.set(before, { by: -1, go });
		pagers.set(after, { by: 1, go });
	};
	const turner = (from, by, all = controls()) => {
		const there = all.filter(e => pagers.get(e)?.by === by);
		for (let at = from; at && there.length; at = at.parentElement) {
			const mine = there.find(e => at.contains(e));
			if (mine) return mine;
		}
		return there[0] || null;
	};
	let waiting = null;
	const stopWaiting = () => {
		if (!waiting) return;
		waiting.seen.disconnect();
		clearTimeout(waiting.timer);
		waiting = null;
	};
	/* Turns the page and goes to what is new on it: the same height sideways, the first or last one up and down. */
	const turn = (from, by, way) => {
		const all = controls(),
			button = turner(from, by, all);
		if (!button) return false;
		const known = new Set(all.map(name)),
			at = middle(place(from));
		stopWaiting();
		safe(() => pagers.get(button).go(by), "core.panel_failed");
		const land = () => {
			const fresh = controls().filter(e => !red(e) && !pagers.has(e) && !known.has(name(e)));
			if (!fresh.length) return false;
			const [first, end] = [place(fresh[0]), place(fresh[fresh.length - 1])];
			go(closest(!way?.[1] ? at : by > 0 ? [first.left, first.top] : [end.left, end.bottom], fresh));
			return true;
		};
		if (land()) return true;
		/* The next page of a store may have to be asked for first. */
		const seen = new MutationObserver(() => land() && stopWaiting());
		seen.observe(document.body, { childList: true, subtree: true });
		waiting = { seen, timer: setTimeout(stopWaiting, 3000) };
		return true;
	};
	/* A text longer than its place is read to its end on the way to the next control. */
	const scroll = (from, to, [, dy]) => {
		const area = dy && (reads(from) ? from : scroller(from));
		if (
			!area ||
			(to && area.contains(to) && Math.abs(middle(place(to))[1] - middle(place(from))[1]) < area.clientHeight)
		)
			return false;
		const was = area.scrollTop;
		area.scrollTop += dy * area.clientHeight * 0.6;
		return area.scrollTop !== was;
	};

	/* What points now: the pointer, or the keys and the stick. The ring and the hints follow it. */
	const root = document.documentElement;
	let by = "pointer",
		via = "keys", // What the last press came as: "keys" or "steam".
		spot = null,
		asked = null;
	const listeners = new Set();
	/* The hints. Without them the ring still moves. */
	const fetchRest = () => (asked ??= core.call("asset", { name: "stick" }));
	const tell = () => listeners.forEach(fn => safe(() => fn(by), "core.callback_failed"));
	const use = (now, way = via) => {
		spot = null;
		document.querySelectorAll("[data-by]").forEach(e => ours(e) && (e.dataset.by = now));
		const same = by === now && via === way;
		via = way;
		if (same) return;
		by = now;
		if (now === "pointer") stopWaiting(); // Whoever points or taps somewhere has gone on.
		root.dataset.fyBy = now;
		for (const w of windows)
			for (const type of ["pointermove", "pointerdown"])
				if (now === "keys") w.addEventListener(type, pointing, true);
				else w.removeEventListener(type, pointing, true);
		if (now === "keys") fetchRest();
		tell();
	};
	const pointing = ev => {
		if (ev.type === "pointermove" && Number.isFinite(ev.screenX)) {
			spot ??= [ev.screenX - (ev.movementX || 0), ev.screenY - (ev.movementY || 0)]; // Where it rested until now.
			if (Math.hypot(ev.screenX - spot[0], ev.screenY - spot[1]) < SHAKE) return;
		}
		use("pointer");
	};

	/* An arrow or a page key that nobody else had a use for. Says whether it led somewhere. */
	const key = ev => {
		const pushed = keyOf(ev),
			way = WAYS[pushed],
			page = TURNS[pushed];
		if (
			(!way && !page) ||
			ev.defaultPrevented ||
			usedByPlugin(ev) ||
			ev.isComposing ||
			ev.altKey ||
			ev.ctrlKey ||
			ev.metaKey ||
			ev.shiftKey
		)
			return false;
		let from = ev.target;
		if (!from?.matches || !ours(from) || drawn(from.ownerDocument)) return false;
		/* Nobody may wait in a field with a key that Framey passes on for Steam: the browser does nothing with it there. */
		const writes = !passing && !lost() && (from.isContentEditable || from.matches(TYPED) || unknown(from));
		if (writes && keeps(from, pushed)) return false;
		if (coming && lost()) {
			arrive();
			from = active() || from;
		}
		/* Only while the pointer is used: one that trembles beside the stick comes to something new all the time. */
		const fresh = by === "pointer" && pointed > (last?.when ?? 0);
		use("keys", ev.isTrusted ? "keys" : via);
		const all = controls();
		/* Whoever pointed at something goes on from there. */
		const hovered = fresh && all.filter(e => e.matches(":hover")).pop();
		if (hovered && hovered !== from) from = hovered;
		else if (from.matches(CONTROL) && from.tabIndex >= 0) {
			if (keeps(from, pushed) && (!passing || from.matches(APART))) return false;
		} else {
			const first = lost() ? again(all) : all.find(e => from.contains(e) && !red(e)) || again(all);
			if (!first) return false;
			go(first);
			ev.preventDefault();
			return true;
		}
		const to = way && next(from, pushed, all);
		let done = false;
		if (page) done = turn(from, page);
		else if (scroll(from, to, way)) done = true;
		else if (to) {
			go(to);
			done = true;
		}
		/* A held key stops at the edge, so that nobody runs through all the pages. */
		else if (!ev.repeat) done = turn(from, way[0] + way[1], way);
		if (done) ev.preventDefault();
		return done;
	};
	/* One press back always leads one step back, also from a frame, and when the page has lost the focus. For the second,
	   a page and a question hear their keys through onkeydown, so that the person's own press can be handed to them. */
	const back = ev => {
		if (ev.key !== "Escape" || ev.defaultPrevented || ev.isComposing || !__trusted(ev)) return;
		const from = ev.target,
			framed = from?.ownerDocument && from.ownerDocument !== document;
		if (framed ? from.ownerDocument.querySelector("dialog[open]") : !alone || !lost()) return;
		const to = !framed && again();
		if (!framed && !to) return;
		if (framed) {
			ev.preventDefault();
			return core.shell?.back();
		}
		go(to);
		/* The person's own press is handed on, from there outwards, as if it had come in there. */
		for (let at = to; at && at !== document.body && !ev.defaultPrevented; at = at.parentElement)
			safe(() => at.onkeydown?.(ev), "core.callback_failed");
		if (ev.defaultPrevented) return;
		ev.preventDefault();
		core.shell?.back();
	};
	const heard = ev => {
		if (usedByPlugin(ev)) rests = true;
		else key(ev);
		forget();
		back(ev);
	};
	/* Joined anew at the start of every key press, so that it is always the last one asked. */
	const renew = ev => {
		const w = ev.currentTarget;
		stopWaiting();
		if (stray(ev)) {
			ev.preventDefault();
			return ev.stopImmediatePropagation();
		}
		w.removeEventListener("keydown", heard);
		w.addEventListener("keydown", heard);
		follow(ev);
	};
	const over = () => (pointed = performance.now());

	/* Steam's own events go on as keys. Any script can send them, so they can do no more than a script's key. */
	let passing = false;
	const press = (meaning, repeat) => {
		const key = KEYS[meaning];
		use("keys", "steam");
		if (lost()) {
			const to = again();
			if (!to) return;
			go(to);
			if (key !== "Escape") return;
		}
		const e = active();
		passing = true;
		const went = !e.dispatchEvent(
			new KeyboardEvent("keydown", { key, repeat, bubbles: true, cancelable: true, composed: true }),
		);
		passing = false;
		/* What the browser does by itself for a real Enter, it does not do for this one. */
		if (key === "Enter" && !went && !repeat && e.matches("button,a[href],input,summary"))
			e.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
	};

	const windows = new Set();
	const watch = w => {
		windows.add(w);
		w.addEventListener("keydown", plain, true);
		w.addEventListener("keydown", renew, true);
		w.addEventListener("focusin", note, true);
		w.addEventListener("pointerover", over, { capture: true, passive: true });
	};
	const leave = w => {
		w.removeEventListener("keydown", plain, true);
		w.removeEventListener("keydown", renew, true);
		w.removeEventListener("keydown", heard);
		w.removeEventListener("focusin", note, true);
		w.removeEventListener("pointerover", over, true);
		["pointermove", "pointerdown"].forEach(type => w.removeEventListener(type, pointing, true));
	};
	/* A frame loses its listeners when its page is written, and says "load" each time. */
	const framed = ev => {
		const frame = ev.target;
		if (frame?.localName !== "iframe" || !ours(frame) || !inside(frame)) return;
		windows.forEach(w => w !== window && !w.frameElement?.isConnected && windows.delete(w));
		watch(frame.contentWindow);
	};

	/* Steam's own button events, where the window gets them. Their numbers are Steam's. They come as a script's. */
	const STEAM = {
		1: "press",
		2: "back",
		5: "before",
		6: "after",
		9: "up",
		10: "down",
		11: "left",
		12: "right",
	};
	/* One press may come both as Steam's event and as a key. It must count once, and the key is the better one: the browser
	   says that it is a person's. So until it is known that Steam's events come by themselves, a press or a step back
	   waits a moment for its key; a direction does not, because there the two do the same. */
	const TOGETHER = 120;
	let single = null, // Whether Steam's events come without keys. Nobody knows at first.
		sent = null, // The last of Steam's that was used,
		typed = null, // the last key,
		waits = null; // and what of Steam's still waits for its key.
	const pair = (one, meaning) => one?.meaning === meaning && performance.now() - one.when < TOGETHER;
	const act = () => {
		const { meaning, repeat, timer } = waits;
		clearTimeout(timer);
		waits = null;
		sent = { meaning, when: performance.now() };
		press(meaning, repeat);
	};
	/* The other buttons are for a page of a Decky plugin, whose door knows what is marked there (decky-buttons.js). */
	const others = (number, repeat) => {
		const frame = by === "pointer" && [...document.querySelectorAll("iframe:hover")].pop(),
			page = (frame && inside(frame)) || active()?.ownerDocument;
		return !!page?.frameyButtons?.press(number, repeat);
	};
	const steam = ev => {
		const number = ev.detail?.button,
			meaning = STEAM[number],
			repeat = !!ev.detail?.is_repeat;
		if (!number || ev.defaultPrevented || !ours(ev.target)) return;
		if (!meaning) {
			if (others(number, repeat)) ev.preventDefault();
			return;
		}
		if (meaning !== "back" && drawn()) return;
		ev.preventDefault();
		if (pair(typed, meaning)) {
			typed = null;
			single = false;
			return;
		}
		if (repeat && single === false) return; // The key repeats itself.
		if (waits) act();
		if (single === null && sent) single = true;
		waits = { meaning, repeat, timer: 0 };
		if (single || (single === null && meaning !== "press" && meaning !== "back")) return act();
		waits.timer = setTimeout(() => {
			single ??= true;
			act();
		}, TOGETHER);
	};
	const plain = ev => {
		const meaning = ev.isTrusted && Object.keys(KEYS).find(x => KEYS[x] === ev.key);
		if (!meaning || ev.repeat) return;
		if (waits?.meaning === meaning) {
			clearTimeout(waits.timer);
			waits = null;
			single = false;
		} else if (pair(sent, meaning)) {
			sent = null;
			single = false;
			ev.preventDefault();
			ev.stopImmediatePropagation();
		} else typed = { meaning, when: performance.now() };
	};

	let awake = false;
	const wake = open => {
		if (open === awake) return;
		awake = open;
		const change = open ? "addEventListener" : "removeEventListener";
		root[change]("load", framed, true); // A frame says it to the page, never to the window.
		window[change]("vgp_onbuttondown", steam);
		if (open) {
			watch(window);
			document.querySelectorAll("iframe").forEach(target => framed({ target }));
			tell();
			return;
		}
		use("pointer");
		stopWaiting();
		forget();
		coming = null;
		clearTimeout(waits?.timer);
		waits = null;
		windows.forEach(leave);
		windows.clear();
	};
	/* A plugin's page on the whole screen takes the window's place, and is used the same way. */
	const opened = () => wake(!!framey.panelOpen || !!core.fullPage?.());

	const style = document.createElement("style");
	style.dataset.fy = "core";
	/* The stick draws the ring where the browser would only draw it for a key, and what lies under the resting pointer
	   loses its own meanwhile: one ring at a time. */
	const KEYED = ':root[data-fy-by="keys"] .fy-panel';
	style.textContent = `
${KEYED} :focus:not(:focus-visible):not([data-by] *){outline:3px solid #9b6fe0!important;outline-offset:-3px}
${KEYED}:not([data-fy-owner="plugin"]) :is([role="button"],[role="tab"],[role="option"],[role="switch"]):hover:not(:focus):not(#fy),${KEYED} .fy-c:hover:not(:focus):not(#fy){background-image:none!important;border-color:transparent!important;outline-color:transparent!important;filter:none!important}
${KEYED} .fy-c:hover:not(:focus):not(#fy)::after{display:none!important}
`;
	document.head.append(style);

	core.move = Object.freeze({
		key,
		next,
		controls,
		keeps,
		typed: e => e.matches(TYPED),
		dial: e => e.matches(DIALS),
		lost,
		/* Whether a question, or a page that is made like one, is in front of everything. */
		asks: () => inFront().nodeType === 1,
		bring,
		active,
		look: opened,
		turner,
		pager,
		by: () => by,
		via: () => via,
		/* Runs fn whenever the pointer takes over from the stick, or the other way round. Gives what ends it. */
		watch(fn) {
			listeners.add(fn);
			return () => listeners.delete(fn);
		},
	});
	const stop = framey.onPanel ? framey.onPanel(opened) : () => {};
	if (framey.onPanel) opened();
	else wake(true); // Without that file nobody says when the window opens.
	core.onEnd(() => {
		stop();
		wake(false);
		listeners.clear();
		delete root.dataset.fyBy;
	});
})();
