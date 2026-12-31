"use strict";
/* "Update 3" updates all three with one press, wherever they came from, and says which one stayed as it was and why. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { open, plugin, settle } = require("./home-fixture");
const { TOK } = require("./harness");

const LIST = [plugin("clock", "Night Clock"), plugin("lamp", "Desk Lamp"), plugin("decky-31", "Example")];
const NEWS = {
	n: 3,
	loader: false,
	plugins: ["clock", "lamp", "decky-31"],
	store: ["lamp"],
	decky: { "decky-31": "decky_stable" },
};
const sent = (env, method) => env.calls.filter(x => x.method === method).map(x => x.arg);
const row = (id, state, more = {}) => ({ id, name: LIST.find(x => x.id === id).name, state, ...more });
/* The button takes only a press by a person, so these are pressed by one, unless a test says otherwise. */
const PERSON = { person: true, trusted: "auto" };
const start = async (t, results, more = {}, byHand = true) => {
	const env = await open(
		t,
		{
			list: LIST,
			update_news: NEWS,
			batch_apply: typeof results === "function" || results === null ? results : { results, ok: 0, failed: 0 },
			...more,
		},
		PERSON,
	);
	env.real = byHand;
	return env;
};

test("one press sends all three, and nothing is asked first", async t => {
	let done = false;
	const results = ["clock", "lamp", "decky-31"].map(id => row(id, "ok", { to: "2.0.0" }));
	/* As the service does it: what has arrived is no news any more. */
	const env = await start(t, () => (done = true) && { results }, { update_news: () => (done ? { ...NEWS, n: 0, plugins: [] } : NEWS) });
	await env.press("Update 3");
	assert.deepEqual(sent(env, "batch_apply").map(arg => [...arg.ids]), [["clock", "lamp", "decky-31"]]);
	assert.equal(sent(env, "batch_plan").length, 0);
	assert.match(env.said(), /3 plugins updated/);
	assert.ok(!env.find("Update 3"));
});

test("while it works the page says which one it is at", async t => {
	const env = await start(t, null);
	await env.press("Update 3");
	const tell = news => env.window.Framey._k(TOK).event("_core", "batch", news);
	tell({ id: "lamp", name: "Desk Lamp", at: 2, of: 3 });
	assert.match(env.said(), /2 of 3: Desk Lamp/);
	assert.equal(env.box().querySelector('[role="progressbar"]').getAttribute("aria-valuenow"), "33");
	for (const odd of [null, {}, { at: 9, of: 3 }, { at: "x", of: "y" }]) tell(odd);
	assert.match(env.said(), /2 of 3: Desk Lamp/);
});

test("one that failed and one that asks are named with their reason, and the third is updated", async t => {
	let turn = 0;
	const first = [
		row("clock", "ok", { to: "2.0.0" }),
		row("lamp", "failed", { error: "Example: the disk is full." }),
		row("decky-31", "ask", { reason: "Its maker is now Someone. It was Somebody Else." }),
	];
	const env = await start(t, () => ({ results: turn++ ? [row("lamp", "ok", { to: "2.0.0" })] : first }));
	const opened = [];
	env.window.Framey._k(TOK).openInDeckyStore = (id, source) => opened.push([id, source]);
	await env.press("Update 3");
	assert.match(env.said(), /2 were not updated/);
	assert.match(env.said(), /1 plugin updated/);
	assert.match(env.said(), /Desk Lamp.*the disk is full/);
	assert.match(env.said(), /Example.*Its maker is now Someone/);
	assert.doesNotMatch(env.said(), /Night Clock/);
	await env.press(/^Desk Lamp/);
	assert.match(env.said(), /Example: the disk is full\./);
	await env.press("Back");
	await env.press(/^Example/);
	assert.deepEqual(opened, [["decky-31", "decky_stable"]], "the card asks");
	await env.press("Try again");
	assert.deepEqual([...sent(env, "batch_apply")[1].ids], ["lamp"], "only what failed");
	assert.match(env.said(), /1 plugin updated/);
});

test("only what became newer is counted as updated", async t => {
	const env = await start(t, [row("clock", "current"), row("lamp", "ok", { to: "2.0.0" }), row("decky-31", "current")]);
	await env.press("Update 3");
	assert.match(env.said(), /1 plugin updated/);
	const none = await start(t, [row("clock", "current"), row("lamp", "current")]);
	await none.press("Update 3");
	assert.match(none.said(), /All up to date/);
	assert.doesNotMatch(none.said(), /updated/);
});

test("what a closed window did not hear is said by the next one, once", async t => {
	const results = [row("clock", "ok", { to: "2.0.0" }), row("lamp", "failed", { error: "Example: the disk is full." })];
	let kept = { id: "b1", results };
	const heard = arg => {
		if (arg && arg.heard === "b1") kept = null;
		return { ...NEWS, ...(kept && { batch: kept }) };
	};
	const env = await start(t, null, { update_news: heard });
	await settle();
	assert.match(env.said(), /1 was not updated/);
	assert.match(env.said(), /Desk Lamp.*the disk is full/);
	assert.match(env.said(), /1 plugin updated/);
	assert.equal(kept, null);
	await env.press("Back");
	assert.doesNotMatch(env.said(), /was not updated/);
	kept = { id: "b2", results };
	const here = await start(t, () => ({ results, batch: "b2" }));
	await here.press("Update 3");
	assert.deepEqual(sent(here, "batch_apply").map(arg => arg.keep), [true]);
	assert.ok(sent(here, "update_news").some(arg => arg && arg.heard === "b2"), "this window has heard it");
});

test("when the service gives no answer the page says why and can try again", async t => {
	const env = await start(t, () => ({ error: "Busy: another check or update is running" }));
	await env.press("Update 3");
	assert.match(env.said(), /another check or update is running/);
	await env.press("Try again");
	assert.equal(sent(env, "batch_apply").length, 2);
});

test("a plugin that is off or held back is not counted", async t => {
	const list = [LIST[0], { ...LIST[1], enabled: false }, LIST[2]];
	const env = await start(t, [], {
		list,
		state_get: { order: [], hidden: [], frozen: { "decky-31": true }, prefs: {} },
	});
	assert.ok(env.find("Update 1"), env.said());
});

test("only a person's own press updates a Decky plugin, because its yes for Steam goes along", async t => {
	const env = await start(t, [], {}, false);
	await env.press("Update 3");
	assert.equal(sent(env, "batch_apply").length, 0);
	env.real = true;
	await env.press("Update 3");
	assert.equal(sent(env, "batch_apply").length, 1);
	const own = await start(t, [], { update_news: { ...NEWS, n: 1, plugins: ["clock"], decky: {} } }, false);
	await own.press("Update 1");
	await settle();
	assert.equal(sent(own, "batch_apply").length, 1);
});

test("a plugin from another list is named so, and its own update opens that list", async t => {
	const own = { source: "custom", url: "https://example.com/list.json" };
	const env = await start(t, [], {
		list: LIST.map(x => ({ ...x, page: "loaded" })),
		update_news: { ...NEWS, store: ["clock", "lamp"], lists: { lamp: own } },
	});
	const opened = [];
	env.window.Framey._k(TOK).openInStore = (id, list) => opened.push([id, { ...list }]);
	assert.match(env.said(), /Update from somebody's own list/);
	await env.press(/^Desk Lamp/);
	await env.press(/^More for/);
	await env.press(/^Update/);
	assert.deepEqual(opened, [["lamp", own]]);
});

test("a card says which list its plugin came from, unless that is Framey's own", async t => {
	const own = { source: "custom", url: "https://example.com/list.json" };
	for (const [news, said] of [
		[{ lists: { lamp: own } }, "Somebody's own list"],
		[{ lists: { lamp: { source: "testing" } } }, "Framey's test list"],
		[{ decky: { lamp: "decky_stable" } }, "Decky's list"],
		[{ decky: { lamp: "decky_testing" } }, "Decky's test list"],
		[{ decky: { lamp: { ...own, source: "decky_custom" } } }, "Somebody's own list"],
		[{}, ""],
	]) {
		const env = await start(t, [], {
			list: LIST.map(x => ({ ...x, page: "loaded" })),
			update_news: { ...NEWS, plugins: [], store: ["clock", "lamp"], decky: {}, lists: {}, ...news },
		});
		await env.press(/^Desk Lamp/);
		if (said) assert.ok(env.said().includes(" · " + said), said);
		else assert.doesNotMatch(env.said(), / · .* list/);
	}
});
