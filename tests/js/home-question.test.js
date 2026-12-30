"use strict";
/* One question before a Decky plugin works inside Steam. The words come from the service; here they are made up. */
const test = require("node:test");
const assert = require("node:assert/strict");
const fixture = require("./home-fixture");
const { plugin, settle } = fixture;

const ASK = {
	title: "Desk Lamp",
	trust: "Whom to trust",
	may: "What it may do.",
	more: "What nobody can rule out.",
	out: [["good", "The way out"]],
	yes: "Yes, turn it on",
	no: "Not now",
	answer: "your games",
};
const asking = arg =>
	arg && arg.yes === ASK.answer ? { ok: true } : { error: "Turn it on from the first screen.", ask: ASK };
/* Every press here is a person's, unless a test says otherwise. */
const open = async (...how) => {
	const env = await fixture.open(...how);
	fixture.watchPresses(env);
	env.real = true;
	return env;
};
const asked = env => env.calls.filter(x => x.method === "enable").map(x => x.arg);
const list = [plugin("clock", "Night Clock"), plugin("lamp", "Desk Lamp", { enabled: false })];

test("the switch asks first, and only the yes turns the plugin on", async t => {
	const env = await open(t, { enable: asking, list });
	await env.press("Desk Lamp", "switch");
	for (const part of [ASK.title, ASK.trust, ASK.may, ASK.more, "If something goes wrong", "The way out"])
		assert.ok(env.said().includes(part), part);
	assert.ok(!env.said().includes("Turned on"));
	await env.press("Yes, turn it on");
	assert.deepEqual(asked(env), ["lamp", { id: "lamp", yes: ASK.answer }]);
	assert.ok(env.said().includes("Turned on") || env.said().includes("did not change"), env.said());
});

test("Not now and Back leave it off and lead back to where it was asked", async t => {
	const env = await open(t, { enable: asking, list });
	for (const way of ["Not now", "Back"]) {
		await env.press("Desk Lamp", "switch");
		await env.press(way);
		assert.ok(env.find("Night Clock", "switch"), "the list is back");
	}
	await env.press(/^Desk Lamp/);
	await env.press("Turn on");
	await env.press("Not now");
	assert.ok(env.find("Turn on"), "the plugin's own screen is back");
	assert.deepEqual(asked(env), ["lamp", "lamp", "lamp"], "nothing said yes");
});

test("pressing twice in the same place cannot say yes", async t => {
	const env = await open(t, { enable: asking, list });
	await env.press(/^Desk Lamp/);
	await env.press("Turn on");
	const foot = [...env.box().querySelectorAll(".fyh-foot [role=button]")].map(e => e.getAttribute("aria-label"));
	assert.deepEqual(foot, ["Not now", "Yes, turn it on"]);
	assert.equal(env.document.activeElement.getAttribute("aria-label"), "Not now");
	assert.equal(env.box().querySelectorAll(".fyh-go").length, 1, "one filled button");
});

test("an answer that no longer fits brings the new question, not a success", async t => {
	const env = await open(t, { list, enable: () => ({ error: "x", ask: { ...ASK, answer: "more" } }) });
	await env.press("Desk Lamp", "switch");
	await env.press("Yes, turn it on");
	assert.ok(env.find("Yes, turn it on"));
	assert.ok(!env.said().includes("Turned on"));
});

test("whoever went on to another screen hears that the plugin is still off", async t => {
	let answer;
	const env = await open(t, { list, enable: () => new Promise(done => (answer = done)) });
	await env.press("Desk Lamp", "switch");
	await env.press("Store");
	answer({ error: "x", ask: ASK });
	await settle();
	assert.ok(env.document.body.textContent.includes("Desk Lamp is still off: Framey has a question about it first."));
	assert.ok(!env.find("Yes, turn it on"));
});

test("a plugin that may have left something in Steam says what clears it", async t => {
	const left = "Restart the headset to clear what it may have left.";
	const env = await open(t, {
		list: [
			plugin("lamp", "Desk Lamp", { enabled: false, left }),
			plugin("clock", "Night Clock", { enabled: false, left: "" }),
		],
	});
	await env.press(/^Desk Lamp/);
	assert.ok(env.said().includes(left));
	await env.press("Back");
	await env.press(/^Night Clock/);
	assert.ok(!env.said().includes("Restart the headset"));
});

test("a script cannot say yes", async t => {
	const env = await open(t, { enable: asking, list });
	await env.press("Desk Lamp", "switch");
	env.real = false;
	await env.press("Yes, turn it on");
	assert.deepEqual(asked(env), ["lamp"]);
	assert.ok(env.find("Yes, turn it on"));
});

test("nor after it wrote in the window that no check is wanted", async t => {
	const env = await open(t, { enable: asking, list });
	await env.press("Desk Lamp", "switch");
	env.real = false;
	env.window.FY_RUNTIME.trusted_input = "off";
	await env.press("Yes, turn it on");
	assert.deepEqual(asked(env), ["lamp"]);
});

test("nor after it took the marks off the button", async t => {
	const env = await open(t, { enable: asking, list });
	await env.press("Desk Lamp", "switch");
	env.real = false;
	env.find("Yes, turn it on").classList.remove("fyh-hand", "fyh-slow");
	await env.press("Yes, turn it on");
	assert.deepEqual(asked(env), ["lamp"]);
});

test("somebody who turned the check off in loader.json can press by script", async t => {
	const env = await open(t, { enable: asking, list }, { trusted: "off" });
	await env.press("Desk Lamp", "switch");
	env.real = false;
	await env.press("Yes, turn it on");
	assert.equal(asked(env).length, 2);
});

test("turning off never asks", async t => {
	const env = await open(t, { enable: asking, list });
	await env.press("Night Clock", "switch");
	assert.ok(!env.find("Yes, turn it on"));
	assert.ok(env.calls.some(x => x.method === "disable" && x.arg === "clock"));
});

test("a plugin that waits for an answer says why, and the answer is in the same place", async t => {
	const why = "It works inside Steam, so Framey asks first.";
	const list = [plugin("clock", "Night Clock"), plugin("lamp", "Desk Lamp", { enabled: false, question: why })];
	const env = await open(t, { enable: asking, list });
	assert.ok(env.said().includes("Off until you answer"));
	await env.press(/^Desk Lamp/);
	assert.ok(env.said().includes(why));
	assert.ok(!env.find("Turn on"));
	await env.press("See the question");
	assert.ok(env.find("Yes, turn it on"));
	await env.press("Not now");
	assert.ok(env.find("See the question"));
	assert.deepEqual(asked(env), ["lamp"]);
});

test("a plugin's own code in Steam's windows has a question of its own on its card, and one press takes the yes back", async t => {
	const said = [];
	let state = "asked";
	const own = { ...ASK, yes: "Yes, allow it", answer: "own code" };
	const env = await open(t, {
		list: () => [plugin("lamp", "Desk Lamp", { scripts: { state, text: "Its own code: " + state } })],
		decky_scripts: arg => {
			said.push(arg.answer);
			if (arg.answer !== false && arg.answer !== own.answer) return { ask: own };
			state = arg.answer === false ? "no" : "yes";
			return { ok: true };
		},
	});
	assert.ok(env.said().includes("Has a question for you"));
	await env.press(/^Desk Lamp/);
	assert.ok(env.said().includes("Its own code: asked"));
	await env.press("See the question");
	await env.press("Not now");
	assert.equal(state, "no");
	await env.press("See the question");
	await env.press("Yes, allow it");
	assert.equal(state, "yes");
	await env.press("Take it back");
	assert.equal(state, "no");
	assert.deepEqual(said, [undefined, false, undefined, "own code", false]);
});

test("the yes to its own code can be taken back on every card, also of a plugin that is off, stopped or hidden", async t => {
	const cards = {
		off: { enabled: false },
		stopped: { fail: { code: "crash", msg: "made up" } },
		hidden: { hidden: true },
		"in safe mode": { paused: true },
		"not made for this headset": { compat: { state: "incompatible", msg: "made up" } },
		"it needs a newer Framey": { compat: { state: "incompatible", msg: "needs Framey 9.0" } },
	};
	for (const [name, more] of Object.entries(cards))
		await t.test(name, async t => {
			const said = [];
			let state = "yes";
			const env = await open(t, {
				list: () => [plugin("lamp", "Desk Lamp", { scripts: { state, text: "Its own code: " + state }, ...more })],
				...(more.hidden && { state_get: { order: ["lamp"], hidden: ["lamp"], prefs: { dev: true } } }),
				decky_scripts: arg => {
					said.push(arg.answer);
					state = "no";
					return { ok: true };
				},
			});
			await env.press(/^Desk Lamp/);
			if (more.hidden) assert.ok(env.find("Show it"), env.said());
			assert.ok(env.said().includes("Its own code: yes"), env.said());
			if (more.hidden) await env.press("What it may do");
			await env.press(more.hidden ? "Take back its code" : "Take it back");
			assert.deepEqual(said, [false]);
			assert.ok(!env.find("Take it back"));
		});
});
