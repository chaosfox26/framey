/* What a plugin hears of Steam: its downloads, and the games that run. The service has it from Steam (fy_steam_news.py) and
 * answers a question as soon as something is newer than what this page has. So a question is open only while a plugin has a
 * listener. The same code serves Framey's window (the end of this file) and a plugin's room inside Steam (room-api.js).
 *
 * createFrameySteamNews({ ask, world }) -> { downloads, games, close }
 *   downloads.now(), games.now() -> how it is now. Rejects with a code when Steam cannot say.
 *   downloads.on(what, fn)       -> "change" (at once how it is now, and then each time), "begun", "done" and "failed"
 *   games.on(what, fn)           -> "change", "started" and "ended". Each gives back what ends it.
 *   ask(method, arg)             -> asks the service, and rejects when it says no
 *   close()                      -> nothing is heard any more */
const createFrameySteamNews = function ({ ask, world }) {
	const { Promise, TypeError, Error } = world;
	const AGAIN = [2000, 10000, 30000, 60000];
	const LASTING = 3; // So often Steam may say that it has changed. An update of Framey is needed then.
	let closed = false;

	/* What happened between two lists. `under` are the downloads that have begun and are not over, so that going on after a
	 * pause is no new beginning. */
	function downloadsOf(before, now, under) {
		const was = new Map(before.map(it => [it.appId, it])),
			said = [];
		for (const it of now) {
			const old = was.get(it.appId);
			if (it.state === "loading" && !under.has(it.appId)) {
				under.add(it.appId);
				said.push(["begun", it]);
			}
			if (it.state !== "done" && it.state !== "failed") continue;
			under.delete(it.appId);
			if (old?.state !== it.state || old.ended !== it.ended) said.push([it.state, it]);
		}
		for (const appId of under) if (!now.some(it => it.appId === appId)) under.delete(appId);
		return said;
	}
	const begunIn = now => new Set(now.filter(it => it.state === "loading" || it.state === "paused").map(it => it.appId));
	function gamesOf(before, now) {
		const without = (these, others) => these.filter(it => !others.some(other => other.appId === it.appId));
		return [...without(before, now).map(it => ["ended", it]), ...without(now, before).map(it => ["started", it])];
	}

	function kind(what, words, happened) {
		const ears = new Map(words.map(word => [word, new Set()]));
		let known = null,
			under = null,
			round = 0,
			running = false,
			resting = false,
			timer;
		const wanted = () => !closed && [...ears.values()].some(all => all.size);
		const tellSafely = (fn, value) => {
			try {
				fn(value);
			} catch (error) {
				world.console?.error(error); // The plugin's own mistake. The others still hear it.
			}
		};
		const tell = (word, value) => {
			for (const one of [...ears.get(word)]) if (ears.get(word).has(one)) tellSafely(one.fn, value);
		};
		const same = (a, b) => world.JSON.stringify(a) === world.JSON.stringify(b);
		const frozen = items => Object.freeze(items.map(it => Object.freeze(it)));
		function hear(items) {
			const now = frozen(items),
				before = known;
			if (before && same(before, now)) return;
			known = now;
			under ??= begunIn(now);
			for (const [word, it] of before ? happened(before, now, under) : []) tell(word, it);
			tell("change", now);
		}
		const rest = ms => new Promise(done => (timer = world.setTimeout(done, ms)));
		async function follow() {
			const mine = ++round;
			let turn = null,
				tries = 0,
				lasting = 0;
			running = true;
			known = under = null;
			while (wanted() && mine === round) {
				try {
					const said = await ask("steam_news", { what, turn });
					if (mine !== round || !wanted()) break;
					turn = said.turn;
					tries = lasting = 0;
					if (said.items) hear(said.items);
				} catch (error) {
					if (mine !== round || !wanted()) break;
					if (!["steam_unavailable", "busy"].includes(error?.code) && ++lasting >= LASTING) break;
					resting = true;
					await rest(AGAIN[Math.min(tries++, AGAIN.length - 1)]);
					if (mine === round) resting = false;
				}
			}
			if (mine === round) running = false;
		}
		const api = Object.freeze({
			now: () =>
				closed
					? Promise.reject(Object.assign(new Error("module disposed"), { code: "disposed" }))
					: ask("steam_news", { what, turn: null }).then(said => {
							if (!said?.items) throw Object.assign(new Error("Steam did not answer in time"), { code: "timeout" });
							return frozen(said.items);
						}),
			on(word, fn) {
				if (typeof fn !== "function") throw new TypeError("This needs a function");
				if (!ears.has(word)) throw new TypeError("This can only be one of: " + words.join(", "));
				if (closed) return () => {};
				const one = { fn };
				ears.get(word).add(one);
				if (!running) follow();
				else if (word === "change" && known) {
					const now = known;
					Promise.resolve().then(() => ears.get(word).has(one) && known === now && tellSafely(fn, now));
				}
				return () => {
					ears.get(word).delete(one);
					if (!wanted()) stop();
				};
			},
		});
		/* The question that is still open is answered within half a minute. Whoever listens again before that goes on with it:
		 * a page that comes and goes would otherwise leave one each time, and the service takes only a few. */
		function stop() {
			if (!resting) return;
			round++;
			running = resting = false;
			world.clearTimeout(timer);
		}
		return {
			api,
			close() {
				for (const all of ears.values()) all.clear();
				stop();
			},
		};
	}
	const downloads = kind("downloads", ["change", "begun", "done", "failed"], downloadsOf),
		games = kind("games", ["change", "started", "ended"], gamesOf);
	return Object.freeze({
		downloads: downloads.api,
		games: games.api,
		close() {
			closed = true;
			downloads.close();
			games.close();
			ask = () => Promise.reject(new TypeError("closed"));
		},
	});
};
if (typeof __FY !== "undefined")
	(() => {
		const privateApi = __FY && __FY._k && __FY._k(typeof __fyt === "string" ? __fyt : "");
		if (!privateApi || !Array.isArray(__FY.ext) || Object.isFrozen(__FY.ext)) return;
		__FY.ext.push((api, p, res) => {
			const { id } = api,
				mine = createFrameySteamNews({ ask: (method, arg) => api._rpc(method, { ...arg, pid: id }), world: window });
			api.steam = Object.freeze({ ...api.steam, downloads: mine.downloads, games: mine.games });
			res.push(mine.close);
		});
	})();
if (typeof module !== "undefined" && module.exports) module.exports = { createFrameySteamNews };
