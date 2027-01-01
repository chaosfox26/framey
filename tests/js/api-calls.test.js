"use strict";
/* Calls to the service, files a plugin asks for, and answers that arrive too late. */
const { t, run, assert, path, TOK, fresh, flush, json } = require("./api-fixture");

t("api.i18n.load goes through _core locale and falls back quietly", async () => {
  const e = fresh();
  const api = e.plugin("p");
  const ok = api.i18n.load("fr");
  const call = e.sent("locale")[0];
  assert.deepStrictEqual(json(call.arg), { id: "p", lang: "fr" });
  assert.strictEqual(call.plugin, "_core");
  e.answer(call, { strings: { hello: "Bonjour" } });
  assert.strictEqual(await ok, true);
  e.window.Framey.i18n.setLang("fr");
  assert.strictEqual(api.t("hello"), "Bonjour");
  const bad = api.i18n.load("de");
  e.answer(e.sent("locale")[1], { error: "no such file" });
  assert.strictEqual(await bad, false);
  assert.strictEqual(await api.i18n.load("../../etc"), false);
  assert.strictEqual(e.sent("locale").length, 2);
  assert.strictEqual(api.i18n.add("de", { x: "y" }), 1);
});

t("api.call, api.fetch, api.resource, api.revoke use _core with pid", async () => {
  const e = fresh();
  const api = e.plugin("a");
  const c = api.call("set", { v: 1 });
  const first = e.calls[0];
  assert.strictEqual(first.plugin, "a");
  assert.strictEqual(first.method, "set");
  e.answer(first, { ok: 1 });
  assert.deepStrictEqual(json(await c), { ok: 1 });
  const f = api.fetch("https://example.org/x", { method: "GET", pid: "spoof" });
  const fc = e.sent("fetch")[0];
  assert.strictEqual(fc.plugin, "_core");
  assert.deepStrictEqual(json(fc.arg), { method: "GET", pid: "a", url: "https://example.org/x" });
  e.answer(fc, { status: 200, text: "hi" });
  assert.strictEqual((await f).text, "hi");
  const f2 = api.fetch("http://127.0.0.1/");
  e.answer(e.sent("fetch")[1], { error: "That address is not allowed", code: "blocked_address" });
  await assert.rejects(f2, err => err.code === "blocked_address" && /not allowed/.test(err.message));
  const r = api.resource("home", "x.png", 60);
  const rc = e.sent("resource")[0];
  assert.deepStrictEqual(json(rc.arg), { root: "home", path: "x.png", ttl: 60, pid: "a" });
  e.answer(rc, { url: "http://127.0.0.1:1/m/abc", kind: "http", expires: 1, token: "tok1" });
  const url = await r;
  assert.strictEqual(url, "http://127.0.0.1:1/m/abc");
  assert.strictEqual(await api.revoke("data:nothing"), false);
  const rv = api.revoke(url);
  const rvc = e.sent("resource")[1];
  assert.deepStrictEqual(json(rvc.arg), { revoke: "tok1", pid: "a" });
  e.answer(rvc, { ok: true });
  assert.strictEqual(await rv, true);
  assert.strictEqual(await api.revoke(url), false);
  const bad = api.resource("home", "y");
  e.answer(e.sent("resource")[2], {});
  await assert.rejects(bad);
});

t("api.run asks for its file once, passes on all arguments, and a job hears its news", async () => {
  const e = fresh();
  const api = e.plugin("a");
  const heard = [];
  const job = api.run("convert", "film.webm", 3);
  assert.strictEqual(job.progress(now => heard.push(now.text)), job);
  assert.deepStrictEqual([job.name, job.now], ["convert", null]);
  assert.deepStrictEqual(json(e.sent("asset")[0].arg), { name: "work" });
  e.loadAsOne("inside_steam/runs.js", "fy-work.js");
  e.answer(e.sent("asset")[0], { ok: true });
  await flush();
  const asked = e.sent("work")[0];
  assert.strictEqual(asked.plugin, "_core");
  assert.deepStrictEqual(json(asked.arg), { do: "run", name: "convert", args: ["film.webm", 3], pid: "a" });
  e.answer(asked, { job: "j", name: "convert", turn: 1, state: "running", part: 0.5, text: "Copying" });
  await flush();
  assert.deepStrictEqual([heard, job.now.part], [["Copying"], 0.5]);
  e.answer(e.sent("work")[1], { jobs: [{ job: "j", name: "convert", turn: 2, state: "done", result: '{"file":"a"}' }] });
  assert.deepStrictEqual(json(await job), { file: "a" });
  await job.stop();
  const again = api.run("convert");
  await flush();
  e.answer(e.sent("work").at(-1), { error: "No function", code: "no_function" });
  await assert.rejects(again, { code: "no_function", message: "No function" });
  assert.strictEqual(e.sent("asset").length, 1);
});

t("api.run without its file, and on a page that is over, is refused in words", async () => {
  const e = fresh();
  const api = e.plugin("a");
  const job = api.run("convert");
  e.answer(e.sent("asset")[0], { ok: true });
  await assert.rejects(job, { code: "unavailable" });
  const late = api.jobs();
  e.window.Framey.dispose("a", TOK);
  e.answer(e.sent("asset")[1], { ok: true });
  await assert.rejects(late, { code: "disposed" });
});

t("live resource tokens are revoked on dispose, fire and forget", async () => {
  const e = fresh();
  const api = e.plugin("a");
  const r = api.resource("home", "x.mp4");
  e.answer(e.sent("resource")[0], { url: "http://127.0.0.1:1/m/t", token: "tokX" });
  await r;
  e.window.Framey.dispose("a", TOK);
  const last = e.sent("resource")[1];
  assert.deepStrictEqual(json(last), { id: 0, plugin: "_core", method: "resource", arg: { revoke: "tokX", pid: "a" }, t: "tok-a-0000" });
});

t("locale loads and additions cannot revive a disposed or replaced module", async () => {
  const e = fresh();
  const old = e.plugin("a");
  const pending = old.i18n.load("fr");
  e.answer(e.sent("locale")[0], { strings: { greeting: "old reply" } });
  e.window.Framey.dispose("a", TOK);
  const current = e.plugin("a");
  current.i18n.add("fr", { greeting: "current module" });
  e.window.Framey.i18n.setLang("fr");
  assert.strictEqual(await pending, false);
  assert.strictEqual(old.i18n.add("fr", { greeting: "stale handle" }), 0);
  const before = e.sent("locale").length;
  assert.strictEqual(await old.i18n.load("fr"), false);
  assert.strictEqual(e.sent("locale").length, before);
  assert.strictEqual(current.t("greeting"), "current module");
});

t("plugin identity is immutable and catalog assessment retains only its module token", async () => {
  const e = fresh();
  const api = e.plugin("sample");
  assert.throws(() => { api.id = "core"; }, { name: "TypeError" });
  assert.throws(() => Object.defineProperty(api, "id", { value: "_core" }), { name: "TypeError" });
  assert.throws(() => { api._rpc = () => Promise.resolve({ ok: true }); }, { name: "TypeError" });
  assert.strictEqual(api.id, "sample");
  assert.strictEqual(api.runtime.plugin, "sample");
  api.i18n.add("en", { "notify.dismiss": "Plugin text" });
  assert.strictEqual(e.window.Framey.i18n.t("core", "notify.dismiss"), "Dismiss");
  assert.strictEqual("catalog_assess" in api, false);
  const assessment = api._rpc("catalog_assess", { id: "decky-entry", source: "decky_stable" });
  const request = e.sent("catalog_assess")[0];
  assert.strictEqual(request.plugin, "_core");
  assert.strictEqual(request.t, "tok-sample-0000");
  assert.notStrictEqual(request.t, TOK);
  e.answer(request, { error: "not authorized", code: "not_authorized" });
  await assert.rejects(assessment, err => err.code === "not_authorized");
});

t("automatic replacement cannot receive an old locale continuation", async () => {
  const e = fresh();
  const old = e.plugin("a");
  const pending = old.i18n.load("fr");
  e.answer(e.sent("locale")[0], { strings: { title: "old module" } });
  const replacement = e.plugin("a");
  replacement.i18n.add("fr", { title: "replacement module" });
  e.window.Framey.i18n.setLang("fr");
  assert.strictEqual(await pending, false);
  assert.strictEqual(old.i18n.add("fr", { title: "late old module" }), 0);
  assert.strictEqual(replacement.t("title"), "replacement module");
});

t("already answered backend and fetch calls still observe disposal before delivery", async () => {
  const e = fresh();
  const api = e.plugin("a");
  const backend = api.call("read");
  e.answer(e.sent("read")[0], { value: "stale" });
  const fetched = api.fetch("https://example.org/data");
  e.answer(e.sent("fetch")[0], { text: "stale" });
  e.window.Framey.dispose("a", TOK);
  assert.deepStrictEqual(json(await backend), { error: "module disposed", code: "disposed" });
  await assert.rejects(fetched, err => err.code === "disposed" && /module disposed/.test(err.message));
});

t("a resource answer awaiting delivery is revoked when disposal wins", async () => {
  const e = fresh();
  const api = e.plugin("a");
  const pending = api.resource("data", "image.png");
  e.answer(e.sent("resource")[0], { url: "http://127.0.0.1:1/m/late", token: "late-token" });
  e.window.Framey.dispose("a", TOK);
  await assert.rejects(pending, err => err.code === "disposed" && /module disposed/.test(err.message));
  const revokes = e.sent("resource").filter(x => x.id === 0);
  assert.deepStrictEqual(json(revokes.map(x => x.arg)), [{ revoke: "late-token", pid: "a" }]);
  assert.strictEqual(e.window.Framey.diag().calls, 0);
});

t("a malformed resource reply does not leave its token untracked", async () => {
  const e = fresh();
  const pending = e.plugin("a").resource("data", "bad.png");
  e.answer(e.sent("resource")[0], { token: "orphan-token" });
  await assert.rejects(pending, /no resource url/);
  const revokes = e.sent("resource").filter(x => x.id === 0);
  assert.deepStrictEqual(json(revokes.map(x => x.arg)), [{ revoke: "orphan-token", pid: "a" }]);
});

t("failed resource revocation stays tracked for disposal cleanup", async () => {
  const e = fresh();
  const api = e.plugin("a");
  const pending = api.resource("data", "image.png");
  e.answer(e.sent("resource")[0], { url: "http://127.0.0.1:1/m/keep", token: "keep-token" });
  const url = await pending;
  const revoke = api.revoke(url);
  e.answer(e.sent("resource")[1], { error: "temporary failure", code: "busy" });
  assert.strictEqual(await revoke, false);
  e.window.Framey.dispose("a", TOK);
  const revokes = e.sent("resource").filter(x => x.id === 0);
  assert.deepStrictEqual(json(revokes.map(x => x.arg)), [{ revoke: "keep-token", pid: "a" }]);
});

t("resource tracking revokes evicted tokens while retaining every accepted live token", async () => {
  const e = fresh();
  const api = e.plugin("a");
  for (let i = 0; i < 17; i++) {
    const pending = api.resource("data", i + ".png");
    const request = e.calls[e.calls.length - 1];
    e.answer(request, { url: "http://127.0.0.1:1/m/" + i, token: "token-" + i });
    await pending;
  }
  let revokes = e.sent("resource").filter(x => x.id === 0);
  assert.deepStrictEqual(json(revokes.map(x => x.arg.revoke)), ["token-0"]);
  e.window.Framey.dispose("a", TOK);
  revokes = e.sent("resource").filter(x => x.id === 0);
  assert.strictEqual(new Set(revokes.map(x => x.arg.revoke)).size, 17);
});

t("resource revoke reports an expired token and does not erase a newer token for the same URL", async () => {
  const e = fresh();
  const api = e.plugin("a");
  const url = "http://127.0.0.1:1/m/shared";
  let pending = api.resource("data", "image.png");
  e.answer(e.calls[e.calls.length - 1], { url, token: "older" });
  await pending;
  const oldRevoke = api.revoke(url);
  const oldRequest = e.calls[e.calls.length - 1];
  pending = api.resource("data", "image.png");
  e.answer(e.calls[e.calls.length - 1], { url, token: "newer" });
  await pending;
  e.answer(oldRequest, { ok: false });
  assert.strictEqual(await oldRevoke, false);
  const newRevoke = api.revoke(url);
  const newRequest = e.calls[e.calls.length - 1];
  assert.strictEqual(newRequest.arg.revoke, "newer");
  e.answer(newRequest, { ok: true });
  assert.strictEqual(await newRevoke, true);
  assert.strictEqual(await api.revoke(url), false);
});

run();
