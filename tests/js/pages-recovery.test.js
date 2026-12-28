/* What stays standing when a page fails, is replaced or closes out of order. */
const { JSDOM } = require(process.env.FRAMEY_JSDOM ? require.resolve("jsdom", { paths: [process.env.FRAMEY_JSDOM] }) : "jsdom");
const { test, run, assert, makeDom, TOK, readLoaderConstants, read, eq, make } = require("./pages-fixture");

test("closing a covered full page keeps focus above it and restores the panel after the last page", () => {
  const e = make(), api = e.plugin("a");
  let panel = true;
  Object.defineProperty(e.FY, "panelOpen", { get: () => panel, configurable: true });
  e.FY.toggle = () => { panel = !panel; };
  const under = api.pages.register({ id: "under", mode: "full", render() {} });
  const top = api.pages.register({ id: "top", mode: "full", render() {} });
  under.open();
  top.open();
  const active = e.d.activeElement;
  under.remove();
  assert.strictEqual(e.d.activeElement, active);
  assert.strictEqual(e.opened.length, 0);
  top.remove();
  assert.strictEqual(e.opened.length, 1);
  assert.strictEqual(e.d.querySelector('[role="dialog"]'), null);
});

test("removing or disposing a full page restores the panel it hid", () => {
  for (const dispose of [false, true]) {
    const e = make(), api = e.plugin("a");
    let panel = true;
    Object.defineProperty(e.FY, "panelOpen", { get: () => panel, configurable: true });
    e.FY.toggle = () => { panel = !panel; };
    const page = api.pages.register({ id: "full", mode: "full", render() {} });
    page.open();
    if (dispose) e.FY.dispose("a", TOK);
    else page.remove();
    assert.strictEqual(e.opened.length, 1);
    assert.strictEqual(e.d.querySelector('[role="dialog"]'), null);
  }
});

test("a rejected full render closes the page and calls onclose once", async () => {
  const e = make(), api = e.plugin("a");
  let reject, closed = 0;
  api.pages.register({ id: "full", mode: "full", render() { return new Promise((resolve, no) => { reject = no; }); }, onclose() { closed++; } }).open();
  reject(new Error("render unavailable"));
  await new Promise(resolve => setImmediate(resolve));
  assert.strictEqual(closed, 1);
  assert.strictEqual(api.pages.list()[0].open, false);
  assert.strictEqual(e.d.querySelector('[role="dialog"]'), null);
});

test("late render rejection cannot close a reopened full page", async () => {
  const e = make(), api = e.plugin("a");
  let reject, renders = 0;
  const page = api.pages.register({ id: "full", mode: "full", render() {
    if (!renders++) return new Promise((resolve, no) => { reject = no; });
  } });
  page.open();
  page.close();
  page.open();
  const current = e.d.querySelector('[role="dialog"]');
  reject(new Error("old render failed"));
  await new Promise(resolve => setImmediate(resolve));
  assert.strictEqual(e.d.querySelector('[role="dialog"]'), current);
  assert.strictEqual(api.pages.list()[0].open, true);
});

test("panel render errors reset shown state and contain their message", () => {
  const e = make(), api = e.plugin("a");
  let closed = 0;
  api.pages.register({ id: "bad", render() { throw new Error("panel render failed"); }, onclose() { closed++; } });
  const box = e.d.createElement("div");
  e.FY.panelPages()[0].render(box);
  assert.strictEqual(box.textContent, "Module error: panel render failed");
  assert.strictEqual(api.pages.list()[0].open, false);
  assert.strictEqual(closed, 1);
});

test("late panel render rejection cannot reset a newer rendered page", async () => {
  const e = make(), api = e.plugin("a");
  let reject, renders = 0;
  api.pages.register({ id: "panel", render(box) {
    box.textContent = "render " + ++renders;
    if (renders === 1) return new Promise((resolve, no) => { reject = no; });
  } });
  const tab = e.FY.panelPages()[0], old = e.d.createElement("div"), current = e.d.createElement("div");
  tab.render(old);
  tab.render(current);
  reject(new Error("old render failed"));
  await new Promise(resolve => setImmediate(resolve));
  assert.strictEqual(current.textContent, "render 2");
  assert.strictEqual(api.pages.list()[0].open, true);
});

test("rejected mount renders clean up only the current mount", async () => {
  const e = make(), api = e.plugin("a");
  let reject;
  const failed = api.global.mount("failed", { render() { return Promise.reject(new Error("mount failed")); } });
  const old = api.global.mount("same", { render() { return new Promise((resolve, no) => { reject = no; }); } });
  const current = api.global.mount("same", { render(el) { el.textContent = "current"; } });
  reject(new Error("old render failed"));
  await new Promise(resolve => setImmediate(resolve));
  assert.strictEqual(failed.el.isConnected, false);
  assert.strictEqual(old.el.isConnected, false);
  assert.strictEqual(current.el.isConnected, true);
  assert.strictEqual(current.el.textContent, "current");
});

test("removed panel tab objects cannot render or change lifecycle state", () => {
  const e = make(), api = e.plugin("a");
  let renders = 0;
  const page = api.pages.register({ id: "panel", render() { renders++; } });
  const tab = e.FY.panelPages()[0];
  page.remove();
  tab.render(e.d.createElement("div"));
  assert.strictEqual(renders, 0);
  eq(api.pages.list(), []);
});

const realCorePages = () => {
  const h = makeDom({ loadFiles: ["fy-api.js", "fy-pages.js"] });
  const FY = h.window.Framey, d = h.document;
  FY.pages.store = { render(box) {
    const button = d.createElement("button");
    button.textContent = "Framey catalog action";
    box.append(button);
  } };
  FY.pages.decky_store = { render(box) {
    const button = d.createElement("button");
    button.textContent = "Decky catalog action";
    box.append(button);
  } };
  const panel = [...d.body.children].find(el => el.getAttribute("aria-label") === "Framey");
  const content = panel.querySelector('[role="tabpanel"]');
  return { h, FY, d, panel, content, current: () => FY._k(TOK).tab() };
};

test("full plugin pages restore the independent core catalog view on close, removal and disposal", () => {
  for (const route of ["#discover", "#decky-store"]) {
    for (const operation of ["close", "remove", "dispose"]) {
      const e = realCorePages(), api = e.h.plugin("routing");
      e.FY.open(route);
      e.content.querySelector("button").focus();
      const page = api.pages.register({ id: "details", mode: "full", render(box) { box.textContent = "Plugin details"; } });
      page.open();
      assert.strictEqual(e.panel.style.display, "none", route + " " + operation);
      if (operation === "dispose") e.FY.dispose("routing", TOK);
      else page[operation]();
      assert.strictEqual(e.current(), route, route + " " + operation);
      assert.strictEqual(e.panel.style.display, "flex", route + " " + operation);
      assert.strictEqual(e.d.querySelector('[role="dialog"]'), null, route + " " + operation);
      assert.strictEqual(e.content.textContent, route === "#discover" ? "Framey catalog action" : "Decky catalog action");
      assert.strictEqual(e.panel.contains(e.d.activeElement), true, route + " " + operation);
    }
  }
});

test("switching core catalogs during a full plugin page preserves the newer route on return", () => {
  for (const [from, to] of [["#discover", "#decky-store"], ["#decky-store", "#discover"]]) {
    const e = realCorePages(), api = e.h.plugin("routing");
    e.FY.open(from);
    const page = api.pages.register({ id: "details", mode: "full", render() {} });
    page.open();
    e.FY.open(to);
    assert.strictEqual(e.current(), to);
    page.close();
    assert.strictEqual(e.current(), to);
    assert.strictEqual(e.content.textContent, to === "#discover" ? "Framey catalog action" : "Decky catalog action");
    assert.strictEqual(e.panel.contains(e.d.activeElement), true);
  }
});

test("a namespaced plugin page called decky-store does not collide with the core Decky Store route", () => {
  const e = realCorePages(), api = e.h.plugin("routing");
  const page = api.pages.register({ id: "decky-store", title: "Plugin catalog", render(box) { box.textContent = "Plugin-owned page"; } });
  assert.strictEqual(typeof page.open, "function");
  page.open();
  assert.strictEqual(e.current(), "routing:decky-store");
  assert.strictEqual(e.content.textContent, "Plugin-owned page");
  e.FY.open("#decky-store");
  assert.strictEqual(e.current(), "#decky-store");
  assert.strictEqual(e.content.textContent, "Decky catalog action");
  assert.strictEqual(api.pages.list()[0].open, false);
  page.remove();
  assert.strictEqual(e.current(), "#decky-store");
  assert.strictEqual(e.content.textContent, "Decky catalog action");
  e.FY.open("#discover");
  assert.strictEqual(e.current(), "#discover");
  assert.strictEqual(e.content.textContent, "Framey catalog action");
});

test("global teardown from a fullscreen plugin page cannot restart the real Decky Store", async () => {
  const { PANEL_JS: files } = readLoaderConstants(["PANEL_JS"]);
  assert.ok(Array.isArray(files) && files.includes("fy-catalog.js"), "the runtime panel script manifest is available");
  const h = makeDom({ loadFiles: files.filter(file => !["inject.js", "fy-optional.js"].includes(file)) });
  const FY = h.window.Framey, K = FY._k(TOK), oldCall = K.call, oldOpen = FY.open;
  try {
    const optionalStore = require("./optional-store-fixture.cjs");
    h.window.FY_RUNTIME = { decky_compat: { profile: 1, import: true } };
    optionalStore.install(h);
    const settle = async () => { for (let n = 0; n < 8; n++) await new Promise(resolve => setImmediate(resolve)); };
    const api = h.plugin("teardown");
    FY.open("#decky-store");
    await settle();
    const status = h.sent("decky_runtime_status")[0];
    assert.ok(status, "the Decky Store checks its runtime first");
    FY._reply(status.gen, status.id, optionalStore.status);
    await settle();
    const request = h.sent("catalog_sources")[0];
    assert.ok(request, "the real catalog has an outstanding source lookup");
    const page = api.pages.register({ id: "details", mode: "full", render() {} });
    page.open();
    const panel = [...h.document.body.children].find(el => el.getAttribute("aria-label") === "Framey");
    assert.strictEqual(panel.style.display, "none");
    const requests = h.sent("catalog_sources").length, calls = h.calls.length;
    K.dispose();
    await new Promise(resolve => setImmediate(resolve));
    assert.strictEqual(h.sent("catalog_sources").length, requests);
    assert.strictEqual(h.calls.length, calls);
    assert.strictEqual(panel.style.display, "none");
    assert.strictEqual(h.document.querySelector('[role="dialog"]'), null);
    assert.strictEqual(K.pending(), 0);
    FY._reply(request.gen, request.id, { sources: [], decky_sources: [], source: { id: "stable" } });
    const result = await oldCall("catalog_sources", {});
    assert.ok(result && result.error);
    oldOpen("#discover");
    await new Promise(resolve => setImmediate(resolve));
    assert.strictEqual(h.calls.length, calls);
    assert.strictEqual(panel.style.display, "none");
    assert.strictEqual(K.pending(), 0);
  } finally {
    K.dispose();
    h.window.close();
  }
});

test("replacement cannot resurrect pages after onclose disposes the plugin", () => {
  const e = make(), api = e.plugin("a");
  api.pages.register({ id: "replace", mode: "full", render() {}, onclose() { e.FY.dispose("a", TOK); } }).open();
  const replacement = api.pages.register({ id: "replace", mode: "full", render() {} });
  eq(replacement, { error: "module disposed" });
  eq(api.pages.list(), []);
  assert.strictEqual(e.d.querySelector('[role="dialog"]'), null);
});

test("replacement preserves an onclose callback's live same-key registration", () => {
  const e = make(), api = e.plugin("a");
  let fromClose;
  api.pages.register({ id: "replace", mode: "full", render() {}, onclose() {
    fromClose = api.pages.register({ id: "replace", mode: "full", title: "From close", render() {} });
    fromClose.open();
  } }).open();
  const replacement = api.pages.register({ id: "replace", mode: "full", title: "Outer", render() {} });
  eq(replacement, { error: "page changed during replacement" });
  assert.strictEqual(api.pages.list()[0].title, "From close");
  assert.strictEqual(e.d.querySelectorAll('[role="dialog"]').length, 1);
  assert.strictEqual(fromClose.close(), true);
  assert.strictEqual(e.d.querySelector('[role="dialog"]'), null);
});

test("pages wait for extension readiness without leaving a partial initialization guard", () => {
  const dom = new JSDOM("<body></body>", { runScripts: "outside-only" });
  const core = {};
  dom.window.waitingCore = core;
  const load = () => dom.window.eval("(function(__FY){" + read("fy-pages.js") + "\n})(window.waitingCore)");
  try {
    load();
    assert.strictEqual(core.panelPages, undefined);
    assert.strictEqual(core.pages, undefined);
    core.ext = [];
    core.plugins = [];
    load();
    assert.strictEqual(typeof core.panelPages, "function");
    assert.strictEqual(core.ext.length, 1);
    load();
    assert.strictEqual(core.ext.length, 1);
  } finally { dom.window.close(); }
});

test("loading pages after plugin binding does not publish unusable partial state", () => {
  const h = makeDom();
  try {
    h.plugin("early");
    assert.strictEqual(Object.isFrozen(h.window.Framey.ext), true);
    h.load("fy-pages.js");
    assert.strictEqual(h.window.Framey.panelPages, undefined);
    assert.strictEqual(h.window.Framey.pages, undefined);
  } finally { h.window.close(); }
});

test("callback isolation reports only fixed cleanup categories for sync and async failures", async () => {
  const e = make(), api = e.plugin("a"), codes = [];
  e.FY._k(TOK).diagnostic = code => codes.push(code);
  const sync = api.pages.register({ id: "sync", mode: "full", render() {}, onclose() { throw new Error("fixture-sensitive-error"); } });
  const async = api.pages.register({ id: "async", mode: "full", render() {}, async onclose() { throw new Error("fixture-sensitive-error"); } });
  sync.open();
  sync.close();
  async.open();
  async.close();
  await new Promise(resolve => setImmediate(resolve));
  eq(codes, ["page.cleanup_failed", "page.cleanup_failed"]);
  assert.strictEqual(JSON.stringify(codes).includes("fixture-sensitive-error"), false);
  assert.strictEqual(e.d.querySelector('[role="dialog"]'), null);
  assert.strictEqual(async.open(), true);
});

test("isolated page cleanup reaches the real memory-only diagnostic counter without transport", () => {
  const e = make(), api = e.plugin("a"), K = e.FY._k(TOK);
  const before = e.calls.length;
  const page = api.pages.register({ id: "full", mode: "full", render() {}, onclose() { throw new Error("fixture-sensitive-error"); } });
  page.open();
  page.close();
  eq(K.diagnostics(), [{ code: "page.cleanup_failed", count: 1 }]);
  assert.strictEqual(e.calls.length, before);
  assert.strictEqual(JSON.stringify(K.diagnostics()).includes("fixture-sensitive-error"), false);
});

test("failed redraw callbacks are diagnosed and do not leave the redraw guard stuck", () => {
  const e = make(), api = e.plugin("a"), codes = [];
  e.FY._k(TOK).diagnostic = code => codes.push(code);
  e.FY.redraw = () => { throw new Error("fixture-sensitive-error"); };
  assert.ok(api.pages.register({ id: "one", render() {} }).open);
  assert.ok(api.pages.register({ id: "two", render() {} }).open);
  eq(codes, ["page.navigation_failed", "page.navigation_failed"]);
  assert.strictEqual(api.pages.list().length, 2);
});

test("failed focus restoration is contained and diagnosed without exception details", () => {
  const e = make(), api = e.plugin("a"), codes = [];
  e.FY._k(TOK).diagnostic = code => codes.push(code);
  const opener = e.d.createElement("button");
  e.d.body.append(opener);
  opener.focus();
  const page = api.pages.register({ id: "full", mode: "full", render() {} });
  page.open();
  opener.focus = () => { throw new Error("fixture-sensitive-error"); };
  page.close();
  eq(codes, ["page.focus_failed"]);
  assert.strictEqual(e.d.querySelector('[role="dialog"]'), null);
});

test("current page and mount render failures use fixed bounded-diagnostic inputs", async () => {
  const e = make(), api = e.plugin("a"), codes = [];
  e.FY._k(TOK).diagnostic = code => codes.push(code);
  api.pages.register({ id: "failed", mode: "full", render() { throw new Error("fixture-sensitive-error"); } }).open();
  api.global.mount("failed", { async render() { throw new Error("fixture-sensitive-error"); } });
  await new Promise(resolve => setImmediate(resolve));
  eq(codes, ["page.render_failed", "page.render_failed"]);
  assert.strictEqual(JSON.stringify(codes).includes("fixture-sensitive-error"), false);
  assert.strictEqual(e.d.querySelector('[role="dialog"]'), null);
  assert.strictEqual(e.d.querySelector('[data-fy-mount="failed"]'), null);
});

run();
