"use strict";
// The parts that Framey made by hand for the searches of Decky plugins: sounds, the page that Steam shows, sleep and
// wake. Each only tells, or plays a sound of Steam's own, and all of it ends with the plugin's room. The plugins'
// ways of asking are made-up twins of those in the store (read on 28 December 2026).
const { test } = require("node:test"),
	assert = require("node:assert/strict");
const { open: openRoom, TABLE } = require("./steam-names-fixture.cjs");

/* Many plugins bring this helper. */
const SEEK = `var seek = property => DFL.findModuleChild(m => {
	if (typeof m !== "object") return undefined;
	for (let prop in m) { try { if (m[prop][property]) return m[prop]; } catch { return undefined; } }
});`;
const open = options => {
	const e = openRoom(options);
	e.run(SEEK);
	return e;
};
const AUDIO = [
	`DFL.findModuleExport(e => e.GamepadUIAudio).GamepadUIAudio`,
	`DFL.findModuleChild(m => { if (typeof m !== "object") return undefined; for (let prop in m) if (m[prop]?.GamepadUIAudio) return m[prop].GamepadUIAudio; })`,
];
const HISTORY = [
	`DFL.findModuleExport(e => e?.m_history !== undefined)?.m_history`,
	`DFL.findModuleChild(m => { if (typeof m !== "object" || m === null) return undefined; for (const prop in m) { const module = m[prop]; if (module?.m_history) return module.m_history; } return undefined; })`,
];
const SLEEP = [
	`DFL.findModuleExport(e => e?.RegisterForNotifyResumeFromSuspend && e?.RegisterForNotifyRequestSuspend)`,
	`DFL.findModuleExport(e => e && typeof e === "object" && typeof e.RegisterForNotifyResumeFromSuspend === "function" && typeof e.RegisterForNotifyRequestSuspend === "function")`,
	`DFL.findVar(e => { if (e?.RegisterForNotifyResumeFromSuspend) return e; })`,
	`seek("RegisterForNotifyResumeFromSuspend")`,
];

/* ---------- sounds ---------- */

test("a plugin plays Steam's own sounds, in every way that plugins ask for them", () => {
	for (const search of AUDIO) {
		const { steam, run, missed } = open();
		run(`const audio = ${search};
			audio.AudioPlaybackManager.PlayAudioURL("/sounds/deck_ui_misc_01.wav");
			audio.AudioPlaybackManager.PlayAudioURL("https://steamloopback.host/sounds/steam_at_mention.m4a");
			audio.PlayNavSound(6);`);
		assert.deepEqual([...steam.said], ["play /sounds/deck_ui_misc_01.wav", "play /sounds/steam_at_mention.m4a", "sound 6"]);
		assert.deepEqual(missed, []);
	}
});

test("no other address is fetched, and the report hears of it", () => {
	const { steam, run, refused } = open();
	const others = [
		"https://example.org/a.wav",
		"https://steamloopback.host.example.org/sounds/a.wav",
		"/sounds/../library.js",
		"/sounds/a.wav?token=1",
		"/other/a.wav",
		"data:audio/wav;base64,AAAA",
		"",
	];
	run(`const { AudioPlaybackManager } = ${AUDIO[0]};
		for (const it of [...${JSON.stringify(others)}, undefined, null, 7, {}, { toString() { throw new Error("mine"); } }]) AudioPlaybackManager.PlayAudioURL(it);`);
	assert.deepEqual([...steam.said], []);
	assert.equal(refused.length, 12);
	assert.equal(refused[0], "Steam's sounds: a sound that is not Steam's own");
});

test("only the numbers of Steam's sounds are played, and a sound that fails stays Steam's matter", () => {
	const { steam, run } = open();
	run(`const audio = ${AUDIO[0]};
		for (const it of [-1, 999, 1.5, "6", undefined, {}]) audio.PlayNavSound(it);
		audio.AudioPlaybackManager.PlayAudioURL("/sounds/broken.wav"); audio.PlayNavSound(0);`);
	assert.deepEqual([...steam.said], ["play /sounds/broken.wav", "sound 0"]);
});

test("the numbers of the sounds are Steam's, both ways round", () => {
	const { run, missed } = open();
	assert.equal(run(`const map = seek("ToastMisc"); map.ToastMisc + map[6] + map.LaunchGame + map[28]`), "6ToastMisc0Screenshot");
	assert.deepEqual(missed, []);
});

/* ---------- the page that Steam shows ---------- */

test("a plugin hears each new page, and reads the present one", () => {
	for (const search of HISTORY) {
		const { steam, run, missed } = open();
		run(`const way = ${search}; globalThis.told = [way.location.pathname]; globalThis.stop = way.listen(info => told.push(info.pathname));`);
		steam.turn("/library/app/10");
		run(`told.push("now " + ${search}.location.pathname)`);
		run(`stop(); stop();`);
		steam.turn("/library/app/20");
		assert.deepEqual([...run(`told`)], ["/library/home", "/library/app/10", "now /library/app/10"]);
		assert.equal(steam.count(), 0);
		assert.deepEqual(missed, []);
	}
});

test("the address is all there is: no way to turn the page, and nothing that Steam keeps with it", () => {
	const { steam, run } = open();
	assert.deepEqual([...run(`Object.getOwnPropertyNames(${HISTORY[0]}).sort()`)], ["listen", "location"]);
	assert.deepEqual([...run(`Object.keys(${HISTORY[0]}.location)`)], ["pathname"]);
	run(`{ const way = ${HISTORY[0]}; way.location = { pathname: "/settings" }; way.location.pathname = "/settings"; }`);
	assert.equal(run(`${HISTORY[0]}.location.pathname`), "/library/home");
	assert.deepEqual([...steam.said], []);
});

/* How Steam starts: long nothing, then its window. And it may make its window anew. */
for (const [name, gone] of [["its place is there", "mainWindowOf(false)"], ["its place is not there either", "delete SteamUIStore.WindowStore"]])
	for (const looks of [0, 1, 12])
		test(`without a window at the start, and ${looks} looks later still without: once it comes, its pages are heard (${name})`, async () => {
			const e = open({ change: gone });
			e.run(`const way = ${HISTORY[0]}; globalThis.told = [way.location.pathname]; way.listen(info => told.push(info.pathname));`);
			await new Promise(done => setTimeout(done, 5));
			for (let n = 0; n < looks; n++) {
				await e.waited();
				e.layout.again();
			}
			assert.deepEqual([...e.run(`told`)], [""]);
			e.steam.mainWindowOf(true);
			e.layout.again(); // The host's sign of life.
			assert.deepEqual([...e.run(`told`)], ["", "/library/home"]);
			e.steam.turn("/library/app/10");
			e.layout.again();
			assert.deepEqual([...e.run(`told`)], ["", "/library/home", "/library/app/10"]);
			e.end();
			assert.equal(e.steam.count(), 0);
		});

test("when Steam makes its window anew, the pages of the new one are heard, and nothing is left on the old one", () => {
	const e = open();
	e.run(`globalThis.told = []; ${HISTORY[0]}.listen(info => told.push(info.pathname));`);
	e.steam.mainWindowAnew("/library/collections");
	e.layout.again();
	e.steam.turn("/library/app/10");
	assert.deepEqual([...e.run(`told`)], ["/library/collections", "/library/app/10"]);
	assert.equal(e.steam.count(), 1);
	e.end();
	e.layout.again();
	assert.equal(e.steam.count(), 0);
});

test("a room that ends before Steam's window came leaves nobody waiting", async () => {
	const e = open({ change: "delete SteamUIStore.WindowStore" });
	e.run(`${HISTORY[0]}.listen(() => {})`);
	await new Promise(done => setTimeout(done, 5));
	e.end();
	e.steam.mainWindowOf(true);
	await e.waited();
	e.layout.again();
	assert.equal(e.steam.count(), 0);
});

/* ---------- sleep and wake ---------- */

test("a plugin is told when the headset goes to sleep and wakes, once each time", () => {
	for (const search of SLEEP) {
		const { steam, run, missed } = open();
		run(`globalThis.told = []; globalThis.part = ${search};
			globalThis.a = part.RegisterForNotifyRequestSuspend((...given) => told.push("sleep " + given.length));
			globalThis.b = part.RegisterForNotifyResumeFromSuspend(() => told.push("wake"));`);
		for (const state of [2, 3, 1]) steam.fire("sleep", { state });
		steam.fire("wake", { state: 2 });
		assert.deepEqual([...run(`told`)], ["sleep 0", "wake"]);
		run(`a.unregister(); a.unregister(); b.unregister();`);
		assert.equal(steam.count(), 0);
		assert.deepEqual(missed, []);
	}
});

test("nothing on the shelf puts the headset to sleep or holds it awake", () => {
	const { steam, run, missed } = open();
	assert.deepEqual([...run(`Object.getOwnPropertyNames(${SLEEP[0]}).sort()`)], [
		"RegisterForNotifyRequestSuspend",
		"RegisterForNotifyResumeFromSuspend",
	]);
	/* Steam could take an answer for "wait". So what the plugin answers goes nowhere. */
	run(`globalThis.part = ${SLEEP[0]}; part.RegisterForNotifyRequestSuspend(() => { throw new Error("never"); }); part.RegisterForNotifyResumeFromSuspend(() => new Promise(() => {}));`);
	assert.deepEqual([...steam.fire("sleep"), ...steam.fire("wake")], [undefined, undefined]);
	for (const name of ["InitiateSleep", "OnSuspendRequest", "BlockSuspendAction", "RequestSuspend", "StartSuspend"])
		assert.equal(run(`seek("${name}")`), undefined, name);
	assert.deepEqual([...steam.said], []);
	assert.equal(missed.length, 5);
});

test("also a Steam that has the older calls itself gets no answer from the plugin", () => {
	const { steam, run, failures } = open({
		change: `SteamClient.System.RegisterForOnSuspendRequest = hears("sleep"); SteamClient.System.RegisterForOnResumeFromSuspend = hears("wake");`,
	});
	run(`globalThis.told = 0; ${SLEEP[0]}.RegisterForNotifyRequestSuspend((...given) => { told += 1 + given.length; return new Promise(() => {}); });
		${SLEEP[0]}.RegisterForNotifyResumeFromSuspend(() => { throw new Error("mine"); });`);
	assert.deepEqual([...steam.fire("sleep"), ...steam.fire("wake")], [undefined, undefined]);
	assert.equal(run(`told`), 1);
	assert.deepEqual(failures, ["mine"]);
});

test("when Steam does not take the listener, the plugin goes on and the report says so", async () => {
	for (const change of ["delete SteamClient.System", `SteamClient.User.RegisterForPrepareForSystemSuspendProgress = () => { throw new Error("made up"); }`,
		`SteamClient.User.RegisterForPrepareForSystemSuspendProgress = () => Promise.reject(new Error("made up"))`, `SteamClient.User.RegisterForPrepareForSystemSuspendProgress = () => {}`]) {
		const { run, refused } = open({ change });
		run(`${SLEEP[0]}.RegisterForNotifyRequestSuspend(() => {}).unregister()`);
		assert.deepEqual(
			refused.filter(it => it.startsWith("sleep")),
			["sleep and wake: Steam did not take the listener"],
			change,
		);
	}
	await new Promise(done => setTimeout(done, 5)); // An error that nobody takes would end this test.
});

test("a sound that fails later is nobody's error", async () => {
	const { run } = open({ change: `sounds.AudioPlaybackManager.PlayAudioURL = () => Promise.reject(new Error("made up")); sounds.PlayNavSound = async () => { throw new Error("made up"); };` });
	run(`${AUDIO[0]}.PlayNavSound(1); ${AUDIO[0]}.AudioPlaybackManager.PlayAudioURL("/sounds/a.wav");`);
	await new Promise(done => setTimeout(done, 5)); // An error that nobody takes would end this test.
});

/* ---------- the end ---------- */

test("when the room ends, no listener is left, and what the plugin kept does nothing any more", () => {
	const { steam, run, end } = open();
	run(`globalThis.told = []; globalThis.kept = { audio: ${AUDIO[0]}, way: ${HISTORY[0]}, sleep: ${SLEEP[0]} };
		kept.stops = [kept.way.listen(() => told.push("page")), kept.way.listen(() => told.push("page")),
			kept.sleep.RegisterForNotifyRequestSuspend(() => told.push("sleep")), kept.sleep.RegisterForNotifyResumeFromSuspend(() => told.push("wake"))];`);
	assert.ok(steam.count() >= 3);
	end();
	assert.equal(steam.count(), 0);
	steam.turn("/library/app/10");
	run(`kept.audio.PlayNavSound(1); kept.audio.AudioPlaybackManager.PlayAudioURL("/sounds/deck_ui_toast.wav");
		kept.way.listen(() => told.push("late")); kept.sleep.RegisterForNotifyRequestSuspend(() => told.push("late")).unregister();
		kept.stops[0](); kept.stops[2].unregister(); told.push(kept.way.location.pathname);`);
	steam.turn("/library/app/20");
	steam.fire("sleep");
	assert.deepEqual([...run(`told`)], [""]);
	assert.deepEqual([...steam.said], []);
	assert.equal(steam.count(), 0);
	assert.equal(run(`DFL.findModuleExport(e => e?.m_history)`), undefined);
});

test("a plugin's own mistakes, in a listener or in what it hands over, stay with the plugin", () => {
	const { steam, run, failures } = open();
	run(`${HISTORY[0]}.listen(() => { throw new Error("mine"); }); ${HISTORY[0]}.listen("no function")(); ${SLEEP[0]}.RegisterForNotifyRequestSuspend().unregister();`);
	steam.turn("/library/app/10");
	assert.deepEqual(failures, ["mine"]);
	assert.equal(steam.count(), 1);
});

/* ---------- a newer Steam ---------- */

const LOST = [
	["SteamUIStore.GamepadUIAudio.PlaySound = 1; delete SteamUIStore.GamepadUIAudio.PlayNavSound", "GamepadUIAudio", "Steam's sounds"],
	["SteamUIStore.WindowStore = { VRGamepadUIMainWindowInstance: { BrowserWindow: {}, m_way: 1 } }", "m_history", "news of the page that Steam shows"],
	["delete SteamClient.User.RegisterForResumeSuspendedGamesProgress", "RegisterForNotifyResumeFromSuspend", "news of when the headset sleeps or wakes"],
];
for (const [change, word, words] of LOST)
	test("a part that a newer Steam has renamed is not there, and the others still are: " + word, () => {
		const { run, missed } = open({ change });
		for (const [, other] of LOST) assert.equal(run(`!!seek("${other}")`), other !== word, other);
		assert.deepEqual(missed, ["Steam: " + words + " [" + word + "]"]);
	});

test("a table without the parts gives a shelf without them", () => {
	const { run, missed } = open({ table: { ...TABLE, sounds: undefined, parts: {} } });
	for (const [, word] of LOST) assert.equal(run(`seek("${word}")`), undefined);
	assert.equal(run(`seek("ToastMisc")`), undefined);
	assert.equal(missed.length, 4);
});

test("a search for a style's name never gives a part", () => {
	const { run } = open();
	for (const name of ["sounds", "page", "sleep", "numbers"]) {
		assert.equal(run(`DFL.findClassByName("${name}")`), undefined, name);
		assert.equal(run(`DFL.findClass("1", "${name}")`), undefined, name);
	}
});
