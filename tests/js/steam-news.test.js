"use strict";
/* What a plugin's page hears of Steam's downloads and running games (fy-steam-news.js), and the same in a plugin's room
 * inside Steam (room-api.js). The service is made up: it answers when the test says so. */
const { t, run, assert, makeDom, json, TOK } = require("./api-fixture");
const { createFrameySteamNews } = require("../../fy-steam-news.js");

const later = () => new Promise(done => setImmediate(done));
const item = (appId, state, more) => ({ appId, name: "Invented Game " + appId, state, part: 0, bytes: 0, total: 9, speed: 0, seconds: null, ended: null, error: "", ...more });
const game = appId => ({ appId, name: "Invented Game " + appId });

/* A service with its questions, and a clock that stands still. */
function service() {
	const asked = [],
		rests = [];
	const world = { Promise, TypeError, Error, JSON, console: { error: e => rests.push(["error", e.message]) }, setTimeout: (fn, ms) => (rests.push([ms, fn]), rests.length), clearTimeout: () => {} };
	const ask = (method, arg) => new Promise((yes, no) => asked.push({ method, arg, yes, no }));
	let turn = 100;
	return {
		asked,
		rests,
		news: createFrameySteamNews({ ask, world }),
		async say(items) {
			asked.at(-1).yes({ ok: true, turn: ++turn, ...(items && { items }) });
			await later();
		},
		async refuse(code) {
			asked.at(-1).no(Object.assign(new Error(code), { code }));
			await later();
		},
	};
}
const listener = (kind, words) => {
	const heard = [];
	for (const word of words) kind.on(word, it => heard.push(Array.isArray(it) ? word : word + " " + it.appId));
	return heard;
};

t("steam news: nobody listens, nothing is asked", async () => {
	const s = service();
	await later();
	assert.equal(s.asked.length, 0);
});

t("steam news: a download begins, is paused, goes on and is done, each told once", async () => {
	const s = service();
	const heard = listener(s.news.downloads, ["begun", "done", "failed", "change"]);
	assert.deepEqual([s.asked.length, s.asked[0].method, s.asked[0].arg], [1, "steam_news", { what: "downloads", turn: null }]);
	await s.say([item(1, "waiting"), item(2, "done", { ended: 5 })]);
	assert.deepEqual(heard.splice(0), ["change"], "what was there before did not happen now");
	assert.equal(s.asked.at(-1).arg.turn, 101);
	await s.say([item(1, "loading"), item(2, "done", { ended: 5 })]);
	assert.deepEqual(heard.splice(0), ["begun 1", "change"]);
	await s.say([item(1, "loading", { part: 0.5 })]);
	await s.say([item(1, "paused", { part: 0.5 })]);
	await s.say([item(1, "loading", { part: 0.6 })]);
	assert.deepEqual(heard.splice(0), ["change", "change", "change"]);
	await s.say([item(1, "done", { ended: 9 })]);
	assert.deepEqual(heard.splice(0), ["done 1", "change"]);
	await s.say([item(1, "done", { ended: 20 }), item(3, "done", { ended: 21 })]);
	assert.deepEqual(heard.splice(0), ["done 1", "done 3", "change"], "so small that nobody saw it load");
});

t("steam news: failed, tried again, taken away, begun anew", async () => {
	const s = service();
	const heard = listener(s.news.downloads, ["begun", "done", "failed"]);
	await s.say([item(1, "loading"), item(2, "paused")]);
	await s.say([item(1, "failed", { error: "made up" }), item(2, "loading")]);
	assert.deepEqual(heard.splice(0), ["failed 1"]);
	await s.say([item(1, "loading"), item(2, "loading")]);
	await s.say([item(1, "loading")]);
	await s.say([item(1, "loading"), item(2, "loading")]);
	assert.deepEqual(heard, ["begun 1", "begun 2"]);
});

t("steam news: a game starts and ends", async () => {
	const s = service();
	const heard = listener(s.news.games, ["started", "ended"]);
	await s.say([game(1)]);
	await s.say([game(2)]);
	await s.say([]);
	assert.deepEqual(heard, ["ended 1", "started 2", "ended 2"]);
});

t("steam news: whoever comes later hears at once how it is, and one mistake is its own", async () => {
	const s = service();
	s.news.games.on("change", () => { throw new Error("my own mistake"); });
	await s.say([game(1)]);
	const heard = [];
	s.news.games.on("change", all => heard.push(json(all)));
	await later();
	assert.deepEqual(heard, [[game(1)]]);
	await s.say(null); // Nothing new for a while.
	await s.say([game(1)]); // Framey was started anew.
	assert.equal(heard.length, 1);
	assert.deepEqual(s.rests, [["error", "my own mistake"]]);
	assert.throws(() => s.news.games.on("change", 5), /function/);
	assert.throws(() => s.news.games.on("begun", () => {}), /change, started, ended/);
});

t("steam news: the last listener goes, and no question follows", async () => {
	const s = service();
	const one = s.news.games.on("started", () => assert.fail("nobody listens"));
	const two = s.news.games.on("ended", () => {});
	one();
	await s.say([]);
	assert.equal(s.asked.length, 2, "one of two is left");
	two();
	await s.say([game(1)]);
	assert.equal(s.asked.length, 2);
	const heard = listener(s.news.games, ["started"]);
	assert.equal(s.asked.length, 3);
	await s.say([game(1)]);
	assert.deepEqual(heard, [], "it ran before anybody listened");
});

t("steam news: a page that comes and goes leaves one question open, not one each time", async () => {
	const s = service(),
		heard = [];
	const open = () => s.news.downloads.on("change", all => heard.push(all.length));
	open()();
	await s.say([item(1, "loading")]);
	let off = open();
	await s.say([item(1, "loading")]);
	for (let n = 0; n < 200; n++) {
		off();
		off = open();
	}
	await later();
	assert.ok(s.asked.length <= 3, s.asked.length + " questions");
	assert.equal(heard.at(-1), 1, "who comes back hears at once how it is");
	await s.say([item(1, "loading"), item(2, "waiting")]);
	assert.equal(heard.at(-1), 2);
	assert.equal(heard.filter(it => it === 2).length, 1);
	off();
	const asked = s.asked.length;
	await s.say([item(1, "done", { ended: 5 })]);
	assert.equal(s.asked.length, asked, "nobody listens any more");
	/* The same while it waits to ask again. */
	open();
	await s.refuse("steam_unavailable");
	const before = s.asked.length;
	off = open();
	s.news.downloads.on("done", () => {});
	assert.equal(s.asked.length, before);
});

t("steam news: without Steam it asks again, ever more slowly; a Steam that has changed is left alone", async () => {
	const s = service();
	const heard = listener(s.news.games, ["change"]);
	for (const ms of [2000, 10000, 30000, 60000, 60000]) {
		await s.refuse("steam_unavailable");
		assert.equal(s.rests.at(-1)[0], ms);
		s.rests.at(-1)[1]();
		await later();
	}
	await s.say([game(1)]);
	assert.deepEqual(heard, ["change"]);
	for (let n = 0; n < 3; n++) {
		const before = s.asked.length;
		await s.refuse("missing");
		if (n === 2) assert.equal(s.asked.length, before);
		else {
			s.rests.at(-1)[1]();
			await later();
		}
	}
	const asked = s.asked.length;
	await later();
	assert.equal(s.asked.length, asked, "quiet");
});

t("steam news: how it is now, or why not", async () => {
	const s = service();
	const now = s.news.downloads.now();
	await s.say([item(1, "loading")]);
	assert.equal((await now)[0].name, "Invented Game 1");
	const no = s.news.downloads.now();
	s.refuse("missing");
	await assert.rejects(no, { code: "missing" });
	const late = s.news.downloads.now();
	s.say(null);
	await assert.rejects(late, { code: "timeout" });
	s.news.close();
	await assert.rejects(s.news.downloads.now(), { code: "disposed" });
	assert.equal(typeof s.news.games.on("change", () => {}), "function");
	assert.equal(s.asked.length, 3);
});

t("steam news: in Framey's window, beside what was there, until the plugin ends", async () => {
	const e = makeDom({ loadFiles: ["fy-api.js", "fy-steam-asks.js", "fy-steam-news.js"] });
	const { steam } = e.plugin("lamp");
	assert.deepEqual(Object.keys(steam).sort(), ["downloads", "games", "notify", "open", "read"]);
	assert.equal(e.sent("steam_news").length, 0);
	steam.games.on("started", () => {});
	await later();
	assert.deepEqual(json(e.sent("steam_news").map(x => x.arg)), [{ what: "games", turn: null, pid: "lamp" }]);
	e.window.Framey.dispose("lamp", TOK);
	assert.equal(typeof steam.games.on("started", () => {}), "function");
	await later();
	assert.equal(e.sent("steam_news").length, 1);
});

t("steam news: in a room inside Steam", async () => {
	globalThis.createFrameySteamNews = createFrameySteamNews;
	globalThis.createFrameyHeadset = require("../../fy-headset.js").createFrameyHeadset;
	const { createFrameyRoomApi } = require("../../inside_steam/room-api.js");
	const sent = [];
	const room = createFrameyRoomApi({ id: "lamp", key: "k", world: globalThis, send: text => sent.push(JSON.parse(text)) });
	const heard = listener(room.api.steam.games, ["started"]);
	const answer = async out => (room.hear(JSON.stringify({ n: sent.at(-1).n, out })), await later());
	assert.deepEqual([sent[0].core, sent[0].a], ["steam_news", { what: "games", turn: null }]);
	await answer({ ok: true, turn: 1, items: [] });
	await answer({ ok: true, turn: 2, items: [game(1)] });
	assert.deepEqual(heard, ["started 1"]);
	const before = sent.length;
	room.close();
	await later();
	assert.equal(sent.length, before);
});

run();
