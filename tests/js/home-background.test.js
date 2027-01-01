"use strict";
/* A plugin that goes on while Framey's window is closed says so, on its card and on its own screen. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { open, plugin } = require("./home-fixture");

const SAYS = "Keeps running in the background";
const WAITS = "Its helper waits for room";
const list = [
	plugin("clock", "Night Clock", { background: true, version: "1.2.0", has_page: false }),
	plugin("shelf", "File Shelf", { late: "Made-up reason, so it starts when you first use it.", has_page: false }),
	plugin("wait", "Slow Start", { late: "Made-up reason.", background: true, page: "coming", has_page: false }),
	plugin("lamp", "Desk Lamp", { version: "1.2.0", has_page: false }),
	plugin("radio", "Old Radio", { background: true, enabled: false }),
	plugin("chess", "Tiny Chess", { background: true, fail: { msg: "made up" } }),
];
const full = [
	list[0],
	list[1],
	plugin("full", "Third Helper", { late: `${WAITS}. It starts by itself. Night Clock and File Shelf use the room.`, background: true, has_page: false }),
	plugin("alone", "Fourth Helper", { late: `${WAITS}.`, has_page: false }),
];

test("the card says it only while it is true", async t => {
	/* A page of the list holds four. */
	const env = await open(t, { list: list.filter(x => !x.late) });
	assert.match(env.find(/^Night Clock/).textContent, new RegExp(SAYS));
	for (const name of [/^Desk Lamp/, /^Old Radio/, /^Tiny Chess/]) assert.ok(!env.find(name).textContent.includes(SAYS));
});

test("its own screen says it too, with the version and the way to end it", async t => {
	const env = await open(t, { list });
	await env.press(/^Night Clock/);
	assert.ok(env.said().includes(SAYS), env.said());
	assert.ok(env.said().includes("Version 1.2.0"));
	assert.ok(env.said().includes("Turn it off to end all of it."));
	assert.ok(!env.said().includes("works in the background"), "one sentence about it is enough");
	await env.press("Back");
	await env.press(/^Desk Lamp/);
	assert.ok(!env.said().includes(SAYS));
});

test("a helper that does not start by itself says why, on the plugin's own screen", async t => {
	const env = await open(t, { list });
	await env.press(/^File Shelf/);
	assert.ok(env.said().includes("Made-up reason, so it starts when you first use it."), env.said());
	await env.press("Back");
	await env.press(/^Desk Lamp/);
	assert.ok(!env.said().includes("first use it"));
	await env.press("Back");
	await env.press(/^Slow Start/);
	assert.ok(!env.said().includes("Made-up") && !env.said().includes(SAYS), "nothing of it while it is starting");
});

test("a helper that waits for room says so on the card, and on its own screen who uses it", async t => {
	const env = await open(t, { list: full });
	assert.match(env.find(/^Third Helper/).textContent, new RegExp(WAITS));
	assert.ok(!env.find(/^Third Helper/).textContent.includes(SAYS), "its helper does not run, so not this");
	assert.ok(!env.find(/^File Shelf/).textContent.includes(WAITS));
	for (const [name, more] of [
		[/^Third Helper/, "It starts by itself. Night Clock and File Shelf use the room."],
		[/^Fourth Helper/, ""],
	]) {
		await env.press(name);
		assert.equal(env.said().split(WAITS).length, 2, "once: " + env.said());
		assert.ok(env.said().includes(more));
		await env.press("Back");
	}
});

test("its own screen says which of Steam's pages it changes, and which this Steam does not have", async t => {
	const env = await open(t, {
		list: [
			plugin("shelf", "File Shelf", { in_steam: { changes: ["home", "menu"], lacks: ["/news"] } }),
			plugin("lamp", "Desk Lamp", { in_steam: null }),
			plugin("radio", "Old Radio", { in_steam: { changes: ["home"], lacks: [] }, enabled: false }),
		],
	});
	/* How many letters fit into two lines. The browser test measures the real ones. */
	let room = 90;
	Object.defineProperty(env.window.HTMLElement.prototype, "scrollHeight", {
		get() {
			return this.classList.contains("fyh-text") && this.textContent.length > room ? 99 : 0;
		},
	});
	await env.press(/^File Shelf/);
	assert.ok(env.said().includes("Changes in Steam: home page, menu of a game. Not in this Steam: /news."), env.said());
	/* With less room it says fewer names, and never leaves out that something is missing. */
	await env.press("Back");
	room = 66;
	await env.press(/^File Shelf/);
	assert.ok(env.said().includes("Changes in Steam: home page and 1 more. Not in this Steam: /news."), env.said());
	for (const name of [/^Desk Lamp/, /^Old Radio/]) {
		await env.press("Back");
		await env.press(name);
		assert.ok(!env.said().includes("in Steam"), env.said());
	}
});

test("its own screen says when something of it goes on in Steam, and what ends that", async t => {
	const env = await open(t, {
		list: [
			plugin("shelf", "File Shelf", { in_steam: { changes: ["home"], lacks: [], goes_on: true } }),
			plugin("lamp", "Desk Lamp", { in_steam: { changes: ["home"], lacks: [], goes_on: false } }),
			plugin("radio", "Old Radio", { in_steam: { changes: [], lacks: [], goes_on: true }, enabled: false }),
		],
	});
	const says = "Part of it did not end. If Steam acts oddly, turn the plugin off and on.";
	await env.press(/^File Shelf/);
	assert.ok(env.said().includes(says), env.said());
	for (const name of [/^Desk Lamp/, /^Old Radio/]) {
		await env.press("Back");
		await env.press(name);
		assert.ok(!env.said().includes("did not end"), env.said());
	}
});

const TITLE = "Works in the background";
const works = (id, name, on, mb, more) =>
	plugin(id, name, { works: mb ? { on, mb } : { on }, has_page: false, version: "1.2.0", ...more });
const goes = async (t, one, replies = {}) => {
	const env = await open(t, { list: [one], ...replies });
	await env.press(new RegExp("^" + one.name));
	return env;
};

test("one that starts with the headset has a switch for it, with what it takes", async t => {
	const env = await goes(t, works("clock", "Night Clock", true, 9));
	const it = env.find(TITLE, "switch");
	assert.equal(it.getAttribute("aria-checked"), "true");
	assert.ok(env.said().includes("It starts with the headset. It takes about 9 MB of memory now."), env.said());
	assert.ok(!env.said().includes("This plugin works in the background."), "it is said once");
});

test("without the memory known nothing is said about it, and off it says when it works", async t => {
	const env = await goes(t, works("clock", "Night Clock", true));
	assert.ok(!env.said().includes("MB"));
	const off = await goes(t, works("lamp", "Desk Lamp", false));
	assert.ok(off.said().includes("It works only while you use it."), off.said());
	assert.equal(off.find(TITLE, "switch").getAttribute("aria-checked"), "false");
});

test("one that only starts at waking does not say that it starts with the headset", async t => {
	const env = await goes(t, plugin("clock", "Night Clock", { works: { on: true, wakes: true }, has_page: false }));
	assert.ok(env.said().includes("It starts when the headset wakes."), env.said());
	assert.ok(!env.said().includes("It starts with the headset."));
});

test("no switch for a plugin that never asked, that is off, or that stopped", async t => {
	for (const one of [
		plugin("lamp", "Desk Lamp", { has_page: false }),
		works("lamp", "Desk Lamp", true, 9, { enabled: false }),
		works("lamp", "Desk Lamp", true, 9, { fail: { msg: "made up" } }),
	]) {
		const env = await goes(t, one);
		assert.ok(!env.find(TITLE, "switch"), env.said());
	}
});

test("one press turns it off without a question, and what is true then is shown", async t => {
	const env = await goes(t, works("clock", "Night Clock", true, 9), {
		mod_background: arg => {
			env.replies.list = [works("clock", "Night Clock", arg.on)];
			return { ok: true };
		},
	});
	await env.press(TITLE, "switch");
	assert.deepEqual(env.calls.filter(c => c.method === "mod_background").map(c => c.arg), [{ id: "clock", on: false }]);
	assert.ok(env.said().includes("It works only while you use it."), env.said());
});

test("when it could not be changed the reason stands there", async t => {
	const env = await goes(t, works("clock", "Night Clock", true, 9), {
		mod_background: { error: "Your settings cannot be saved right now.", code: "not_saved" },
	});
	await env.press(TITLE, "switch");
	assert.ok(env.said().includes("cannot be saved"), env.said());
	assert.equal(env.find(TITLE, "switch").getAttribute("aria-checked"), "true");
});

test("why it does not run now stands beside the switch, once, instead of what it costs", async t => {
	const late = `${WAITS}. It starts by itself. Night Clock uses the room.`;
	const env = await goes(t, works("shelf", "File Shelf", true, 9, { late }));
	assert.equal(env.said().split("Night Clock uses the room.").length, 2, env.said());
	for (const no of ["starts with the headset", "MB"]) assert.ok(!env.said().includes(no), env.said());
});

test("beside the switch the way to end it is not said a second time", async t => {
	const env = await goes(t, works("clock", "Night Clock", true, 9, { background: true }));
	assert.ok(!env.said().includes("Turn it off to end all of it."), env.said());
});

test("in another language the reason is said in that language", async t => {
	const late = `${WAITS}. It starts by itself. Night Clock and 3 more use the room.`;
	const env = await open(t, { list: [works("shelf", "File Shelf", true, 9, { late })] });
	env.window.__S.K.say = words => words.replace("It starts by itself.", "Es startet von selbst.");
	await env.press(/^File Shelf/);
	assert.ok(env.said().includes("Es startet von selbst."), env.said());
});
