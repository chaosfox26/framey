"use strict";
// An answer of any size as the browser's own Response: inside_steam/pieces.js with a made-up service.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createFrameyPieces } = require("../../inside_steam/pieces.js");
const { createFrameyDeckyBridge } = require("../../decky_runtime/compat/decky-bridge.js");
const { createFrameyRoomApi } = (() => {
	globalThis.createFrameyPieces = createFrameyPieces;
	globalThis.createFrameyRuns = require("../../inside_steam/runs.js").createFrameyRuns;
	globalThis.createFrameyHeadset = require("../../fy-headset.js").createFrameyHeadset;
	globalThis.createFrameySteamNews = require("../../fy-steam-news.js").createFrameySteamNews;
	return require("../../inside_steam/room-api.js");
})();
const calm = () => new Promise(go => setTimeout(go, 5));

/* As fy_pieces.py: it holds `data` and gives out `size` bytes with each question. */
function service(data, { size = 100, status = 200, headers = { "content-type": "text/plain" }, breaks } = {}) {
	const said = [];
	let at = 0;
	const next = () => {
		if (breaks !== undefined && at >= breaks) throw Object.assign(new Error("closed early"), { code: "network" });
		const piece = data.subarray(at, (at += size));
		return { b64: Buffer.from(piece).toString("base64"), done: at >= data.length, job: "j" };
	};
	const ask = async what => {
		said.push(what);
		await null;
		if (what.do === "stop") return { ok: true };
		if (what.do === "give") return { done: false };
		if (what.do === "open" && "length" in what) return { job: "j" };
		return what.do === "next" ? next() : { status, headers, ...next() };
	};
	return { said, ask, stream: createFrameyPieces({ ask, world: globalThis }) };
}
const many = n => Uint8Array.from({ length: n }, (_, i) => (i * 7) & 255);

test("the answer is a Response with everything that plugins read of it", async () => {
	const words = Buffer.from(JSON.stringify({ games: ["é", 2] }));
	const answer = () => service(words, { size: 5, headers: { "content-type": "application/json", "x-own": "1" } }).stream("https://a.test/");
	const first = await answer();
	assert.ok(first instanceof Response);
	assert.deepEqual([first.ok, first.status, first.headers.get("X-Own")], [true, 200, "1"]);
	assert.deepEqual(await first.json(), { games: ["é", 2] });
	assert.equal(await (await answer()).text(), words.toString());
	assert.equal((await (await answer()).arrayBuffer()).byteLength, words.length);
	assert.equal((await (await answer()).blob()).type, "application/json");
	const parts = [];
	for await (const part of (await answer()).body) parts.push(...part);
	assert.deepEqual(Buffer.from(parts), words);
});

test("a small answer is one question, and every status is an answer", async () => {
	const made = service(Buffer.from("no"), { status: 404 });
	const answer = await made.stream("https://a.test/", { method: "PATCH", headers: new Headers({ "X-A": "b" }), body: "hello" });
	assert.deepEqual([answer.ok, answer.status, await answer.text()], [false, 404, "no"]);
	assert.deepEqual(made.said, [
		{ do: "open", url: "https://a.test/", method: "PATCH", timeout: undefined, headers: { "x-a": "b" }, body: "hello" },
	]);
	const none = service(Buffer.from(""), { status: 204 });
	assert.equal(await (await none.stream("https://a.test/")).text(), "");
});

test("a server is not asked for more than the plugin may read soon", async () => {
	const made = service(many(20 << 20), { size: 128 << 10 });
	const answer = await made.stream("https://a.test/");
	await new Promise(go => setTimeout(go, 100));
	const before = made.said.length;
	assert.ok(before <= 34, before + " pieces, 4 MB");
	const reader = answer.body.getReader();
	await reader.read();
	await reader.cancel();
	await calm();
	assert.equal(made.said.at(-1).do, "stop");
});

test("a break in the middle is an error with its code, never a short answer", async () => {
	const made = service(many(1000), { breaks: 300 });
	const answer = await made.stream("https://a.test/");
	await assert.rejects(answer.arrayBuffer(), { code: "network" });
});

/* Both services end by themselves after `calls` questions, so that a fault here cannot fill the headset's memory. */
const endless = (piece, calls) => {
	const said = [];
	const ask = async what => {
		said.push(what.do);
		if (what.do === "stop") return { ok: true };
		if (said.length > calls) throw new Error("asked too often");
		await null;
		return { status: 200, headers: {}, b64: piece, done: false, job: "j" };
	};
	return { said, stream: createFrameyPieces({ ask, world: globalThis }) };
};

test("an end that is known only after the last piece ends the answer, with one more question", async () => {
	const said = [];
	const ask = async what => {
		said.push(what.do);
		return what.do === "open"
			? { status: 200, headers: { "content-type": "text/plain" }, b64: "aGk=", done: false, job: "j" }
			: { b64: "", done: true, job: "j" };
	};
	const stream = createFrameyPieces({ ask, world: globalThis });
	assert.equal(await (await stream("https://a.test/")).text(), "hi");
	assert.deepEqual(said, ["open", "next"]);
});

test("an answer that never ends is stopped at 128 MB, however it is read", async () => {
	const { said, stream } = endless(Buffer.alloc(128 << 10).toString("base64"), 1200);
	const reader = (await stream("https://a.test/")).body.getReader();
	let bytes = 0;
	await assert.rejects(
		async () => {
			for (;;) bytes += (await reader.read()).value.length;
		},
		{ code: "too_large" },
	);
	assert.ok(bytes <= 128 << 20, bytes + " bytes");
	assert.equal(said.at(-1), "stop");
});

test("a server that says at once that it is larger is not read at all", async () => {
	const made = service(many(1000), { headers: { "content-length": String((128 << 20) + 1) } });
	await assert.rejects(made.stream("https://a.test/"), { code: "too_large" });
	assert.deepEqual(
		made.said.map(what => what.do),
		["open", "stop"],
	);
	const head = await made.stream("https://a.test/", { method: "HEAD" });
	assert.equal(head.headers.get("content-length"), "134217729");
});

test("empty pieces without an end are an error, and not a page that asks for ever", async () => {
	const { said, stream } = endless("", 50);
	await assert.rejects((await stream("https://a.test/")).text(), { code: "network" });
	assert.deepEqual(said, ["open", "next", "stop"]);
});

test("AbortController stops it before, and in the middle", async () => {
	const control = new AbortController(),
		made = service(many(20 << 20), { size: 128 << 10 });
	const answer = await made.stream("https://a.test/", { signal: control.signal });
	control.abort();
	await assert.rejects(answer.arrayBuffer(), { name: "AbortError" });
	assert.ok(made.said.some(what => what.do === "stop"));
	await assert.rejects(made.stream("https://a.test/", { signal: control.signal }), { name: "AbortError" });
});

test("bodies: bytes, forms and blobs keep their kind, and a large one goes in pieces", async () => {
	const small = service(Buffer.from("ok"));
	await small.stream("https://a.test/", { method: "POST", body: new Blob(["abc"], { type: "image/png" }) });
	assert.equal(small.said[0].headers["content-type"], "image/png");
	assert.equal(Buffer.from(small.said[0].body_b64, "base64").toString(), "abc");
	const form = new FormData();
	form.set("a", "1");
	await small.stream("https://a.test/", { method: "POST", body: form });
	assert.match(small.said.at(-1).headers["content-type"], /^multipart\/form-data; boundary=/);
	for (const body of [many(300000), "é".repeat(200000)]) {
		const large = service(Buffer.from("ok"));
		assert.equal(await (await large.stream("https://a.test/", { method: "PUT", body })).text(), "ok");
		const given = Buffer.concat(large.said.filter(it => it.do === "give").map(it => Buffer.from(it.b64, "base64")));
		/* Not deepEqual: when that fails on large buffers, its comparison takes gigabytes. */
		assert.ok(given.equals(Buffer.from(body)));
		assert.equal(large.said[0].length, given.length);
		assert.ok(large.said.every(it => JSON.stringify(it).length < 256 * 1024));
	}
});

test("forty at once wait for each other here, four at a time", async () => {
	let now = 0,
		most = 0;
	const stream = createFrameyPieces({
		world: globalThis,
		ask: async () => {
			most = Math.max(most, ++now);
			await calm();
			now--;
			return { status: 200, headers: {}, b64: "", done: true, job: "j" };
		},
	});
	await Promise.all(Array.from({ length: 40 }, () => stream("https://a.test/")));
	assert.equal(most, 4);
});

test("a Decky plugin's fetchNoCors gets answers over the old limit, in both of its forms", async () => {
	const made = service(many(900000), { size: 128 << 10 });
	const bridge = createFrameyDeckyBridge({
		api: { stream: made.stream },
		realm: () => globalThis,
		active() {},
		safely: fn => fn(),
		errorMessage: String,
	});
	const answer = await bridge.fetchNoCors("https://a.test/");
	assert.ok(answer instanceof Response);
	assert.equal((await answer.arrayBuffer()).byteLength, 900000);
	assert.equal(made.said[0].timeout, 60);
	const older = service(Buffer.from("x".repeat(700000)), { size: 128 << 10 });
	const legacy = createFrameyDeckyBridge({ api: { stream: older.stream }, realm: () => globalThis, active() {}, safely: fn => fn() });
	const said = await legacy.legacyFetchNoCors("https://a.test/", { json: [1] });
	assert.deepEqual([said.success, said.result.body.length], [true, 700000]);
	assert.deepEqual([older.said[0].method, older.said[0].body, older.said[0].headers["content-type"]], ["POST", "[1]", "application/json"]);
});

test("inside Steam it goes over the room's own line, and ends with the room", async () => {
	const sent = [];
	const room = createFrameyRoomApi({ id: "a", key: "k", world: globalThis, send: text => sent.push(JSON.parse(text)) });
	const wanted = room.api.stream("https://a.test/");
	await calm();
	assert.deepEqual([sent[0].core, sent[0].a.do, sent[0].k], ["fetch", "open", "k"]);
	room.hear(JSON.stringify({ n: sent[0].n, out: { status: 200, headers: {}, b64: "aGk=", done: true, job: "j" } }));
	assert.equal(await (await wanted).text(), "hi");
	room.close();
	await assert.rejects(room.api.stream("https://a.test/"), { code: "disposed" });
});

test("a room of a plugin inside Steam runs its helper's functions in the same way", async () => {
	const sent = [];
	const room = createFrameyRoomApi({ id: "a", key: "k", world: globalThis, send: text => sent.push(JSON.parse(text)) });
	const wanted = room.api.run("add", 2, 3);
	await calm();
	assert.deepEqual([sent[0].core, sent[0].a], ["work", { do: "run", name: "add", args: [2, 3] }]);
	room.hear(JSON.stringify({ n: sent[0].n, out: { job: "j", turn: 1, state: "done", result: '{"sum":5}' } }));
	assert.deepEqual(await wanted, { sum: 5 });
	const refused = room.api.jobs();
	room.hear(JSON.stringify({ n: sent[1].n, out: { error: "not authorized" } }));
	await assert.rejects(refused, /not authorized/);
	room.close();
	await assert.rejects(room.api.run("add"), { code: "disposed" });
	await assert.rejects(room.api.jobs(), { code: "disposed" });
});

/* A service that begins to answer only when the test says so. */
const slow = () => {
	const said = [],
		waiting = [];
	const ask = what => {
		said.push(what);
		return what.do === "open" ? new Promise(go => waiting.push(go)) : Promise.resolve({ ok: true });
	};
	return { said, waiting, stream: createFrameyPieces({ ask, world: globalThis }) };
};
const LATE = { status: 200, headers: {}, b64: "aGk=", done: false, job: "late" };

test("a plugin's own time limit counts at once, also before the server begins", async () => {
	const { said, waiting, stream } = slow(),
		began = performance.now();
	const wanted = stream("https://a.test/", { signal: AbortSignal.timeout(50) });
	setTimeout(() => waiting[0]?.(LATE), 1000).unref();
	await assert.rejects(wanted, { name: "TimeoutError" });
	assert.ok(performance.now() - began < 500, performance.now() - began + " ms");
	const { job } = said[0];
	assert.match(job, /^[0-9a-f]{16}$/, "it names the request, so that it can end it now");
	assert.deepEqual(said[1], { do: "stop", job });
	/* An older Framey gives its own number, and only with the answer. */
	waiting[0](LATE);
	await calm();
	assert.deepEqual(said[2], { do: "stop", job: "late" });
});

test("a large body is not sent on once it was stopped, and the next request does not wait for it", async () => {
	const control = new AbortController(),
		said = [];
	const ask = async what => {
		said.push(what.do);
		if (what.do === "give") control.abort();
		return what.do === "open" ? { job: "j", ...("length" in what ? {} : { ...LATE, done: true }) } : { done: false };
	};
	const stream = createFrameyPieces({ ask, world: globalThis });
	await assert.rejects(stream("https://a.test/", { method: "PUT", body: many(900000), signal: control.signal }), {
		name: "AbortError",
	});
	await calm();
	assert.deepEqual([...new Set(said)], ["open", "give", "stop"]);
	assert.equal(said.filter(what => what === "give").length, 1);
	assert.equal(await (await stream("https://a.test/")).text(), "hi");
});

const bridgeTo = stream =>
	createFrameyDeckyBridge({ api: { stream }, realm: () => globalThis, active() {}, safely: fn => fn(), errorMessage: String });

test("a Decky plugin may put a game's name into the address as it is", async () => {
	const made = service(Buffer.from("ok"));
	const { fetchNoCors } = bridgeTo(made.stream);
	for (const [written, sent] of [
		["https://a.test/search?term=Half-Life 2&all=1", "https://a.test/search?term=Half-Life%202&all=1"],
		["https://a.test/apps/Pok\u00e9 Game\u2122", "https://a.test/apps/Pok%C3%A9%20Game%E2%84%A2"],
		["https://a.test/apps/Half-Life%202", "https://a.test/apps/Half-Life%202"],
		[new URL("https://a.test/a b"), "https://a.test/a%20b"],
		["not an address", "not an address"], // Framey's service says what is wrong with it.
	]) {
		await fetchNoCors(written);
		assert.equal(made.said.at(-1).url, sent);
	}
});

const packed = (kind, data) => require("node:zlib")[kind === "gzip" ? "gzipSync" : "deflateSync"](data);

test("an answer that arrives compressed is unpacked, as the browser does it", async () => {
	for (const kind of ["gzip", "deflate"]) {
		const headers = { "content-type": "application/json", "content-encoding": kind, "content-length": "33" };
		const made = service(packed(kind, '{"games":[1,2,3]}'), { size: 7, headers });
		const answer = await made.stream("https://a.test/");
		assert.deepEqual(await answer.json(), { games: [1, 2, 3] });
		assert.deepEqual([...answer.headers.keys()], ["content-type"], "what was about the compressed form is gone");
	}
	const plain = service(Buffer.from("hi"), { headers: { "content-encoding": "identity" } });
	assert.equal(await (await plain.stream("https://a.test/")).text(), "hi");
	/* Browsers pay no attention to words there that name no packing. */
	for (const kind of ["", "none", "utf-8", "aws-chunked"]) {
		const odd = service(Buffer.from("hi"), { headers: { "content-encoding": kind } });
		assert.equal(await (await odd.stream("https://a.test/")).text(), "hi", kind);
	}
	const other = service(many(500), { headers: { "content-encoding": "br" } });
	await assert.rejects(other.stream("https://a.test/"), { code: "compressed" });
	assert.equal(other.said.at(-1).do, "stop");
	const broken = service(many(500), { headers: { "content-encoding": "gzip" } });
	await assert.rejects((await broken.stream("https://a.test/")).text());
});

/* Reads and forgets, so that no test holds a large answer. */
const count = async answer => {
	const reader = answer.body.getReader();
	for (let bytes = 0; ;) {
		const { value, done } = await reader.read();
		if (done) return bytes;
		bytes += value.length;
	}
};

test("a small compressed answer cannot fill the memory once it is unpacked", async () => {
	const zeros = packed("gzip", Buffer.alloc(40 << 20)); // 40 KB on its way.
	const made = service(zeros, { size: 1 << 10, headers: { "content-type": "text/plain", "content-encoding": "gzip" } });
	await assert.rejects(made.stream("https://a.test/").then(count), { code: "too_large", message: /32 MB/ });
});

test("text and JSON end at 32 MB, everything else at 128 MB, and the error says which", async () => {
	const says = async (type, size) =>
		service(many(10), { headers: { ...(type && { "content-type": type }), "content-length": String(size) } })
			.stream("https://a.test/")
			.then(
				() => "ok",
				error => error.message.match(/\d+ MB/)?.[0],
			);
	for (const type of ["application/json", "text/html; charset=utf-8", "application/ld+json", "image/svg+xml", "text/javascript"])
		assert.deepEqual([await says(type, 32 << 20), await says(type, (32 << 20) + 1)], ["ok", "32 MB"], type);
	for (const type of ["video/webm", "application/octet-stream", ""])
		assert.deepEqual([await says(type, 128 << 20), await says(type, (128 << 20) + 1)], ["ok", "128 MB"], type);
	const said = [];
	const stream = createFrameyPieces({
		world: globalThis,
		ask: async what => {
			said.push(what.do);
			if (said.length > 400) throw new Error("asked too often");
			return { status: 200, headers: { "content-type": "application/json" }, b64: LARGE, done: false, job: "j" };
		},
	});
	await assert.rejects(stream("https://a.test/").then(count), { code: "too_large", message: /32 MB/ });
	assert.equal(said.at(-1), "stop");
});
const LARGE = Buffer.alloc(128 << 10).toString("base64");

test("the words of the status arrive, and a status that no browser knows is still an answer", async () => {
	const says = async (status, reason) => {
		const ask = async () => ({ status, reason, headers: {}, b64: "aGk=", done: true, job: "j" });
		const answer = await bridgeTo(createFrameyPieces({ ask, world: globalThis })).fetchNoCors("https://a.test/");
		return [answer.ok, answer.status, answer.statusText, await answer.text()];
	};
	assert.deepEqual(await says(404, "Not Found"), [false, 404, "Not Found", "hi"]);
	assert.deepEqual(await says(999, "Request denied"), [false, 599, "999 Request denied", "hi"]);
	assert.deepEqual(await says(200, undefined), [true, 200, "", "hi"]);
});
