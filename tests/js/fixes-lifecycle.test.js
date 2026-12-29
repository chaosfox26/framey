"use strict";
const { assert, TOK, CATALOG_FILES, settle, boot } = require("./fixes-fixture.js");
const { t, run } = require("./runner");

t("registration safety: one plugin cannot take or dispose another plugin's slot", async () => {
  const e = boot();
  const FY = e.FY;
  const victim = e.plugin("victim");
  let cleaned = 0;
  victim.cleanup(() => cleaned++);
  assert.throws(() => e.window.__bindFramey("victim", "forged-token-1"), /already in use/);
  const evil = e.window.__bindFramey("evil", "tok-evil-00000");
  assert.throws(() => evil.register({ id: "victim", render() {} }), /does not match evil/);
  assert.strictEqual(cleaned, 0);
  assert.strictEqual(FY.plugins.filter(p => p.id === "victim").length, 1);
  assert.strictEqual(FY.plugins.find(p => p.id === "victim").dead, undefined);
  ["", "A", "a b", 'x"]', "a".repeat(40), 5, null].forEach(id => assert.throws(() => e.window.__bindFramey(id, "tok-xxxxxxxx"), /invalid module id/));
  ["core", "modules", "settings", "store"].forEach(id => assert.throws(() => e.window.__bindFramey(id, "tok-xxxxxxxx"), /is reserved/));
  assert.throws(() => e.window.__bindFramey("ok1", "short"), /invalid module token/);
  const again = e.window.__bindFramey("victim", "tok-victim-0000").register({ render() {} });
  assert.strictEqual(again.id, "victim");
  assert.strictEqual(cleaned, 1);
  assert.strictEqual(FY.plugins.filter(p => p.id === "victim").length, 1);
});

t("registration safety: a throwing dispose does not stop the cleanup of the others and ids never reach selectors", async () => {
  const e = boot();
  const FY = e.FY;
  const reg = (id, dispose) => e.window.__bindFramey(id, "tok-" + id + "-0000", { name: id, short: id }).register({ render() {}, dispose });
  const a = reg("a", () => { throw new Error("boom"); });
  const b = reg("b");
  const c = reg("c");
  let ran = 0;
  c.cleanup(() => ran++);
  const mk = id => { const x = e.document.createElement("div"); x.dataset.fy = id; e.document.body.append(x); return x; };
  const nodes = ["a", "b", "c"].map(mk);
  FY.dispose(undefined, TOK);
  assert.strictEqual(ran, 1);
  assert.ok(nodes.every(n => !n.isConnected));
  assert.ok(FY.plugins.every(p => p.dead));
  assert.ok(a && b);
});

t("timers and listeners: the registry shrinks when they fire or are cleared and is bounded", async () => {
  const e = boot();
  const api = e.plugin("a");
  const F = e.FY;
  for (let i = 0; i < 256; i++) api.timeout(() => {}, 1);
  assert.throws(() => api.timeout(() => {}, 1), { name: "RangeError" });
  assert.strictEqual(F.diag().plugins[0].timers, 256);
  e.clock.tick(5);
  assert.strictEqual(F.diag().plugins[0].timers, 0);
  const h = api.timeout(() => {}, 100);
  const i = api.interval(() => {}, 100);
  assert.deepStrictEqual([F.diag().plugins[0].timers, F.diag().plugins[0].intervals], [1, 1]);
  api.clear(h);
  api.clear(i);
  assert.deepStrictEqual([F.diag().plugins[0].timers, F.diag().plugins[0].intervals], [0, 0]);
  const offs = [];
  for (let k = 0; k < 256; k++) offs.push(api.on(e.document, "click", () => {}));
  assert.throws(() => api.on(e.document, "click", () => {}), { name: "RangeError" });
  assert.strictEqual(F.diag().plugins[0].listeners, 256);
  offs.forEach(f => f());
  assert.strictEqual(F.diag().plugins[0].listeners, 0);
  let fired = 0;
  const kept = api.timeout(() => fired++, 10);
  const other = api.interval(() => fired++, 10);
  F.dispose("a", TOK);
  e.clock.tick(50);
  assert.strictEqual(fired, 0);
  assert.ok(kept && other !== undefined);
});

t("disposed plugins: api calls return an error, fetch rejects, rail omits them", async () => {
  const e = boot();
  const api = e.plugin("a");
  e.plugin("b");
  e.FY.toggle();
  assert.ok(e.tab("a"));
  e.FY.dispose("a", TOK);
  const n = e.calls.length;
  assert.strictEqual((await api.call("x")).error, "module disposed");
  await assert.rejects(api.fetch("https://example.org/"), /module disposed/);
  await assert.rejects(api.resource("home", "x"), /module disposed/);
  assert.strictEqual(e.calls.length, n);
  e.FY.redraw();
  assert.ok(!e.tab("a"));
  assert.ok(e.tab("b"));
});

t("events are accepted only through the loader's token", () => {
  const e = boot();
  const seen = [];
  e.FY._k(TOK).listen("progress", p => seen.push(p));
  assert.strictEqual(e.FY._k("forged-token-x"), null);
  assert.strictEqual(e.FY._event, undefined);
  e.FY._k(TOK).event("_core", "progress", { stage: "y" }, 0);
  assert.deepStrictEqual(seen, [{ stage: "y" }]);
});

t("reload isolation: old page and mount handles cannot remove a replacement or another plugin's content", () => {
  const e = boot();
  const old = e.plugin("a");
  const neighbor = e.plugin("b");
  const oldPage = old.pages.register({ id: "tools", mode: "full", render(box) { box.textContent = "old tools"; } });
  const oldMount = old.global.mount("status", { render(box) { box.textContent = "old status"; } });
  const otherMount = neighbor.global.mount("status", { render(box) { box.textContent = "neighbor status"; } });
  oldPage.open();
  e.FY.dispose("a", TOK);
  const current = e.plugin("a");
  const currentPage = current.pages.register({ id: "tools", mode: "full", render(box) { box.textContent = "current tools"; } });
  const currentMount = current.global.mount("status", { render(box) { box.textContent = "current status"; } });
  currentPage.open();
  assert.strictEqual(oldPage.close(), false);
  assert.strictEqual(oldPage.remove(), false);
  oldMount.unmount();
  assert.strictEqual(current.pages.list()[0].open, true);
  assert.ok(e.document.querySelector('[role="dialog"]').textContent.includes("current tools"));
  assert.ok(currentMount.el.isConnected);
  assert.ok(otherMount.el.isConnected);
  assert.strictEqual(otherMount.el.textContent, "neighbor status");
  e.FY.dispose("a", TOK);
  assert.strictEqual(currentMount.el.isConnected, false);
  assert.strictEqual(e.document.querySelector('[role="dialog"]'), null);
  assert.ok(otherMount.el.isConnected);
});

t("reload isolation: stale unsubscribe and cleanup removers leave replacement registrations intact", () => {
  const e = boot();
  const previous = e.plugin("a");
  const got = [];
  const oldOff = previous.events.on("tick", () => got.push("previous"));
  const oldRemoveCleanup = previous.cleanup(() => got.push("previous cleanup"));
  const current = e.plugin("a");
  current.events.on("tick", value => got.push("current " + value));
  current.cleanup(() => got.push("current cleanup"));
  oldOff();
  oldRemoveCleanup();
  previous.events.off("tick", () => {});
  e.event("a", "tick", 1);
  assert.deepStrictEqual(got, ["previous cleanup", "current 1"]);
  e.FY.dispose("a", TOK);
  assert.deepStrictEqual(got, ["previous cleanup", "current 1", "current cleanup"]);
});

t("event disposal is immediate for its remaining callbacks and does not clear another plugin", () => {
  const e = boot();
  const a = e.plugin("a");
  const b = e.plugin("b");
  const got = [];
  a.events.on("tick", () => { got.push("a first"); e.FY.dispose("a", TOK); });
  a.events.on("tick", () => got.push("a after disposal"));
  b.events.on("tick", value => got.push("b " + value));
  e.event("a", "tick", 1);
  e.event("b", "tick", 2);
  e.event("a", "tick", 3);
  assert.deepStrictEqual(got, ["a first", "b 2"]);
  assert.strictEqual(e.FY.diag().plugins.find(p => p.id === "b").subscriptions, 1);
});

t("reload isolation: cleanup of one module removes its listeners without changing a neighbor's listener", () => {
  const e = boot();
  const a = e.plugin("a");
  const b = e.plugin("b");
  const target = e.document.createElement("button");
  e.document.body.append(target);
  const got = [];
  const oldOff = a.on(target, "click", () => got.push("previous"));
  b.on(target, "click", () => got.push("neighbor"));
  const current = e.plugin("a");
  current.on(target, "click", () => got.push("current"));
  oldOff();
  target.click();
  assert.deepStrictEqual(got, ["neighbor", "current"]);
  e.FY.dispose("a", TOK);
  target.click();
  assert.deepStrictEqual(got, ["neighbor", "current", "neighbor"]);
});

t("catalog isolation: scoped assessment requests never acquire the catalog's core capability", async () => {
  const e = boot({ files: CATALOG_FILES, answers: {
    catalog_assess: (arg, request) => request.t === TOK ? { read_only: true } : { error: "not authorized", code: "forbidden" },
  } });
  const api = e.plugin("a");
  const n = e.calls.length;
  const denied = await e.FY.call("_core", "catalog_assess", { id: "fixture", source: "decky_stable" });
  assert.strictEqual(denied.error, "not authorized");
  assert.strictEqual(e.calls.length, n);
  await assert.rejects(api._rpc("catalog_assess", { id: "fixture", source: "decky_stable" }), error => error.code === "forbidden");
  const scoped = e.sent("catalog_assess").at(-1);
  assert.strictEqual(scoped.plugin, "_core");
  assert.strictEqual(scoped.t, "tok-a-0000");
  assert.notStrictEqual(scoped.t, TOK);
  assert.strictEqual(e.FY._k(scoped.t), null);
  assert.strictEqual("catalog_assess" in api, false);
  const allowed = await e.K().call("catalog_assess", { id: "fixture", source: "decky_stable" });
  assert.strictEqual(allowed.read_only, true);
  assert.strictEqual(e.sent("catalog_assess").at(-1).t, TOK);
});

t("catalog isolation: loaded catalog pages cannot be replaced through the public page registry", () => {
  const e = boot({ files: CATALOG_FILES });
  const a = e.window.__bindFramey("a", "tok-a-0000", { name: "a" });
  a.register({ render() {} });
  const before = e.FY.pages.decky_store;
  const replace = e.window.eval(`(function(FY, scope) {
    try { FY.pages.decky_store = { render() {} }; } catch (error) {}
    try { Object.defineProperty(FY.pages, "decky_store", { value: { render() {} } }); } catch (error) {}
    try { FY.pages = { decky_store: { render() {} } }; } catch (error) {}
    try { scope.pages = FY.pages; } catch (error) {}
  })`);
  replace(e.FY, a);
  assert.strictEqual(e.FY.pages.decky_store, before);
  assert.strictEqual(Object.isFrozen(before), true);
  assert.strictEqual("pages" in a, false);
  for (const id of ["store", "discover", "decky-store"]) {
    assert.throws(() => e.window.__bindFramey(id, "tok-reserved-0000", {}), /reserved/);
  }
  assert.strictEqual(typeof e.FY.pages.store.render, "function");
  assert.strictEqual(typeof e.FY.pages.decky_store.render, "function");
});

t("catalog isolation: switching native and Decky stores preserves peers and hides all tabs of a hidden module", async () => {
  const source = id => ({ id, label: id, url: "https://example.com/catalog.json" });
  const e = boot({ files: CATALOG_FILES, answers: {
    state_get: { order: ["a", "b"], hidden: ["a"], sort: "custom", frozen: {}, prefs: {}, safe: false },
    catalog_sources: { source: source("stable"), sources: [source("stable"), source("testing"), source("custom")], decky_sources: [source("decky_stable"), source("decky_testing")], custom_url: "" },
    catalog_list: arg => ({ rows: [], total: 0, offset: 0, limit: 50, categories: [], source: source(arg.source), origin: "downloaded", stale: false, error: null }),
  } });
  const a = e.plugin("a"), b = e.plugin("b");
  a.pages.register({ id: "extra", title: "Hidden extra", render(box) { box.textContent = "Hidden body"; } });
  const am = a.global.mount("status", { render(box) { box.textContent = "A status"; } });
  const bm = b.global.mount("status", { render(box) { box.textContent = "B status"; } });
  a.notify({ title: "A notice", duration: 0 });
  b.notify({ title: "B notice", duration: 0 });
  const target = e.document.createElement("button");
  e.document.body.append(target);
  let events = 0, clicks = 0;
  b.events.on("tick", () => events++);
  b.on(target, "click", () => clicks++);
  e.FY.open("#discover");
  await settle();
  e.FY.open("#decky-store");
  await settle();
  e.FY.open("#plugins");
  assert.ok(!e.tab("a"));
  assert.ok(!e.tab("Hidden"));
  assert.ok(e.tab("b"));
  assert.ok(am.el.isConnected && bm.el.isConnected);
  e.FY.dispose("a", TOK);
  assert.strictEqual(am.el.isConnected, false);
  assert.strictEqual(bm.el.isConnected, true);
  e.event("b", "tick", {});
  target.click();
  assert.strictEqual(events, 1);
  assert.strictEqual(clicks, 1);
  const notices = [...e.document.querySelectorAll('[role="status"]')].filter(node => node.dataset.fy === "a" || node.dataset.fy === "b");
  assert.strictEqual(notices.length, 1);
  assert.strictEqual(notices[0].dataset.fy, "b");
  assert.strictEqual(e.sent("catalog_assess").length, 0);
  assert.strictEqual(e.sent("catalog_install").length, 0);
});

t("event lifecycle: once is removed before recursive dispatch and peer ordering is preserved", () => {
  const e = boot({ files: ["fy-api.js"] });
  const a = e.plugin("a"), b = e.plugin("b"), seen = [];
  a.events.once("tick", value => { seen.push("once " + value); e.event("a", "tick", "nested"); });
  a.events.on("tick", value => seen.push("a " + value));
  b.events.on("tick", value => seen.push("b " + value));
  e.event("a", "tick", "outer");
  e.event("b", "tick", "peer");
  assert.deepStrictEqual(seen, ["once outer", "a nested", "a outer", "b peer"]);
  assert.strictEqual(e.FY.diag().plugins.find(plugin => plugin.id === "a").subscriptions, 1);
});

t("event lifecycle: subscriptions added during dispatch wait and removed callbacks stay removed", () => {
  const e = boot({ files: ["fy-api.js"] });
  const a = e.plugin("a"), seen = [];
  let changed = false, offRemoved;
  a.events.on("tick", value => {
    seen.push("first " + value);
    if (!changed) {
      changed = true;
      a.events.on("tick", next => seen.push("added " + next));
      offRemoved();
    }
  });
  offRemoved = a.events.on("tick", value => seen.push("removed " + value));
  a.events.on("tick", value => seen.push("last " + value));
  e.event("a", "tick", "one");
  e.event("a", "tick", "two");
  assert.deepStrictEqual(seen, ["first one", "last one", "first two", "last two", "added two"]);
});

t("event lifecycle: rebind during a callback kills the old dispatch without losing the new instance or peer", () => {
  const e = boot({ files: ["fy-api.js"] });
  const a = e.plugin("a"), b = e.plugin("b"), seen = [];
  a.events.on("tick", value => {
    seen.push("old " + value);
    const replacement = e.plugin("a");
    replacement.events.on("tick", next => seen.push("new " + next));
    e.event("a", "tick", "nested");
  });
  a.events.on("tick", () => seen.push("old after replacement"));
  b.events.on("tick", value => seen.push("b " + value));
  e.event("a", "tick", "outer");
  e.event("a", "tick", "next");
  e.event("b", "tick", "peer");
  assert.deepStrictEqual(seen, ["old outer", "new nested", "new next", "b peer"]);
});

t("event lifecycle: callback errors with hostile message accessors cannot escape or expose their details", () => {
  const e = boot({ files: ["fy-api.js"] });
  const a = e.plugin("private_fixture_module"), b = e.plugin("b"), seen = [];
  const privateText = "token=fixture-secret /srv/private-fixture/device 192.0.2.23";
  let messageReads = 0;
  const error = Object.defineProperty({}, "message", { get() { messageReads++; throw new Error(privateText); } });
  a.events.on("tick", () => { throw error; });
  a.events.on("tick", value => seen.push("a " + value));
  b.events.on("tick", value => seen.push("b " + value));
  const calls = e.calls.length;
  assert.doesNotThrow(() => e.event("private_fixture_module", "tick", "after failure"));
  e.event("b", "tick", "peer");
  assert.deepStrictEqual(seen, ["a after failure", "b peer"]);
  assert.strictEqual(messageReads, 0);
  assert.strictEqual(e.calls.length, calls);
  const diagnostics = e.K().diagnostics();
  assert.ok(diagnostics.some(row => row.count > 0));
  for (const row of diagnostics) {
    assert.deepStrictEqual(Object.keys(row).sort(), ["code", "count"]);
    assert.strictEqual(typeof row.code, "string");
    assert.ok(Number.isInteger(row.count) && row.count >= 1 && row.count <= 9999);
  }
  const exposed = JSON.stringify(diagnostics);
  for (const value of [privateText, "fixture-secret", "private_fixture_module", "private-fixture", "192.0.2.23"]) assert.ok(!exposed.includes(value));
  assert.strictEqual(e.document.querySelector('[role="status"],[role="alert"]'), null);
});

t("event lifecycle: fixed diagnostics are bounded immutable snapshots and reject arbitrary values without coercion", () => {
  const e = boot({ files: ["fy-api.js"] });
  const api = e.plugin("a");
  api.events.on("tick", () => { throw new Error("fixture-private-detail"); });
  e.event("a", "tick", null);
  const core = e.K();
  const row = core.diagnostics().find(entry => entry.count > 0);
  assert.ok(row);
  let coerced = false;
  const before = JSON.stringify(core.diagnostics());
  const values = ["fixture-private-detail", "__proto__", "constructor", "a", "", null, 1, Symbol("private"), { toString() { coerced = true; throw new Error("do not coerce"); } }];
  for (const value of values) assert.doesNotThrow(() => core.diagnostic(value));
  assert.strictEqual(coerced, false);
  assert.strictEqual(JSON.stringify(core.diagnostics()), before);
  const calls = e.calls.length;
  for (let i = 0; i < 12000; i++) core.diagnostic(row.code);
  const snapshot = core.diagnostics();
  assert.ok(snapshot.length <= 24);
  assert.strictEqual(snapshot.find(entry => entry.code === row.code).count, 9999);
  try { snapshot[0].count = -1; snapshot[0].code = "injected"; snapshot.push({ code: "injected", count: 1 }); } catch (error) {}
  assert.strictEqual(core.diagnostics().find(entry => entry.code === row.code).count, 9999);
  assert.ok(!core.diagnostics().some(entry => entry.code === "injected"));
  assert.strictEqual(e.calls.length, calls);
  assert.strictEqual(e.clock.pending(), 0);
  assert.strictEqual("diagnostic" in api, false);
  assert.strictEqual("diagnostics" in e.FY, false);
});

t("event lifecycle: diagnostic counters survive module cleanup and reset with a fresh injection", () => {
  const e = boot({ files: ["fy-api.js"] });
  const a = e.plugin("a");
  a.events.on("tick", () => { throw new Error("private-first-error"); });
  e.event("a", "tick", null);
  const previous = e.K(), record = previous.diagnostics().find(row => row.count > 0);
  assert.ok(record);
  e.FY.dispose("a", TOK);
  assert.strictEqual(previous.diagnostics().find(row => row.code === record.code).count, record.count);
  const replacement = e.plugin("a");
  replacement.events.on("tick", () => { throw new Error("private-second-error"); });
  e.event("a", "tick", null);
  assert.strictEqual(previous.diagnostics().find(row => row.code === record.code).count, record.count + 1);
  e.FY.dispose(undefined, TOK);
  assert.ok(previous.diagnostics().length > 0);
  e.window.eval("delete window.Framey");
  e.load("inject.js");
  e.load("fy-api.js");
  const current = e.window.Framey._k(TOK);
  assert.notStrictEqual(current, previous);
  assert.deepStrictEqual(JSON.parse(JSON.stringify(current.diagnostics())), []);
  e.window.close();
});

run();
