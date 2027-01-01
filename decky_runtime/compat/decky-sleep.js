/* The parts of SteamClient that tell when the headset sleeps and wakes, and when a game starts and ends, for a Decky plugin
 * in Framey's window. Sleep comes from the system (fy_headset.py), games from Steam (fy_steam_news.py). Everything else of
 * SteamClient stays absent there, and is reported.
 *
 * createFrameyDeckySleep({ headset, steam, absent }) -> { client, end }
 *   headset -> api.headset. A Framey from before has none, and then all of it is absent as it was.
 *   steam   -> api.steam, whose `games` tells of those that run
 *   client  -> what the plugin gets as SteamClient
 *   end()   -> every listener is gone */
const createFrameyDeckySleep = function ({ headset, steam, absent }) {
	const ends = new Set();
	const until = off => {
		ends.add(off);
		const stop = () => {
			if (ends.delete(off)) off();
		};
		return { unregister: stop, Unregister: stop };
	};
	/* What the plugin gives back is waited for, so that it can save something first. In Steam nobody waits. */
	const listen = (kind, ...given) =>
		function (fn) {
			return until(typeof fn === "function" ? headset[kind](() => fn(...given)) : () => {});
		};
	/* In Steam's words. Which of several copies of a game it is, is not known here. */
	function games(fn) {
		if (typeof fn !== "function") return until(() => {});
		const say = bRunning => it => fn({ unAppID: it.appId, nInstanceID: 0, bRunning });
		const offs = [steam.games.on("started", say(true)), steam.games.on("ended", say(false))];
		return until(() => offs.forEach(off => off()));
	}
	/* 1 is Steam's number for "through with it", the last of its steps. */
	const DONE = Object.freeze({ state: 1 });
	const parts = {
		System: {
			RegisterForOnSuspendRequest: listen("onSleep"),
			RegisterForOnResumeFromSuspend: listen("onWake"),
		},
		User: {
			RegisterForPrepareForSystemSuspendProgress: listen("onSleep", DONE),
			RegisterForResumeSuspendedGamesProgress: listen("onWake", DONE),
		},
	};
	if (steam?.games) parts.GameSessions = { RegisterForAppLifetimeNotifications: games };
	const over = (name, own) =>
		new Proxy(absent(name), {
			get: (away, key) => (Object.hasOwn(own, key) ? own[key] : away[key]),
			has: (away, key) => Object.hasOwn(own, key) || key in away,
		});
	if (!headset) return { client: absent("SteamClient"), end() {} };
	for (const name of Object.keys(parts)) parts[name] = over("SteamClient." + name, parts[name]);
	return {
		client: over("SteamClient", parts),
		end() {
			for (const off of ends) off();
			ends.clear();
		},
	};
};
if (typeof module === "object" && module && module.exports) module.exports = { createFrameyDeckySleep };
