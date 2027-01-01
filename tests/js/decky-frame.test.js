"use strict";
// Runs Framey-owned source with a private closure seam and entirely synthetic realm.
// No load(), document, view runtime, browser, vendor code or native timer is used.
const assert = require("node:assert/strict");
const test = require("node:test");
const vm = require("node:vm");
const source = require("./decky-compat-source.cjs").compatSource();
const seam = "return Object.freeze({ load, status, icon, show, hide, renew, found, goodbye: sayGoodbye, forget, dispose });";
assert.equal(source.split(seam).length, 2, "exact current-host seam");
const context = vm.createContext({ module: { exports: {} } });
vm.runInContext(
	source.replace(
		seam,
		"return Object.freeze({load,status,dispose,__timerTest:{instrument(){world.instrument(realm)},setRealm(value){realm=value},resourceCount(){return resources.size}}});",
	),
	context,
);
const createHost = context.module.exports.createFrameyDeckyHost;

function fixture() {
	const timers = new Map(),
		frames = new Map(),
		cancellations = [],
		observerCounts = [],
		urls = new Set();
	let timerId = 0,
		frameId = 0,
		unregistered = 0;
	class Target {
		constructor() {
			this.listeners = [];
		}
		addEventListener(name, listener, init) {
			this.listeners.push({ name, listener, init });
		}
		removeEventListener(name, listener) {
			this.listeners = this.listeners.filter(v => v.name !== name || v.listener !== listener);
		}
	}
	const realm = new Target();
	function add(kind, fn, delay, args) {
		const id = ++timerId;
		timers.set(id, { kind, fn, delay, args });
		return id;
	}
	function cancel(kind, id, pool) {
		assert.equal(this, realm, "native cancel receiver");
		cancellations.push({ kind, id });
		pool.delete(id);
	}
	class Observer {
		constructor(callback) {
			this.callback = callback;
			this.disconnects = 0;
			observerCounts.push(this);
		}
		disconnect() {
			this.disconnects++;
		}
	}
	Object.assign(realm, {
		EventTarget: Target,
		MutationObserver: Observer,
		ResizeObserver: Observer,
		IntersectionObserver: Observer,
		URL: {
			createObjectURL() {
				const url = "owned:" + urls.size;
				urls.add(url);
				return url;
			},
			revokeObjectURL(url) {
				urls.delete(url);
			},
		},
		setTimeout(fn, delay, ...args) {
			assert.equal(this, realm, "native schedule receiver");
			return add("timeout", fn, delay, args);
		},
		setInterval(fn, delay, ...args) {
			assert.equal(this, realm, "native schedule receiver");
			return add("interval", fn, delay, args);
		},
		clearTimeout(id) {
			return cancel.call(this, "timeout", id, timers);
		},
		clearInterval(id) {
			return cancel.call(this, "interval", id, timers);
		},
		requestAnimationFrame(fn) {
			assert.equal(this, realm);
			const id = ++frameId;
			frames.set(id, { kind: "raf", fn, args: [] });
			return id;
		},
		cancelAnimationFrame(id) {
			return cancel.call(this, "raf", id, frames);
		},
	});
	const host = createHost(
		{
			call() {
				throw Error("backend calls forbidden");
			},
			cleanup() {
				return () => unregistered++;
			},
			events: {
				on() {
					throw Error("subscriptions forbidden");
				},
			},
		},
		{
			name: "Own synthetic timer fixture",
			createViewRuntime() {
				throw Error("view/browser execution forbidden");
			},
		},
	);
	host.__timerTest.setRealm(realm);
	host.__timerTest.instrument();
	const baseline = host.__timerTest.resourceCount();
	function fire(kind, id, ...invocation) {
		const receiver = invocation.length ? invocation[0] : realm,
			values = invocation[1];
		const pool = kind === "raf" ? frames : timers,
			record = pool.get(id);
		assert.ok(record, "scheduled callback exists");
		if (record.kind !== "interval") pool.delete(id);
		return Reflect.apply(record.fn, receiver, values ?? record.args);
	}
	return {
		host,
		realm,
		timers,
		frames,
		cancellations,
		observerCounts,
		urls,
		baseline,
		fire,
		resources: () => host.__timerTest.resourceCount() - baseline,
		unregistered: () => unregistered,
	};
}
for (const [kind, start] of [
	["timeout", "setTimeout"],
	["interval", "setInterval"],
	["raf", "requestAnimationFrame"],
]) {
	test(kind + " preserves scheduler-supplied receiver for strict callback", () => {
		const f = fixture(),
			receiver = { label: "scheduler receiver" };
		let seen;
		const id = f.realm[start](function () {
			"use strict";
			seen = this;
		}, 10);
		f.fire(kind, id, receiver, [123]);
		assert.equal(seen, receiver);
		f.host.dispose();
	});
}
for (const [kind, start] of [
	["timeout", "setTimeout"],
	["interval", "setInterval"],
	["raf", "requestAnimationFrame"],
]) {
	test(kind + " preserves undefined null string number and object scheduler receivers without coercion", () => {
		const f = fixture();
		for (const receiver of [undefined, null, "receiver string", 42, { owned: true }]) {
			let seen = "not called";
			const id = f.realm[start](function () {
				"use strict";
				seen = this;
			}, 10);
			f.fire(kind, id, receiver, []);
			assert.equal(seen, receiver);
			if (kind === "interval") f.realm.clearInterval(id);
		}
		f.host.dispose();
	});
}
for (const [start, stop] of [
	["setInterval", "clearTimeout"],
	["setTimeout", "clearInterval"],
]) {
	test(start + "/" + stop + " leaves zero owned records after 100 valid cross-clears", () => {
		const f = fixture();
		for (let i = 0; i < 100; i++) f.realm[stop](f.realm[start](() => {}, 10));
		assert.equal(f.timers.size, 0, "native timer pool is empty");
		assert.equal(f.resources(), 0, "host ownership pool is empty");
		f.host.dispose();
	});
}
test("timeout callback arguments and scheduling delay pass through without copying values", () => {
	const f = fixture(),
		object = { owned: true };
	let seen;
	const id = f.realm.setTimeout(
		function (...args) {
			seen = args;
		},
		37,
		object,
		2,
		"three",
	);
	assert.equal(f.timers.get(id).delay, 37);
	f.fire("timeout", id);
	assert.equal(seen[0], object);
	assert.deepEqual(seen.slice(1), [2, "three"]);
	f.host.dispose();
});
test("interval repeats retain one record and forward arguments", () => {
	const f = fixture(),
		seen = [];
	const id = f.realm.setInterval(value => seen.push(value), 10, "tick");
	f.fire("interval", id);
	f.fire("interval", id);
	assert.deepEqual(seen, ["tick", "tick"]);
	assert.equal(f.resources(), 1);
	f.realm.clearInterval(id);
	assert.equal(f.resources(), 0);
	f.host.dispose();
});
test("timeout completion releases ownership before callback and leaves newly created timer owned", () => {
	const f = fixture();
	let inside, second;
	const first = f.realm.setTimeout(() => {
		inside = f.resources();
		second = f.realm.setTimeout(() => {}, 1);
	}, 1);
	f.fire("timeout", first);
	assert.equal(inside, 0);
	assert.equal(f.resources(), 1);
	assert.ok(f.timers.has(second));
	f.host.dispose();
	assert.equal(f.timers.size, 0);
});
test("RAF timestamp is forwarded and RAF completion releases its record", () => {
	const f = fixture();
	let stamp;
	const id = f.realm.requestAnimationFrame(value => (stamp = value));
	f.fire("raf", id, undefined, [90.25]);
	assert.equal(stamp, 90.25);
	assert.equal(f.resources(), 0);
	f.host.dispose();
});
test("RAF and timeout identical numeric IDs remain independent when timeout is cleared", () => {
	const f = fixture();
	const timeout = f.realm.setTimeout(() => {}, 1),
		raf = f.realm.requestAnimationFrame(() => {});
	assert.equal(timeout, raf);
	f.realm.clearTimeout(timeout);
	assert.equal(f.resources(), 1);
	assert.equal(f.frames.size, 1);
	f.host.dispose();
	assert.equal(f.frames.size, 0);
});
test("RAF and interval identical numeric IDs remain independent when RAF is cancelled", () => {
	const f = fixture();
	const interval = f.realm.setInterval(() => {}, 1),
		raf = f.realm.requestAnimationFrame(() => {});
	assert.equal(interval, raf);
	f.realm.cancelAnimationFrame(raf);
	assert.equal(f.resources(), 1);
	assert.equal(f.timers.size, 1);
	f.host.dispose();
	assert.equal(f.timers.size, 0);
});
test("RAF completion cannot release same-ID interval ownership", () => {
	const f = fixture();
	const interval = f.realm.setInterval(() => {}, 1),
		raf = f.realm.requestAnimationFrame(() => {});
	assert.equal(interval, raf);
	f.fire("raf", raf);
	assert.equal(f.resources(), 1);
	f.host.dispose();
	assert.equal(f.timers.size, 0);
});
test("timeout completion cannot release same-ID RAF ownership", () => {
	const f = fixture();
	const timeout = f.realm.setTimeout(() => {}, 1),
		raf = f.realm.requestAnimationFrame(() => {});
	assert.equal(timeout, raf);
	f.fire("timeout", timeout);
	assert.equal(f.resources(), 1);
	f.host.dispose();
	assert.equal(f.frames.size, 0);
});
test("dispose cancels every remaining timeout interval and RAF exactly once", () => {
	const f = fixture();
	f.realm.setTimeout(() => {}, 1);
	f.realm.setInterval(() => {}, 1);
	f.realm.requestAnimationFrame(() => {});
	f.host.dispose();
	assert.equal(f.timers.size + f.frames.size, 0);
	assert.deepEqual(
		f.cancellations.map(v => v.kind),
		["timeout", "interval", "raf"],
	);
	assert.equal(f.host.__timerTest.resourceCount(), 0);
	f.host.dispose();
	assert.equal(f.cancellations.length, 3);
	assert.equal(f.unregistered(), 1);
});
test("completed and explicitly cleared timers are not cancelled again on disposal", () => {
	const f = fixture();
	const done = f.realm.setTimeout(() => {}, 1),
		cleared = f.realm.setInterval(() => {}, 1);
	f.fire("timeout", done);
	f.realm.clearTimeout(cleared);
	assert.equal(f.cancellations.length, 1);
	f.host.dispose();
	assert.equal(f.cancellations.length, 1);
});
test("already queued callbacks cannot run after disposal", () => {
	const f = fixture();
	let calls = 0;
	const t = f.realm.setTimeout(() => calls++, 1),
		i = f.realm.setInterval(() => calls++, 1),
		r = f.realm.requestAnimationFrame(() => calls++);
	const queued = [f.timers.get(t).fn, f.timers.get(i).fn, f.frames.get(r).fn];
	f.host.dispose();
	for (const fn of queued) Reflect.apply(fn, f.realm, [10]);
	assert.equal(calls, 0);
});
test("scheduling after disposal returns zero without native allocation", () => {
	const f = fixture();
	f.host.dispose();
	for (const name of ["setTimeout", "setInterval", "requestAnimationFrame"])
		assert.equal(
			f.realm[name](() => {}, 1),
			0,
		);
	assert.equal(f.timers.size + f.frames.size, 0);
	assert.equal(f.host.__timerTest.resourceCount(), 0);
});
test("throwing timeout callback is contained and completed ownership is released", () => {
	const f = fixture();
	const id = f.realm.setTimeout(() => {
		throw Error("owned timeout failure");
	}, 1);
	assert.doesNotThrow(() => f.fire("timeout", id));
	assert.ok(f.host.status().errors.includes("owned timeout failure"));
	assert.equal(f.resources(), 0);
	f.host.dispose();
});
test("throwing interval callback is contained while interval remains owned", () => {
	const f = fixture();
	const id = f.realm.setInterval(() => {
		throw Error("owned interval failure");
	}, 1);
	assert.doesNotThrow(() => f.fire("interval", id));
	assert.equal(f.resources(), 1);
	f.realm.clearTimeout(id);
	assert.equal(f.resources(), 0);
	f.host.dispose();
});
test("listener observer and owned object-URL cleanup remains unchanged", () => {
	const f = fixture(),
		target = new f.realm.EventTarget();
	target.addEventListener("owned", () => {});
	for (const name of ["MutationObserver", "ResizeObserver", "IntersectionObserver"]) new f.realm[name](() => {});
	f.realm.URL.createObjectURL({});
	f.realm.setInterval(() => {}, 1);
	f.host.dispose();
	assert.equal(target.listeners.length, 0);
	assert.equal(f.realm.listeners.length, 0);
	assert.equal(f.urls.size, 0);
	assert.deepEqual(
		f.observerCounts.map(v => v.disconnects),
		[1, 1, 1],
	);
	assert.equal(f.timers.size, 0);
	assert.equal(f.host.__timerTest.resourceCount(), 0);
});
test("invalid timer callbacks remain rejected without allocating ownership", () => {
	const f = fixture();
	for (const name of ["setTimeout", "setInterval", "requestAnimationFrame"])
		assert.throws(() => f.realm[name]("code string", 1), /Timer callback must be a function/);
	assert.equal(f.resources(), 0);
	assert.equal(f.timers.size + f.frames.size, 0);
	f.host.dispose();
});
