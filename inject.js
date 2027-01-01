/* Framey's start. It takes hold of the one safe line to the service, carries every call over it, and gives the other
   files the few small tools they share. Nothing here draws the window: fy-registry.js looks after plugins, fy-shell.js
   the panel and fy-launcher.js the strip of tiles. They meet through the private object _k() returns to trusted files. */
const __trust = {
	mode: ["off", "require"].includes((window.FY_RUNTIME || {}).trusted_input) ? window.FY_RUNTIME.trusted_input : "auto",
	seen: false,
	n: 0,
};
/* Asked of the browser itself: an object that only says it was a real press, given to a caught listener, is no event. */
const __real = (() => {
	const { get } = Object.getOwnPropertyDescriptor(new Event("fy"), "isTrusted") || {},
		{ apply } = Reflect;
	return ev => {
		try {
			return apply(get, ev, []) === true;
		} catch {
			return false;
		}
	};
})();
/* "byHand" is for what only a person may choose: then not even the first press may be one that a script made up. */
const __trusted = (ev, byHand = false) => {
	const early = __trust.mode === "auto" && !__trust.seen && !byHand;
	if (__trust.mode === "off" || early || __real(ev)) return true;
	if (__trust.n < 100000) __trust.n++;
	return false;
};
/* For a choice of the person's own. A refused press says so, once at a time, so that it never looks like a dead button. */
const __byPerson = (() => {
	let told = 0;
	return (ev, tell) => {
		if (__trusted(ev, true)) return true;
		const now = Date.now();
		if (now - told > 8000 || now < told) {
			told = now;
			tell("Nothing changed. Framey could not tell that you pressed this yourself.", 8000);
		}
		return false;
	};
})();
const __FY = (() => {
	if (window.Framey) {
		console.warn("Framey: window.Framey already defined; not injecting");
		return null;
	}
	/* Framey's own files ask core.FONT. bar.js and fy-rescue.js run on their own and hold the same list. A font of
	   Steam's is not in it: Steam's bar would get it and Framey's window not. */
	const FONT = '"Noto Sans",system-ui,sans-serif';
	const fyCall = window.fyCall;

	const serializeJSON = JSON.stringify;
	const { apply: applyTo } = Reflect;
	const { slice: sliceText } = String.prototype;
	const parseJSON = JSON.parse;
	/* Python also writes NaN and Infinity, which JSON does not have. In 1.0 they arrived as they were. */
	const ODD = { NaN, Infinity, "-Infinity": -Infinity };
	const parseAnswer = answer => {
		try {
			return parseJSON(answer);
		} catch (error) {
			const marked = answer.replace(/"(?:[^"\\]+|\\.)*"|-?Infinity|NaN/g, x =>
				x[0] === '"' ? x : `"\\u0000odd ${x}"`,
			);
			return parseJSON(marked, (key, x) => (typeof x === "string" && x.startsWith("\0odd ") ? ODD[x.slice(5)] : x));
		}
	};
	const defineProperty = Object.defineProperty;
	const freezeObject = Object.freeze;
	const PromiseConstructor = Promise;
	const scheduleTimeout = setTimeout;
	const cancelTimeout = clearTimeout;
	const functionToString = Function.prototype.toString;
	const DIAGNOSTIC_CODES = [
		"core.callback_failed",
		"core.cleanup_failed",
		"core.extension_failed",
		"core.storage_failed",
		"core.binding_failed",
		"core.transport_failed",
		"core.timer_failed",
		"core.event_failed",
		"core.visibility_failed",
		"core.panel_failed",
		"api.resource_failed",
		"api.locale_failed",
		"api.notification_failed",
		"api.compat_failed",
		"page.callback_failed",
		"page.render_failed",
		"page.cleanup_failed",
		"page.navigation_failed",
		"page.focus_failed",
		"ui.callback_failed",
		"ui.control_failed",
		"ui.pointer_capture_failed",
		"ui.pointer_release_failed",
		"picker.cleanup_failed",
		"picker.request_failed",
		"picker.focus_failed",
	];
	const diagnosticCounts = [];
	const diagnostic = code => {
		try {
			if (typeof code !== "string") return;
			for (let i = 0; i < DIAGNOSTIC_CODES.length && i < 32; i++) {
				if (code !== DIAGNOSTIC_CODES[i]) continue;
				const count = diagnosticCounts[i] || 0;
				if (count < 9999) diagnosticCounts[i] = count + 1;
				return;
			}
		} catch (error) {}
	};
	const diagnostics = () => {
		try {
			const rows = [];
			for (let i = 0; i < DIAGNOSTIC_CODES.length && i < 32; i++) {
				if (diagnosticCounts[i]) rows.push({ code: DIAGNOSTIC_CODES[i], count: diagnosticCounts[i] });
			}
			return rows;
		} catch (error) {
			return [];
		}
	};
	if (typeof fyCall !== "function" || !/\[native code\]/.test(functionToString.call(fyCall))) {
		const m = document.createElement("div");
		m.dataset.fy = "";
		m.setAttribute("role", "alert");
		m.style.cssText =
			"position:fixed;top:11px;right:11px;z-index:99999;background:#101018;color:#fff;border-radius:14px;padding:14px 24px;font:20px " +
			FONT;
		m.textContent = "Framey could not start safely";
		document.body.append(m);
		return null;
	}
	try {
		defineProperty(window, "fyCall", { value: fyCall, writable: false, configurable: true });
	} catch (error) {
		diagnostic("core.binding_failed");
	}
	const mark = ev => {
		if (__real(ev)) __trust.seen = true;
	};
	["click", "keydown", "pointerdown"].forEach(t => window.addEventListener(t, mark, true));
	const TOK = typeof __fyt === "string" ? __fyt : "";
	const ID = /^[a-z0-9_-]{1,32}$/;
	const codeIssues = new Map();
	const calls = {},
		LONG = new Set([
			"check",
			"update",
			"file_install",
			"link_look",
			"finish",
			"retry",
			"rollback",
			"loader_update",
			"loader_done",
			"loader_roll",
			"install",
			"add",
			"enable",
			"disable",
			"uninstall",
			"reload",
			"reload_one",
			"ver_list",
			"ver_install",
			"repair",
			"notes",
			"batch_plan",
			"batch_apply",
			"loader_check",
			"companion_fetch",
			"build_look",
			"build_try",
			"maint_refresh",
			"settings_repair",
			"fetch",
			"work",
			"catalog_install",
			"catalog_import",
			"versions_list",
			"versions_take",
			"versions_back",
			"admin_on",
			"admin_off",
			"files_choose",
			"decky_runtime_enable",
			"decky_runtime_remove",
		]);
	const READ = new Set([
		"resource",
		"admin_state",
		"catalog_sources",
		"catalog_list",
		"catalog_details",
		"catalog_assess",
		"file_look",
		"panel_mode",
		"panel_launch",
		/* These wait for their turn first, up to TURN_WAIT in fy_calls.py. */
		"start_plain",
		"dev_mode",
		"own_make",
		"own_ready",
		"own_remove",
		"language_set",
		/* This one also waits for SteamOS's own program: WAIT in fy_remote.py. */
		"remote_on",
	]);
	const limit = (plugin, method, to) =>
		plugin !== "_core" ? (to || 50000) + 10000 : LONG.has(method) ? 600000 : READ.has(method) ? 55000 : 15000;
	const gen = Math.random().toString(36).slice(2);
	/* Who may call: plugin id to the token its calls carry. The registry fills it. */
	const callers = new Map();
	const inst = {};
	let requestId = 0;
	let toastBox;
	let owner = "";
	let closing = false,
		closed = false;
	const ended = () => closing || closed;
	const endings = [],
		lostFiles = [];
	const safe = (fn, code = "core.callback_failed") => {
		try {
			return fn();
		} catch (error) {
			diagnostic(code);
		}
	};
	const cleanup = fn => safe(fn, "core.cleanup_failed");
	const sessionValue = (k, v) =>
		safe(() => (v === undefined ? sessionStorage[k] : (sessionStorage[k] = v)), "core.storage_failed");
	const stamp = pl => gen + ":" + pl + "." + (inst[pl] | 0);
	const el = (css, text) => {
		const e = document.createElement("div");
		e.dataset.fy = owner;
		e.style.cssText = css;
		if (text !== undefined) e.textContent = text;
		return e;
	};
	const lock = (o, ...ks) =>
		ks.forEach(k => defineProperty(o, k, { value: o[k], writable: false, configurable: false }));
	/* Without a prototype, no toJSON in the page can turn the call into another one. The token is put in by hand:
	   whoever replaced JSON.stringify before Framey came must not see it. */
	const wire = (o, t) => {
		const text = serializeJSON({ __proto__: null, ...o });
		return t === undefined ? text : '{"t":"' + t + '",' + applyTo(sliceText, text, [1]);
	};
	const disposed = who => ({
		error: who === "_core" ? "Framey panel disposed" : "module disposed",
		code: "disposed",
	});
	const cleanupRevoke = (method, arg, t, who) =>
		arg &&
		typeof arg === "object" &&
		!Array.isArray(arg) &&
		arg.pid === who &&
		ID.test(who) &&
		callers.get(who) === t &&
		Object.keys(arg).length === 2 &&
		((method === "resource" &&
			Object.keys(arg).every(k => k === "pid" || k === "revoke") &&
			typeof arg.revoke === "string" &&
			/^[A-Za-z0-9_-]{1,128}$/.test(arg.revoke)) ||
			(method === "decky_code_revoke" &&
				Object.keys(arg).every(k => k === "pid" || k === "token") &&
				typeof arg.token === "string" &&
				/^[0-9a-f]{64}$/.test(arg.token)));
	const post = (method, arg, t, who) => {
		if (ended() && !cleanupRevoke(method, arg, t, who)) return;
		safe(() => fyCall(wire({ id: 0, plugin: "_core", method, arg }, t)), "core.transport_failed");
	};
	const retireCodeReceipt = (record, value) => {
		if (
			!value ||
			typeof value !== "object" ||
			Array.isArray(value) ||
			Object.prototype.hasOwnProperty.call(value, "error") ||
			value.ttl !== 600 ||
			typeof value.token !== "string" ||
			!/^[0-9a-f]{64}$/.test(value.token)
		)
			return;
		const pattern = new RegExp("^http://127\\.0\\.0\\.1:([1-9][0-9]{0,4})/g/" + value.token + "/$");
		const match = typeof value.root === "string" && pattern.exec(value.root);
		if (!match || Number(match[1]) > 65535 || value.entry !== value.root + "dist/index.js") return;
		post("decky_code_revoke", { pid: record.p, token: value.token }, record.auth, record.p);
	};
	const send = (plugin, method, arg, t, who, to) =>
		ended()
			? PromiseConstructor.resolve(disposed(who))
			: method === "decky_code_issue" && plugin === "_core" && codeIssues.size >= 128
				? PromiseConstructor.resolve({ error: "Module requests are busy", code: "busy" })
				: new PromiseConstructor(r => {
						const id = ++requestId;
						const g = stamp(who);
						const c = { r, g, p: who, t: 0 };
						if (plugin === "_core" && method === "decky_code_issue")
							codeIssues.set(id, { g, p: who, auth: t, abandoned: false });
						calls[id] = c;
						c.t =
							to === NEVER
								? 0
								: scheduleTimeout(
										() => {
											if (calls[id] === c) {
												delete calls[id];
												if (codeIssues.has(id)) codeIssues.get(id).abandoned = true;
												r({
													error:
														"Framey " +
														(plugin === "_core" ? "core" : "module") +
														" did not reply in " +
														limit(plugin, method, to) / 1000 +
														" s",
												});
											}
										},
										limit(plugin, method, to),
									);
						try {
							fyCall(wire({ gen: g, id, plugin, method, arg }, t));
						} catch (e) {
							diagnostic("core.transport_failed");
							cancelTimeout(c.t);
							delete calls[id];
							codeIssues.delete(id);
							r({ error: String((e && e.message) || e) });
						}
					});
	const io = (id, tok) => ({
		core: (method, arg) => send("_core", method, arg, tok, id),
		be: (method, arg, to) => send(id, method, arg, tok, id, to),
		post: (method, arg) => post(method, arg, tok, id),
	});
	/* Which key it is, for Framey's own controls on a plugin's page. fy-move.js notices whoever asks the event itself:
	   that is the plugin, and then the key is the plugin's. */
	const readKey = Object.getOwnPropertyDescriptor(KeyboardEvent.prototype, "key").get;
	const keyOf = ev => {
		try {
			return applyTo(readKey, ev, []);
		} catch (error) {
			return ev.key; // Not a real key event.
		}
	};
	const press = (t, fn) => {
		t.addEventListener("click", ev => fn(ev));
		t.addEventListener("keydown", ev => {
			const key = keyOf(ev);
			if (ev.target !== t || (key !== "Enter" && key !== " ")) return;
			ev.preventDefault();
			if (!ev.repeat) fn(ev);
		});
	};
	const tile = (css, text, fn, role) => {
		const t = el("display:flex;align-items:center;border-radius:18px;background:#1d1d2b;" + css, text);
		t.tabIndex = 0;
		t.setAttribute("role", role);
		press(t, fn);
		return t;
	};
	/* The line drawings that every part of Framey shares. */
	const ICONS = {
		framey:
			"M5.100 7.400H18.900A3.200 3.200 0 0 1 22.100 10.600V12.500A4.100 4.100 0 0 1 18 16.600H15.700Q14.500 14 12 14Q9.500 14 8.300 16.600H6A4.100 4.100 0 0 1 1.900 12.500V10.600A3.200 3.200 0 0 1 5.100 7.400Z",
		plugin: "M8 3h8v5h5v8h-5v5H8v-5H3V8h5V3Z",
		code: "m8 7-5 5 5 5m8-10 5 5-5 5",
		back: "m15 5-7 7 7 7",
		next: "m9 5 7 7-7 7",
		close: "M6 6l12 12M18 6L6 18",
		plus: "M12 5v14M5 12h14",
		up: "M12 20V5M6 11l6-6 6 6",
		folder: "M3 6h6l2 3h10v10H3Z",
		file: "M6 3h8l4 4v14H6Z M14 3v4h4",
		link: "M10 14a4 4 0 0 0 5.700 0l3-3a4 4 0 0 0-5.700-5.700l-1 1M14 10a4 4 0 0 0-5.700 0l-3 3a4 4 0 0 0 5.700 5.700l1-1",
		more: "M5 12v.1M12 12v.1M19 12v.1",
		good: "M5 13l4 4 10-10",
		bad: "M7 7l10 10M17 7L7 17",
		ask: "M8 8.500a4 4 0 1 1 5.500 3.700c-1.200.5-1.500 1.200-1.500 2.300M12 19v.1",
		update: "M20 7a8 8 0 1 0 0 10M20 3v5h-5",
		down: "M12 4v11M7 11l5 5 5-5M5 20h14",
		undo: "M4 9h10a5 5 0 0 1 0 10H8M4 9l4-4M4 9l4 4",
		bin: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13",
		layers: "m3 7 9-4 9 4-9 4-9-4Zm0 5 9 4 9-4M3 17l9 4 9-4",
		sliders: "M5 4v16M12 4v16M19 4v16M2 8h6m1 8h6m1-8h6",
		sort: "M7 5v14m-4-4 4 4 4-4M17 19V5m-4 4 4-4 4 4",
		memory: "M7 7h10v10H7zM9 2v5m6-5v5M9 17v5m6-5v5M2 9h5m-5 6h5m10-6h5m-5 6h5",
		globe: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16ZM4 12h16M12 4c-5 5-5 11 0 16 5-5 5-11 0-16",
		clock: "M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16ZM12 8v4l3 2",
		fan: "M11 10C6 5 9 1 13 3C17 4 16 8 14 10M14 11C20 9 23 14 19 17C16 20 13 17 12.500 14M10 13C8 19 2 19 2 14C2 10 6 9 10 11",
		store: "M5 8h14l1 13H4L5 8Zm3 0V6a4 4 0 0 1 8 0v2",
		support: "M5 4h14v13H9l-4 4V4Zm5 4a2 2 0 0 1 4 0c0 2-2 1-2 4m0 2v1",
		terminal: "M3 5h18v14H3ZM7 9l3 3-3 3m6 0h4",
		wrench: "m14 4 2 2-4 4-2-2-7 7 3 3 7-7-2-2 4-4 2 2 2-2-5-5Z",
	};
	const icon = (name, width = 2.4) => {
		const make = (kind, values) => {
			const node = document.createElementNS("http://www.w3.org/2000/svg", kind);
			Object.entries(values).forEach(([key, value]) => node.setAttribute(key, String(value)));
			return node;
		};
		const svg = make("svg", { viewBox: "0 0 24 24", "aria-hidden": "true" });
		svg.append(
			make("path", {
				d: ICONS[name] || ICONS.plugin,
				fill: "none",
				stroke: "currentColor",
				"stroke-width": name === "more" ? 3.6 : width,
				"stroke-linecap": "round",
				"stroke-linejoin": "round",
			}),
		);
		return svg;
	};
	const SIGNS = new Intl.Segmenter(undefined, { granularity: "grapheme" });
	const signs = words => Array.from(SIGNS.segment(words), x => x.segment);
	const dispose = only => {
		if (ended()) return;
		if (!only) closing = true;
		try {
			if (!only) endings.forEach(cleanup);
			if (K.retirePlugins) cleanup(() => K.retirePlugins(only));
			Object.keys(calls).forEach(k => {
				const c = calls[k];
				if (only && c.p !== only) return;
				cancelTimeout(c.t);
				delete calls[k];
				if (codeIssues.has(Number(k))) codeIssues.get(Number(k)).abandoned = true;
				c.r(disposed(c.p));
			});
		} finally {
			if (!only) {
				inst._core = (inst._core | 0) + 1;
				closed = true;
				closing = false;
			}
		}
	};
	const NEVER = {};
	const FY = {
		ext: [],
		dispose(only, tok) {
			if (TOK && tok === TOK) dispose(only);
		},
		/* Backends of plugins made for 1.0 can be called from here, for as long as it takes. No other one can. */
		call(plugin, method, arg) {
			if (plugin === "_core")
				return K.tells(method) ? K.call(method).then(K.told) : PromiseConstructor.resolve({ error: "not authorized" });
			const key = K.keyOf(plugin);
			return send(plugin, method, arg, key, plugin, key && NEVER);
		},
		/* A long answer comes in parts of its text, before the reply to it. */
		_part(g, id, text) {
			const c = calls[id];
			if (c && g === c.g && g === stamp(c.p)) (c.parts = c.parts || []).push(text);
		},
		_reply(g, id, v) {
			if (!Number.isSafeInteger(id) || id <= 0) return;
			const c = calls[id];
			if (!c) {
				const retired = codeIssues.get(id);
				if (retired && retired.abandoned && g === retired.g) {
					codeIssues.delete(id);
					retireCodeReceipt(retired, v);
				}
				return;
			}
			if (g !== c.g || g !== stamp(c.p)) return;
			cancelTimeout(c.t);
			delete calls[id];
			codeIssues.delete(id);
			if (c.p === "_core" && K.adopt) safe(() => K.adopt(v), "core.panel_failed");
			const whole = c.parts && !(v && v.error);
			c.r(whole ? parseAnswer(c.parts.join("")) : v);
		},
		toast(text, ms) {
			if (ended()) return;
			if (!toastBox || !toastBox.isConnected) {
				toastBox = el(
					"position:fixed;left:50%;bottom:min(40px,8vh);width:max-content;max-width:calc(100vw - 22px);transform:translateX(-50%);z-index:99999;display:flex;flex-direction:column;align-items:center;gap:8px;pointer-events:none",
				);
				toastBox.setAttribute("role", "status");
				document.body.append(toastBox);
			}
			while (toastBox.childElementCount >= 4) toastBox.firstElementChild.remove();
			const t = el(
				"background:#1d1d2b;color:#fff;border:3px solid #33334a;border-radius:22px;padding:14px 24px;font:22px " + FONT,
				String(text).slice(0, 200),
			);
			toastBox.append(t);
			scheduleTimeout(() => t.remove(), Math.min(ms || 2500, 60000));
		},
		fail(id, e) {
			FY.toast(K.say("Module " + id + " failed: " + (e && e.message)), 4000);
		},
	};
	FY.el = el;
	FY.button = (text, css, fn) =>
		tile("justify-content:center;font-weight:700;" + css, text, ev => __trusted(ev) && fn(ev), "button");
	const K = {
		/* The same words in the chosen language, once fy-said.js is there. Whoever shows Framey's own words asks here. */
		say: words => words,
		FONT,
		call: (method, arg) => send("_core", method, arg, TOK, "_core"),
		post: (method, arg) => post(method, arg, TOK, "_core"),
		pending: () => Object.keys(calls).length,
		diagnostic,
		diagnostics,
		lock,
		/* The registry and the panel replace these. Until then they fail in a way a person can read. */
		tab: () => "",
		apiOf: () => undefined,
		keyOf: () => undefined,
		tells: () => false,
		bind() {
			throw new Error("Framey's plugin loader did not start");
		},
		untrusted: () => __trust.n,
		dispose,
		reply: FY._reply,
		part: FY._part,
		ended,
		onEnd: fn => endings.push(fn),
		/* The service sends each file so that one which is missing, empty or fails while it starts is noted here by name. */
		lost: file => lostFiles.push(file),
		lostFiles: () => [...lostFiles],
		/* For the registry, which makes calls on behalf of plugins. */
		service: freezeObject({ callers, io, send, stamp, renew: id => (inst[id] = (inst[id] | 0) + 1) }),
		/* For the panel and its pages. */
		tools: freezeObject({
			el,
			tile,
			icon,
			signs,
			keyOf,
			press,
			stamp,
			safe,
			cleanup,
			session: sessionValue,
			/* Marks everything drawn inside fn as belonging to one plugin, so it can all be removed together. */
			as(who, fn) {
				const was = owner;
				owner = who;
				try {
					return fn();
				} finally {
					owner = was;
				}
			},
		}),
	};
	FY._k = t => (TOK && t === TOK ? K : null);
	K.onEnd(() => ["click", "keydown", "pointerdown"].forEach(t => window.removeEventListener(t, mark, true)));
	/* The window is drawn by fy-shell.js. Without it, this small box says so and offers the ways back. */
	let rescue = null;
	const showRescue = on => {
		if (ended() || !!rescue === on) return;
		sessionValue("fyOpen", on ? "1" : "");
		K.post("panel", on);
		if (!on) {
			rescue.remove();
			rescue = null;
			return;
		}
		const box = (rescue = el(
			"position:fixed;left:11px;bottom:11px;z-index:99999;box-sizing:border-box;width:440px;max-width:calc(100vw - 22px);padding:8px 10px;border-radius:24px;background:#101018;color:#fff;font:20px/26px " +
				FONT,
		));
		box.setAttribute("role", "alert");
		const said = el("padding:0 8px;height:26px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis");
		said.textContent = "Framey's window did not load.";
		const buttons = el("display:flex;gap:8px;margin-top:8px");
		const add = (name, run) =>
			buttons.append(FY.button(name, "flex:1;height:64px;border-radius:22px;background:#1d1d2b", run));
		const ask = (words, method, arg) => {
			said.textContent = words;
			K.call(method, arg).then(reply => {
				if (reply && reply.error) said.textContent = String(reply.error).slice(0, 200);
			});
		};
		add("Reload", () => ask("Reloading\u2026", "reload"));
		add("Close", () => showRescue(false));
		box.append(said, buttons);
		document.body.append(box);
		K.call("loader").then(reply => {
			if (rescue !== box || !reply) return;
			if (typeof reply.first === "string")
				add("Use " + reply.first, () => {
					said.style.cssText = "padding:0 8px";
					said.textContent =
						"Framey " +
						reply.first +
						" has no safe mode, and plugins for the new Framey do not work, nor does the page of the new Fan Control. Your plugins and settings stay. Only the Framey App brings the new Framey back.";
					buttons.textContent = "";
					add("Go back", () => ask("Going back to Framey " + reply.first + "\u2026", "loader_roll", "first"));
					add("Close", () => showRescue(false));
				});
			else if (reply.kept === true)
				add("Undo update", () => ask("Going back to the Framey you had\u2026", "loader_roll"));
		});
	};
	FY.open = () => showRescue(true);
	FY.toggle = () => showRescue(!rescue);
	FY.redraw = () => {};
	FY.restore = () => (sessionValue("fyOpen") ? showRescue(true) : K.post("panel", false));
	K.closePanel = () => showRescue(false);
	K.openLauncher = FY.open;
	defineProperty(FY, "plugins", { get: () => freezeObject(K.plugins ? K.plugins() : []), enumerable: true });
	lock(FY, "dispose", "call", "_reply", "_part", "_k", "toast", "fail", "el", "button", "ext");
	defineProperty(window, "Framey", { value: FY, writable: false, configurable: true });
	return FY;
})();
