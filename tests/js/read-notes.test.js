"use strict";
/* A note that has to be read counts as read only when a person answered it, or when its time ran out before their eyes.
 * Until then each new window is told it again, and the strip of tiles keeps it back. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { open, settle } = require("./home-fixture");

const GONE = { title: "Clock was removed", body: "Made-up way back.", duration: 0, note: "removed-clock|" };
const NEWS = { title: "Update available", body: "Made up.", note: "updates|v2", actions: [{ id: "open:settings", label: "Open Settings" }] };
const start = async (t, on = "#home") => {
	const env = await open(t, {}, { trusted: "auto", person: true });
	env.window.Framey.open(on);
	await settle();
	const notes = () => [...env.document.querySelectorAll('[data-fy="_core"][role="status"]')];
	return Object.assign(env, {
		tell: note => env.event("_core", "notice", note),
		notes: () => notes().map(it => it.textContent),
		read: () => env.sent("note_read").map(call => call.arg),
		click: (name, real = true) => {
			env.real = real;
			[...notes()[0].querySelectorAll("button")].find(it => it.textContent === name).click();
			env.real = false;
		},
	});
};
const seen = (env, state) => {
	Object.defineProperty(env.document, "visibilityState", { configurable: true, get: () => state });
	env.document.dispatchEvent(new env.window.Event("visibilitychange"));
};

test("it is read once the person dismisses it, and is said once however often the service sends it", async t => {
	const env = await start(t);
	env.tell(GONE);
	env.tell(GONE);
	assert.equal(env.notes().length, 1);
	env.clock.tick(600000);
	assert.deepEqual(env.read(), [], "nobody has answered it yet");
	env.click("Dismiss");
	assert.deepEqual([env.notes(), env.read()], [[], [GONE.note]]);
});

test("over the strip of tiles it waits, and the full page shows it", async t => {
	const env = await start(t, "#launcher");
	env.tell(GONE);
	env.tell(NEWS);
	env.clock.tick(60000);
	assert.deepEqual([env.notes(), env.read()], [[], []]);
	env.window.Framey.open("#home");
	await settle();
	assert.equal(env.notes().length, 2);
});

test("a window that nobody sees keeps it back too", async t => {
	const env = await start(t);
	seen(env, "hidden");
	env.tell(NEWS);
	env.clock.tick(60000);
	assert.deepEqual([env.notes(), env.read()], [[], []]);
	seen(env, "visible");
	assert.equal(env.notes().length, 1);
	seen(env, "hidden");
	env.clock.tick(5000);
	assert.deepEqual(env.read(), [], "its time ran out while nobody saw it");
	seen(env, "visible");
	assert.equal(env.notes().length, 1);
	env.clock.tick(5000);
	assert.deepEqual([env.notes(), env.read()], [[], [NEWS.note]]);
});

test("a press by a script does not count as read, also before a person's first press", async t => {
	const env = await start(t);
	env.tell(GONE);
	env.click("Dismiss", false);
	env.tell(NEWS);
	env.click("Open Settings", false);
	assert.deepEqual(env.read(), []);
	const again = await start(t);
	again.tell(NEWS);
	again.click("Open Settings");
	assert.deepEqual(again.read(), [NEWS.note]);
});

test("newer words about the same take the place of the older ones", async t => {
	const env = await start(t);
	env.tell({ ...NEWS, duration: 0 });
	env.tell({ ...NEWS, duration: 0, body: "Newer.", note: "updates|v3" });
	assert.equal(env.notes().length, 1);
	assert.ok(env.notes()[0].includes("Newer."));
	assert.deepEqual(env.read(), []);
	env.click("Dismiss");
	assert.deepEqual(env.read(), ["updates|v3"]);
});
