/* The plugin registry: gives each plugin its own handle and tools, and takes everything back when the plugin goes.
   Front door: core.bind, core.plugins, core.onRegister, core.apiOf. core.dispose calls core.retirePlugins. */
(() => {
	const framey = __FY;
	const core = framey && framey._k && framey._k(typeof __fyt === "string" ? __fyt : "");
	if (!core || core.plugins) return;
	const { service, diagnostic } = core;
	const { cleanup, safe } = core.tools;
	const { callers } = service;
	const defineProperty = Object.defineProperty;
	const freezeObject = Object.freeze;
	const PromiseConstructor = Promise;
	const scheduleTimeout = setTimeout;
	const cancelTimeout = clearTimeout;
	const scheduleInterval = setInterval;
	const cancelInterval = clearInterval;
	const ID = /^[a-z0-9_-]{1,32}$/;
	const RESERVED = ["core", "modules", "settings", "store", "discover", "decky-store", "developer", "dev"];
	const mods = [],
		gone = new WeakSet();
	const APIS = new WeakMap();
	const hearers = new Set();
	let extLocked = false;
	const owned = id => [...document.querySelectorAll("[data-fy]")].filter(e => e.dataset.fy === id);
	const reg = (i, p) => {
		if (core.ended()) throw new Error("Framey panel disposed");
		if (i.used) throw new Error("this module is already registered");
		if (!p || typeof p !== "object") throw new Error("register needs a module object");
		if (p.id !== undefined && p.id !== i.id) throw new Error("module id does not match " + i.id);
		i.used = true;
		callers.set(i.id, i.tok);
		const id = i.id;
		p.id = id;
		p.meta = i.meta;
		p.name = String(p.name || i.meta.name || id);
		p.short = String(p.short || i.meta.short || p.name.split(" ")[0]);
		const res = [() => i.watching.forEach(off => off())];
		const tm = new Set();
		const iv = new Set();
		const ls = new Set();
		const room = (m, what) => {
			if (m.size >= 256) throw new RangeError("too many " + what);
		};
		const runTimer = fn => {
			try {
				return fn();
			} catch (error) {
				diagnostic("core.timer_failed");
				throw error;
			}
		};
		const api = {
			id,
			timeout(fn, ms) {
				if (p.dead) return 0;
				room(tm, "timers");
				const h = scheduleTimeout(() => {
					tm.delete(h);
					if (!p.dead) runTimer(fn);
				}, ms);
				tm.add(h);
				return h;
			},
			interval(fn, ms) {
				if (p.dead) return 0;
				room(iv, "intervals");
				const h = scheduleInterval(() => {
					if (p.dead) cancelInterval(h);
					else runTimer(fn);
				}, ms);
				iv.add(h);
				return h;
			},
			clear(h) {
				const t = tm.delete(h);
				const i = iv.delete(h);
				if (t || !i) cancelTimeout(h);
				if (i || !t) cancelInterval(h);
			},
			on(t, type, fn, o) {
				if (p.dead) return () => {};
				if (ls.size >= 256) throw new RangeError("too many listeners");
				t.addEventListener(type, fn, o);
				const off = () => {
					if (ls.delete(off)) t.removeEventListener(type, fn, o);
				};
				ls.add(off);
				return off;
			},
			_clear() {
				const a = res.splice(0);
				while (a.length) cleanup(a.pop());
			},
		};
		APIS.set(p, api);
		defineProperty(api, "_n", {
			value: () => ({ timers: tm.size, intervals: iv.size, listeners: ls.size }),
		});
		res.push(() => {
			tm.forEach(cancelTimeout);
			iv.forEach(cancelInterval);
			tm.clear();
			iv.clear();
			[...ls].forEach(f => f());
		});
		const x = service.io(id, i.tok);
		defineProperty(api, "_rpc", {
			value: (method, arg) =>
				(p.dead
					? PromiseConstructor.reject(Object.assign(new Error("module disposed"), { code: "disposed" }))
					: x.core(method, arg)
				).then(r => {
					if (r && r.error) {
						const e = new Error(String(r.error));
						e.code = r.code;
						throw e;
					}
					return r;
				}),
		});
		framey.ext.forEach(extend => {
			try {
				extend(api, p, res, x);
			} catch (error) {
				diagnostic("core.extension_failed");
			}
		});
		i.api = api;
		defineProperty(p, "dead", { get: () => gone.has(p) || undefined, enumerable: true });
		freezeObject(p);
		const k = mods.findIndex(q => q.id === id);
		if (k < 0) mods.push(p);
		else {
			core.dispose(id);
			mods[k] = p;
		}
		[...hearers].forEach(hear => safe(() => hear(p), "core.panel_failed"));
		return api;
	};
	const proxy = i => {
		const o = Object.create(null);
		const put = (k, v) => defineProperty(o, k, { value: v, enumerable: true });
		put("register", p => reg(i, p));
		put("call", (pid, method, arg, to) => service.send(i.id, method, arg, i.tok, i.id, to));
		put("dispose", () => core.dispose(i.id));
		put("listen", (name, fn) => (i.api && i.api.events ? i.api.events.on(name, fn) : () => {}));
		put("_meta", i.meta);
		["el", "button", "toast", "fail", "lazy", "open", "toggle", "restore", "redraw"].forEach(k => put(k, framey[k]));
		put("notify", framey.notify && (o => (i.api ? i.api.notify(o) : framey.notify(o))));
		put(
			"onPanel",
			framey.onPanel &&
				(fn => {
					if (i.used && callers.get(i.id) === i.tok && !mods.some(p => APIS.get(p) === i.api && !gone.has(p)))
						return () => {};
					const stop = framey.onPanel(fn);
					const off = () => {
						i.watching.delete(off);
						stop();
					};
					i.watching.add(off);
					return off;
				}),
		);
		defineProperty(o, "panelOpen", { get: () => framey.panelOpen, enumerable: true });
		return freezeObject(o);
	};
	/* `old`: a plugin made for Framey 1.0, which may have the name of a later part of Framey. Only fy-old-plugins.js says so. */
	const bindPlugin = (id, tok, meta, old) => {
		if (core.ended()) throw new Error("Framey panel disposed");
		if (typeof id !== "string" || !ID.test(id)) throw new Error("invalid module id");
		if (RESERVED.includes(id) && !(old === true && id !== "core")) throw new Error("module id " + id + " is reserved");
		if (typeof tok !== "string" || tok.length < 8 || tok.length > 256) throw new Error("invalid module token");
		if (callers.has(id) ? callers.get(id) !== tok : callers.size >= 64)
			throw new Error("module id " + id + " is already in use");
		if (!extLocked) {
			freezeObject(framey.ext);
			extLocked = true;
		}
		const given = meta && typeof meta === "object" ? meta : {};
		return proxy({ id, tok, meta: freezeObject(Object.assign({}, given, { id })), used: false, watching: new Set() });
	};
	core.bind = bindPlugin;
	core.apiOf = p => APIS.get(p);
	core.plugins = () => mods.slice();
	/* hear(page) runs whenever a plugin has registered its page. Gives what stops that. */
	core.onRegister = hear => {
		hearers.add(hear);
		return () => hearers.delete(hear);
	};
	core.retirePlugins = only =>
		mods.forEach(p => {
			if (gone.has(p) || (only && p.id !== only)) return;
			gone.add(p);
			if (p.dispose) cleanup(() => p.dispose());
			cleanup(() => APIS.get(p)._clear());
			cleanup(() => owned(p.id).forEach(e => e.remove()));
			service.renew(p.id);
		});
})();
