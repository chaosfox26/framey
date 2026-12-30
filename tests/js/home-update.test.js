"use strict";
/* Framey's first screen updates Framey through the real update service, in a throwaway home that still keeps the older
   version. Nothing that stops halfway may cost the person the way back. */
const assert = require("node:assert/strict");
const path = require("node:path");
const { spawn } = require("node:child_process");
const { createInterface } = require("node:readline");
const { test } = require("node:test");
const { ROOT } = require("./harness");
const { open, settle } = require("./home-fixture");

const BEFORE = { runs: "running", kept: "older", plugins: true };
const AFTER = { runs: "offered", kept: "running", plugins: true };

const service = async t => {
	const child = spawn(process.env.FRAMEY_PYTHON || "python3", [path.join(ROOT, "tests/fixtures/update_service.py")], {
		stdio: ["pipe", "pipe", "inherit"],
		env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" },
	});
	const over = new Promise(done => child.once("exit", done));
	t.after(() => {
		child.stdin.end();
		return over;
	});
	const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]();
	const next = async () => {
		const { value, done } = await lines.next();
		assert.ok(!done, "the update service stopped");
		return JSON.parse(value);
	};
	assert.ok((await next()).ready);
	let turn = Promise.resolve(),
		id = 0;
	return (method, arg) => {
		const mine = turn.then(async () => {
			child.stdin.write(JSON.stringify({ id: ++id, method, arg }) + "\n");
			return (await next()).reply;
		});
		turn = mine.catch(() => {});
		return mine;
	};
};

/* From the first screen to the button that updates Framey. What the window asks about Framey reaches the service. */
const toUpdate = async (t, offer = "v9.0.0") => {
	const ask = await service(t);
	await ask("fixture_offer", offer);
	const real = ["loader", "loader_check", "loader_update", "loader_done", "loader_roll"];
	const owed = new Set();
	const call = method => arg => {
		const answer = ask(method, arg).finally(() => owed.delete(answer));
		owed.add(answer);
		return answer;
	};
	const env = await open(t, Object.fromEntries(real.map(method => [method, call(method)])));
	/* An answer can lead to the next call, so this goes on until the window waits for nothing. */
	const quiet = async () => {
		while (owed.size) {
			await Promise.all(owed);
			await settle();
		}
	};
	const press = async label => {
		await env.press(label);
		await quiet();
	};
	const versions = () => ask("fixture_versions");
	await quiet();
	await press("Settings");
	await press("Check for updates");
	assert.equal(env.sent("loader_update").length, 0);
	assert.deepEqual(await versions(), BEFORE, "looking costs nothing");
	return { env, ask, press, versions };
};
const stillTheWayBack = async w => {
	assert.deepEqual(await w.versions(), BEFORE);
	assert.equal(w.env.sent("loader_done").length, 0);
	assert.ok((await w.ask("loader_roll")).ok, "going back works");
	assert.equal((await w.versions()).runs, "older");
};

test("an update that works leaves the version that ran as the one to go back to", async t => {
	const w = await toUpdate(t);
	await w.press("Update Framey");
	assert.match(w.env.said(), /Installed\. Framey opens again soon/);
	assert.deepEqual(await w.versions(), AFTER);
	assert.ok((await w.ask("loader_roll")).ok);
	assert.equal((await w.versions()).runs, "running");
});

test("the button says that the way back stays, and one press updates", async t => {
	const w = await toUpdate(t);
	assert.match(w.env.said(), /Framey v9\.0\.0 is ready\. The old one is kept/);
	await w.press("Update Framey");
	assert.equal(w.env.sent("loader_update").length, 1);
});

test("a download that is cut off says so and leaves both versions", async t => {
	const w = await toUpdate(t);
	await w.ask("fixture_break");
	await w.press("Update Framey");
	assert.equal(w.env.sent("loader_update").length, 1);
	assert.ok(w.env.find("Try again"), w.env.said());
	await stillTheWayBack(w);
});

test("Cancel at the service's own question about an older version leaves both versions", async t => {
	const w = await toUpdate(t, "v0.0.1");
	await w.press("Use the older one");
	assert.match(w.env.said(), /Going back to v0\.0\.1/);
	await w.press("Cancel");
	await stillTheWayBack(w);
});

test("an update the service refuses, because another version came out meanwhile, leaves both versions", async t => {
	const w = await toUpdate(t);
	await w.ask("fixture_offer", "v9.0.1");
	await w.press("Update Framey");
	assert.match(w.env.said(), /release changed/);
	await stillTheWayBack(w);
});
