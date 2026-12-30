"use strict";
/* The window's update pages, answered by the real update service in a throwaway home. The person must always keep a
   way back: nothing that stops halfway may cost the older Framey. */
const assert = require("node:assert/strict");
const path = require("node:path");
const { spawn } = require("node:child_process");
const { createInterface } = require("node:readline");
const { test } = require("node:test");
const { ROOT, START, readLoaderConstants } = require("./harness");
const { boot, settle } = require("./window-fixture");

const { PANEL_JS } = readLoaderConstants(["PANEL_JS"]);
const FILES = PANEL_JS.filter(file => !START.includes(file));
const BEFORE = { runs: "running", kept: "older", plugins: true };
const AFTER = { runs: "offered", kept: "running", plugins: true };

const service = async t => {
	const child = spawn(process.env.FRAMEY_PYTHON || "python3", [path.join(ROOT, "tests/fixtures/update_service.py")], {
		stdio: ["pipe", "pipe", "inherit"],
		env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" },
	});
	const waiting = new Map();
	const over = new Promise(done => child.once("exit", done));
	let id = 0;
	await new Promise((yes, no) => {
		child.once("exit", code => no(new Error("the service stopped: " + code)));
		createInterface({ input: child.stdout }).on("line", line => {
			const message = JSON.parse(line);
			if (message.ready) return yes();
			waiting.get(message.id)(message.reply);
			waiting.delete(message.id);
		});
	});
	t.after(async () => {
		child.stdin.end();
		await over;
	});
	return {
		ask: (method, arg) =>
			new Promise(done => {
				waiting.set(++id, done);
				child.stdin.write(JSON.stringify({ id, method, arg }) + "\n");
			}),
		async idle() {
			do {
				await Promise.race([over, new Promise(done => setTimeout(done, 5))]);
				await settle();
			} while (waiting.size);
		},
	};
};

const open = async (t, route, offer = "v9.0.0") => {
	const real = await service(t);
	await real.ask("fixture_offer", offer);
	const answers = new Proxy({}, { has: () => true, get: (_, method) => arg => real.ask(method, arg) });
	const w = boot(answers, FILES);
	t.after(w.close);
	const press = async label => {
		await w.click(label);
		await real.idle();
	};
	await w.open(route);
	await real.idle();
	return { ...w, press, real, versions: () => real.ask("fixture_versions") };
};

/* From the page "Versions and notes" to the button that starts the update. */
const choose = async w => {
	await w.press("Check for updates");
	await w.press("Update");
	assert.match(w.text(), /v9\.0\.0|v0\.0\.1/);
	assert.deepEqual(await w.versions(), BEFORE, "asking costs nothing");
};

test("an update works while the older Framey is kept, and then goes back to the one that ran", async t => {
	const w = await open(t, "#settings:updates");
	await choose(w);
	await w.press("Update now");
	assert.deepEqual(await w.versions(), AFTER);
	assert.equal(w.sent("loader_done").length, 0);
	await w.press("Back");
	await w.press("Go back a version");
	assert.deepEqual(await w.versions(), AFTER, "it asks first");
	await w.press("Go back a version");
	assert.equal((await w.versions()).runs, "running");
	assert.equal((await w.versions()).plugins, true);
	assert.match(w.text(), /Rolled back, Framey is restarting/);
});

test("Cancel leaves both versions, at the first question and at the one about an older version", async t => {
	const w = await open(t, "#settings:updates", "v0.0.1");
	await choose(w);
	await w.press("Cancel");
	assert.deepEqual(await w.versions(), BEFORE);
	await w.press("Update");
	await w.press("Update now");
	assert.match(await w.all(), /Going back to v0\.0\.1/);
	await w.press("Cancel");
	assert.deepEqual(await w.versions(), BEFORE);
	await w.press("Go back a version");
	await w.press("Go back a version");
	assert.equal((await w.versions()).runs, "older");
});

test("a failed update says why, and leaves both versions and the way back", async t => {
	const w = await open(t, "#settings:updates");
	await choose(w);
	await w.real.ask("fixture_break");
	await w.press("Update now");
	assert.match(await w.all(), /cut off|download/i);
	assert.deepEqual(await w.versions(), BEFORE);
	await w.press("Back");
	await w.press("Go back a version");
	await w.press("Go back a version");
	assert.equal((await w.versions()).runs, "older");
});

test("a version from History works the same way, and a failure costs nothing", async t => {
	const w = await open(t, "#settings:updates");
	await w.real.ask("fixture_break");
	const pick = async () => {
		await w.press("History");
		await w.press("9.0.0");
		await w.press("Install this version");
		assert.match(w.text(), /older/i);
		await w.press("Continue");
	};
	await pick();
	assert.deepEqual(await w.versions(), BEFORE);
	await w.real.ask("fixture_offer", "v9.0.0");
	await w.open("#settings:updates");
	await w.real.idle();
	await pick();
	assert.deepEqual(await w.versions(), AFTER);
});

test("Keep this version asks, and only then deletes the older Framey", async t => {
	const w = await open(t, "#settings:updates");
	await w.press("Keep this version");
	assert.deepEqual(await w.versions(), BEFORE);
	await w.press("Cancel");
	assert.deepEqual(await w.versions(), BEFORE);
	await w.press("Keep this version");
	await w.press("Keep this version");
	assert.deepEqual(await w.versions(), { ...BEFORE, kept: null });
	await w.press("Back");
	assert.equal(w.control("Go back a version"), undefined);
});

/* The way from Framey's first screen: Settings, Check for updates, Update Framey. */
const fromHome = async (t, offer) => {
	const w = await open(t, "#home", offer);
	await w.press("Settings");
	await w.press("Check for updates");
	await w.press(w.control("Use the older one") ? "Use the older one" : "Update Framey");
	return w;
};
/* Presses on until the update has started, whatever is asked first. */
const goOn = async w => {
	for (const label of ["Update", "Use older", "Continue"]) if (!w.sent("loader_update").length && w.control(label)) await w.press(label);
};

test("from the first screen too, a failed update leaves both versions", async t => {
	const w = await fromHome(t);
	await w.real.ask("fixture_break");
	await goOn(w);
	assert.equal(w.sent("loader_update").length, 1);
	assert.deepEqual(await w.versions(), BEFORE);
});

test("from the first screen too, Cancel at the question about an older version leaves both versions", async t => {
	const w = await fromHome(t, "v0.0.1");
	await goOn(w);
	await w.press("Cancel");
	assert.deepEqual(await w.versions(), BEFORE);
});
