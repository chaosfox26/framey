(() => {
	const framey = __FY;
	const coreToken = typeof __fyt === "string" ? __fyt : "";
	const privateApi = framey && framey._k && framey._k(coreToken);
	if (!privateApi || framey.apiReady || privateApi.apiInitialization) return;
	const diagnose = code => {
		try {
			if (typeof privateApi.diagnostic === "function") privateApi.diagnostic(code);
		} catch {}
	};
	if (!Array.isArray(framey.ext) || !Object.isExtensible(framey.ext)) {
		diagnose("core.extension_failed");
		return;
	}
	let installedPagehide = null;
	let previousPagehide = null;
	privateApi.apiInitialization = "initializing";
	try {
		const NativePromise = Promise;
		const PluralRules = Intl.PluralRules;
		const scheduleTimeout = setTimeout;
		const cancelTimeout = clearTimeout;
		const requestFrame = requestAnimationFrame;
		const cancelFrame = cancelAnimationFrame;
		const NAME = /^[A-Za-z0-9_.-]{1,40}$/;
		const LANG = /^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})?$/;
		const LEVELS = ["debug", "info", "warning", "error"];
		const STEAM_CATEGORY_FIELDS = [
			"steamDeckCategory",
			"steamOsCategory",
			"steamMachineCategory",
			"steamFrameCategory",
		];
		const STEAM_FOCUS_FIELDS = ["focusedAppId", "focusedWindowId", "focusedOverlayAppId", "focusedOverlayPid"];
		const STEAM_FAILURE_CODES = new Set([
			"unknown_operation",
			"invalid_arguments",
			"not_allowed",
			"stale_caller",
			"busy",
			"rate_limited",
			"service_closed",
			"provider_disposed",
			"stale_context",
			"target_unavailable",
			"capability_unavailable",
			"context_unavailable",
			"ambiguous_context",
			"provider_timeout",
			"provider_read_failed",
			"invalid_provider_result",
			"result_limit",
			"inventory_limit",
		]);
		const steamError = code => Object.assign(new Error(code), { code });
		const steamInteger = (value, low, high) => Number.isInteger(value) && value >= low && value <= high;
		const steamShape = (value, keys) =>
			value !== null &&
			typeof value === "object" &&
			!Array.isArray(value) &&
			Object.prototype.toString.call(value) === "[object Object]" &&
			Object.keys(value).length === keys.length &&
			keys.every(key => Object.prototype.hasOwnProperty.call(value, key));
		const steamApp = value =>
			steamShape(value, ["appId", ...STEAM_CATEGORY_FIELDS]) &&
			steamInteger(value.appId, 1, 4294967295) &&
			STEAM_CATEGORY_FIELDS.every(key => value[key] === null || steamInteger(value[key], 0, 2147483647));
		const steamPartial = value => STEAM_CATEGORY_FIELDS.some(key => value[key] === null);
		const steamAppSnapshot = value => ({
			appId: value.appId,
			steamDeckCategory: value.steamDeckCategory,
			steamOsCategory: value.steamOsCategory,
			steamMachineCategory: value.steamMachineCategory,
			steamFrameCategory: value.steamFrameCategory,
		});
		const steamSnapshot = (operation, args, result) => {
			if (result && result.ok === false && result.available === false)
				throw steamError(STEAM_FAILURE_CODES.has(result.code) ? result.code : "provider_read_failed");
			const source = operation === "focus" ? "steam-focus-cache" : "steam-appstore-cache";
			if (
				!steamShape(result, ["ok", "available", "source", "data"]) ||
				result.ok !== true ||
				result.available !== true ||
				result.source !== source
			)
				throw steamError("invalid_provider_result");
			const data = result.data;
			let snapshot;
			if (operation === "focus") {
				if (!steamShape(data, ["status", ...STEAM_FOCUS_FIELDS])) throw steamError("invalid_provider_result");
				const values = STEAM_FOCUS_FIELDS.map(key => data[key]);
				const valid = values.every(
					value =>
						value === null ||
						(typeof value === "string" && value.length <= 256) ||
						(typeof value === "number" && Number.isFinite(value)),
				);
				const empty = values.every(value => value === null || value === 0 || value === "0" || value === "");
				if (!valid || data.status !== (empty ? "empty" : "present")) throw steamError("invalid_provider_result");
				snapshot = {
					status: data.status,
					focusedAppId: data.focusedAppId,
					focusedWindowId: data.focusedWindowId,
					focusedOverlayAppId: data.focusedOverlayAppId,
					focusedOverlayPid: data.focusedOverlayPid,
				};
			} else if (operation === "app") {
				if (!steamShape(data, ["status", "app"])) throw steamError("invalid_provider_result");
				if (data.app === null) {
					if (data.status !== "not_found") throw steamError("invalid_provider_result");
				} else if (
					!steamApp(data.app) ||
					data.app.appId !== args.appId ||
					data.status !== (steamPartial(data.app) ? "partial" : "present")
				)
					throw steamError("invalid_provider_result");
				snapshot = { status: data.status, app: data.app === null ? null : steamAppSnapshot(data.app) };
			} else {
				if (
					!steamShape(data, ["status", "apps", "visibleCount", "truncated"]) ||
					!Array.isArray(data.apps) ||
					!steamInteger(data.visibleCount, 0, 2147483647) ||
					typeof data.truncated !== "boolean" ||
					data.apps.length !== Math.min(data.visibleCount, 4096) ||
					data.truncated !== data.visibleCount > 4096 ||
					!Array.from(data.apps).every(steamApp) ||
					new Set(data.apps.map(app => app.appId)).size !== data.apps.length ||
					data.status !== (data.visibleCount === 0 ? "empty" : data.apps.some(steamPartial) ? "partial" : "present")
				)
					throw steamError("invalid_provider_result");
				snapshot = {
					status: data.status,
					apps: data.apps.map(steamAppSnapshot),
					visibleCount: data.visibleCount,
					truncated: data.truncated,
				};
			}
			return { ok: true, available: true, source, data: snapshot };
		};
		const OPEN = new Map([
			["open:modules", "#modules"],
			["open:settings", "#settings"],
		]);
		const moduleStates = new WeakMap();
		const noop = () => {};
		const cut = (v, n) => String(v == null ? "" : v).slice(0, n);
		const invokeSafely = (code, callback, ...args) => {
			try {
				const result = callback(...args);
				if (result && typeof result.then === "function") NativePromise.resolve(result).catch(() => diagnose(code));
				return result;
			} catch {
				diagnose(code);
			}
		};
		const runtimeMetadata = window.FY_RUNTIME || {};

		const createEventHub = cap => {
			const listenersByName = new Map();
			let subscriptionCount = 0;
			const removeSubscription = (name, subscription) => {
				const listeners = listenersByName.get(name);
				const i = listeners ? listeners.indexOf(subscription) : -1;
				if (i < 0) return;
				subscription.dead = true;
				listeners.splice(i, 1);
				subscriptionCount--;
				if (!listeners.length) listenersByName.delete(name);
			};
			return {
				get size() {
					return subscriptionCount;
				},
				on(name, fn, once) {
					if (typeof name !== "string" || !NAME.test(name) || typeof fn !== "function") return noop;
					if (subscriptionCount >= cap) throw new RangeError("too many event subscriptions");
					const subscription = { fn, once };
					if (!listenersByName.has(name)) listenersByName.set(name, []);
					listenersByName.get(name).push(subscription);
					subscriptionCount++;
					return () => removeSubscription(name, subscription);
				},
				off(name, fn) {
					const listeners = listenersByName.get(name);
					const subscription = listeners && listeners.find(candidate => candidate.fn === fn);
					if (subscription) removeSubscription(name, subscription);
				},
				emit(name, payload, info) {
					const listeners = listenersByName.get(name);
					if (!listeners) return;
					listeners.slice().forEach(subscription => {
						if (subscription.dead) return;
						if (subscription.once) removeSubscription(name, subscription);
						invokeSafely("core.event_failed", () => subscription.fn(payload, info));
					});
				},
				clear() {
					listenersByName.forEach(listeners =>
						listeners.forEach(subscription => {
							subscription.dead = true;
						}),
					);
					listenersByName.clear();
					subscriptionCount = 0;
				},
			};
		};

		const core = createEventHub(64);
		const byKey = new Map();
		privateApi.listen = (name, fn) => core.on(name, fn, false);
		privateApi.event = (plugin, name, payload, dropped) => {
			if (typeof name !== "string" || !NAME.test(name)) return;
			const info = { name, dropped: dropped | 0, open: framey.panelOpen, tab: privateApi.tab() };
			if (plugin === "_core") {
				const say = payload?.note && privateApi.keepNote ? privateApi.keepNote : framey.notify;
				if (name === "notice") invokeSafely("api.notification_failed", () => say(payload));
				core.emit(name, payload, info);
				return;
			}
			const s = byKey.get(plugin);
			if (s && !s.p.dead) s.hub.emit(name, payload, info);
		};

		let isPanel = false;
		Object.defineProperty(framey, "panelOpen", { get: () => isPanel, enumerable: true });
		const pan = new Set();
		const vis = new Set();
		const nowVisible = () => isPanel && document.visibilityState === "visible";
		/* Whether one of this plugin's own pages is on the screen, not only whether Framey is open. */
		const nowShown = id =>
			nowVisible() && !!privateApi.shell && (privateApi.shell.owner() === id || privateApi.guestShown === id);
		const poke = () =>
			[...vis].forEach(r => {
				const v = r.now();
				if (v === r.last || !vis.has(r)) return;
				r.last = v;
				invokeSafely("core.visibility_failed", r.fn, v);
			});
		privateApi.shownChanged = poke;
		const addVis = (fn, now) => {
			const r = { fn, now, last: now() };
			if (!vis.size) document.addEventListener("visibilitychange", poke);
			vis.add(r);
			return () => {
				if (!vis.delete(r) || vis.size) return;
				document.removeEventListener("visibilitychange", poke);
			};
		};
		framey._panel = open => {
			open = !!open;
			if (open === isPanel) return;
			isPanel = open;
			[...pan].forEach(r => {
				if (pan.has(r)) invokeSafely("core.panel_failed", r.fn, open);
			});
			poke();
		};
		framey.onPanel = fn => {
			if (typeof fn !== "function") return noop;
			const r = { fn };
			pan.add(r);
			return () => {
				pan.delete(r);
			};
		};

		const strings = new Map();
		const rules = new Map();
		let userLang = "";
		const norm = l => (typeof l === "string" && LANG.test(l) ? l.toLowerCase() : "");
		const plural = (l, n) => {
			if (!rules.has(l)) rules.set(l, invokeSafely("api.locale_failed", () => new PluralRules(l)) || null);
			const r = rules.get(l);
			return r ? r.select(n) : "other";
		};
		const fill = (s, v) =>
			s.replace(/\{([A-Za-z0-9_]{1,32})\}/g, (m, k) => (Object.prototype.hasOwnProperty.call(v, k) ? String(v[k]) : m));
		const addStr = (plugin, lang, dict) => {
			const l = norm(lang);
			if (!l || typeof plugin !== "string" || !dict || typeof dict !== "object") return 0;
			if (!strings.has(plugin)) {
				if (strings.size >= 64) return 0;
				strings.set(plugin, new Map());
			}
			const langs = strings.get(plugin);
			if (!langs.has(l)) {
				if (langs.size >= 16) return 0;
				langs.set(l, new Map());
			}
			const d = langs.get(l),
				most = plugin === "core" ? 6000 : 2000;
			let n = 0;
			for (const k of Object.keys(dict)) {
				if (typeof dict[k] !== "string" || k.length > 128 || (d.size >= most && !d.has(k))) continue;
				d.set(k, dict[k].slice(0, 1024));
				n++;
			}
			return n;
		};
		privateApi.str = (lang, dict) => addStr("core", lang, dict);
		/* A word of Framey's own, also for files that are brought in later and get no public Framey. If the list itself did
		   not load, "h.try_again" still reads "Try again", and what belongs in its gaps follows. */
		privateApi.word = (key, vars) => {
			const said = I18N.t("core", key, vars);
			if (said !== key) return said;
			const plain = key.slice(key.indexOf(".") + 1).replace(/_/g, " ");
			const gaps = Object.values(vars || {}).join(", ");
			return plain.charAt(0).toUpperCase() + plain.slice(1) + (gaps && ": " + gaps);
		};
		privateApi.listIn = lang => (strings.get("core") || new Map()).get(norm(lang)) || new Map();
		privateApi.wordsIn = lang => [...privateApi.listIn(lang).keys()];
		const chain = plugin => {
			const l = norm(I18N.lang());
			const p = framey.plugins.find(x => x.id === plugin);
			const d = norm(p && p.meta && p.meta.i18n && p.meta.i18n.default) || "en";
			const c = [l, l.split("-")[0], d, "en"];
			return c.filter((x, i) => x && c.indexOf(x) === i);
		};
		const I18N = (framey.i18n = {
			lang() {
				return (
					userLang ||
					(norm(runtimeMetadata.lang) && runtimeMetadata.lang) ||
					(norm(navigator.language) && navigator.language) ||
					"en"
				);
			},
			setLang(l) {
				if (l && !norm(l)) return false;
				userLang = l || "";
				return true;
			},
			add: (plugin, lang, dict) => (plugin === "core" ? 0 : addStr(plugin, lang, dict)),
			t(plugin, key, vars) {
				key = String(key);
				vars = vars && typeof vars === "object" ? vars : {};
				const n = typeof vars.count === "number" && isFinite(vars.count) ? vars.count : null;
				const langs = strings.get(plugin);
				for (const l of chain(plugin)) {
					const d = langs && langs.get(l);
					if (!d) continue;
					const ks = n === null ? [key] : [n === 0 ? key + "_zero" : "", key + "_" + plural(l, n), key + "_other", key];
					const k = ks.find(x => x && d.has(x));
					if (k) return fill(d.get(k), vars);
				}
				return key;
			},
		});
		addStr("core", "en", { "notify.dismiss": "Dismiss" });
		Object.freeze(I18N);

		const ns = { vis: [], q: [], n: 0, host: null };
		const mk = (tag, css, text) => {
			const e = document.createElement(tag);
			e.style.cssText = css;
			if (text) e.textContent = text;
			return e;
		};
		const btn = (label, fn) => {
			const b = mk(
				"button",
				"font:inherit;font-weight:700;color:#fff;border:3px solid transparent;border-radius:14px;padding:7px 18px;min-height:48px",
				label,
			);
			b.className = "fy-note-b";
			b.type = "button";
			b.tabIndex = 0;
			b.addEventListener("click", fn);
			return b;
		};
		/* The Framey window begins at the top and has room under it, so a message goes there: it covers neither the title
		   nor Close. Newer ones go on top of older ones. */
		const NOTES = "position:fixed;z-index:100000;display:flex;gap:8px;";
		const UNDER =
			"bottom:11px;left:50%;transform:translateX(-50%);width:560px;max-width:calc(100vw - 22px);max-height:calc(100vh - 100px);overflow:hidden;flex-direction:column-reverse";
		const CORNER = "top:11px;left:11px;width:460px;max-width:90vw;flex-direction:column";
		const RING = `.fy-note-b{background:#2a2a3a}
.fy-note-b:is(:hover,:focus-visible){outline:0;background:linear-gradient(#2a2a3a,#2a2a3a) padding-box,linear-gradient(135deg,#5585ff,#d940b8) border-box}`;
		const stack = () => {
			if (!ns.host || !ns.host.isConnected) {
				const under = privateApi.singleWindow && privateApi.singleWindow();
				ns.host = mk("div", NOTES + (under ? UNDER : CORNER));
				ns.host.dataset.fy = "core";
				ns.host.append(mk("style", "", RING));
				document.body.append(ns.host);
			}
			return ns.host;
		};
		const room = r =>
			ns.vis.length < 4 &&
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
			cancelTimeout(r.t);
			if (r.el) r.el.remove();
			pump();
			if (!ns.vis.length && ns.host) {
				ns.host.remove();
				ns.host = null;
			}
			if (!silent && r.onclose) {
				invokeSafely("api.notification_failed", () =>
					r.p === null ? r.onclose(reason, byHand === true) : r.onclose(reason),
				);
			}
		};
		const pick = (r, a, byHand) => {
			/* Framey's own message is about a new Framey, so it leads to the button that updates it. */
			const place = { "open:settings": { tab: "settings", section: "check" }, "open:modules": { tab: "plugins" } }[
				a.id
			];
			const home = r.pid === "_core" && place && privateApi.openHome;
			if (home) invokeSafely("api.notification_failed", () => home(place));
			else if (OPEN.has(a.id)) invokeSafely("api.notification_failed", () => framey.open(OPEN.get(a.id)));
			if (r.onaction) {
				invokeSafely("api.notification_failed", () => r.onaction(a.id));
			}
			close(r, "action", false, byHand);
		};
		const draw = r => {
			const b = mk(
				"div",
				"background:#101018;color:#fff;border-radius:22px;padding:10px 18px;font:20px/26px " +
					privateApi.FONT +
					";box-shadow:0 4px 18px rgba(0,0,0,.5)",
			);
			b.dataset.fy = r.pid;
			b.setAttribute("role", "status");
			if (r.from)
				b.append(
					mk(
						"div",
						"font-size:16px;line-height:20px;color:#a9a9bd;overflow-wrap:anywhere",
						privateApi.say("From your plugin: " + r.from),
					),
				);
			const h = mk("div", "display:flex;gap:10px;align-items:center;font-weight:700;font-size:22px");
			if (r.icon) h.append(mk("span", "", r.icon));
			if (r.title) h.append(mk("span", "word-break:break-word", r.title));
			if (h.childNodes.length) b.append(h);
			if (r.body)
				b.append(
					mk("div", "margin-top:6px;font-size:19px;white-space:pre-wrap;word-break:break-word;color:#d0d0e0", r.body),
				);
			const row = mk("div", "display:flex;flex-wrap:wrap;gap:10px;margin-top:8px");
			r.acts.forEach(a =>
				row.append(
					btn(a.label, ev => {
						if (__trusted(ev)) pick(r, a, __trusted(ev, true));
					}),
				),
			);
			row.append(btn(I18N.t("core", "notify.dismiss"), ev => close(r, "dismiss", false, __trusted(ev, true))));
			b.append(row);
			return b;
		};
		const show = r => {
			r.el = draw(r);
			stack().append(r.el);
			ns.vis.push(r);
			if (r.ms) r.t = scheduleTimeout(() => close(r, "timeout"), r.ms);
		};
		const notify = (p, pid, o, from) => {
			o = o && typeof o === "object" ? o : {};
			const say = words => (pid === "_core" ? privateApi.say(words) : words);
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
				ms: o.duration == null || !isFinite(d) || d < 0 ? 4000 : Math.min(d, 60000),
				onaction: typeof o.onaction === "function" ? o.onaction : null,
				onclose: typeof o.onclose === "function" ? o.onclose : null,
			};
			if (room(r)) show(r);
			else {
				ns.q.push(r);
				const mine = ns.q.filter(x => x.p === p);
				if (p !== null && mine.length > 3) close(mine[0], "dropped");
				else if (ns.q.length > 8) close(ns.q.find(x => x.p !== null) || ns.q[0], "dropped");
			}
			return { id: r.id, dismiss: () => close(r, "dismiss") };
		};
		framey.notify = o => notify(null, "_core", o);

		framey.ext.push((api, p, res, io) => {
			const s = { p, regs: 0, raf: new Set(), tok: new Map(), lt: 0, ln: 0 };
			const key = api.id;
			/* From plugin.json, so a plugin cannot sign as somebody else later. */
			const from = () => (privateApi.ownName && cut(privateApi.ownName(key), 40)) || cut(p.meta && p.meta.name, 40);
			Object.defineProperty(api, "id", {
				value: key,
				enumerable: true,
				writable: false,
				configurable: false,
			});
			const alive = () => !p.dead && byKey.get(key) === s;
			const disposed = () => Object.assign(new Error("module disposed"), { code: "disposed" });
			const revokeToken = token =>
				invokeSafely("api.resource_failed", () => io.post("resource", { revoke: token, pid: key }));
			const rpc = (method, arg) => api._rpc(method, arg);
			s.hub = createEventHub(64);
			let compatibilityClient = null,
				compatibilityGeneration = -1,
				mountSequence = 0,
				pageBroke = false;
			const compatibilityWaits = new Set();
			const compatibilityError = () =>
				Object.assign(new Error("Compatibility runtime is unavailable"), { code: "runtime_unavailable" });
			const compatibilityDispose = (replacing = false) => {
				if (!replacing) mountSequence++;
				const value = compatibilityClient;
				compatibilityClient = null;
				compatibilityGeneration = -1;
				for (const wait of compatibilityWaits) {
					if (!replacing || wait.ready) {
						wait.reject(alive() ? compatibilityError() : disposed());
						compatibilityWaits.delete(wait);
					}
				}
				if (value) invokeSafely("api.compat_failed", () => value.dispose());
			};
			const compatibilityWait = work =>
				new NativePromise((resolve, reject) => {
					const wait = { reject, ready: false };
					compatibilityWaits.add(wait);
					NativePromise.resolve()
						.then(() => work(wait))
						.then(resolve, reject)
						.finally(() => compatibilityWaits.delete(wait));
				});
			const compatibilityManager = () => privateApi.optionalRuntime;
			const compatibilityClientFor = async () => {
				if (!alive()) throw disposed();
				const manager = compatibilityManager();
				if (!manager) throw compatibilityError();
				const provider = await manager.ensure("decky", 1);
				if (!alive()) throw disposed();
				if (!manager.current(provider.generation)) throw compatibilityError();
				if (compatibilityClient && compatibilityGeneration === provider.generation) return compatibilityClient;
				if (compatibilityClient) compatibilityDispose();
				const generation = provider.generation;
				const allowed = new Set([
					"decky_code_issue",
					"decky_code_touch",
					"decky_code_revoke",
					"decky_icon",
					"decky_room",
				]);
				const request = (method, arg) =>
					allowed.has(method) ? rpc(method, { ...(arg || {}), pid: key }) : NativePromise.reject(compatibilityError());
				const client = provider.attach({
					api,
					generation,
					alive: () => alive() && manager.current(generation),
					current: () => manager.current(generation),
					request,
					rooms: true,
					cleanupRequest(method, arg) {
						if (method === "decky_code_revoke" || method === "decky_room")
							io.post(method, { ...(arg || {}), pid: key });
					},
					/* A page that breaks after it opened: `render` has long succeeded, so nobody else would hear of it. */
					broke(why) {
						pageBroke = true;
						privateApi.post("fail", { id: key, what: "render", msg: String(why).slice(0, 300) });
					},
					/* Opened again, and well: the card need not say "Stopped working" any more. */
					opened() {
						if (pageBroke) privateApi.post("fail", { id: key, what: "render", msg: "" });
						pageBroke = false;
					},
					lost: code =>
						s.hub.emit("compat.modules.lost", Object.freeze({ code }), {
							name: "compat.modules.lost",
							dropped: 0,
							open: framey.panelOpen,
							tab: privateApi.tab(),
						}),
				});
				if (
					!client ||
					typeof client.dispose !== "function" ||
					typeof client.mount !== "function" ||
					["issue", "touch", "revoke"].some(method => typeof client.modules?.[method] !== "function")
				) {
					invokeSafely("api.compat_failed", () => client?.dispose?.());
					throw compatibilityError();
				}
				compatibilityClient = client;
				compatibilityGeneration = generation;
				return client;
			};
			const compatibilityCall = (method, args) =>
				compatibilityWait(wait =>
					compatibilityClientFor().then(client => {
						wait.ready = true;
						if (!alive()) throw disposed();
						return client.modules[method](...args);
					}),
				);
			api.compat = Object.freeze({
				modules: Object.freeze({
					issue: (...args) => compatibilityCall("issue", args),
					touch: (...args) => compatibilityCall("touch", args),
					revoke: (...args) => compatibilityCall("revoke", args),
				}),
				mount(container, descriptor) {
					const sequence = ++mountSequence;
					return compatibilityWait(wait =>
						compatibilityClientFor().then(async client => {
							wait.ready = true;
							const generation = compatibilityGeneration;
							const handle = await client.mount(container, descriptor);
							if (!alive() || sequence !== mountSequence || !compatibilityManager()?.current(generation)) {
								invokeSafely("api.compat_failed", () => handle?.dispose?.());
								throw alive() ? compatibilityError() : disposed();
							}
							return handle;
						}),
					);
				},
			});
			const compatibilityOff = compatibilityManager()?.subscribe(compatibilityDispose);
			res.push(() => {
				compatibilityOff?.();
				compatibilityDispose();
			});
			s.log = (level, msg) => {
				const t = Date.now();
				if (t - s.lt >= 1000) {
					s.lt = t;
					s.ln = 0;
				}
				if (s.ln++ >= 5) return;
				io.post("log", {
					pid: p.id,
					level: LEVELS.includes(level) ? level : "info",
					msg: cut(msg, 2048),
				});
			};
			moduleStates.set(p, s);
			byKey.set(key, s);
			const put = f => {
				if (s.regs >= 256) throw new RangeError("too many registrations");
				s.regs++;
				res.push(f);
				return () => {
					const i = res.lastIndexOf(f);
					if (i < 0) return;
					res.splice(i, 1);
					s.regs--;
				};
			};
			res.push(() => {
				if (byKey.get(key) === s) byKey.delete(key);
				s.hub.clear();
				s.raf.forEach(h => invokeSafely("core.timer_failed", cancelFrame, h));
				s.raf.clear();
				s.tok.forEach(revokeToken);
				s.tok.clear();
				ns.vis
					.concat(ns.q)
					.filter(r => r.p === p)
					.forEach(r => close(r, "dispose", true));
				if (p.id !== "core") strings.delete(p.id);
			});
			api.cleanup = fn => {
				if (typeof fn !== "function") return noop;
				if (p.dead) {
					invokeSafely("core.cleanup_failed", fn);
					return noop;
				}
				return put(() => invokeSafely("core.cleanup_failed", fn));
			};
			api.call = (method, arg, to) =>
				alive()
					? io.be(method, arg, to).then(r => (alive() ? r : { error: "module disposed", code: "disposed" }))
					: NativePromise.resolve({ error: "module disposed", code: "disposed" });
			api.raf = fn => {
				if (p.dead || typeof fn !== "function") return 0;
				if (s.raf.size >= 256) {
					const o = s.raf.values().next().value;
					cancelFrame(o);
					s.raf.delete(o);
				}
				const h = requestFrame(t => {
					s.raf.delete(h);
					if (!alive()) return;
					invokeSafely("core.timer_failed", fn, t);
				});
				s.raf.add(h);
				return h;
			};
			const saidWrong = new Set();
			const listen = (name, fn, once) => {
				if (p.dead) return noop;
				const shown = cut(name, 60);
				const wrong = typeof name !== "string" || !NAME.test(name);
				if (wrong && !saidWrong.has(shown) && saidWrong.size < 20) {
					saidWrong.add(shown);
					s.log(
						"warning",
						`The event "${shown}" can never arrive: a name has 1 to 40 characters, only A-Z, a-z, 0-9, dot, dash and underscore`,
					);
				}
				return s.hub.on(name, fn, once);
			};
			api.events = {
				on: (name, fn) => listen(name, fn, false),
				once: (name, fn) => listen(name, fn, true),
				off: (name, fn) => {
					if (!p.dead) s.hub.off(name, fn);
				},
			};
			api.notify = o => (p.dead ? { id: 0, dismiss: noop } : notify(p, key, o, from()));
			const tellWhen = now => fn => {
				if (p.dead || typeof fn !== "function") return noop;
				let off = noop;
				const d = put(() => off());
				off = addVis(fn, now);
				return () => {
					d();
					off();
				};
			};
			api.onVisible = tellWhen(nowVisible);
			api.onShown = tellWhen(() => nowShown(key));
			api.t = (name, vars) => I18N.t(key, name, vars);
			api.i18n = {
				add: (lang, dict) => (alive() ? addStr(key, lang, dict) : 0),
				load: lang => {
					if (!alive() || !norm(lang)) return NativePromise.resolve(false);
					return io.core("locale", { id: key, lang }).then(
						r => {
							if (!alive()) return false;
							if (!r || !r.strings) {
								diagnose("api.locale_failed");
								return false;
							}
							return !!addStr(key, lang, r.strings);
						},
						() => {
							if (alive()) diagnose("api.locale_failed");
							return false;
						},
					);
				},
			};
			api.steam = Object.freeze({
				read(operation, args) {
					if (!alive()) return NativePromise.reject(disposed());
					try {
						if (!["visibleApps", "app", "focus"].includes(operation)) throw steamError("unknown_operation");
						const input = args === undefined ? {} : args;
						if (
							!steamShape(input, operation === "app" ? ["appId"] : []) ||
							(operation === "app" && !steamInteger(input.appId, 1, 4294967295))
						)
							throw steamError("invalid_arguments");
						const copied = operation === "app" ? { appId: input.appId } : {};
						return rpc("steam_read", { operation, args: copied, pid: key })
							.then(result => {
								if (!alive()) throw disposed();
								return steamSnapshot(operation, copied, result);
							})
							.catch(error => {
								if (!alive()) throw disposed();
								throw steamError(error && STEAM_FAILURE_CODES.has(error.code) ? error.code : "provider_read_failed");
							});
					} catch (error) {
						return NativePromise.reject(
							steamError(error && STEAM_FAILURE_CODES.has(error.code) ? error.code : "invalid_arguments"),
						);
					}
				},
			});
			api.openURL = url => {
				if (!alive()) return NativePromise.reject(disposed());
				try {
					return rpc("open_url", { url, pid: key }).then(result => {
						if (!alive()) throw disposed();
						if (
							!result ||
							typeof result !== "object" ||
							Array.isArray(result) ||
							result.requested !== true ||
							Object.prototype.hasOwnProperty.call(result, "error")
						)
							throw Object.assign(new Error("The browser request did not return a valid result"), {
								code: "bad_response",
							});
						return { requested: true };
					});
				} catch (error) {
					return NativePromise.reject(error);
				}
			};
			api.fetch = (url, o) =>
				rpc("fetch", Object.assign({}, o, { url, pid: key })).then(r => {
					if (!alive()) throw disposed();
					return r;
				});
			api.home = Object.freeze({
				choose: name => {
					if (!alive()) return NativePromise.reject(disposed());
					const { homeDevices } = privateApi;
					return homeDevices
						? homeDevices.choose(key, name)
						: NativePromise.reject(
								Object.assign(new Error("Framey's part for devices at home is missing"), { code: "home_missing" }),
							);
				},
				state: name => rpc("home_state", { key: name, pid: key }).then(r => r.state),
			});
			api.resource = (root, path, ttl) =>
				rpc("resource", { root, path, ttl, pid: key })
					.then(r => {
						const token = r && typeof r.token === "string" ? r.token : "";
						if (!alive()) {
							if (token) revokeToken(token);
							throw disposed();
						}
						if (!r || typeof r.url !== "string") {
							if (token) revokeToken(token);
							throw new Error("no resource url");
						}
						if (token) {
							const old = s.tok.get(r.url);
							if (old && old !== token) revokeToken(old);
							if (!old && s.tok.size >= 16) {
								const [url, stale] = s.tok.entries().next().value;
								s.tok.delete(url);
								revokeToken(stale);
							}
							s.tok.set(r.url, token);
						}
						return r.url;
					})
					.catch(error => {
						if (alive()) diagnose("api.resource_failed");
						throw error;
					});
			api.revoke = url => {
				const t = s.tok.get(url);
				if (!t) return NativePromise.resolve(false);
				return rpc("resource", { revoke: t, pid: key }).then(
					r => {
						if (s.tok.get(url) === t) s.tok.delete(url);
						return !!(r && r.ok);
					},
					() => {
						if (alive()) diagnose("api.resource_failed");
						return false;
					},
				);
			};
			api.log = (level, msg) => {
				if (alive()) s.log(level, msg);
			};
			Object.defineProperties(api, {
				visible: { enumerable: true, get: () => !p.dead && nowVisible() },
				shown: { enumerable: true, get: () => !p.dead && nowShown(key) },
				lang: { enumerable: true, get: () => I18N.lang() },
				runtime: {
					enumerable: true,
					get: () => {
						const r = runtimeMetadata;
						const m = p.meta || {};
						return Object.freeze({
							framey: typeof r.version === "string" ? r.version : "",
							api: Number.isInteger(r.api) ? r.api : 1,
							platform: typeof r.platform === "string" ? r.platform : "",
							lang: I18N.lang(),
							plugin: key,
							version: typeof m.version === "string" ? m.version : "",
						});
					},
				},
			});
		});

		framey.diag = () => {
			const plugins = framey.plugins
				.filter(p => !p.dead && moduleStates.has(p))
				.map(p => {
					const s = moduleStates.get(p);
					const a = privateApi.apiOf(p) || {};
					const x = typeof a._diag === "function" ? invokeSafely("core.callback_failed", () => a._diag()) || {} : {};
					const c = typeof a._n === "function" ? invokeSafely("core.callback_failed", () => a._n()) || {} : {};
					return {
						id: p.id,
						timers: c.timers | 0,
						intervals: c.intervals | 0,
						listeners: c.listeners | 0,
						subscriptions: s.hub.size,
						pages:
							x.pages | 0 ||
							(a.pages && typeof a.pages.list === "function"
								? invokeSafely("core.callback_failed", () => a.pages.list().length) | 0
								: 0),
						globals: x.globals | 0,
						targets: x.targets | 0,
						notifications: ns.vis.concat(ns.q).filter(r => r.p === p).length,
						nodes: [...document.querySelectorAll("[data-fy]")].filter(e => e.dataset.fy === p.id).length,
					};
				});
			const calls = privateApi.pending();
			let subs = core.size;
			plugins.forEach(x => {
				subs += x.subscriptions;
			});
			const mem = window.performance && window.performance.memory;
			return {
				plugins,
				calls,
				notifications: ns.vis.length + ns.q.length,
				subs,
				heap: mem ? mem.usedJSHeapSize : null,
				untrusted_clicks: privateApi.untrusted(),
			};
		};

		framey.lazy = name =>
			name === "picker" || name === "dev"
				? NativePromise.resolve()
				: NativePromise.reject(new Error("unknown asset " + cut(name, 20)));

		const bye = () => privateApi.dispose();
		previousPagehide = window.__fyBye;
		if (previousPagehide) window.removeEventListener("pagehide", previousPagehide);
		installedPagehide = bye;
		window.__fyBye = bye;
		window.addEventListener("pagehide", bye);
		privateApi.lock(framey, "_panel", "onPanel", "notify", "diag", "lazy", "i18n");
		framey.apiReady = true;
		privateApi.apiInitialization = "ready";
	} catch {
		if (installedPagehide) {
			try {
				window.removeEventListener("pagehide", installedPagehide);
				if (window.__fyBye === installedPagehide) {
					if (previousPagehide) {
						window.__fyBye = previousPagehide;
						window.addEventListener("pagehide", previousPagehide);
					} else delete window.__fyBye;
				}
			} catch {
				diagnose("core.cleanup_failed");
			}
		}
		privateApi.apiInitialization = "failed";
		diagnose("core.extension_failed");
	}
})();
