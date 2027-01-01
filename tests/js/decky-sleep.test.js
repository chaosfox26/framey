"use strict";
/* A Decky plugin in Framey's window hears sleep and waking through the names that Steam has for it (decky-sleep.js). */
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createFrameyDeckySleep } = require("../../decky_runtime/compat/decky-sleep.js");

function made(withHeadset = true) {
	const ears = { onSleep: new Set(), onWake: new Set() },
		asked = [];
	const on = kind => fn => {
		ears[kind].add(fn);
		return () => ears[kind].delete(fn);
	};
	const absent = name =>
		new Proxy(function () {}, {
			get(_, key) {
				asked.push(name + "." + String(key));
				return /^Register/.test(key) ? undefined : absent(name + "." + key);
			},
		});
	const headset = withHeadset ? { onSleep: on("onSleep"), onWake: on("onWake") } : undefined;
	const sleep = createFrameyDeckySleep({ headset, absent });
	return { ...sleep, ears, asked, say: kind => [...ears[kind]].map(fn => fn(60)) };
}

test("the four calls answer from the system, with Steam's arguments and an unregister", () => {
	const { client, ears, asked, say } = made(),
		heard = [];
	const calls = [
		client.System.RegisterForOnSuspendRequest((...what) => heard.push(["sleep", ...what])),
		client.System.RegisterForOnResumeFromSuspend((...what) => heard.push(["wake", ...what])),
		client.User.RegisterForPrepareForSystemSuspendProgress((...what) => heard.push(["step", ...what])),
		client.User.RegisterForResumeSuspendedGamesProgress((...what) => heard.push(["back", ...what])),
	];
	say("onSleep");
	say("onWake");
	assert.deepEqual(heard, [["sleep"], ["step", { state: 1 }], ["wake"], ["back", { state: 1 }]]);
	calls[0].unregister();
	calls[0].unregister();
	calls[1].Unregister();
	assert.deepEqual([ears.onSleep.size, ears.onWake.size], [1, 1]);
	assert.deepEqual(asked, [], "nothing of this counts as missing");
	assert.ok("RegisterForOnSuspendRequest" in client.System && "System" in client);
});

test("what the plugin saves first is waited for, and nobody listens after its end", async () => {
	const { client, ears, say, end } = made();
	client.System.RegisterForOnSuspendRequest(async () => "saved");
	assert.deepEqual(await Promise.all(say("onSleep")), ["saved"]);
	assert.equal(typeof client.System.RegisterForOnSuspendRequest("no function").unregister, "function");
	end();
	end();
	assert.equal(ears.onSleep.size, 0);
});

test("everything else of SteamClient is absent as before, and so is all of it without that part of Framey", () => {
	const { client, asked } = made();
	assert.equal(client.System.RegisterForSomethingElse, undefined);
	void client.Apps.AddShortcut;
	assert.deepEqual(asked, ["SteamClient.System.RegisterForSomethingElse", "SteamClient.Apps", "SteamClient.Apps.AddShortcut"]);
	const without = made(false);
	assert.equal(without.client.System.RegisterForOnSuspendRequest, undefined);
	without.end();
});

test("a game that starts and ends is told in Steam's words, until the plugin ends", () => {
	const games = { started: new Set(), ended: new Set() };
	const on = (word, fn) => (games[word].add(fn), () => games[word].delete(fn));
	const say = (word, appId) => [...games[word]].forEach(fn => fn({ appId, name: "Invented Game" }));
	const headset = { onSleep: () => () => {}, onWake: () => () => {} };
	const { client, end } = createFrameyDeckySleep({ headset, steam: { games: { on } }, absent: () => ({}) });
	const heard = [];
	const one = client.GameSessions.RegisterForAppLifetimeNotifications(it => heard.push(it));
	client.GameSessions.RegisterForAppLifetimeNotifications(it => heard.push(it.bRunning));
	say("started", 700101);
	assert.deepEqual(heard.splice(0), [{ unAppID: 700101, nInstanceID: 0, bRunning: true }, true]);
	one.unregister();
	say("ended", 700101);
	assert.deepEqual(heard, [false]);
	end();
	assert.deepEqual([games.started.size, games.ended.size], [0, 0]);
	const older = createFrameyDeckySleep({ headset, steam: {}, absent: name => ({ absent: name }) });
	assert.equal(older.client.GameSessions, undefined);
});
