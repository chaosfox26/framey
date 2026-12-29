"use strict";
// The bridge alone, with a synthetic Framey API: calls, events and downloads.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createFrameyDeckyBridge } = require("../../decky_runtime/compat/decky-bridge.js");
const PENDING = "__framey_decky_rpc_pending__";
const done = value => ({ __framey_decky_rpc_result__: 1, value });

function bridge(api = {}, resultVersion = 1, onBackend) {
	let disposed = false;
	const wires = [];
	const value = createFrameyDeckyBridge({
		api: {
			events: {
				on(name, fn) {
					const wire = { name, fn };
					wires.push(wire);
					return () => wires.splice(wires.indexOf(wire), 1);
				},
			},
			...api,
		},
		resultVersion,
		onBackend,
		realm: () => globalThis,
		active() {
			if (disposed) throw new Error("disposed");
		},
		isDisposed: () => disposed,
		safely: fn => fn(),
		unsupported(name) {
			throw new Error("unsupported " + name);
		},
		errorMessage: error => String(error?.message ?? error),
	});
	return {
		...value,
		wires,
		send: (name, payload) => wires.filter(wire => wire.name === name).forEach(wire => wire.fn(payload)),
		dispose() {
			disposed = true;
			value.dispose();
		},
	};
}

test("events with capitals, colons, slashes and long names reach their own listener", () => {
	const b = bridge(),
		names = ["timerDone", "state:changed", "download/progress", "has space", "é", "n".repeat(60), "decky.compat.event"],
		heard = [];
	for (const name of names) b.addEventListener(name, (...args) => heard.push([name, ...args]));
	for (const name of names) b.send("decky.compat.event", { v: 1, name, args: [name.length, true] });
	assert.deepEqual(
		heard,
		names.map(name => [name, name.length, true]),
	);
});

test("plain event names still use Framey's own events", () => {
	const b = bridge(),
		heard = [];
	const listener = (...args) => heard.push(args);
	b.addEventListener("timer_event", listener);
	assert.deepEqual(
		b.wires.map(wire => wire.name),
		["timer_event"],
	);
	b.send("timer_event", [1, 2]);
	assert.deepEqual(heard, [[1, 2]]);
	b.removeEventListener("timer_event", listener);
	assert.equal(b.wires.length, 0);
});

test("a long call is collected by its ticket until the backend finishes", async () => {
	const sent = [];
	const replies = [{ [PENDING]: 7 }, { [PENDING]: 7 }, done({ files: 3 })];
	const b = bridge({
		call: async (method, arg) => {
			sent.push([method, arg]);
			return replies.shift();
		},
	});
	assert.deepEqual(await b.call("download", "big"), { files: 3 });
	assert.deepEqual(sent, [
		["download", { args: ["big"], legacy: false }],
		["download", { ticket: 7 }],
		["download", { ticket: 7 }],
	]);
});

test("a long call reports a late failure and stops asking once the plugin is gone", async () => {
	const failing = [{ [PENDING]: 1 }, { error: "disk full", code: "exception" }];
	const b = bridge({ call: async () => failing.shift() });
	await assert.rejects(b.call("download"), { message: "disk full", code: "exception" });
	let asked = 0,
		release;
	const gone = bridge({
		call: () => {
			asked++;
			return new Promise(resolve => (release = resolve));
		},
	});
	const waiting = gone.call("download");
	await new Promise(setImmediate);
	gone.dispose();
	await assert.rejects(waiting, /disposed/);
	release({ [PENDING]: 1 });
	await new Promise(setImmediate);
	assert.equal(asked, 1);
});

test("malformed tickets are refused instead of being asked for", async () => {
	for (const ticket of [0, -1, 1.5, "1", null, true]) {
		const b = bridge({ call: async () => ({ [PENDING]: ticket }) });
		await assert.rejects(b.call("x"), { code: "bad_response" });
	}
	const extra = bridge({ call: async () => ({ [PENDING]: 1, value: 2 }) });
	await assert.rejects(extra.call("x"), { code: "bad_response" });
});

test("a download Framey cut short fails with a reason instead of passing as complete", async () => {
	const b = bridge({ fetch: async () => ({ status: 200, text: '{"items":[1,2', truncated: true }) });
	await assert.rejects(b.fetchNoCors("https://example.invalid/private?key=synthetic"), error => {
		assert.equal(error.code, "too_large");
		assert.match(error.message, /larger than Framey/);
		assert.doesNotMatch(error.message, /synthetic/);
		return true;
	});
	const legacy = await b.legacyFetchNoCors("https://example.invalid/private?key=synthetic");
	assert.equal(legacy.success, false);
	assert.match(legacy.result, /larger than Framey/);
	const whole = bridge({ fetch: async () => ({ status: 200, text: "ok", truncated: false }) });
	assert.equal(await (await whole.fetchNoCors("https://example.invalid/")).text(), "ok");
});

test("a wait for the backend is told, then what came of it, and quick calls tell nothing", async t => {
	t.mock.timers.enable({ apis: ["setTimeout"] });
	const told = [],
		answers = [];
	const b = bridge({ call: () => new Promise((resolve, reject) => answers.push({ resolve, reject })) }, 1, (state, why) =>
		told.push(why ? [state, why] : state),
	);
	const ask = async (wait, finish) => {
		const reply = b.call("read").catch(error => error.message);
		await new Promise(setImmediate);
		t.mock.timers.tick(wait);
		finish(answers.shift());
		return reply;
	};
	await ask(100, call => call.resolve(done(1)));
	assert.deepEqual(told, []);
	await ask(5000, call => call.resolve({ error: "There is no room to start this plugin yet." }));
	assert.deepEqual(told, ["waiting", ["failed", "There is no room to start this plugin yet."]]);
	await ask(100, call => call.resolve(done(1)));
	assert.deepEqual(told.splice(0), ["waiting", ["failed", "There is no room to start this plugin yet."], "ready"]);
	await ask(5000, call => call.reject(new Error("gone")));
	await ask(5000, call => call.resolve(done(1)));
	assert.deepEqual(told, ["waiting", ["failed", "gone"], "waiting", "ready"]);
});

test("the first wait is for the plugin to start, and a ticket ends it", async t => {
	t.mock.timers.enable({ apis: ["setTimeout"] });
	const told = [],
		answers = [];
	const b = bridge({ call: () => new Promise(resolve => answers.push(resolve)) }, 1, state => told.push(state));
	const both = Promise.all([b.call("download"), b.call("read")]);
	await new Promise(setImmediate);
	t.mock.timers.tick(5000);
	assert.deepEqual(told, ["starting"]);
	answers.shift()({ [PENDING]: 1 });
	await new Promise(setImmediate);
	assert.deepEqual(told, ["starting", "ready"]);
	t.mock.timers.tick(60000);
	answers.shift()(done(1));
	answers.shift()(done(2));
	await both;
	b.dispose();
	t.mock.timers.tick(60000);
	assert.deepEqual(told, ["starting", "ready"]);
});

test("64 calls at once are all answered, also when Framey would refuse that many together", async () => {
	let going = 0,
		most = 0;
	const asked = new Map();
	const b = bridge({
		call: async (method, envelope) => {
			most = Math.max(most, ++going);
			try {
				if (going > 24) return { error: "module busy; too many pending calls", code: "busy" };
				await new Promise(resolve => setImmediate(resolve));
				const { ticket } = envelope,
					number = ticket ?? envelope.args[0];
				asked.set(number, (asked.get(number) || 0) + 1);
				return !ticket && number % 2 ? { [PENDING]: number } : done(number);
			} finally {
				going--;
			}
		},
	});
	const numbers = Array.from({ length: 64 }, (_, index) => index + 1);
	assert.deepEqual(await Promise.all(numbers.map(number => b.call("ping", number))), numbers);
	assert.ok(most <= 8, "at once: " + most);
	assert.equal(asked.get(1), 2, "a slow one was asked for again");
	assert.equal(await b.call("ping", 100), 100, "and there is a turn for the next one");
});

test("calls that failed give their turn back, and those that wait are sent when the page closes", async () => {
	const sent = [];
	let fail = true;
	const b = bridge({
		call: async (method, { args }) => {
			sent.push(args[0]);
			if (fail) throw new Error("broken");
			return new Promise(() => {});
		},
	});
	const failed = await Promise.allSettled(Array.from({ length: 20 }, (_, index) => b.call("go", index)));
	assert.ok(failed.every(one => one.status === "rejected"));
	assert.equal(sent.length, 20);
	fail = false;
	const calls = Array.from({ length: 12 }, (_, index) => b.call("go", index));
	assert.equal(sent.length, 28, "the first eight are sent at once: a page that is closing has no later moment");
	b.dispose();
	assert.equal(sent.length, 32, "the rest too, before dispose() is over: a page may save many things as it closes");
	assert.ok((await Promise.allSettled(calls)).every(one => one.status === "rejected"));
	assert.equal(sent.length, 32, "each once");
});

test("what a plugin sends may be a file or bytes, and arrives with its kind", async () => {
	const sent = [];
	const b = bridge({
		fetch: async (url, init) => {
			sent.push(JSON.parse(JSON.stringify(init))); // As it travels to Framey.
			return { status: 200, text: "ok" };
		},
	});
	const bytes = Uint8Array.from({ length: 100000 }, (_, i) => i % 256);
	const post = (body, headers) => b.fetchNoCors("https://example.invalid/up", { method: "POST", body, headers });
	assert.equal((await post(new Blob([bytes]))).ok, true);
	assert.equal(sent[0].method, "POST");
	assert.equal("body" in sent[0], false);
	assert.deepEqual(Buffer.from(sent[0].body_b64, "base64"), Buffer.from(bytes));
	await post(new Blob(["{}"], { type: "application/json" }));
	assert.deepEqual(sent[1].headers, { "content-type": "application/json" });
	await post(new Blob(["{}"], { type: "text/plain" }), { "Content-Type": "application/json", "X-Made-Up": "1" });
	assert.deepEqual(sent[2].headers, { "Content-Type": "application/json", "X-Made-Up": "1" });
	await post(bytes.subarray(1, 4));
	assert.equal(sent[3].body_b64, "AQID");
	await post(new URLSearchParams({ a: "1 2" }));
	assert.equal(Buffer.from(sent[4].body_b64, "base64").toString(), "a=1+2");
	assert.match(sent[4].headers["content-type"], /^application\/x-www-form-urlencoded/);
	await post("plain words", new Headers({ "X-Made-Up": "2" }));
	assert.deepEqual(sent[5], { method: "POST", body: "plain words", headers: { "x-made-up": "2" } });
	await post("plain words", [["X-Made-Up", "3"]]);
	assert.deepEqual(sent[6].headers, { "x-made-up": "3" });
	await post(bytes.subarray(1, 4), [["X-Made-Up", "4"]]);
	assert.deepEqual(sent[7].headers, { "x-made-up": "4" });
});

test("an upload that is too large for Framey is refused at once, with the limit", async () => {
	let asked = 0;
	const b = bridge({ fetch: async () => (asked++, { status: 200, text: "ok" }) });
	for (const [body, limit] of [
		[new Blob([new Uint8Array(500000)]), /\(180 KB\)/],
		["x".repeat(300000), /\(256 KB\)/],
	])
		await assert.rejects(b.fetchNoCors("https://example.invalid/up", { method: "POST", body }), error => {
			assert.equal(error.code, "too_large");
			assert.match(error.message, limit);
			return true;
		});
	const older = await b.legacyFetchNoCors("https://example.invalid/up", { body: new Blob([new Uint8Array(500000)]) });
	assert.match(older.result, /^This upload .*\(180 KB\)/);
	assert.equal(asked, 0);
	await b.fetchNoCors("https://example.invalid/up", { method: "POST", body: new Uint8Array(180 * 1024) });
	assert.equal(asked, 1);
	await b.fetchNoCors("https://example.invalid/up", { method: "POST", body: "\u20ac".repeat(80000) });
	assert.equal(asked, 2);
});
