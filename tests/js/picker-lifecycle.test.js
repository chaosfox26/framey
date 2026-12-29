"use strict";
// The picker when its page goes away or something breaks, and its small pages.
const assert = require("assert");
const { boot, node, settle, TOK } = require("./picker-fixture");
const { t, run } = require("./runner");

t("immediate dismissal does not send a listing for the closed picker", async () => {
  const { api, sim, button } = boot();
  const p = api.pickFolder();
  button("Cancel").click();
  assert.equal(await p, null);
  await settle();
  assert.equal(sim.calls.length, 0);
});


const coreRoutes = ({ FY, d }) => {
  FY.pages = {
    store: { render(box) { const b = d.createElement("button"); b.dataset.pickOpener = "true"; b.textContent = "Pick from Store"; box.append(b); } },
    decky_store: { render(box) { const b = d.createElement("button"); b.dataset.nextRoute = "true"; b.textContent = "Decky Store is current"; box.append(b); } },
  };
  FY.open("#discover");
  const opener = d.querySelector("[data-pick-opener]");
  opener.focus();
  return opener;
};

t("switching core Store routes cancels a pending picker and ignores its listing", async () => {
  const e = boot();
  coreRoutes(e);
  let release, result = "pending";
  e.sim.delay[""] = new Promise(r => { release = r; });
  const p = e.api.pickFile().then(v => { result = v; });
  await settle();
  const sent = e.sim.calls.filter(c => c.method === "files_list").length;
  assert.equal(sent, 1);
  e.FY.open("#decky-store");
  await settle();
  assert.equal(result, null);
  assert.equal(e.view(), null);
  assert.equal(e.d.activeElement, e.d.querySelector("[data-next-route]"));
  release();
  await settle();
  assert.equal(e.sim.calls.filter(c => c.method === "files_list").length, sent);
  assert.equal(e.view(), null);
  await p;
});

t("hiding the opener's view cancels the picker without restoring hidden focus", async () => {
  const e = boot();
  const wrapper = e.d.createElement("div"), opener = e.d.createElement("button");
  wrapper.append(opener);
  e.d.body.append(wrapper);
  opener.focus();
  let result = "pending";
  const p = e.api.pickFolder().then(v => { result = v; });
  await settle();
  wrapper.setAttribute("aria-hidden", "true");
  await settle();
  assert.equal(result, null);
  assert.equal(e.view(), null);
  assert.notEqual(e.d.activeElement, opener);
  await p;
});

t("a view removed before the queued request sends cannot retain that request", async () => {
  const e = boot();
  const opener = coreRoutes(e);
  let result = "pending";
  const p = e.api.pickFolder().then(v => { result = v; });
  opener.remove();
  await settle();
  assert.equal(result, null);
  assert.equal(e.view(), null);
  assert.equal(e.sim.calls.filter(c => c.method === "files_list").length, 0);
  await p;
});

t("closing the underlying Framey panel cancels its open picker", async () => {
  const e = boot();
  const opener = coreRoutes(e);
  let result = "pending";
  const p = e.api.pickFolder().then(v => { result = v; });
  await settle();
  e.FY.toggle();
  await settle();
  assert.equal(result, null);
  assert.equal(e.view(), null);
  assert.notEqual(e.d.activeElement, opener);
  await p;
});


const readPickerDiagnostics = FY => () => FY._k(TOK).diagnostics().filter(row => row.code.startsWith("picker."));

t("a missing core context cannot poison later authorized picker initialization", async () => {
  const { api, FY, w, load } = boot({ lazy: true });
  const fs = require("fs"), path = require("path");
  const source = fs.readFileSync(path.join(require("./harness").ROOT, "fy-picker.js"), "utf8");
  w.eval("(function(__fyt,__FY){" + source + "\n})(\"invalid-core-context\",window.__S.FY)");
  assert.notEqual(FY.pickerReady, true);
  assert.equal(api.pickFolder, undefined);
  load("fy-picker.js");
  assert.equal(FY.pickerReady, true);
  assert.equal(typeof api.pickFolder, "function");
});

t("a failing cleanup callback cannot strand cancellation or prevent focus return", async () => {
  const { api, FY, d, button, view } = boot();
  const diagnostics = readPickerDiagnostics(FY);
  const opener = d.body.appendChild(d.createElement("button"));
  opener.focus();
  const originalCleanup = api.cleanup;
  api.cleanup = () => () => { throw new Error("private-cleanup-fixture-details"); };
  let result = "pending";
  const p = api.pickFolder().then(value => { result = value; });
  await settle();
  button("Cancel").click();
  await settle();
  assert.equal(result, null);
  assert.equal(view(), null);
  assert.equal(d.activeElement, opener);
  assert.deepEqual(diagnostics(), [{ code: "picker.cleanup_failed", count: 1 }]);
  api.cleanup = originalCleanup;
  const next = api.pickFolder();
  await settle();
  button("Cancel").click();
  assert.equal(await next, null);
  await p;
});

t("focus return failure still settles cancellation and records only a fixed code", async () => {
  const { api, FY, d, button, view } = boot();
  const diagnostics = readPickerDiagnostics(FY);
  const opener = d.body.appendChild(d.createElement("button"));
  opener.focus();
  let result = "pending";
  const p = api.pickFile().then(value => { result = value; });
  await settle();
  opener.focus = () => { throw new Error("private-focus-fixture-details"); };
  button("Cancel").click();
  await settle();
  assert.equal(result, null);
  assert.equal(view(), null);
  assert.deepEqual(diagnostics(), [{ code: "picker.focus_failed", count: 1 }]);
  await p;
});

t("diagnostics are optional and a broken sink cannot break picker cleanup", async () => {
  const { api, FY, d, button, view } = boot();
  const opener = d.body.appendChild(d.createElement("button"));
  opener.focus();
  FY._k(TOK).diagnostic = () => { throw new Error("diagnostic sink fixture failure"); };
  let result = "pending";
  const p = api.pickFolder().then(value => { result = value; });
  await settle();
  opener.focus = () => { throw new Error("private-focus-fixture-details"); };
  button("Cancel").click();
  await settle();
  assert.equal(result, null);
  assert.equal(view(), null);
  await p;
});

t("listing failure diagnostics contain no error text or request fields", async () => {
  const { api, FY, sim, errLine, button } = boot();
  const diagnostics = readPickerDiagnostics(FY);
  sim.errors[""] = "private-request-fixture-details";
  const p = api.pickFolder({ title: "Private title fixture" });
  await settle();
  assert.equal(errLine().textContent, "private-request-fixture-details");
  assert.deepEqual(diagnostics(), [{ code: "picker.request_failed", count: 1 }]);
  button("Cancel").click();
  assert.equal(await p, null);
});

t("expected disposed replies cancel without counting a request failure", async () => {
  const { api, FY, sim, view } = boot();
  const diagnostics = readPickerDiagnostics(FY);
  sim.raw[""] = { error: "module disposed", code: "disposed" };
  const value = await api.pickFolder();
  assert.equal(value, null);
  assert.equal(view(), null);
  assert.deepEqual(diagnostics(), []);
});

t("dismissed listing failures do not create diagnostics after cancellation", async () => {
  const { api, FY, sim, button, view } = boot();
  const diagnostics = readPickerDiagnostics(FY);
  let release;
  sim.delay[""] = new Promise(resolve => { release = resolve; });
  sim.errors[""] = "private-late-request-fixture-details";
  const p = api.pickFolder();
  await settle();
  button("Cancel").click();
  assert.equal(await p, null);
  release();
  await settle();
  assert.equal(view(), null);
  assert.deepEqual(diagnostics(), []);
});

t("cleanup registration failure settles quietly and is diagnosable without payloads", async () => {
  const { api, FY, view } = boot();
  const diagnostics = readPickerDiagnostics(FY);
  api.cleanup = () => { throw new Error("private-registration-fixture-details"); };
  assert.equal(await api.pickFolder(), null);
  assert.equal(view(), null);
  assert.deepEqual(diagnostics(), [{ code: "picker.cleanup_failed", count: 1 }]);
});

t("compact picker pages all bounded entries without more backend calls", async () => {
  const h = boot();
  Object.defineProperty(h.w, "innerHeight", { value: 320, configurable: true });
  h.sim.tree.data = node({}, Array.from({length: 12}, (_, i) => "file" + String(i).padStart(2, "0") + ".txt"));
  const pending = h.api.pickFile();
  await settle();
  assert.equal(h.rows().length, 1);
  assert.equal(h.view().style.overflow, "hidden");
  const sent = h.sim.calls.length;
  for (let i = 0; i < 11; i++) h.button("Next").click();
  assert.deepEqual(h.labels(), ["file11.txt"]);
  assert.equal(h.button("Next").getAttribute("aria-disabled"), "true");
  assert.equal(h.sim.calls.length, sent);
  h.row("file11.txt").click();
  h.button("Previous").click();
  h.button("Select").click();
  assert.deepEqual(await pending, {root: "data", path: "file11.txt", name: "file11.txt"});
});

t("compact picker pages root choices and long names without losing the exact selection", async () => {
  const h = boot();
  Object.defineProperty(h.w, "innerHeight", {value: 320, configurable: true});
  h.sim.tree = Object.fromEntries(Array.from({length: 12}, (_, i) => ["root" + i, node()]));
  const longName = "a".repeat(120) + ".txt";
  h.sim.tree.root11 = node({}, [longName]);
  const pending = h.api.pickFile(); await settle();
  assert.ok(h.button("Locations"), "Many permitted roots need a Locations screen");
  h.button("Locations").click();
  for (let i = 0; i < 11; i++) h.button("Next").click();
  h.row("root11").click(); await settle();
  assert.equal(h.rows().length, 1);
  h.rows()[0].click();
  assert.ok(h.view().querySelector('[data-picker-details]'));
  h.button("Choose file").click();
  h.button("Select").click();
  assert.deepEqual(await pending, {root: "root11", path: longName, name: longName});
});

t("long listing errors expose every part with Retry and Cancel still reachable", async () => {
  const h = boot();
  h.sim.errors[""] = "Connection " + "unavailable ".repeat(24);
  const pending = h.api.pickFolder(); await settle();
  assert.ok(h.view().querySelector('[data-picker-details]').textContent.length <= 42);
  let text = h.view().querySelector('[data-picker-details]').textContent;
  assert.ok(text.length > 0, "Long failure needs a readable first detail page");
  while (h.button("Next").getAttribute("aria-disabled") !== "true") {
    h.button("Next").click(); text += h.view().querySelector('[data-picker-details]').textContent;
  }
  assert.equal(text, h.sim.errors[""]);
  assert.ok(h.button("Retry"));
  h.button("Cancel").click(); assert.equal(await pending, null);
});

run();
