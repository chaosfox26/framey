"use strict";
// api.run and api.jobs, for a plugin's page in Framey's window and for a room inside Steam: inside_steam/runs.js.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createFrameyRuns } = require("../../inside_steam/runs.js");

const settled = () => new Promise(setImmediate);

/* A made-up service: it notes each question, and answers when the test says so. */
function service() {
	const open = [];
	const ask = what =>
		new Promise((answer, refuse) => open.push({ what, answer, refuse: code => refuse(Object.assign(new Error(code), { code })) }));
	const page = createFrameyRuns({ ask, world: globalThis });
	return {
		page,
		open,
		/* The next question of this kind, taken off the list. */
		async next(kind) {
			for (let tries = 0; tries < 50; tries++) {
				const at = open.findIndex(it => it.what.do === kind);
				if (at >= 0) return open.splice(at, 1)[0];
				await settled();
			}
			assert.fail("nobody asked to " + kind + ": " + JSON.stringify(open.map(it => it.what)));
		},
	};
}
const runs = (job, turn, part = null, text = "") => ({ job, name: "convert", turn, state: "running", part, text });
const done = (job, turn, result) => ({ job, name: "convert", turn, state: "done", result: JSON.stringify(result) });
const failed = (job, turn, code, error) => ({ job, name: "convert", turn, state: "failed", code, error });

test("a quick function costs one question", async () => {
	const { page, open, next } = service();
	const job = page.run("add", [2, 3]);
	const asked = await next("run");
	assert.deepEqual(asked.what, { do: "run", name: "add", args: [2, 3] });
	asked.answer(done("a", 1, { sum: 5 }));
	assert.deepEqual(await job, { sum: 5 });
	await settled();
	assert.deepEqual(open, []);
});

test("progress, and then the result, which the service may forget", async () => {
	const { page, open, next } = service();
	const heard = [];
	const job = page.run("convert", ["film"]).progress(now => heard.push([now.state, now.part, now.text]));
	(await next("run")).answer(runs("a", 0));
	let watch = await next("watch");
	assert.deepEqual(watch.what.jobs, { a: 0 });
	watch.answer({ jobs: [runs("a", 1, 0.4, "Copying")] });
	watch = await next("watch");
	assert.deepEqual(watch.what.jobs, { a: 1 });
	assert.deepEqual([job.name, job.now.part], ["convert", 0.4]);
	watch.answer({ jobs: [done("a", 2, "film.webm")] });
	assert.equal(await job, "film.webm");
	assert.deepEqual(heard, [
		["running", null, ""],
		["running", 0.4, "Copying"],
	]);
	assert.deepEqual((await next("heard")).what.jobs, ["a"]);
	assert.deepEqual(open, []);
});

test("many at once have one question for news, and an old answer to it does not count", async () => {
	const { page, next } = service();
	const one = page.run("convert", []),
		two = page.run("convert", []);
	(await next("run")).answer(runs("a", 0));
	const old = await next("watch");
	(await next("run")).answer(runs("b", 0));
	const both = await next("watch");
	assert.deepEqual(both.what.jobs, { a: 0, b: 0 });
	assert.equal(old.what.page, both.what.page);
	old.answer({ jobs: [] });
	both.answer({ jobs: [done("a", 1, 1), done("b", 1, 2)] });
	assert.deepEqual(await Promise.all([one, two]), [1, 2]);
});

test("a failure has its code, and a mistake in the page's own function stops nothing", async t => {
	t.mock.method(console, "error", () => {});
	const { page, next } = service();
	const job = page.run("convert", []).progress(() => {
		throw new Error("mine");
	});
	(await next("run")).answer(runs("a", 0));
	(await next("watch")).answer({ jobs: [failed("a", 1, "no_card", "There is no card")] });
	await assert.rejects(job, { code: "no_card", message: "There is no card" });
	const refused = page.run("convert", []);
	(await next("run")).refuse("busy");
	await assert.rejects(refused, { code: "busy" });
});

test("stop asks for the end, also before the service has given it a number", async () => {
	const { page, next } = service();
	const job = page.run("convert", []);
	const asked = await next("run");
	const stopped = job.stop();
	asked.answer(runs("a", 0));
	const end = await next("end");
	assert.equal(end.what.job, "a");
	end.answer({ ok: true });
	await stopped;
	(await next("watch")).answer({ jobs: [failed("a", 1, "stopped", "It was stopped")] });
	await assert.rejects(job, { code: "stopped" });
	await job.stop(); // Once it is over, there is nothing to ask.
});

test("a hundred begin 32 at a time, and one that is stopped in the line never begins", async () => {
	const { page, open, next } = service();
	const all = Array.from({ length: 100 }, (_, n) => page.run("add", [n]));
	await settled();
	assert.equal(open.length, 32);
	all[99].stop();
	const last = assert.rejects(all[99], { code: "stopped" });
	for (let n = 0; n < 99; n++) {
		const asked = await next("run");
		asked.answer(done("j" + n, 1, asked.what.args[0]));
	}
	assert.deepEqual(await Promise.all(all.slice(0, 99)), [...Array(99).keys()]);
	await last;
	assert.deepEqual(open, []);
});

test("a page that opens again finds what runs, how far it is, and what ended meanwhile", async () => {
	const { page, next } = service();
	const asked = page.jobs();
	(await next("jobs")).answer({ jobs: ["a", "b", "c"].map(job => ({ job, name: "convert" })) });
	const watch = await next("watch");
	assert.deepEqual(watch.what.jobs, { a: -1, b: -1, c: -1 });
	watch.answer({ jobs: [runs("a", 7, 0.5, "Copying"), done("b", 3, "film.webm"), failed("c", 2, "exit", "It ended")] });
	const [a, b, c] = await asked;
	assert.deepEqual([a.name, a.now.part, a.now.text], ["convert", 0.5, "Copying"]);
	assert.equal(await b, "film.webm");
	await assert.rejects(c, { code: "exit" });
	const heard = [];
	a.progress(now => heard.push(now.part));
	assert.deepEqual(heard, [0.5]);
	const again = page.jobs();
	(await next("jobs")).answer({ jobs: [{ job: "a", name: "convert" }] });
	assert.equal((await again)[0], a);
});

test("no jobs, no question for news", async () => {
	const { page, open, next } = service();
	const asked = page.jobs();
	(await next("jobs")).answer({ jobs: [] });
	assert.deepEqual(await asked, []);
	assert.deepEqual(open, []);
});

test("without a place for the question it asks again, and when the page is over all of them end", async t => {
	t.mock.timers.enable({ apis: ["setTimeout"] });
	const { page, next } = service();
	const job = page.run("convert", []);
	(await next("run")).answer(runs("a", 0));
	(await next("watch")).refuse("busy");
	await settled();
	t.mock.timers.tick(1000);
	(await next("watch")).refuse("disposed");
	await assert.rejects(job, { code: "disposed" });
});
