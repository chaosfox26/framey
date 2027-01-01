"use strict";
/* Runs the questions of fy_steam_data.news() in a made-up Steam page. test_fy_steam_news_page.py gives the questions and
 * reads what comes back. Everything in here is made up; the forms are those of Steam's own files, seen on 31 December 2026. */
const vm = require("vm");
const ask = JSON.parse(require("fs").readFileSync(0, "utf8"));
const rest = ms => new Promise(done => setTimeout(done, ms));

const ears = { items: new Set(), overview: new Set(), games: new Set() };
const hears = name => fn => {
	ears[name].add(fn);
	return { unregister: () => ears[name].delete(fn) };
};
const say = name => [...ears[name]].forEach(fn => fn());
const count = () => ears.items.size + ears.overview.size + ears.games.size;
const progress = (now, total) => [0, 1, 2, 3].map(n => ({ bytes_in_progress: n === 2 ? now : 7, bytes_total: n === 2 ? total : 7 }));
const item = (appid, more) => ({
	appid, active: false, completed: false, completed_time: 0, deferred_time: 0, paused: false, queue_index: 1, update_result: 0, update_error: "",
	overall_percent_complete: 0, update_type_info: [{ progress: progress(10, 40) }, { progress: progress(0, 0) }, { progress: progress(5, 20) }], ...more,
});
const none = { paused: false, update_appid: 0, update_network_bytes_per_second: 0, overall_percent_complete: 0, overall_estimated_time_remaining_sec: -1 };
const names = new Map([[700101, "Invented Game A"], [700102, "Invented Game B"]]);
const store = { m_DownloadItems: new Map([["0", []], ["55", [item(700199)]]]), m_DownloadOverview: new Map([["0", { ...none }]]) };
const window = {
	appStore: { GetAppOverviewByAppID: id => (names.has(id) ? { appid: id, display_name: names.get(id) } : null) },
	downloadsStore: store,
	SteamUIStore: { RunningApps: [] },
	SteamClient: {
		Downloads: { RegisterForDownloadItems: hears("items"), RegisterForDownloadOverview: hears("overview") },
		GameSessions: { RegisterForAppLifetimeNotifications: hears("games") },
	},
};
const run = (what, seen = 0) => vm.runInNewContext(ask[what].replaceAll("987654321", String(seen)), { window, setTimeout });
const put = (items, now = none) => (store.m_DownloadItems.set("0", items), store.m_DownloadOverview.set("0", now));

(async () => {
	const out = {};
	out.empty = await run("downloads");
	put(
		[
			item(700101, { active: true, queue_index: 0 }), item(700102, { paused: true }), item(700103), item(700104, { queue_index: -1, deferred_time: 1900000000 }),
			item(700105, { completed: true, completed_time: 1800000000, queue_index: -1 }), item(700106, { update_result: 9, update_error: "made up", paused: true }),
			item(700107, { update_result: 2, paused: true }), item(700108, { queue_index: -1 }),
		],
		{ ...none, update_appid: 700101, overall_percent_complete: 25, update_network_bytes_per_second: 3000000, overall_estimated_time_remaining_sec: 90 },
	);
	out.all = await run("downloads");
	out.left = count();
	put([item(700101, { active: true })], { ...none, paused: true, update_appid: 700101, update_network_bytes_per_second: 9 });
	out.stopped = await run("downloads");

	/* It waits until something is different. */
	const waiting = run("downloads", out.stopped.seen);
	await rest(20);
	out.heard = count();
	say("overview");
	await rest(60);
	out.still = count();
	put([item(700101, { completed: true, completed_time: 5 })]);
	say("items");
	out.done = await waiting;
	out.after = count();
	out.nothing = await run("short", out.done.seen);
	out.end = count();

	out.idle = await run("games");
	const playing = run("games", out.idle.seen);
	await rest(20);
	say("games");
	window.SteamUIStore.RunningApps = [{ appid: 700102 }]; // Steam's own page hears it after us.
	out.playing = await playing;

	delete store.m_DownloadItems;
	out.missing = await run("downloads");
	window.SteamUIStore.RunningApps = [{ appid: 700102 }];
	window.SteamClient.GameSessions = {};
	out.changed = await run("games", out.playing.seen);
	console.log(JSON.stringify(out));
	process.exit(0);
})();
