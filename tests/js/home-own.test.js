"use strict";
/* One's own plugin in the window: from the name to "It's ready", and every way it can go wrong. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { open, settle, watchPresses } = require("./home-fixture");

const LINE = "Add-on dev? Check here";
const CARD = { id: "one", title: "A lamp", make: "My lamp", says: "Turns on.", icon: "plugin", code: { "main.js": "x" } };
const LAMP = { id: "my-lamp", name: "My lamp", path: "~/framey/plugins/TEST/my-lamp" };
const RUN = "test-my-lamp";
const asked = (env, method) => env.calls.filter(c => c.method === method).map(c => c.arg);
const loads = (env, id, page) => () => {
	env.window.__S.K.bind(id, id + "-token", { name: "My lamp" }).register({ ...page });
	return { id, name: "My lamp" };
};
const byHand = async (env, name, role) => {
	env.real = true;
	await env.press(name, role);
	env.real = false;
};
const news = async (env, more) => {
	env.window.__S.K.event("_core", "guest", { id: RUN, ...more }, 0);
	await settle();
};
const begin = async (t, answers = {}, plugins = []) => {
	const env = await open(t, { try_cards: { cards: [CARD] }, own_list: { plugins }, own_make: { ok: true, ...LAMP }, ...answers });
	watchPresses(env);
	const drawn = { render: box => box.append("The lamp is on") };
	env.replies.try_start = loads(env, "framey-example", drawn);
	if (!answers.own_start) env.replies.own_start = loads(env, RUN, drawn);
	await env.press(LINE);
	return env;
};
const mine = async (t, answers) => {
	const env = await begin(t, answers, [LAMP]);
	await env.press(/^My lamp/);
	await env.press("Try it");
	return env;
};

test("five presses lead from the first screen to one's own running plugin", async t => {
	const env = await begin(t);
	await env.press(/^A lamp/);
	await env.press("Try it");
	await env.press("Make a plugin");
	assert.equal(env.box().querySelector(".fyh-field").value, "My lamp");
	await byHand(env, "Make it");
	assert.deepEqual(asked(env, "own_make"), [{ card: "one", name: "My lamp" }]);
	assert.match(env.said(), /It is yours now, and it runs\./);
	assert.match(env.said(), /The lamp is on/);
});

test("a press by a script makes, moves and removes nothing", async t => {
	const env = await begin(t, {}, [LAMP]);
	await env.press(/^A lamp/);
	await env.press("Try it");
	await env.press("Make a plugin");
	await env.press("Make it");
	assert.deepEqual(asked(env, "own_make"), []);
	await env.press("Back");
	await env.press("Back");
	await env.press(/^My lamp/);
	await env.press("Try it");
	await env.press("It's ready");
	await env.press("Move it");
	assert.deepEqual(asked(env, "own_ready"), []);
});

test("a new window shows one's own plugin and starts it only by a press", async t => {
	const place = { tab: "dev", own: "my-lamp", at: Date.now() - 20 * 60000 };
	const replies = { try_cards: { cards: [CARD] }, own_list: { plugins: [LAMP] } };
	const env = await open(t, replies, { memory: { fyHome: JSON.stringify(place) } });
	env.replies.own_start = loads(env, RUN, { render: box => box.append("The lamp is on") });
	assert.match(env.said(), /My lamp/);
	assert.deepEqual(asked(env, "own_start"), []);
	await env.press("Try it");
	assert.deepEqual(asked(env, "own_start"), ["my-lamp"]);
	assert.match(env.said(), /The lamp is on/);
});

test("a plugin that hangs can be changed and removed without starting it", async t => {
	const env = await begin(t, { own_remove: { ok: true } }, [LAMP]);
	await env.press(/^My lamp/);
	await env.press("Change it");
	await env.press("Reload when I save", "switch");
	assert.equal(env.find("Reload when I save", "switch").getAttribute("aria-checked"), "true");
	assert.deepEqual(asked(env, "own_watch"), [], "it waits for the start");
	await env.press("Back");
	assert.ok(env.find("Try it"));
	assert.deepEqual(asked(env, "own_start"), []);
	await env.press("Try it");
	assert.deepEqual(asked(env, "own_watch"), [true]);
});

test("inside Steam's page it says that a plugin that hangs takes Steam along", async t => {
	const env = await begin(t, { own_list: { plugins: [LAMP], inside: true } });
	await env.press(/^My lamp/);
	assert.match(env.said(), /Steam gets stuck too/);
	const other = await begin(t, {}, [LAMP]);
	await other.press(/^My lamp/);
	assert.doesNotMatch(other.said(), /Steam gets stuck/);
});

test("a taken name offers one that is free", async t => {
	const env = await begin(t, { own_make: { error: "taken", code: "taken", try: "My lamp 2" } });
	await env.press(/^A lamp/);
	await env.press("Try it");
	await env.press("Make a plugin");
	await byHand(env, "Make it");
	assert.equal(env.box().querySelector(".fyh-field").value, "My lamp 2");
	assert.match(env.said(), /That name is taken\. How about this one\?/);
	env.replies.own_make = { ok: true, ...LAMP };
	await byHand(env, "Make it");
	assert.deepEqual(asked(env, "own_make")[1], { card: "one", name: "My lamp 2" });
});

test("a mistake says the file and the line, and never whose fault it is", async t => {
	const env = await mine(t, { own_line: { text: "box.append(lamp));" } });
	await news(env, { msg: "SyntaxError: Unexpected token ')'", file: "main.js", line: 7 });
	assert.match(env.said(), /Line 7 of main\.js/);
	assert.match(env.said(), /Unexpected token/);
	assert.match(env.said(), /Mistakes are part of it\./);
	assert.match(env.said(), /box\.append\(lamp\)\);/);
	assert.deepEqual(asked(env, "own_line"), [{ id: "my-lamp", file: "main.js", line: 7 }]);
	await env.press("Try again");
	assert.match(env.said(), /The lamp is on/);
});

test("a page that never arrives because of a mistake says so at once", async t => {
	const env = await mine(t, { own_start: { id: RUN, name: "My lamp" } });
	assert.match(env.said(), /Starting…/);
	await news(env, { msg: "SyntaxError: Unexpected end of input", file: "main.js", line: 12 });
	assert.match(env.said(), /Line 12 of main\.js/);
});

test("a damaged plugin.json is explained on its page", async t => {
	const env = await mine(t, { own_start: { error: "Expecting value", code: "damaged", file: "plugin.json", line: 3 } });
	assert.match(env.said(), /Line 3 of plugin\.json/);
});

test("a mistake while drawing names its line from the stack", async t => {
	const env = await mine(t, {});
	await env.press("Back");
	env.replies.own_start = loads(env, RUN, {
		render() {
			const error = new Error("lamp is not defined");
			error.stack = "ReferenceError: lamp is not defined\n    at Object.render (main.js:4:9)";
			throw error;
		},
	});
	await env.press(/^My lamp/);
	await env.press("Try it");
	assert.match(env.said(), /Line 4 of main\.js/);
});

test("a mistake in a button is told, and the plugin stays", async t => {
	const env = await mine(t);
	const { ErrorEvent } = env.window;
	env.window.dispatchEvent(new ErrorEvent("error", { filename: "main.js", message: "count is not defined" }));
	env.window.dispatchEvent(new ErrorEvent("error", { filename: "https://steam.test/x.js", message: "not ours" }));
	await settle();
	assert.match(env.said(), /count is not defined/);
	assert.doesNotMatch(env.said(), /not ours/);
	assert.match(env.said(), /The lamp is on/);
});

test("a saved file is loaded again on the page that is open", async t => {
	const env = await mine(t, { own_watch: { ok: true, on: true } });
	await env.press("Change it");
	await env.press("Reload when I save", "switch");
	assert.deepEqual(asked(env, "own_watch"), [true]);
	assert.equal(env.find("Reload when I save", "switch").getAttribute("aria-checked"), "true");
	await env.press("Back");
	await news(env, { again: true });
	loads(env, RUN, { render: box => box.append("The lamp is blue") })();
	await settle();
	assert.match(env.said(), /Loaded again/);
	assert.match(env.said(), /The lamp is blue/);
});

test("the page with the files says that the test room is no wall", async t => {
	const env = await mine(t);
	await env.press("Change it");
	await env.press(/^Where its files are/);
	assert.match(env.said(), /TEST\/my-lamp/);
	assert.match(env.said(), /no wall/);
	assert.match(env.said(), /Only run what you wrote or trust/);
	assert.doesNotMatch(env.said(), /sandbox|safe/i);
});

test("the log opens at its newest end", async t => {
	const env = await mine(t, { own_log: { text: Array.from({ length: 40 }, (_, i) => "line " + (i + 1)).join("\n") } });
	await env.press("Change it");
	await env.press(/^Show the log/);
	assert.match(env.said(), /line 40/);
	await env.press("Previous page");
	assert.match(env.said(), /line 19/);
	await env.press("Previous page");
	assert.match(env.said(), /line 1/);
});

test("start fresh runs it again with empty settings", async t => {
	const env = await mine(t);
	env.replies.own_fresh = env.replies.own_start;
	await env.press("Change it");
	await env.press(/^Start fresh/);
	assert.deepEqual(asked(env, "own_fresh"), ["my-lamp"]);
	assert.match(env.said(), /Started fresh/);
});

test("ready asks about the settings, and moves it by a real press", async t => {
	const env = await mine(t, { own_ready: { ok: true, id: "my-lamp", name: "My lamp" } });
	await env.press("It's ready");
	assert.match(env.said(), /Well done!/);
	await env.press("Keep its settings", "switch");
	assert.match(env.said(), /It starts fresh/);
	await byHand(env, "Move it");
	assert.deepEqual(asked(env, "own_ready"), [{ id: "my-lamp", keep: false }]);
});

const PAGE = "https://github.com/chaosfox26/framey/blob/main/docs/get-listed.md";
for (const [opened, words, in_steam] of [
	[true, /The page that shows how is open in Steam/, true],
	[true, /asked the headset's browser/],
	[false, /could not ask the headset's browser/],
])
	test("the way into the Store is one press from It's ready, " + (in_steam ? "in Steam" : opened ? "in the browser" : "also without a browser"), async t => {
		const env = await mine(t, { own_guide: { address: PAGE, opened, in_steam } });
		await env.press("It's ready");
		await env.press(/^Get it into the Store/);
		assert.deepEqual(asked(env, "own_guide"), [], "a script opens no browser");
		await byHand(env, /^Get it into the Store/);
		assert.equal(asked(env, "own_guide").length, 1);
		assert.match(env.said(), words);
		assert.ok(env.said().includes(PAGE));
		await env.press("Back");
		assert.match(env.said(), /Well done!/);
	});

test("the way into the Store stays on Make your own, after the plugin has moved to the others", async t => {
	const env = await begin(t, { own_guide: { address: PAGE, opened: true } });
	await byHand(env, /^Get it into the Store/);
	assert.ok(env.said().includes(PAGE));
	await env.press("Back");
	assert.match(env.said(), /Make your own/);
});

test("removing asks first and says that it is for good", async t => {
	const env = await mine(t, { own_remove: { ok: true } });
	await env.press("Change it");
	await byHand(env, "Remove");
	assert.match(env.said(), /It cannot be brought back\./);
	assert.deepEqual(asked(env, "own_remove"), []);
});

test("without this module the cards still work, and offer nothing that is missing", async t => {
	const env = await open(t, { try_cards: { cards: [CARD] } }, { without: ["fy-home-own.js"] });
	env.replies.try_start = loads(env, "framey-example", { render: box => box.append("The lamp is on") });
	await env.press(LINE);
	await env.press(/^A lamp/);
	await env.press("Try it");
	assert.match(env.said(), /The lamp is on/);
	assert.equal(env.find("Make a plugin"), undefined);
});

test("sleep and waking are played to the plugin on the screen, and it is said how that went", async t => {
	const fine = { heard: 1, took: 0.01, late: false, error: "" };
	const env = await mine(t, { headset_play: { ok: true, sleep: fine, wake: fine } });
	const play = async reply => {
		env.replies.headset_play = reply;
		await env.press("Change it");
		await env.press("Play sleep");
		assert.match(env.said(), /Only your plugin falls asleep…/);
		assert.match(env.said(), /The lamp is on/);
		env.clock.tick(700);
		await settle();
		return env.said();
	};
	assert.match(await play({ ok: true, sleep: fine, wake: fine }), /It slept and woke up/);
	assert.deepEqual(asked(env, "headset_play"), [RUN]);
	assert.match(await play({ ok: true, sleep: { ...fine, late: true, error: "x" }, wake: fine }), /Too slow before sleep/);
	assert.match(await play({ ok: true, sleep: { ...fine, error: "my mistake" }, wake: fine }), /Before sleep: my mistake/);
	assert.match(await play({ ok: true, sleep: fine, wake: { ...fine, error: "another" } }), /After waking: another/);
	assert.match(await play({ error: "nothing", code: "nothing_there" }), /It has nothing for sleep and waking yet/);
	assert.match(await play({ error: "fy_headset unavailable" }), /unavailable|did not work/i);
});

test("a plugin that does not run yet is started before sleep is played to it", async t => {
	const fine = { heard: 1, took: 0, late: false, error: "" };
	const env = await begin(t, { headset_play: { ok: true, sleep: fine, wake: fine } }, [LAMP]);
	await env.press(/^My lamp/);
	await env.press("Change it");
	await env.press("Play sleep");
	assert.deepEqual(asked(env, "own_start"), ["my-lamp"]);
	env.clock.tick(700);
	await settle();
	assert.match(env.said(), /It slept and woke up/);
});
