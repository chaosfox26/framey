"use strict";
// A plugin's page asks a program of its own on this headset: what goes through the door, and what does not.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { compatSource } = require("./decky-compat-source.cjs");
const { openPlugin, withBoth } = require("./decky-renderers.cjs");
const create = new Function(compatSource() + "\nreturn createFrameyDeckyDoor;")();
const ADDRESS = "http://127.0.0.1:45678/" + "ab".repeat(32);
const clock = { setTimeout: () => 1, clearTimeout() {} };
const REFUSED = { status: 403, headers: new Map([["framey-door", "closed"]]) };
const FINE = { status: 200, headers: new Map() };

const given = (reply = { address: ADDRESS }) => create({ ask: async () => reply, clock, say() {}, own: end => end });

test("what a page asks of this headset goes through the door, whole", async () => {
	const door = given();
	assert.equal(await door.open(), ADDRESS + "/ " + ADDRESS.replace("http", "ws") + "/");
	const asked = [];
	const browser = async (url, init) => (asked.push([url, init]), FINE);
	const init = { method: "POST" };
	for (const [url, place] of [
		["http://localhost:5000/a%20b?c=d", "/5000/a%20b?c=d"],
		["http://127.0.0.1:5000", "/5000/"],
		["http://[::1]:5000//a", "/5000//a"],
		["http://localhost/a", "/80/a"],
	]) {
		assert.equal(await door.fetch(url, init, browser), FINE);
		assert.deepEqual(asked.pop(), [ADDRESS + place, init]);
	}
	for (const url of [
		"https://made.up/",
		"http://made.up:5000/",
		"https://localhost:5000/",
		"data:,a",
		"/a",
		"http://localhost.made.up/",
	])
		assert.equal(door.fetch(url, init, browser), null, url);
	assert.deepEqual(asked, []);
});

test("a refusal is an error with a reason, and an answer of the program itself never is", async () => {
	const door = given();
	await door.open();
	const says = answer => door.fetch("http://localhost:8080/json", {}, async () => answer);
	await assert.rejects(says(REFUSED), /only the programs of its own plugin/);
	await assert.rejects(says({ ...REFUSED, status: 502 }), /This plugin's program does not answer/);
	assert.equal((await says({ status: 403, headers: new Map() })).status, 403);
});

test("without an address nothing changes", async () => {
	const door = given({});
	assert.equal(await door.open(), "");
	assert.equal(
		door.fetch("http://localhost:5000/", {}, () => assert.fail()),
		null,
	);
});

test("an open line is the browser's own, only to this headset, and ends with the page", async () => {
	const ends = [],
		made = [];
	class Line {
		static OPEN = 1;
		constructor(url, protocols) {
			made.push([url, protocols]);
			this.closed = false;
		}
		addEventListener(name, listener) {
			this["on" + name] = listener;
		}
		close() {
			this.closed = true;
		}
	}
	const door = create({ ask: async () => ({ address: ADDRESS }), clock, say() {}, own: end => (ends.push(end), end) });
	await door.open();
	const Near = door.socket({ WebSocket: Line }, () => "refused");
	const line = new Near("ws://localhost:5000/ws", ["made"]);
	assert.deepEqual(made, [[ADDRESS.replace("http", "ws") + "/5000/ws", ["made"]]]);
	assert.ok(line instanceof Near);
	assert.equal(Near.OPEN, 1);
	ends[0]();
	assert.equal(line.closed, true);
	Near("ws://made.up/");
	assert.equal(made.length, 1);
});

const PLUGIN = `(() => {
	let said = "none";
	try { new WebSocket("ws://made.up:5000/"); } catch (error) { said = error.message; }
	return { content: window.SP_REACT.createElement("p", { id: "said" }, said) };
})`;
for (const door of [true, false])
	withBoth(
		test,
		door ? "an opened plugin has its door" : "a plugin without the mark asks nobody for a door",
		async (t, make) => {
			const asked = [];
			const opened = await openPlugin(t, make, PLUGIN, {
				...(door ? { door: true } : {}),
				api: { call: async (method, envelope) => (asked.push([method, envelope]), { address: ADDRESS }) },
			});
			assert.deepEqual(asked, door ? [["framey_door", { door: true }]] : []);
			assert.match(opened.find("#said").textContent, /unsupported network\.WebSocket/);
			const rule = opened.find("meta").content;
			assert.equal(/connect-src data: http:\S+\/ ws:\S+\/;/.test(rule), door);
			assert.equal(rule.includes(ADDRESS), door);
		},
	);
