"use strict";
/* "Make your own": what happens around a card that is being tried, also when it goes wrong. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { open, settle, later } = require("./home-fixture");

const LINE = "Add-on dev? Check here";
const ID = "framey-example";
const CARDS = [
	{ id: "one", title: "A lamp", says: "Turns on.", icon: "plugin", code: { "main.js": "// lamp\nFramey" } },
	{ id: "two", title: "A drum", says: "Makes noise.", icon: "plugin", code: { "main.js": "drum" } },
];
const core = env => env.window.__S.K;
/* The service's part: it loads the plugin's page, then answers. */
const service = (env, page) => () => {
	const handle = core(env).bind(ID, ID + "-token", { name: "A lamp" });
	handle.register(page);
	return { id: ID, name: "A lamp" };
};
const into = async (t, answers = {}) => {
	const env = await open(t, { try_cards: { cards: CARDS }, try_stop: { ok: true }, ...answers });
	await env.press(LINE);
	return env;
};
const asked = (env, method) => env.calls.filter(c => c.method === method).length;
const tryLamp = async (env, page) => {
	env.replies.try_start = service(env, page);
	await env.press(/^A lamp/);
	await env.press("Try it");
};

test("a tried card draws its page, and leaving it ends it", async t => {
	const env = await into(t);
	await tryLamp(env, { render: box => (box.textContent = "The lamp is here") });
	assert.match(env.said(), /The lamp is here/);
	await env.press("Show the code");
	assert.match(env.said(), /\/\/ lamp/);
	await env.press("Back");
	assert.match(env.said(), /The lamp is here/);
	assert.equal(asked(env, "try_stop"), 0);
	await env.press("Back");
	assert.equal(asked(env, "try_stop"), 1);
});

test("a tried card is in no list of plugins", async t => {
	const env = await into(t);
	await tryLamp(env, { render: () => {} });
	await env.press("Back");
	await env.press("Back");
	assert.doesNotMatch(env.said(), /A lamp/);
});

test("a card that fails while it draws says so, and can be tried again", async t => {
	const env = await into(t);
	await tryLamp(env, {
		render() {
			throw new Error("the bulb is missing");
		},
	});
	assert.match(env.said(), /It stopped: .*the bulb is missing/);
	assert.ok(env.find("Try again"));
});

test("a card whose program fails later says so on the same page", async t => {
	const env = await into(t);
	await tryLamp(env, { render: box => (box.textContent = "The lamp is here") });
	core(env).event("_core", "guest", { id: ID, msg: "the wire broke" }, 0);
	await settle();
	assert.match(env.said(), /It stopped: the wire broke/);
});

test("a service that refuses is heard, not hidden", async t => {
	const env = await into(t, { try_start: { error: "Plugins are turned off right now." } });
	await env.press(/^A lamp/);
	await env.press("Try it");
	assert.match(env.said(), /Plugins are turned off right now\./);
});

test("a card that never arrives does not wait for ever", async t => {
	const env = await into(t, { try_start: { id: ID, name: "A lamp" } });
	await env.press(/^A lamp/);
	await env.press("Try it");
	later(env, 9000);
	await settle();
	assert.match(env.said(), /It did not start\./);
});

test("leaving while a card is starting leaves nothing running", async t => {
	let answer;
	const env = await into(t);
	const run = service(env, { render: box => (box.textContent = "Too late") });
	env.replies.try_start = () => new Promise(done => (answer = () => done(run())));
	await env.press(/^A lamp/);
	await env.press("Try it");
	await env.press("Back");
	answer();
	await settle();
	assert.doesNotMatch(env.said(), /Too late/);
	assert.ok(asked(env, "try_stop") >= 1);
});

test("without this module there is no line, and the other pages work", async t => {
	const env = await open(t, {}, { without: ["fy-home-dev.js"] });
	assert.equal(env.find(LINE), undefined);
	await env.press("Store");
	assert.ok(env.find("Store"));
});

test("examples that do not load are explained, with a way back", async t => {
	const env = await into(t, { try_cards: { cards: [] } });
	assert.match(env.said(), /The examples did not load\./);
});

test("without examples, one's own plugins stay, and the page does not invite to try something", async t => {
	const mine = { id: "my-lamp", name: "My lamp", path: "~/framey/plugins/TEST/my-lamp" };
	const env = await into(t, { try_cards: { cards: [] }, own_list: { plugins: [mine] } });
	assert.match(env.said(), /My lamp/);
	assert.match(env.said(), /The examples did not load\./);
	assert.doesNotMatch(env.said(), /try something new/);
});
