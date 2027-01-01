"use strict";
/* The plugin API: events, visibility, words, clean-up and what the types promise. */
const { t, run, assert, fs, path, makeDom, ROOT, TOK, fresh, flush, wait, json, shown, withDispose } = require("./api-fixture");

t("dispose is idempotent and marks the plugin dead", () => {
  const e = fresh();
  const api = e.plugin("a");
  let n = 0;
  api.cleanup(() => n++);
  e.window.Framey.dispose("a", TOK);
  e.window.Framey.dispose("a", TOK);
  e.window.Framey.dispose(undefined, TOK);
  assert.strictEqual(n, 1);
  assert.strictEqual(e.record("a").dead, true);
});

t("cleanup runs LIFO across every kind of registration, after the plugin's own dispose", () => {
  const e = fresh();
  const order = [];
  const api = withDispose(e, "a", () => order.push("own"));
  api.cleanup(() => order.push(1));
  api.onVisible(() => {});
  api.cleanup(() => order.push(2));
  const target = e.document.createElement("div");
  target.addEventListener = (type, fn) => {};
  target.removeEventListener = () => order.push("listener");
  api.on(target, "click", () => {});
  api.cleanup(() => order.push(3));
  e.window.Framey.dispose("a", TOK);
  assert.deepStrictEqual(order, ["own", 3, 2, 1, "listener"]);
});

t("a throwing disposer does not stop the others", () => {
  const e = fresh();
  const ran = [];
  const api = withDispose(e, "a", () => { throw new Error("own boom"); });
  api.cleanup(() => ran.push(1));
  api.cleanup(() => { throw new Error("boom"); });
  api.cleanup(() => ran.push(3));
  e.window.Framey.dispose("a", TOK);
  assert.deepStrictEqual(ran, [3, 1]);
  assert.strictEqual(e.record("a").dead, true);
});

t("pagehide disposes every plugin once", () => {
  const e = fresh();
  const a = e.plugin("a");
  const b = e.plugin("b");
  const ran = [];
  a.cleanup(() => ran.push("a"));
  b.cleanup(() => ran.push("b"));
  a.notify({ title: "x" });
  e.window.dispatchEvent(new e.window.Event("pagehide"));
  e.window.dispatchEvent(new e.window.Event("pagehide"));
  assert.deepStrictEqual(ran.sort(), ["a", "b"]);
  assert.strictEqual(shown(e).length, 0);
});

t("pagehide registration is single and idle cost is zero", () => {
  const seen = { window: [], document: [] };
  const e = fresh({
    before: w => {
      const wrap = (obj, key) => {
        const add = obj.addEventListener.bind(obj);
        obj.addEventListener = (type, ...r) => { seen[key].push(type); return add(type, ...r); };
      };
      wrap(w, "window");
      wrap(w.document, "document");
    },
  });
  e.load("fy-api.js");
  e.plugin("a");
  assert.deepStrictEqual(seen.window.filter(x => x === "pagehide"), ["pagehide"]);
  assert.deepStrictEqual(seen.document.filter(x => x === "visibilitychange"), []);
  assert.strictEqual(e.clock.pending(), 0);
});

t("reinjection replaces the pagehide handler: exactly one stays registered after N reinjections", () => {
  const live = new Set();
  const e = fresh({
    before: w => {
      const add = w.addEventListener.bind(w), rem = w.removeEventListener.bind(w);
      w.addEventListener = (type, fn, ...r) => { if (type === "pagehide") live.add(fn); return add(type, fn, ...r); };
      w.removeEventListener = (type, fn, ...r) => { if (type === "pagehide") live.delete(fn); return rem(type, fn, ...r); };
    },
  });
  e.load("fy-api.js");
  assert.strictEqual(live.size, 1);
  for (let i = 0; i < 3; i++) {
    e.window.eval("Framey.dispose(undefined, '" + TOK + "'); delete window.Framey");
    e.load("inject.js");
    e.load("fy-api.js");
    assert.strictEqual(live.size, 1);
  }
  let n = 0;
  e.plugin("a").cleanup(() => n++);
  e.window.dispatchEvent(new e.window.Event("pagehide"));
  assert.strictEqual(n, 1);
});

t("events: on, off, once, order, dropped info, bad names", () => {
  const e = fresh();
  const api = e.plugin("a");
  const F = e.window.Framey;
  const got = [];
  const off1 = api.events.on("tick", (p, i) => got.push(["1", p, i.name, i.dropped]));
  api.events.on("tick", p => got.push(["2", p]));
  api.events.once("tick", p => got.push(["once", p]));
  e.event("a", "tick", { n: 1 }, 3);
  e.event("a", "tick", { n: 2 }, 0);
  assert.deepStrictEqual(json(got), [
    ["1", { n: 1 }, "tick", 3], ["2", { n: 1 }], ["once", { n: 1 }],
    ["1", { n: 2 }, "tick", 0], ["2", { n: 2 }],
  ]);
  off1();
  got.length = 0;
  e.event("a", "tick", 3);
  assert.deepStrictEqual(json(got), [["2", 3]]);
  const h = () => got.push("h");
  api.events.on("x", h);
  api.events.on("x", h);
  api.events.off("x", h);
  got.length = 0;
  e.event("a", "x", null);
  assert.strictEqual(got.length, 1);
  api.events.on("Bad Name", () => got.push("bad"));
  api.events.on("", () => got.push("bad"));
  api.events.on("y", "not a function");
  e.event("a", "Bad Name", 1);
  e.event("a", "y", 1);
  e.event("nobody", "tick", 1);
  e.event("a", 5, 1);
  assert.strictEqual(got.length, 1);
});

t("events: a name may have capital letters, and upper and lower case are two names", () => {
  const e = fresh();
  const api = e.plugin("a");
  const got = [];
  api.events.on("FanSpeed", p => got.push(p));
  e.event("a", "FanSpeed", 1);
  e.event("a", "fanspeed", 2);
  assert.deepStrictEqual(got, [1]);
  assert.strictEqual(e.sent("log").length, 0);
});

t("events: listening for a name that can never arrive says so in the plugin's log", () => {
  const e = fresh();
  const api = e.plugin("a");
  assert.strictEqual(typeof api.events.on("fan speed", () => {}), "function");
  api.events.once(undefined, () => {});
  api.events.on("fan speed", () => {});
  const said = e.sent("log").map(call => call.arg);
  assert.deepStrictEqual(said.map(line => [line.pid, line.level]), [["a", "warning"], ["a", "warning"]]);
  assert.match(said[0].msg, /"fan speed" can never arrive/);
});

t("events: unsubscribing inside a handler takes effect immediately", () => {
  const e = fresh();
  const api = e.plugin("a");
  const got = [];
  let offB;
  api.events.on("e", () => { got.push("a"); offB(); });
  offB = api.events.on("e", () => got.push("b"));
  e.event("a", "e", 1);
  e.event("a", "e", 1);
  assert.deepStrictEqual(got, ["a", "a"]);
});

t("events after dispose are ignored; subscriptions after dispose are ignored", () => {
  const e = fresh();
  const api = e.plugin("a");
  const got = [];
  api.events.on("e", () => got.push("old"));
  e.window.Framey.dispose("a", TOK);
  e.event("a", "e", 1);
  api.events.on("e", () => got.push("late"));
  api.events.once("e", () => got.push("late-once"));
  e.event("a", "e", 1);
  assert.deepStrictEqual(got, []);
  const again = e.plugin("a");
  again.events.on("e", () => got.push("new"));
  e.event("a", "e", 1);
  assert.deepStrictEqual(got, ["new"]);
});

t("throwing subscribers are isolated and counted without sending callback details", () => {
  const e = fresh();
  const api = e.plugin("a");
  const got = [];
  api.events.on("e", () => { throw new Error("PRIVATE_CALLBACK_DETAIL"); });
  api.events.on("e", () => got.push(1));
  for (let i = 0; i < 20; i++) e.event("a", "e", i);
  assert.strictEqual(got.length, 20);
  assert.strictEqual(e.sent("log").length, 0);
  const counters = e.window.__S.K.diagnostics();
  assert.deepStrictEqual(json(counters), [{ code: "core.event_failed", count: 20 }]);
  assert.ok(!JSON.stringify(counters).includes("PRIVATE_CALLBACK_DETAIL"));
});

t("events: subscription cap is 64", () => {
  const e = fresh();
  const api = e.plugin("a");
  for (let i = 0; i < 64; i++) api.events.on("e", () => {});
  assert.throws(() => api.events.on("e", () => {}), { name: "RangeError" });
});

t("core events: core dispatcher gets them, plugin listeners only get events addressed to them, notice becomes a notification", () => {
  const e = fresh();
  const F = e.window.Framey;
  const got = [];
  const off = e.window.__S.K.listen("progress", (p, i) => got.push([json(p), i.dropped]));
  const api = e.plugin("a");
  const mine = [];
  api.events.on("progress", p => mine.push(json(p)));
  assert.strictEqual("listen" in F, false);
  e.event("_core", "progress", { stage: "download" }, 2);
  assert.deepStrictEqual(got, [[{ stage: "download" }, 2]]);
  assert.deepStrictEqual(mine, []);
  e.event("a", "progress", { mine: 1 }, 0);
  assert.deepStrictEqual(mine, [{ mine: 1 }]);
  assert.strictEqual(got.length, 1);
  off();
  e.event("_core", "progress", {});
  assert.strictEqual(got.length, 1);
  e.event("_core", "notice", { title: "Update", body: "available", actions: [{ id: "open:settings", label: "Open Settings" }] });
  assert.strictEqual(shown(e).length, 1);
  assert.strictEqual(shown(e)[0].dataset.fy, "_core");
});

t("visibility truth table", () => {
  const e = fresh();
  const api = e.plugin("a");
  const F = e.window.Framey;
  let state = "visible";
  Object.defineProperty(e.document, "visibilityState", { configurable: true, get: () => state });
  const rows = [
    [false, "visible", false], [false, "hidden", false], [false, "prerender", false],
    [true, "visible", true], [true, "hidden", false], [true, "prerender", false],
  ];
  rows.forEach(([panel, doc, want]) => {
    F._panel(panel);
    state = doc;
    assert.strictEqual(api.visible, want, panel + "/" + doc);
  });
  assert.strictEqual(F.panelOpen, true);
});

t("onVisible fires only on change and removes its document listener", () => {
  const added = [];
  const removed = [];
  const e = fresh({
    before: w => {
      const add = w.document.addEventListener.bind(w.document);
      const rem = w.document.removeEventListener.bind(w.document);
      w.document.addEventListener = (type, ...r) => { added.push(type); return add(type, ...r); };
      w.document.removeEventListener = (type, ...r) => { removed.push(type); return rem(type, ...r); };
    },
  });
  const api = e.plugin("a");
  const F = e.window.Framey;
  let state = "visible";
  Object.defineProperty(e.document, "visibilityState", { configurable: true, get: () => state });
  const seen = [];
  const off1 = api.onVisible(v => seen.push(v));
  const off2 = api.onVisible(v => { throw new Error("subscriber failure"); });
  assert.deepStrictEqual(added, ["visibilitychange"]);
  F._panel(true);
  F._panel(true);
  state = "hidden";
  e.document.dispatchEvent(new e.window.Event("visibilitychange"));
  e.document.dispatchEvent(new e.window.Event("visibilitychange"));
  state = "visible";
  e.document.dispatchEvent(new e.window.Event("visibilitychange"));
  F._panel(false);
  assert.deepStrictEqual(seen, [true, false, true, false]);
  assert.strictEqual(e.sent("log").length, 0);
  assert.strictEqual(e.window.__S.K.diagnostics().find(row => row.code === "core.visibility_failed").count, 4);
  off1();
  off1();
  assert.deepStrictEqual(removed, []);
  off2();
  assert.deepStrictEqual(removed, ["visibilitychange"]);
  assert.deepStrictEqual(added, ["visibilitychange"]);
  api.onVisible(() => {});
  e.window.Framey.dispose("a", TOK);
  assert.deepStrictEqual(removed, ["visibilitychange", "visibilitychange"]);
  assert.strictEqual(api.visible, false);
  assert.strictEqual(typeof api.onVisible(() => {}), "function");
  assert.strictEqual(added.length, 2);
});

t("an async visibility failure is diagnosed once without stopping later subscribers", async () => {
  const e = fresh();
  const api = e.plugin("a");
  Object.defineProperty(e.document, "visibilityState", { configurable: true, value: "visible" });
  const seen = [];
  api.onVisible(async () => { throw new Error("async subscriber failure"); });
  api.onVisible(v => seen.push(v));
  e.window.Framey._panel(true);
  await flush();
  assert.deepStrictEqual(seen, [true]);
  const row = e.window.__S.K.diagnostics().find(row => row.code === "core.visibility_failed");
  assert.strictEqual(row.count, 1);
  e.window.Framey.dispose("a", TOK);
  e.window.Framey._panel(false);
  await flush();
  assert.deepStrictEqual(seen, [true]);
  assert.strictEqual(e.window.__S.K.diagnostics().find(row => row.code === "core.visibility_failed").count, 1);
});

t("onPanel reports changes only", () => {
  const e = fresh();
  const F = e.window.Framey;
  const seen = [];
  const off = F.onPanel(v => seen.push(v));
  F._panel(true);
  F._panel(true);
  F._panel(false);
  off();
  F._panel(true);
  assert.deepStrictEqual(seen, [true, false]);
});

t("i18n fallback chain: exact, base, plugin default, en, key", () => {
  const e = fresh();
  const I = e.window.Framey.i18n;
  const api = e.plugin("p", { i18n: { default: "de" } });
  I.setLang("pt-BR");
  assert.strictEqual(I.lang(), "pt-BR");
  I.add("p", "pt-BR", { a: "exact" });
  I.add("p", "pt", { a: "base", b: "base-b" });
  I.add("p", "de", { a: "de-a", b: "de-b", c: "de-c" });
  I.add("p", "en", { a: "en-a", b: "en-b", c: "en-c", d: "en-d" });
  assert.strictEqual(api.t("a"), "exact");
  assert.strictEqual(api.t("b"), "base-b");
  assert.strictEqual(api.t("c"), "de-c");
  assert.strictEqual(api.t("d"), "en-d");
  assert.strictEqual(api.t("zzz"), "zzz");
  assert.strictEqual(api.lang, "pt-BR");
  I.setLang("PT-br");
  assert.strictEqual(api.t("a"), "exact");
  assert.strictEqual(I.setLang("not a lang!"), false);
  assert.strictEqual(I.lang(), "PT-br");
  assert.strictEqual(I.setLang(""), true);
  assert.ok(/^[a-z]{2,3}(-[A-Za-z0-9]+)?$/i.test(I.lang()));
  const noDefault = e.plugin("q");
  I.setLang("fr");
  I.add("q", "en", { k: "q-en" });
  assert.strictEqual(noDefault.t("k"), "q-en");
});

t("i18n: runtime language comes from FY_RUNTIME, setLang wins, core strings merge", () => {
  const e = fresh({ before: w => { w.FY_RUNTIME = { version: "1.1.0", api: 1, platform: "linux-aarch64", lang: "es-MX" }; } });
  const I = e.window.Framey.i18n;
  assert.strictEqual(I.lang(), "es-MX");
  I.setLang("it");
  assert.strictEqual(I.lang(), "it");
  assert.strictEqual(I.t("core", "notify.dismiss"), "Dismiss");
  assert.strictEqual(I.add("core", "en", { "notify.dismiss": "Keep it" }), 0);
  assert.strictEqual(I.t("core", "notify.dismiss"), "Dismiss");
  assert.strictEqual(Object.isFrozen(I), true);
});

t("i18n plural and interpolation", () => {
  const e = fresh();
  const I = e.window.Framey.i18n;
  const api = e.plugin("p");
  I.add("p", "en", { items_one: "{count} item", items_other: "{count} items", items_zero: "no items", only_other: "{count} things", plain: "Hello {name}, {missing}" });
  I.setLang("en");
  assert.strictEqual(api.t("items", { count: 1 }), "1 item");
  assert.strictEqual(api.t("items", { count: 5 }), "5 items");
  assert.strictEqual(api.t("items", { count: 0 }), "no items");
  assert.strictEqual(api.t("only_other", { count: 1 }), "1 things");
  assert.strictEqual(api.t("plain", { name: "Ana" }), "Hello Ana, {missing}");
  assert.strictEqual(api.t("plain", { name: "{name}" }), "Hello {name}, {missing}");
  assert.strictEqual(api.t("plain", { constructor: 1, toString: 2 }), "Hello {name}, {missing}");
  I.add("p", "en", { nz_one: "{count} one", nz_other: "{count} many" });
  assert.strictEqual(api.t("nz", { count: 0 }), "0 many");
  I.add("p", "pl", { it_one: "{count} rzecz", it_few: "{count} rzeczy", it_many: "{count} rzeczy (many)", it_other: "{count} rzeczy (other)" });
  I.setLang("pl");
  assert.strictEqual(api.t("it", { count: 1 }), "1 rzecz");
  assert.strictEqual(api.t("it", { count: 3 }), "3 rzeczy");
  assert.strictEqual(api.t("it", { count: 5 }), "5 rzeczy (many)");
  assert.strictEqual(api.t("it", { count: 22 }), "22 rzeczy");
  assert.strictEqual(api.t("items", { count: 2 }), "2 items");
  assert.strictEqual(api.t("items", { count: "2" }), "items");
  I.add("p", "pl", { only_en_has_one: "pl-plain" });
  assert.strictEqual(api.t("only_en_has_one", { count: 1 }), "pl-plain");
});

t("i18n: hostile keys and bounds", () => {
  const e = fresh();
  const I = e.window.Framey.i18n;
  const api = e.plugin("p");
  assert.strictEqual(I.add("p", "en", JSON.parse('{"__proto__":"x","constructor":"c","ok":"fine","n":5}')), 3);
  assert.strictEqual(api.t("ok"), "fine");
  assert.strictEqual(api.t("toString"), "toString");
  assert.strictEqual(I.add("p", "bad lang", { a: "b" }), 0);
  const big = {};
  for (let i = 0; i < 2500; i++) big["k" + i] = "v";
  I.add("p", "fr", big);
  I.setLang("fr");
  assert.strictEqual(api.t("k1999"), "v");
  assert.strictEqual(api.t("k2000"), "k2000");
  for (let i = 0; i < 20; i++) I.add("p", "x" + String.fromCharCode(97 + i) + "z", { a: "b" });
  assert.strictEqual(I.add("p", "xtz", { a: "c" }) >= 0, true);
  assert.strictEqual(I.add("p", "yyy", { a: "z" }), 0);
  assert.strictEqual(api.t("big", { count: 1 }), "big");
  I.add("p", "en", { long: "x".repeat(5000) });
  assert.strictEqual(I.t("p", "long").length, 1024);
});

t("only English and the languages in words/ ship", () => {
  const spoken = ["en.json", ...fs.readdirSync(path.join(ROOT, "words"))];
  const found = [];
  const walk = dir => {
    fs.readdirSync(dir, { withFileTypes: true }).forEach(d => {
      if (d.name === "node_modules" || d.name === ".git") return;
      const full = path.join(dir, d.name);
      if (d.isDirectory()) return walk(full);
      if (/^fy-strings-/.test(d.name) && d.name !== "fy-strings-en.js") found.push(full);
      if (path.basename(path.dirname(full)) === "locales" && /\.json$/.test(d.name) && !spoken.includes(d.name)) found.push(full);
    });
  };
  walk(ROOT);
  assert.deepStrictEqual(found, []);
});

t("API initialization becomes ready only after setup and does not duplicate a failed partial install", () => {
  let attempts = 0;
  let normalAdd;
  const e = makeDom({ loadFiles: [], before(w) {
    const add = w.addEventListener.bind(w);
    normalAdd = add;
    w.addEventListener = (type, ...args) => {
      if (type === "pagehide") { attempts++; throw new Error("PRIVATE_INIT_DETAIL"); }
      return add(type, ...args);
    };
  } });
  e.load("fy-api.js");
  const K = e.window.__S.K;
  assert.notStrictEqual(e.window.Framey.apiReady, true);
  assert.strictEqual(K.apiInitialization, "failed");
  const extensions = e.window.Framey.ext.length;
  e.load("fy-api.js");
  assert.strictEqual(attempts, 1);
  assert.strictEqual(e.window.Framey.ext.length, extensions);
  assert.strictEqual(e.window.__fyBye, undefined);
  assert.deepStrictEqual(json(K.diagnostics()), [{ code: "core.extension_failed", count: 1 }]);
  assert.strictEqual(e.calls.length, 0);
  assert.ok(!JSON.stringify(K.diagnostics()).includes("PRIVATE_INIT_DETAIL"));
  e.window.addEventListener = normalAdd;
  delete e.window.Framey;
  e.load("inject.js");
  e.load("fy-api.js");
  assert.strictEqual(e.window.Framey.apiReady, true);
  assert.strictEqual(e.window.__S.K.apiInitialization, "ready");
  assert.notStrictEqual(e.window.__S.K, K);
  assert.deepStrictEqual(json(e.window.__S.K.diagnostics()), []);
  e.window.close();
});

t("missing extension registration capacity fails before mutating API state", () => {
  const e = makeDom({ loadFiles: [] });
  Object.freeze(e.window.Framey.ext);
  e.load("fy-api.js");
  assert.notStrictEqual(e.window.Framey.apiReady, true);
  assert.strictEqual(Object.getOwnPropertyDescriptor(e.window.Framey, "panelOpen"), undefined);
  assert.strictEqual(e.window.__fyBye, undefined);
  assert.deepStrictEqual(json(e.window.__S.K.diagnostics()), [{ code: "core.extension_failed", count: 1 }]);
  e.window.close();
});

t("async callback failures use fixed diagnostics and preserve explicit logging", async () => {
  const e = fresh();
  const api = e.plugin("a");
  api.events.on("tick", async () => { throw new Error("PRIVATE_ASYNC_DETAIL"); });
  api.cleanup(async () => { throw new Error("PRIVATE_CLEANUP_DETAIL"); });
  e.window.Promise = { resolve() { throw new Error("PRIVATE_REPLACED_PROMISE_DETAIL"); } };
  e.event("a", "tick", 1);
  api.log("info", "Explicit module message");
  e.window.Framey.dispose("a", TOK);
  await flush();
  const counters = json(e.window.__S.K.diagnostics());
  assert.strictEqual(counters.find(row => row.code === "core.event_failed").count, 1);
  assert.strictEqual(counters.find(row => row.code === "core.cleanup_failed").count, 1);
  assert.ok(!JSON.stringify(counters).includes("PRIVATE_"));
  assert.strictEqual(e.sent("log").length, 1);
  assert.strictEqual(e.sent("log")[0].arg.msg, "Explicit module message");
});

t("a broken diagnostic recorder cannot interrupt callback isolation", () => {
  const e = fresh();
  const api = e.plugin("a");
  e.window.__S.K.diagnostic = () => { throw new Error("PRIVATE_RECORDER_DETAIL"); };
  let reached = false;
  api.events.on("tick", () => { throw new Error("PRIVATE_EVENT_DETAIL"); });
  api.events.on("tick", () => { reached = true; });
  assert.doesNotThrow(() => e.event("a", "tick", 1));
  assert.strictEqual(reached, true);
  assert.strictEqual(e.sent("log").length, 0);
});

t("resource and locale fallbacks count only fixed failure categories", async () => {
  const e = fresh();
  const api = e.plugin("a");
  const locale = api.i18n.load("fr");
  e.answer(e.sent("locale")[0], { error: "PRIVATE_LOCALE_DETAIL" });
  assert.strictEqual(await locale, false);
  const resource = api.resource("data", "image.png");
  e.answer(e.sent("resource")[0], { error: "PRIVATE_RESOURCE_DETAIL", code: "bad_type" });
  await assert.rejects(resource, error => error.code === "bad_type");
  const counters = json(e.window.__S.K.diagnostics());
  assert.strictEqual(counters.find(row => row.code === "api.locale_failed").count, 1);
  assert.strictEqual(counters.find(row => row.code === "api.resource_failed").count, 1);
  assert.ok(!JSON.stringify(counters).includes("PRIVATE_"));
  assert.strictEqual(e.sent("log").length, 0);
});

t("runtime: shape, read-only copy, no environment", () => {
  const e = fresh({ before: w => { w.FY_RUNTIME = { version: "1.1.0", api: 1, platform: "linux-aarch64", lang: "en", token: "secret", env: { A: 1 } }; } });
  const api = e.plugin("fan", { version: "2.3.4", secret: "s3" });
  const r = api.runtime;
  assert.deepStrictEqual(json(r), { framey: "1.1.0", api: 1, platform: "linux-aarch64", lang: "en", plugin: "fan", version: "2.3.4" });
  assert.strictEqual(Object.isFrozen(r), true);
  assert.notStrictEqual(api.runtime, r);
  assert.ok(!/secret|s3|env|token/.test(JSON.stringify(r)));
  assert.throws(() => { "use strict"; r.api = 2; });
  assert.strictEqual(api.runtime.api, 1);
  const bare = fresh();
  const rb = bare.plugin("x").runtime;
  assert.deepStrictEqual(json(rb), { framey: "", api: 1, platform: "", lang: rb.lang, plugin: "x", version: "1.0.0" });
});

t("disposed API handles cannot write log messages", () => {
  const e = fresh();
  const api = e.plugin("a");
  e.window.Framey.dispose("a", TOK);
  api.log("info", "late message");
  assert.strictEqual(e.sent("log").length, 0);
});

t("api.log: levels, truncation, 5 per second, fire and forget", () => {
  const e = fresh();
  const api = e.plugin("a");
  let now = 5000;
  e.window.Date.now = () => now;
  for (let i = 0; i < 9; i++) api.log(i === 0 ? "warning" : "nonsense", "m".repeat(5000));
  const logs = e.sent("log");
  assert.strictEqual(logs.length, 5);
  assert.strictEqual(logs[0].arg.level, "warning");
  assert.strictEqual(logs[1].arg.level, "info");
  assert.strictEqual(logs[0].arg.msg.length, 2048);
  assert.ok(logs.every(c => c.id === 0));
  now += 999;
  api.log("info", "still limited");
  assert.strictEqual(e.sent("log").length, 5);
  now += 1;
  api.log("debug", "ok");
  assert.strictEqual(e.sent("log").length, 6);
});

t("cleanup: remover, immediate run after dispose, bad input, cap", () => {
  const e = fresh();
  const api = e.plugin("a");
  let n = 0;
  const rm = api.cleanup(() => n++);
  rm();
  rm();
  assert.strictEqual(api.cleanup("x")(), undefined);
  const same = () => n++;
  api.cleanup(same);
  api.cleanup(same);
  e.window.Framey.dispose("a", TOK);
  assert.strictEqual(n, 2);
  api.cleanup(() => n++);
  assert.strictEqual(n, 3);
  const b = e.plugin("b");
  for (let i = 0; i < 256; i++) b.cleanup(() => {});
  assert.throws(() => b.cleanup(() => {}), { name: "RangeError" });
  const off = b.cleanup;
  e.window.Framey.dispose("b", TOK);
  assert.strictEqual(typeof off, "function");
});

t("timers and listeners registered after dispose are refused; raf is tracked", async () => {
  const e = fresh();
  const api = e.plugin("a");
  let frames = 0;
  const h = api.raf(() => frames++);
  assert.ok(h > 0);
  await wait(60);
  assert.strictEqual(frames, 1);
  api.raf(() => frames++);
  e.window.Framey.dispose("a", TOK);
  await wait(60);
  assert.strictEqual(frames, 1);
  assert.strictEqual(api.raf(() => frames++), 0);
  assert.strictEqual(api.timeout(() => {}, 10), 0);
  assert.strictEqual(api.interval(() => {}, 10), 0);
  assert.strictEqual(e.clock.pending(), 0);
});

t("diag shape and counts", async () => {
  const e = fresh();
  const api = e.plugin("a");
  const F = e.window.Framey;
  api.timeout(() => {}, 100);
  api.interval(() => {}, 100);
  api.on(e.document, "click", () => {});
  api.events.on("e", () => {});
  api.events.on("f", () => {});
  api.notify({ title: "n", duration: 0 });
  api.events.on("progress", () => {});
  const el = e.document.createElement("div");
  el.dataset.fy = "a";
  e.document.body.append(el);
  api.call("x");
  const d = F.diag();
  assert.deepStrictEqual(Object.keys(d).sort(), ["calls", "heap", "notifications", "plugins", "subs", "untrusted_clicks"]);
  assert.deepStrictEqual(json(d.plugins), [{
    id: "a", timers: 1, intervals: 1, listeners: 1, subscriptions: 3, pages: 0, globals: 0, targets: 0, notifications: 1, nodes: 2,
  }]);
  assert.strictEqual(d.calls, 1);
  assert.strictEqual(d.notifications, 1);
  assert.strictEqual(d.subs, 3);
  assert.ok(d.heap === null || typeof d.heap === "number");
  e.answer(e.sent("x")[0], 1);
  await flush();
  assert.strictEqual(F.diag().calls, 0);
  api._diag = () => ({ pages: 2, globals: 1, targets: 3 });
  const x = F.diag().plugins[0];
  assert.deepStrictEqual([x.pages, x.globals, x.targets], [2, 1, 3]);
  F.dispose("a", TOK);
  assert.deepStrictEqual(json(F.diag().plugins), []);
  assert.strictEqual(F.diag().notifications, 0);
});

t("lazy: built-in assets resolve at once, unknown names reject, the loader is never asked", async () => {
  const e = fresh();
  const F = e.window.Framey;
  await assert.rejects(F.lazy("../x"), /unknown asset/);
  await assert.rejects(F.lazy("constructor"), /unknown asset/);
  await F.lazy("picker");
  await F.lazy("dev");
  assert.strictEqual(e.calls.length, 0);
});

t("existing inject.js behaviour is kept", async () => {
  const e = fresh();
  const F = e.window.Framey;
  const api = e.plugin("a");
  F.toast("hello", 1000);
  assert.ok(e.document.body.textContent.includes("hello"));
  const p = api.call("m");
  const c = e.calls[e.calls.length - 1];
  F.dispose("a", TOK);
  F._reply(c.gen, c.id, "late");
  const settled = [];
  p.then(value => settled.push(json(value)));
  await flush();
  assert.deepStrictEqual(settled, [{ error: "module disposed", code: "disposed" }]);
  const again = e.plugin("a");
  const p2 = again.call("m");
  e.answer(e.calls[e.calls.length - 1], "fresh");
  assert.strictEqual(await p2, "fresh");
  e.load("fy-api.js");
  assert.strictEqual(F.apiReady, true);
});

t("types/framey.d.ts members exist on a registered api and on Framey", async () => {
  const src = fs.readFileSync(path.join(ROOT, "types", "framey.d.ts"), "utf8");
  assert.strictEqual((src.match(/\{/g) || []).length, (src.match(/\}/g) || []).length);
  const iface = name => {
    const m = src.match(new RegExp("interface " + name + " \\{\\r?\\n([\\s\\S]*?)\\r?\\n\\}\\r?\\n"));
    assert.ok(m, "interface " + name);
    return m[1].split(/\r?\n/).map(l => /^  (readonly )?([A-Za-z_]\w*)(?:<[^>\r\n]*>)?(\?)?(\()?/.exec(l)).filter(Boolean)
      .map(m2 => ({ name: m2[2], fn: !!m2[4], ro: !!m2[1], opt: !!m2[3] }));
  };
  const e = fresh({ loadFiles: ["fy-api.js", "fy-headset.js", "fy-ui.js", "fy-pages.js"], before: w => { w.FY_RUNTIME = { version: "1.1.0", api: 1, platform: "linux-aarch64", lang: "en" }; } });
  const api = e.plugin("a");
  const F = e.window.Framey;
  const check = (label, obj, members) => {
    assert.ok(members.length > 0, label);
    members.forEach(m => {
      if (m.opt && !(m.name in obj)) return;
      assert.ok(m.name in obj, label + "." + m.name);
      if (m.fn) assert.strictEqual(typeof obj[m.name], "function", label + "." + m.name);
    });
  };
  const apiMembers = iface("FrameyApi");
  check("api", api, apiMembers);
  check("api.events", api.events, iface("FrameyEvents"));
  check("api.i18n", api.i18n, iface("FrameyApiI18n"));
  check("api.ui", api.ui, iface("FrameyUi"));
  check("api.pages", api.pages, iface("FrameyPages"));
  check("api.global", api.global, iface("FrameyGlobalZones"));
  const binding = e.window.__bindFramey("binding", "tok-binding-0000", { name: "Binding" });
  check("Framey binding", binding, iface("FrameyBinding"));
  assert.ok(/declare const Framey:\s*FrameyBinding\s*;/.test(src));
  assert.ok(/interface Window\s*\{[\s\S]*?readonly Framey:\s*FrameyGlobal\s*;/.test(src));
  check("Framey", F, iface("FrameyGlobal"));
  check("Framey.i18n", F.i18n, iface("FrameyI18n"));
  check("runtime", api.runtime, iface("FrameyRuntime"));
  const declared = new Set(apiMembers.map(m => m.name));
  Object.keys(api).filter(k => k !== "_clear" && k !== "_diag" && k !== "_n").forEach(k => assert.ok(declared.has(k), "undeclared api." + k));
  const typeOf = { id: "string", visible: "boolean", shown: "boolean", lang: "string", runtime: "object", steam: "object", headset: "object", compat: "object", events: "object", i18n: "object", home: "object", files: "object", ui: "object", pages: "object", global: "object" };
  apiMembers.filter(m => !m.fn && (!m.opt || m.name in api)).forEach(m => assert.strictEqual(typeof api[m.name], typeOf[m.name], m.name));
  assert.deepStrictEqual(Object.keys(api.runtime).sort(), iface("FrameyRuntime").map(m => m.name).sort());
  const diagKeys = Object.keys(F.diag());
  assert.deepStrictEqual(diagKeys.sort(), iface("FrameyDiag").map(m => m.name).sort());
  F.notify({ title: "x" });
  const n = api.notify({ title: "y" });
  assert.deepStrictEqual(Object.keys(n).sort(), iface("FrameyNotification").map(m => m.name).sort());
  api.timeout(() => {}, 1);
  api.interval(() => {}, 1);
  api.cleanup(() => {});
  api.onVisible(() => {});
  api.t("k");
  api.log("info", "m");
  api.call("m");
  api.raf(() => {});
  api.events.on("e", () => {});
  api.i18n.add("en", {});
  F.onPanel(() => {})();
  api.events.on("e", () => {})();
  F._panel(true);
  e.event("a", "e", 1);
  F.dispose(undefined, TOK);
});

run();
