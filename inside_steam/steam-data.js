/* Steam's data, as one plugin's room sees it. The room gets no object of Steam's own, only a view of it: reading works
 * at every depth, a change is refused in words, and Framey ends whatever the plugin listened to.
 *
 * createFrameySteamData({ window, room, lend, note, headset }) ->
 *   names     -> what the room's window gets: { SteamClient: () => view, appStore: () => view, … }
 *   release() -> ends every listener. After that a view that the plugin left somewhere can only be read.
 * headset(): what tells of sleep from the system (api.headset), or undefined
 * note(kind, name): "refused" = the plugin wanted to change something, "missing" = Steam does not have that call,
 *                   "goodbye" = a listener could not be ended.
 *
 * What belongs to the login is known by its name only. A property with such a name is not there for the plugin, and a
 * call is refused. Who uses Steam is not handed out either: no friends or their messages, no mail address, and for the
 * number and the name of the account one that is the same for everybody, because many plugins keep their settings by it.
 *
 * What it does not cover: a plugin that takes Steam's window by itself (`parent`), and what Steam hands to a part that it
 * draws. A function counts as reading only if its name says so; any other is refused. */

/* These are made out here because Steam may keep them for ever. Out here they hold their cell and nothing of the room. */
const frameyArrives = (cell, how) => value => cell[how]?.(value);
/* Steam reports several steps of one sleep, and 1 when it is through with it. The old call came once. */
const frameyOnce = (fn, clock, last = -Infinity) =>
	function (step) {
		const fresh = clock.now() - last > 10000;
		last = step?.state === 1 ? -Infinity : clock.now();
		if (fresh) fn();
	};
/* The system tells of sleep too (fy-headset.js). Whichever is first is passed on; the other's word for it is not. */
const frameyFirst =
	(fn, given, clock, last = {}) =>
	(from, other) =>
	() => {
		if (clock.now() - (last[other] ?? -Infinity) < 60000) return undefined;
		last[from] = clock.now();
		return given ? fn({ ...given }) : fn();
	};

/* Steam may tell of a download many times a second. A plugin hears at most four pieces a second, and always the last one
 * of each computer: Steam tells of the person's others too. What it leaves out is older news of the same. Lists that wait
 * become one, so that no older one comes after a newer. */
const frameyCalm = (fn, steam, QUIET = 250) => {
	const waiting = new steam.Map();
	let timer = 0,
		last = -Infinity;
	const next = () => {
		const [key, what] = waiting.entries().next().value;
		waiting.delete(key);
		last = steam.performance.now();
		timer = waiting.size ? steam.setTimeout(next, QUIET) : 0;
		fn(...what);
	};
	return {
		hear(...what) {
			const [first, all] = what,
				list = steam.Array.isArray(all),
				of = list ? "lists" : first?.remote_client_id,
				before = list && waiting.get(of);
			if (before) {
				/* The mark for "read all of it anew" stays. An older Steam hands over the games themselves, which name no
				 * computer. */
				what[0] = first || before[0];
				const each = [...before[1], ...all].map(it => [it?.remote_client_id, it]);
				if (each.every(([computer]) => computer !== undefined))
					what[1] = steam.Array.from(new steam.Map(each).values());
			}
			waiting.set(of, what);
			const wait = QUIET - (steam.performance.now() - last);
			if (!timer && wait <= 0) next();
			else timer ||= steam.setTimeout(next, wait);
		},
		end() {
			steam.clearTimeout(timer);
			waiting.clear();
		},
	};
};

const createFrameySteamData = function ({ window: steam, room, lend, note, headset = () => undefined }) {
	const STORES = [
		"App",
		"appStore",
		"appDetailsStore",
		"appInfoStore",
		"appAchievementProgressCache",
		"collectionStore",
		"downloadsStore",
		"friendStore",
		"loginStore",
		"settingsStore",
		"securitystore",
		"MainRunningApp",
		"NotificationStore",
		"SteamUIStore",
		"SuspendResumeStore",
		"SystemNetworkStore",
		"SystemPerfStore",
	];
	const READS =
		/^(?:Get|Is|Has|Find|get|is|has|find)(?![a-z])(?!\w*(?:OrCreate|And(?:Clear|Set|Delete|Remove)))|^B(?!Set|Add|Remove|Delete|Clear)[A-Z]/;
	const READS_TOO = new Set(
		(
			"forEach keys values entries next return toString toJSON propertyIsEnumerable " +
			"RequestAppDetails RequestIconDataForApp RequestCacheUpdate WaitForServicesInitialized"
		).split(" "),
	);
	const LISTENS = /^(?:RegisterFor\w+|observe_?|addListener|AddListener|subscribe|Subscribe)$/;
	const ENDS = ["unregister", "Unregister", "unsubscribe", "Unsubscribe"];
	const SECRET =
		/^Auth\.|^NotificationStore\.(?:m_|Get)|^App\.(?:m_)?cm\b|secret|passw|token|cd_?key|refresh_?info|steam_?guard/i;
	/* The last number that a person's account could have, so nobody has it. Plugins calculate with it, and some take 0 for
	 * "nobody": its short form is not 0. compat/decky_backend.py knows it too. */
	const PERSON =
		/friend|persona(?!l)|(?:player|nick)_?name|avatar|e_?mail|(?<!micro)phone_?num|steam_?id|account_?(?:id|name|balance)/i;
	const NUMBER = "76561202255233023",
		NAME = "player";
	const withoutPerson = text => text.replace(/\b7656\d{13}\b/g, NUMBER).replace(/[^\s"'<>()@]+@[^\s"'<>()@]+/g, "…");
	/* Calls that Steam no longer has, or may lose: what tells the same from the system, and in today's Steam. The last
	 * is what the call hands over: 1 is Steam's number for "through with it". */
	const OLD_CALLS = {
		"System.RegisterForOnSuspendRequest": ["onSleep", "RegisterForPrepareForSystemSuspendProgress"],
		"System.RegisterForOnResumeFromSuspend": ["onWake", "RegisterForResumeSuspendedGamesProgress"],
		"User.RegisterForPrepareForSystemSuspendProgress": ["onSleep", "", { state: 1 }],
		"User.RegisterForResumeSuspendedGamesProgress": ["onWake", "", { state: 1 }],
	};
	/* Everything else is handed over as it is: windows and their elements, bytes. Of a date the plugin gets a copy. */
	const VIEWED = /^\[object (?:Object|Array|Map|Set|Generator|(?:Array|Map|Set|Iterator)(?: Iterator| Helper)?)\]$/;
	const views = new WeakMap(), // Steam's object -> its view, always the same one
		behind = new WeakMap(), // a view -> Steam's object
		shared = new WeakMap(), // a call of Steam's -> the one that every view has for it
		dressed = new WeakMap(), // a plugin's function -> the one that Steam gets,
		told = new WeakMap(), // the one that Steam's program gets,
		toldName = new WeakMap(), // and the one that is told of the login
		listeners = new Set(),
		waiting = new Set();
	const kindOf = value => steam.Object.prototype.toString.call(value);

	/* ---------- refusing ---------- */

	const isPrivate = name => SECRET.test(name) || PERSON.test(name);
	/* A plugin may look at thousands of games, and all have the same names. */
	const known = new Map();
	function isPrivateAt(at, key) {
		let names = known.get(at);
		if (!names) {
			if (known.size > 500) known.clear();
			known.set(at, (names = new Map()));
		}
		let is = names.get(key);
		if (is === undefined) {
			if (names.size > 500) names.clear();
			names.set(key, (is = isPrivate(path(at, key))));
		}
		return is;
	}
	const refusal = name => {
		const words = isPrivate(name) ? "Framey does not hand this out" : "Framey cannot change this yet";
		note("refused", name);
		return new (room || steam).Error(words + ": " + name);
	};
	/* Steam's program answers later, and many plugins do not wait for it. So it says no later, too. */
	function refuseLater(name) {
		const no = (room || steam).Promise.reject(refusal(name));
		no.catch(() => {});
		return no;
	}

	/* ---------- who it is ---------- */

	/* What stands in the place of something about the person. Undefined: it is not there. */
	function instead(key, value) {
		if (typeof value === "string" && value)
			return /steam_?id/i.test(key) ? NUMBER : /(?:account|persona|player|nick)_?name/i.test(key) ? NAME : undefined;
		if (value === "") return value;
		if (steam.Array.isArray(value)) return new (room || steam).Array();
		return value && kindOf(value) === "[object Map]" ? new (room || steam).Map() : undefined;
	}
	/* What Steam's program says comes to the plugin as it is, without a view. Only what is about the person is taken out. */
	function plain(value, deep = 0) {
		if (value === null || typeof value !== "object") return value;
		const list = steam.Array.isArray(value);
		if (!list && kindOf(value) !== "[object Object]") return value;
		if (deep > 12) return undefined;
		let changed = false;
		const parts = [];
		for (const [key, one] of steam.Object.entries(value)) {
			const now = !list && PERSON.test(key) ? instead(key, one) : plain(one, deep + 1);
			changed ||= now !== one;
			if (list || now !== undefined) parts.push([key, now]);
		}
		if (!changed) return value;
		return list ? steam.Array.from(parts, part => part[1]) : steam.Object.fromEntries(parts);
	}
	/* A failure of Steam's as one of the room's own, without what its words say of the person. */
	function failed(error) {
		if (typeof error === "string") return withoutPerson(error);
		if (error === null || typeof error !== "object") return error;
		const parts = steam.Object.entries(plain({ ...error })).map(([key, one]) => [
			key,
			typeof one === "string" ? withoutPerson(one) : one,
		]);
		if (kindOf(error) === "[object Object]") return steam.Object.fromEntries(parts);
		const own = new (room || steam).Error(withoutPerson(String(error.message)));
		steam.Object.defineProperty(own, "name", { value: String(error.name), configurable: true, writable: true });
		return steam.Object.assign(own, steam.Object.fromEntries(parts));
	}
	function asking(ask) {
		try {
			return ask();
		} catch (error) {
			throw failed(error);
		}
	}
	/* This one says the name by itself. Plugins look whether there is one. */
	const LOGIN = "User.RegisterForLoginStateChange";
	const fromClient = (value, at) => (at === LOGIN && typeof value === "string" && value ? NAME : plain(value));

	/* ---------- from Steam to the plugin ---------- */

	/* `at` is where it was found, for example "appStore.m_mapApps". `client`: a part of SteamClient. */
	function show(value, at, client = false) {
		if (value === null || typeof value !== "object") return value;
		const known = views.get(value);
		if (known) return known;
		if (behind.has(value)) return value;
		const kind = kindOf(value);
		if (kind === "[object Promise]") return arriving(value, at, client);
		if (kind === "[object Date]") return new (room || steam).Date(value.getTime());
		if (!VIEWED.test(kind) || value.$$typeof) return value;
		const view = viewOf(value, at, client);
		views.set(value, view);
		behind.set(view, value);
		return view;
	}
	/* A promise of the room's own, so that a failure nobody waits for is told to the room and not to Steam. */
	function arriving(promise, at, client) {
		if (!room) return promise;
		return new room.Promise((yes, no) => {
			const cell = {
				yes(value) {
					waiting.delete(cell);
					yes(client ? plain(value) : show(value, at));
				},
				no(error) {
					waiting.delete(cell);
					no(failed(error));
				},
			};
			waiting.add(cell);
			promise.then(frameyArrives(cell, "yes"), frameyArrives(cell, "no"));
		});
	}

	/* ---------- from the plugin to Steam ---------- */

	/* Steam gets its own things as they are, and of the plugin's a copy: a kept one would keep the whole room. */
	function give(value, at, client, deep = 0) {
		if (typeof value === "function") return dress(value, at, client);
		if (value === null || typeof value !== "object") return value;
		if (behind.has(value)) return behind.get(value);
		const kind = kindOf(value);
		if (deep > 8 || (kind !== "[object Object]" && kind !== "[object Array]")) return deep > 8 ? undefined : value;
		const parts = steam.Object.entries(value).map(([key, one]) => [key, give(one, at, client, deep + 1)]);
		return kind === "[object Array]" ? steam.Array.from(parts, part => part[1]) : steam.Object.fromEntries(parts);
	}
	const seeing = (fn, at) =>
		function (...what) {
			const back = fn.apply(
				this,
				what.map(one => show(one, at)),
			);
			return behind.get(back) ?? back;
		};
	/* Steam calls it with its own objects; the plugin gets views of them, and Steam never gets a view back. What
	 * Steam's program tells was made for this one listener. */
	function dress(fn, at, client) {
		const known = !client ? dressed : at === LOGIN ? toldName : told;
		if (!known.has(fn))
			known.set(
				fn,
				lend(fn, "call", {
					in: one => (client ? fromClient(one, at) : show(one, at)),
					out: back => give(back, at, client),
				}),
			);
		return known.get(fn);
	}

	/* ---------- listening ---------- */

	function listen(start, at, after = () => {}) {
		const nothing = { unregister() {} };
		if (!room) return nothing;
		const got = start();
		const end =
			typeof got === "function" ? got : got && ENDS.map(name => got[name]).find(fn => typeof fn === "function");
		if (!end) return show(got, at);
		const stop = () => {
			if (!listeners.delete(stop)) return;
			after();
			try {
				end.call(got);
			} catch {
				note("goodbye", at);
			}
		};
		listeners.add(stop);
		return typeof got === "function" ? stop : steam.Object.fromEntries(ENDS.map(name => [name, stop]));
	}

	/* ---------- the views ---------- */

	/* A library has thousands of games, and every room may look at all of them. So a view is one small object that
	 * says what it stands for; what a view does, and the calls of Steam's classes, are there once. */
	function View(raw, at, client) {
		this.raw = raw;
		this.at = at;
		this.client = client;
		/* Steam's program and the stores themselves: their calls also work when a plugin keeps one without its object. */
		this.calls = client || STORES.includes(at) ? new Map() : null;
	}
	const LIST = steam.Symbol("list");
	const path = (at, key) => (at ? at + "." : "") + String(key);

	function callOf(object, fn, name, at, client) {
		const read = READS.test(name) || READS_TOO.has(name);
		return function (...given) {
			const self = behind.get(this) ?? object;
			if (isPrivate(at) || !(read || LISTENS.test(name))) {
				if (client) return refuseLater(at);
				throw refusal(at);
			}
			/* forEach calls back at once, so an error in there belongs to whoever called it. */
			const ready = given.map(one =>
				name === "forEach" && typeof one === "function" ? seeing(one, at) : give(one, at, client),
			);
			if (!read) {
				const calm =
					client && at.startsWith("Downloads.")
						? ready.map(one => typeof one === "function" && frameyCalm(one, steam))
						: [];
				return listen(
					() =>
						asking(() =>
							fn.apply(
								self,
								ready.map((one, n) => (calm[n] ? calm[n].hear : one)),
							),
						),
					at,
					() => calm.forEach(one => one && one.end()),
				);
			}
			const back = name === "forEach" ? fn.apply(self, ready) : asking(() => fn.apply(self, ready));
			/* What Steam's program answers was made for this one question. */
			return client && kindOf(back) !== "[object Promise]" ? plain(back) : show(back, at, client);
		};
	}
	function oldCall(at) {
		const user = steam.SteamClient?.User,
			[kind, name, given] = OLD_CALLS[at] ?? [],
			steams = typeof user?.[name] === "function";
		if (!kind || !(steams || headset())) return undefined;
		return fn =>
			listen(() => {
				const tell = frameyFirst(lend(fn), given, steam.performance);
				const fromSteam = () => user[name](frameyOnce(tell("steam", "system"), steam.performance));
				const system = headset()?.[kind](tell("system", "steam"));
				if (!system) return fromSteam();
				let other;
				try {
					other = steams && fromSteam();
					other?.catch?.(() => {});
				} catch {} // The system tells it all the same.
				const unregister = () => {
					system();
					other?.unregister?.();
				};
				return { unregister };
			}, at);
	}
	const hidden = ({ raw, at }, key) => {
		if (typeof key !== "string" || !isPrivateAt(at, key) || !(key in raw) || typeof raw[key] === "function")
			return false;
		return SECRET.test(path(at, key)) || instead(key, raw[key]) === undefined;
	};
	const missing = (view, key) => view.client && typeof key === "string" && /^[A-Z]/.test(key) && !(key in view.raw);
	function read(view, key) {
		const { raw, at, client, calls } = view;
		if (key === "constructor")
			return raw.constructor === steam.Object ? (room || steam).Object : steam.Function.prototype;
		const walks = key === steam.Symbol.iterator;
		if (typeof key === "symbol" && !walks && key !== steam.Symbol.toStringTag) return undefined;
		const person = typeof key === "string" && isPrivateAt(at, key);
		/* The line to Steam's servers. Some plugins look there for the name, and nothing else of it is there. */
		if (at === "App" && (key === "cm" || key === "m_cm") && raw[key])
			return steam.Object.assign(new (room || steam).Object(), { persona_name: NAME });
		if (person && hidden(view, key)) return void note("refused", path(at, key));
		const value = raw[key];
		if (person && typeof value !== "function") return instead(key, value);
		if (value === null || (typeof value !== "object" && typeof value !== "function" && value !== undefined))
			return value;
		if (typeof value === "function") {
			const kept = calls || shared;
			if (!kept.has(value)) {
				const name = walks ? "values" : String(key);
				kept.set(value, callOf(calls ? raw : undefined, value, name, path(at, name), client));
			}
			return kept.get(value);
		}
		if (!missing(view, key)) return show(value, path(at, key), client);
		const old = path(at, key);
		if (!calls.has(old)) calls.set(old, oldCall(old));
		if (!calls.get(old)) note("missing", old);
		return calls.get(old);
	}
	/* The browser must not find that a view says something else than the small object behind it. Every property is
	 * therefore said to be changeable, and changing it is what fails. */
	const about = (raw, key, value) => {
		const own = steam.Reflect.getOwnPropertyDescriptor(raw, key);
		return own && { value, writable: true, configurable: true, enumerable: own.enumerable };
	};
	const keysOf = raw => steam.Reflect.ownKeys(raw).filter(key => typeof key === "string");
	const noChange = {
		set(view, key) {
			throw refusal(path((view[LIST] || view).at || "SteamClient", key));
		},
		setPrototypeOf: () => false,
		preventExtensions: () => false,
	};
	noChange.defineProperty = noChange.deleteProperty = noChange.set;
	const FORMS = { "[object Map]": steam.Map, "[object Set]": steam.Set };
	const things = {
		...noChange,
		get: read,
		has: (view, key) => (key in view.raw && !hidden(view, key)) || (view.client && !!oldCall(path(view.at, key))),
		ownKeys: view => keysOf(view.raw).filter(key => !hidden(view, key)),
		getOwnPropertyDescriptor: (view, key) =>
			hidden(view, key) ? undefined : about(view.raw, key, typeof key === "string" ? read(view, key) : undefined),
		getPrototypeOf: view => (FORMS[kindOf(view.raw)] || steam.Object).prototype,
	};
	/* A list has the methods of the room's own lists. They read through the view, and those that change it fail. */
	const holds = (view, key) => typeof key === "string" && steam.Object.prototype.hasOwnProperty.call(view.raw, key);
	const one = (view, key) => show(view.raw[key], (view.each ||= view.at + "[]"));
	const lists = {
		...noChange,
		get: (base, key) => (holds(base[LIST], key) ? one(base[LIST], key) : base[key]),
		has: (base, key) => holds(base[LIST], key) || key in base,
		ownKeys: base => keysOf(base[LIST].raw),
		getOwnPropertyDescriptor(base, key) {
			const view = base[LIST];
			if (key === "length") return { value: view.raw.length, writable: true, enumerable: false, configurable: false };
			return holds(view, key) ? about(view.raw, key, one(view, key)) : undefined;
		},
	};
	function viewOf(raw, at, client) {
		const view = new View(raw, at, client);
		if (!steam.Array.isArray(raw)) return new steam.Proxy(view, things);
		const base = new (room || steam).Array();
		base[LIST] = view;
		return new steam.Proxy(base, lists);
	}

	const names = { SteamClient: () => show(steam.SteamClient, "", true) };
	for (const name of STORES) names[name] = () => show(steam[name], name);
	return Object.freeze({
		names,
		release() {
			for (const stop of [...listeners]) stop();
			for (const cell of waiting) cell.yes = cell.no = null;
			waiting.clear();
			room = null;
		},
	});
};
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameySteamData };
