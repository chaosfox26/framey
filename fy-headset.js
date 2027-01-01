/* What a plugin hears of the headset itself: it goes to sleep, wakes up, comes on or off the charger, has a network.
 * The service has it from the system and tells every plugin that wants it (fy_headset.py). Steam's pages have no part in
 * it. The same code serves Framey's window (the end of this file) and a plugin's room inside Steam (room-api.js).
 *
 * createFrameyHeadset({ ask, world }) -> { api, hear, close }
 *   api          -> onSleep(fn), onWake(fn), onPower(fn), onNetwork(fn), each gives back what ends it; and state()
 *   ask(method, arg) -> asks the service, and rejects when it says no
 *   hear(news)   -> news from the service. It learns when the functions are through, so that sleep waits no longer.
 *   close()      -> nothing is heard any more. Gives whether the service still thinks that somebody listens. */
const createFrameyHeadset = function ({ ask, world }) {
	const { Promise, TypeError } = world;
	const ears = { sleep: new Set(), wake: new Set(), power: new Set(), network: new Set() };
	const AGAIN = [1000, 5000, 30000];
	let wanted = "",
		refused = false,
		tries = 0,
		again,
		due = false,
		closed = false;
	const kinds = () => Object.keys(ears).filter(kind => ears[kind].size);
	/* Several at once, as most plugins begin, are one question. */
	const say = () => {
		due = false;
		const now = kinds().join();
		if (closed || (now === wanted && !refused)) return;
		world.clearTimeout(again);
		[wanted, refused] = [now, false];
		ask("headset_listen", { kinds: kinds() }).then(
			() => (tries = 0),
			() => {
				/* Framey can be busy when many plugins start together. If that part is missing, state() says so. */
				if (closed || now !== wanted || tries === AGAIN.length) return;
				refused = true;
				again = world.setTimeout(say, AGAIN[tries++]);
			},
		);
	};
	const changed = () => {
		if (due) return;
		due = true;
		Promise.resolve().then(say);
	};
	const on = kind => fn => {
		if (typeof fn !== "function") throw new TypeError("This needs a function");
		if (closed) return () => {};
		const mine = { fn };
		ears[kind].add(mine);
		changed();
		return () => {
			if (ears[kind].delete(mine)) changed();
		};
	};
	const known = (value, kind) => (typeof value === kind ? value : null);
	const api = Object.freeze({
		onSleep: on("sleep"),
		onWake: on("wake"),
		onPower: on("power"),
		onNetwork: on("network"),
		state: () =>
			ask("headset_state", {}).then(
				now => ({
					sleep: now?.sleep === true,
					plugged: known(now?.plugged, "boolean"),
					charge: known(now?.charge, "number"),
					online: known(now?.online, "boolean"),
				}),
				() => ({ sleep: false, plugged: null, charge: null, online: null }),
			),
	});
	return Object.freeze({
		api,
		hear({ kind, value, number }) {
			if (closed || !ears[kind]) return;
			let error = "";
			const calls = [...ears[kind]].map(({ fn }) =>
				new Promise(done => done(fn(value && typeof value === "object" ? { ...value } : value))).catch(
					why => void (error ||= String(why?.message ?? why).slice(0, 300) || "failed"),
				),
			);
			Promise.all(calls).then(() => !closed && ask("headset_heard", { number, error }).catch(() => {}));
		},
		close() {
			closed = true;
			for (const kind of Object.keys(ears)) ears[kind].clear();
			ask = () => Promise.reject(new TypeError("closed"));
			return wanted !== "";
		},
	});
};
if (typeof __FY !== "undefined")
	(() => {
		const privateApi = __FY && __FY._k && __FY._k(typeof __fyt === "string" ? __fyt : "");
		if (!privateApi?.listen || !Array.isArray(__FY.ext) || Object.isFrozen(__FY.ext)) return;
		const all = new Map();
		privateApi.listen("headset", news => all.get(news.to)?.hear(news));
		__FY.ext.push((api, p, res, io) => {
			const { id } = api,
				mine = createFrameyHeadset({ ask: (method, arg) => api._rpc(method, { ...arg, pid: id }), world: window });
			all.set(id, mine);
			api.headset = mine.api;
			res.push(() => {
				/* The next page of this plugin can have the same key. Without this word Framey would go on waiting for this one
				 * before every sleep. A room inside Steam need not say it: the service knows which rooms are open. */
				if (mine.close()) io.post("headset_listen", { kinds: [], pid: id });
				if (all.get(id) === mine) all.delete(id);
			});
		});
	})();
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameyHeadset };
