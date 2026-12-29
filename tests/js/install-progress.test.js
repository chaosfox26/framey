"use strict";
/* The screen while a plugin is installed: how far it is, and a Cancel button for as long as that can still work. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { settle, plugin, open, kept, later, installRain } = require("./home-fixture");

const job = (more = {}) => ({
	job: 7,
	id: "rain",
	action: "install",
	stage: "download",
	index: 2,
	total: 5,
	label: "Downloading",
	state: "running",
	measured: null,
	error: null,
	can_cancel: true,
	...more,
});
const tell = async (env, more) => {
	env.event("_core", "catalog_progress", job(more));
	await settle();
};
const installing = (t, more = {}) =>
	installRain(t, null, { catalog_job: { job: job() }, catalog_cancel: { ok: true, job: 7 }, ...more });
const filled = env => parseFloat(env.box().querySelector(".fyh-bar i").style.width);

test("an install says what it is doing and how far it is", async t => {
	const env = await installing(t);
	assert.match(env.said(), /Downloading/);
	await tell(env, { measured: { done: 500000, total: 1000000 } });
	assert.match(env.said(), /Downloading, 50%/);
	const half = filled(env);
	assert.ok(half > 20 && half < 40, "half of the second step of five");
	await tell(env, { measured: { done: 1500000, total: null } });
	assert.match(env.said(), /Downloading, 1\.5 MB/, "without a size there is no percentage");
	await tell(env, { id: "other", label: "Something else" });
	assert.doesNotMatch(env.said(), /Something else/);
	await tell(env, { stage: "start", index: 5, label: "Starting the plugin", can_cancel: false });
	assert.match(env.said(), /Starting the plugin/);
	assert.ok(filled(env) > half);
	env.replies.list = [plugin("rain", "Rain Window")];
	env.answer(env.sent("catalog_install")[0], { ok: "rain" });
	await settle();
	assert.match(env.said(), /Rain Window is ready/);
});

test("Cancel stops an install, and that is calm news", async t => {
	const env = await installing(t);
	await env.press("Cancel");
	assert.deepEqual(JSON.parse(JSON.stringify(env.sent("catalog_cancel")[0].arg)), { job: 7 });
	assert.match(env.said(), /Cancelling/);
	assert.equal(env.find("Cancel"), undefined);
	env.answer(env.sent("catalog_install")[0], { error: "Installation cancelled. Nothing was changed.", code: "cancelled" });
	await settle();
	assert.match(env.said(), /Cancelled\. Nothing was changed\./);
	assert.equal(env.box().querySelector(".fyh-bad"), null);
	assert.ok(env.find(/^Rain Window/), "back in the Store");
});

test("once it is too late to cancel, the screen says so and has no such button", async t => {
	const env = await installing(t);
	await tell(env, { stage: "install", index: 4, label: "Putting it in place", can_cancel: false });
	assert.equal(env.find("Cancel"), undefined);
	assert.match(env.said(), /Too late to cancel/);
	const late = await installing(t, { catalog_cancel: { error: "It is too late to cancel.", code: "too_late" } });
	await late.press("Cancel");
	assert.equal(late.find("Cancel"), undefined);
	assert.match(late.said(), /Too late to cancel/);
});

test("without the two calls the plain waiting screen is shown, with no Cancel", async t => {
	const env = await installing(t, { catalog_job: { error: "unknown method" } });
	assert.match(env.said(), /Installing/);
	assert.match(env.said(), /You can close Framey/);
	await tell(env);
	assert.equal(env.find("Cancel"), undefined);
	assert.equal(env.sent("catalog_job").length, 1, "it does not keep asking");
});

test("progress is followed only while that screen is showing", async t => {
	const env = await installing(t);
	const heard = env.window.Framey.diag().subs;
	await env.press("Back");
	assert.equal(env.window.Framey.diag().subs, heard - 1);
	const other = await installing(t);
	other.find("Close").click();
	assert.equal(other.window.Framey.diag().subs, heard - 2, "and the closed window no longer waits for news of pages");
	const idle = await open(t);
	await idle.press("Store");
	assert.equal(idle.sent("catalog_job").length, 0);
});

test("opening Framey during an install shows how far it is", async t => {
	const first = await installing(t);
	const env = await open(t, { catalog_job: { job: job() } }, { memory: kept(first) });
	assert.match(env.said(), /Rain Window|Downloading/);
	assert.ok(env.find("Cancel"));
	env.replies.list = [plugin("rain", "Rain Window")];
	await tell(env, { state: "ok", index: 5, can_cancel: false });
	assert.match(env.said(), /Ready to use/);
});

test("opening Framey after an install failed says why", async t => {
	const first = await installing(t);
	const failed = { job: job({ state: "failed", error: "Disk is full", can_cancel: false }) };
	const env = await open(t, { catalog_job: failed }, { memory: kept(first) });
	assert.match(env.said(), /Disk is full/);
	await env.press("Back");
	assert.ok(env.find("Settings"));
});

const GONE = "This plugin was removed while its update was on the way, so the update was not installed.";
const REASON =
	"The new version could not start: " +
	"its helper program answered with a made-up fault that takes many words to describe. ".repeat(2) +
	"The old version is back. Any other files it changed were not put back.";

test("a plugin that was removed meanwhile is calm news, and can be installed again", async t => {
	const env = await installing(t);
	env.answer(env.sent("catalog_install")[0], { error: GONE, code: "removed" });
	await settle();
	assert.ok(env.said().includes(GONE));
	assert.equal(env.box().querySelector(".fyh-bad"), null);
	assert.equal(env.sent("catalog_install").length, 1, "it is never installed again by itself");
	await env.press("Install");
	await env.press("Install");
	assert.equal(env.sent("catalog_install").length, 2);
});

test("Install pressed while the first request still ends waits for it, then offers Install", async t => {
	const env = await installing(t, { catalog_install: null });
	await env.press("Back");
	await env.press(/^Rain Window/);
	await env.press("Install");
	await env.press("Install");
	env.answer(env.sent("catalog_install")[1], { error: "Another plugin is being installed", code: "busy" });
	await settle();
	assert.doesNotMatch(env.said(), /That did not work|Another plugin/);
	assert.match(env.said(), /Downloading/, "it shows how far the first request is");
	env.answer(env.sent("catalog_install")[0], { error: GONE, code: "removed" });
	await tell(env, { state: "failed", error: GONE, can_cancel: false });
	assert.ok(env.said().includes(GONE));
	assert.equal(env.document.body.textContent.split(GONE).length, 2, "said once");
	assert.ok(env.find("Install"));
	assert.equal(env.sent("catalog_install").length, 2, "it is never installed again by itself");
});

test("another plugin being installed is a reason to wait, not something to follow", async t => {
	const env = await installing(t, { catalog_job: { job: job({ id: "other" }) } });
	env.answer(env.sent("catalog_install")[0], { error: "Another plugin is being installed", code: "busy" });
	await settle();
	assert.match(env.said(), /Another plugin is being installed/);
	assert.ok(env.find("Try again"));
});

test("a long reason can be read to its end, on the screen and after leaving it", async t => {
	const env = await installing(t);
	env.answer(env.sent("catalog_install")[0], { error: REASON, code: "restore_failed" });
	await settle();
	assert.ok(env.said().includes(REASON));
	assert.doesNotMatch(env.said(), /Nothing else was changed/, "that would not be true here");
	const gone = await installing(t);
	await gone.press("Back");
	gone.answer(gone.sent("catalog_install")[0], { error: REASON, code: "restore_failed" });
	await settle();
	gone.clock.tick(59000);
	assert.ok(gone.document.body.textContent.includes(REASON), "it stays until it is dismissed");
	assert.match(gone.document.body.textContent, /Rain Window was not installed/);
});

test("news in a Store with more than one page has room to be read", async t => {
	const rows = ["Amber", "Birch", "Cedar", "Dune", "Rain Window"].map((name, i) => ({
		id: name === "Rain Window" ? "rain" : "p" + i,
		name,
		version: "1.0.0",
		eligible: true,
		identity: "made-up",
		compat: { state: "ok" },
	}));
	const env = await installing(t, { catalog_list: { rows: [rows[4], ...rows.slice(0, 4)], origin: "network" } });
	env.answer(env.sent("catalog_install")[0], { error: "Installation cancelled. Nothing was changed.", code: "cancelled" });
	await settle();
	assert.match(env.said(), /Cancelled\. Nothing was changed\./);
	assert.doesNotMatch(env.said(), /1 of 2/);
	assert.equal(env.find("Search"), undefined);
	await env.press("Next page");
	assert.ok(env.find("Search"));
});

test("the focus stays on Cancel while the install moves on, and never drops off the window", async t => {
	const env = await installing(t);
	env.find("Cancel").focus();
	const cancel = env.document.activeElement;
	await tell(env, { measured: { done: 500000, total: 1000000 } });
	assert.equal(env.document.activeElement, cancel, "the same button, so a press is never lost between two messages");
	await tell(env, { stage: "install", index: 4, label: "Putting it in place", can_cancel: false });
	assert.equal(env.document.activeElement, env.find("Back"), "Cancel is gone, so the way back has the focus");
	const other = await installing(t);
	other.find("Cancel").focus();
	await tell(other, { job: 8 });
	await other.press("Cancel");
	assert.deepEqual(JSON.parse(JSON.stringify(other.sent("catalog_cancel")[0].arg)), { job: 8 }, "the newest job");
	assert.equal(other.document.activeElement, other.find("Back"));
});

const store = ["Amber", "Birch", "Cedar", "Dune", "Ember", "Flint", "Gale", "Hazel", "Iris"].map((name, i) => ({
	id: "p" + i,
	name,
	version: "1.0.0",
	eligible: true,
	compat: { state: "ok" },
}));
test("turning a page of search results keeps the focus", async t => {
	const env = await open(t, { catalog_list: { rows: store, origin: "network" } });
	await env.press("Store");
	await env.press("Search");
	env.find("Next page").focus();
	await env.press("Next page");
	assert.equal(env.document.activeElement, env.find("Next page"));
	await env.press("Next page");
	assert.match(env.document.activeElement.getAttribute("aria-label"), /^Iris/, "no next page is left, so the first result");
});

test("an install that failed after Framey was closed is told when it is opened again, once", async t => {
	const env = await installing(t);
	await env.press("Close");
	env.answer(env.sent("catalog_install")[0], { error: "Disk is full" });
	await settle();
	env.clock.tick(60000);
	env.window.Framey.open("#home");
	await settle();
	const told = () => env.document.body.textContent.split("Rain Window was not installed").length - 1;
	assert.equal(told(), 1);
	assert.match(env.document.body.textContent, /Disk is full/);
	later(env, 9000);
	const again = await open(t, {}, { memory: { ...env.window.localStorage }, session: { ...env.window.sessionStorage } });
	assert.doesNotMatch(again.document.body.textContent, /Disk is full/);
});

test("an install that worked after Framey was closed is told once, by the page it leads to", async t => {
	const env = await installing(t);
	await env.press("Close");
	env.replies.list = [plugin("rain", "Rain Window")];
	env.answer(env.sent("catalog_install")[0], { ok: "rain" });
	await settle();
	env.window.Framey.open("#home");
	await settle();
	assert.match(env.said(), /Ready to use/);
	assert.doesNotMatch(env.document.body.textContent, /Rain Window is ready/);
});

test("when the install is followed again on a new screen, its end is told once", async t => {
	const env = await installing(t);
	await env.press("Close");
	env.window.Framey.open("#home");
	await settle();
	assert.match(env.said(), /Downloading/);
	await tell(env, { state: "failed", error: "Disk is full", can_cancel: false });
	env.answer(env.sent("catalog_install")[0], { error: "Disk is full" });
	await settle();
	assert.equal(env.document.body.textContent.split("Disk is full").length - 1, 1);
});

test("when the last message about an install is lost, its answer still ends the waiting screen", async t => {
	const env = await installing(t);
	await env.press("Close");
	env.window.Framey.open("#home");
	await settle();
	assert.match(env.said(), /Downloading/);
	env.replies.catalog_job = { job: job({ state: "failed", error: "Disk is full", can_cancel: false }) };
	env.answer(env.sent("catalog_install")[0], { error: "Disk is full" });
	await settle();
	assert.doesNotMatch(env.said(), /Downloading/);
	assert.equal(env.document.body.textContent.split("Disk is full").length - 1, 1);
});
