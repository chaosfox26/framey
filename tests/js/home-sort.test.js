"use strict";
/* Sorting on Framey's first Store page: it follows the same choice as the larger Store, and the button is beside the search. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { open, settle } = require("./home-fixture");

/* The day so many days ago where the person is, as the page counts it. In UTC it can be another one. */
const ago = days => {
	const at = new Date();
	at.setDate(at.getDate() - days);
	return [at.getFullYear(), at.getMonth() + 1, at.getDate()].map(part => String(part).padStart(2, "0")).join("-");
};
const sold = (id, name, updated, description = "It glows.") => ({
	id,
	name,
	description,
	updated,
	version: "1.0.0",
	eligible: true,
	compat: { state: "ok" },
});
const SHELF = [
	sold("ant", "Ant Lamp", ago(30)),
	sold("bee", "Bee Lamp", ago(2), "For ants."),
	sold("cat", "Cat Clock", ago(9)),
];
/* As the service answers. */
const list = arg => {
	const up = (a, b) => (a < b ? -1 : 1),
		key = arg.sort === "updated" ? "updated" : "name",
		rows = [...SHELF].sort((a, b) => up(a[key], b[key]) * (arg.order === "desc" ? -1 : 1));
	return { rows, origin: "network", counted: false };
};
const store = async (t, answers = {}, options = {}) => {
	const env = await open(
		t,
		{
			catalog_list: list,
			asset: arg => (arg.name === "search" && env.load("fy-search.js"), { ok: true }),
			...answers,
		},
		{ more: ["fy-store-data.js"], ...options },
	);
	await env.press("Store");
	env.names = () => [...env.box().querySelectorAll(".fyh-row .fyh-name")].map(e => e.textContent);
	env.asked = () => env.calls.filter(x => x.method === "catalog_list").map(({ arg }) => [arg.sort, arg.order].filter(Boolean).join());
	env.pressed = () => env.box().querySelector('[aria-pressed="true"]').getAttribute("aria-label");
	env.type = async words => {
		const field = env.box().querySelector(".fyh-field");
		field.value = words;
		field.dispatchEvent(new env.window.Event("input"));
		await settle();
	};
	return env;
};
const kept = env => ({ "fySort:framey": env.window.localStorage.getItem("fySort:framey") });

test("one press on Sort shows every order, one more puts the list in it, and each card says why it stands there", async t => {
	const env = await store(t);
	await env.press("Search");
	assert.deepEqual(env.names(), ["Ant Lamp", "Bee Lamp", "Cat Clock"]);
	await env.press("Sort");
	assert.equal(env.pressed(), "Name, A to Z");
	assert.doesNotMatch(env.said(), /used|Best match/i, "nobody counts Framey's own plugins, and nothing is searched");
	await env.press("Newest first");
	assert.deepEqual(env.names(), ["Bee Lamp", "Cat Clock", "Ant Lamp"]);
	assert.match(env.said(), /Last changed 2 days ago/);
	await env.press("Sort");
	assert.equal(env.pressed(), "Newest first");
	await env.press("Name, Z to A");
	assert.deepEqual(env.names(), ["Cat Clock", "Bee Lamp", "Ant Lamp"]);
	assert.doesNotMatch(env.said(), /Last changed/);
});

test("the choice holds on the first page too, and after the window was closed", async t => {
	const env = await store(t);
	await env.press("Search");
	await env.press("Sort");
	await env.press("Newest first");
	await env.press("Back");
	assert.deepEqual(env.names(), ["Bee Lamp", "Cat Clock", "Ant Lamp"]);
	const again = await store(t, {}, { memory: kept(env) });
	assert.deepEqual(again.asked(), ["updated,desc"], "asked for once, in that order");
	assert.deepEqual(again.names(), ["Bee Lamp", "Cat Clock", "Ant Lamp"]);
});

test("the best match comes first until another order is chosen, and that one ends with the search", async t => {
	const env = await store(t, {}, { memory: { "fySort:framey": "updated" } });
	await env.press("Search");
	await env.type("ant");
	assert.deepEqual(env.names(), ["Ant Lamp", "Bee Lamp"], "called so before only speaking of it");
	await env.press("Sort");
	assert.equal(env.pressed(), "Best match first");
	await env.press("Newest first");
	assert.deepEqual(env.names(), ["Bee Lamp", "Ant Lamp"]);
	assert.equal(env.box().querySelector(".fyh-field").value, "ant", "what was typed is still there");
	await env.press(/^Ant Lamp/);
	await env.press("Back");
	assert.deepEqual(env.names(), ["Bee Lamp", "Ant Lamp"], "also on the way back from a plugin");
	await env.type("");
	assert.deepEqual(env.names(), ["Bee Lamp", "Cat Clock", "Ant Lamp"]);
	await env.type("ant");
	assert.deepEqual(env.names(), ["Ant Lamp", "Bee Lamp"]);
	assert.equal(kept(env)["fySort:framey"], "updated", "the list's own order was never touched");
});

test("a service that does not answer leaves the list as it was, and says so", async t => {
	const env = await store(t);
	await env.press("Search");
	await env.press("Sort");
	env.replies.catalog_list = { error: "Made-up silence" };
	await env.press("Newest first");
	assert.match(env.said(), /Made-up silence/);
	assert.equal(kept(env)["fySort:framey"], null);
});

test("without the Store's data file there is no Sort, and everything else works", async t => {
	const env = await store(t, {}, { more: [] });
	assert.deepEqual(env.asked(), ["name"]);
	await env.press("Search");
	assert.equal(env.find("Sort"), undefined);
	assert.deepEqual(env.names(), ["Ant Lamp", "Bee Lamp", "Cat Clock"]);
});
