"use strict";
// A plugin's own large files and getExternalResourceURL, from the page's side.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { compatSource } = require("./decky-compat-source.cjs");
const { openPlugin, withBoth } = require("./decky-renderers.cjs");
const create = new Function(compatSource() + "\nreturn createFrameyDeckyStreams;")();
const ADDRESS = "http://127.0.0.1:45678/" + "ab".repeat(32);
const OWN = "http://127.0.0.1:1337/plugins/Made Up/";

function given(ask, clock = { setTimeout, clearTimeout }) {
	const said = [];
	return { said, streams: create({ ask, clock, say: state => said.push(state) }) };
}

test("the plugin's text gets the address of its own files, in styles too", async () => {
	const { streams, said } = given(async () => ({ address: ADDRESS }));
	assert.equal(await streams.open(), ADDRESS + "/");
	assert.equal(
		streams.source(`a='${OWN}assets/x.webm';b=\`url("${OWN}data/7.jpg")\``),
		`a='${ADDRESS}/plugins/Made Up/assets/x.webm';b=\`url("${ADDRESS}/plugins/Made Up/data/7.jpg")\``,
	);
	assert.deepEqual(said, ["ready"]);
});

test("an address on the internet goes through whole", async () => {
	const { streams } = given(async () => ({ address: ADDRESS }));
	await streams.open();
	const url = "https://made.up/a b?x=1&y=2#z";
	const made = new URL(streams.external(url));
	assert.equal(made.href.startsWith(ADDRESS + "/web?url="), true);
	assert.equal(made.searchParams.get("url"), url);
});

test("without a good address the plugin's text stays as it came", async () => {
	for (const reply of [
		null,
		{ error: "no" },
		{ address: "http://192.168.1.2:80/" + "ab".repeat(32) },
		{ address: ADDRESS + "; script-src *" },
		{ address: "http://127.0.0.1:1/" },
	]) {
		const { streams } = given(async () => reply);
		assert.equal(await streams.open(), "");
		assert.equal(streams.source(OWN), OWN);
		assert.equal(streams.external("https://made.up/"), "");
	}
	const { streams } = given(() => Promise.reject(new Error("no helper")));
	assert.equal(await streams.open(), "");
});

test("a helper that never answers holds the page up for a while only, and the page says so", async () => {
	const waiting = new Map();
	let next = 0;
	const { streams, said } = given(() => new Promise(() => {}), {
		setTimeout: (fn, after, ...rest) => (waiting.set(++next, [after, () => fn(...rest)]), next),
		clearTimeout: id => waiting.delete(id),
	});
	const opened = streams.open();
	const [notice, end] = [...waiting.values()];
	assert.deepEqual([notice[0], end[0]], [1000, 10000]);
	notice[1]();
	assert.deepEqual(said, ["starting"]);
	end[1]();
	assert.equal(await opened, "");
	assert.deepEqual(said, ["starting", "ready"]);
	assert.equal(waiting.size, 0);
});

const FILM = `(() => {
	const api = window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit.connect(2, "Example");
	let made;
	try { made = api.getExternalResourceURL("https://made.up/a.ogg"); } catch (error) { made = error.message; }
	return { content: window.SP_REACT.createElement("video", { id: "film", title: made,
		src: "http://127.0.0.1:1337/plugins/Example/assets/film.webm" }) };
})`;

for (const streams of [true, false])
	withBoth(test, streams ? "an opened plugin has its files" : "a plugin without the mark asks nobody", async (t, create) => {
		const asked = [];
		const opened = await openPlugin(t, create, FILM, {
			...(streams ? { streams: true } : {}),
			api: { call: async (method, envelope) => (asked.push([method, envelope]), { address: ADDRESS }) },
		});
		const film = opened.find("#film"),
			rule = opened.find("meta").content;
		assert.deepEqual(asked, streams ? [["framey_streams", { streams: true }]] : []);
		assert.equal(film.src.startsWith(streams ? ADDRESS : "http://127.0.0.1:1337/"), true);
		assert.match(film.title, streams ? /\/web\?url=https%3A%2F%2Fmade\.up%2Fa\.ogg$/ : /unsupported/);
		assert.match(rule, streams ? /connect-src data: http:\S+\/;/ : /connect-src data:;/);
		assert.equal(rule.includes(ADDRESS), streams);
	});

const PIXEL = `data:image/png;base64,${Buffer.concat([
	Buffer.from("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489", "hex"),
	Buffer.alloc(16),
]).toString("base64")}`;
const SMALL = `(() => {
	const small = "http://127.0.0.1:1337/plugins/Example/assets/a.png";
	return { content: window.SP_REACT.createElement("p", { id: "small", style: { backgroundImage: "url(" + small + ")" } }) };
})`;

withBoth(test, "a style gets a small picture of the plugin without asking anybody", async (t, create) => {
	const asked = [],
		assets = new Function(compatSource() + "\nreturn createFrameyDeckyAssets;")();
	const opened = await openPlugin(t, create, SMALL, {
		assets: assets("Example", { "dist/assets/a.png": PIXEL }),
		api: { call: async (...what) => asked.push(what) },
	});
	assert.match(opened.find("#small").style.backgroundImage, /^url\("?data:image\/png/);
	assert.deepEqual(asked, []);
});
