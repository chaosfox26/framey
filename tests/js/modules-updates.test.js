"use strict";
const { assert, TOK, FILES, defaults, settle, boot, checked, plan } = require("./modules-fixture.js");
const { t, run } = require("./runner");

t("a manual update of a frozen module asks to unfreeze first, and does nothing if cancelled", async () => {
  const c = boot({ state_get: Object.assign(defaults().state_get, { frozen: { a: { at: 5, version: "1.0.0" } } }) });
  c.R.mod_freeze = () => defaults().state_get;
  c.R.update = () => ({ ok: true, version: "1.1.0" });
  await c.open("modules");
  await c.click("Update");
  assert.ok(c.text().includes("You asked Alpha to stay on v1.0.0"));
  assert.equal(c.sent("update").length, 0);
  await c.click("Cancel");
  assert.equal(c.sent("update").length, 0);
  assert.ok(c.has("Sort: Custom"));
  await c.click("Update");
  await c.click("Allow updates and continue");
  assert.deepEqual(c.last("mod_freeze").arg, { id: "a", frozen: false });
  assert.equal(c.sent("update").length, 0);
  await c.click("Install");
  assert.equal(c.last("update").arg, "a");
  assert.ok(c.text().includes("Updated Alpha to v1.1.0"));
});

t("check for updates marks cards and summarises, update then runs and shows the result", async () => {
  const c = boot();
  c.R.check = () => ({ checked: { a: { state: "update", latest: "abcdef1" }, b: { state: "current" } } });
  c.R.update = () => ({ ok: true, version: "2.0.0" });
  await c.open("modules");
  await c.click("Check for updates");
  assert.ok(c.text().includes("1 update available"));
  assert.ok(c.text().includes("Update available: abcdef1"));
  assert.ok(c.text().includes("Up to date"));
  await c.click("Update");
  await c.click("Install");
  assert.ok(c.text().includes("Updated Alpha to v2.0.0"));
  await c.click("Back");
  assert.ok(c.has("Sort: Custom"));
  assert.ok(!c.text().includes("Update available: abcdef1"));
});

t("single update: hostile release notes stay text and are cut to 600 characters", async () => {
  const c = boot();
  const evil = "<img src=x onerror=alert(1)><script>alert(2)</script>";
  c.R.check = () => checked(evil + "x".repeat(900));
  await c.open("modules");
  await c.click("Check for updates");
  await c.click("Update");
  assert.equal(c.box.querySelectorAll("img,script").length, 0);
  assert.ok(c.text().includes(evil));
  const n = c.text().split("Release notes:\n")[1];
  assert.ok(n.startsWith(evil + "x".repeat(600 - evil.length) + "...Install"));
});

t("single update: without notes or a check there is no notes block, and the target is not called unknown", async () => {
  const c = boot();
  await c.open("modules");
  await c.click("Update");
  assert.ok(!c.text().includes("Release notes:"));
  assert.ok(c.text().includes("Alpha: v1.0.0 to the newest version"));
  assert.equal(c.sent("update").length, 0);
});

t("single update: Cancel restores the row and never installs", async () => {
  const c = boot();
  c.R.check = () => checked("n");
  await c.open("modules");
  await c.click("Check for updates");
  await c.click("Update");
  await c.click("Cancel");
  assert.equal(c.sent("update").length, 0);
  assert.ok(c.has("Sort: Custom") && c.has("Update"));
  assert.ok(c.text().includes("Update available: v2.0.0"));
});

t("single update: only the Install tap installs, once, and a second tap is ignored", async () => {
  const c = boot();
  c.R.check = () => checked("n");
  let release;
  c.R.update = () => new Promise(r => { release = r; });
  await c.open("modules");
  await c.click("Check for updates");
  await c.click("Update");
  const install = c.find("Install");
  install.click();
  install.click();
  await settle();
  install.click();
  await settle();
  assert.equal(c.sent("update").length, 1);
  assert.deepEqual(c.last("update").arg, "a");
  release({ ok: true, version: "2.0.0" });
  await settle();
  assert.ok(c.text().includes("Updated Alpha to v2.0.0"));
  assert.equal(c.sent("update").length, 1);
});

t("check failure is shown with the loader text", async () => {
  const c = boot();
  c.R.check = () => ({ checked: { a: { state: "error", msg: "GitHub rate limit reached" } } });
  await c.open("modules");
  await c.click("Check for updates");
  assert.ok(c.text().includes("1 check failed"));
  assert.ok(c.text().includes("Check failed: GitHub rate limit reached"));
});

t("nothing eligible: the Update button is disabled and the apply call can not be made", async () => {
  const c = boot();
  c.R.batch_plan = () => ({ items: [{ id: "c", name: "Gamma", from: "1", to: "", eligible: false, reason: "current" }] });
  await c.open("modules");
  await c.click("Update all");
  assert.ok(c.text().includes("Nothing to update"));
  assert.equal(c.find("Update 0").getAttribute("aria-disabled"), "true");
  await c.click("Update 0");
  assert.equal(c.sent("batch_apply").length, 0);
});

t("batch results: every module has its own row, a failure never hides the successes", async () => {
  const c = boot();
  c.R.batch_plan = plan;
  c.R.batch_apply = () => ({
    results: [
      { id: "a", name: "Alpha", state: "ok", from: "1.0.0", to: "1.1.0" },
      { id: "b", name: "Beta", state: "failed", from: "0.9.0", to: "", error: "download failed: timeout" },
      { id: "d", name: "Delta", state: "current", from: "1", to: "1" },
      { id: "e", name: "Echo", state: "skipped", reason: "incompatible: needs Framey 2" },
    ],
    ok: 1,
    failed: 1,
  });
  await c.open("modules");
  await c.click("Update all");
  await c.click("Update 2");
  const s = c.text();
  assert.ok(s.includes("1 updated, 1 failed"));
  assert.ok(s.includes("Alpha: updated to v1.1.0"));
  assert.ok(s.includes("Beta: failed. download failed: timeout"));
  assert.ok(s.includes("Delta: already up to date"));
  assert.ok(s.includes("Echo: skipped. incompatible: needs Framey 2"));
  const rows = [...c.box.querySelectorAll("div")].filter(e => /^(Alpha|Beta|Delta|Echo): /.test(e.textContent) && e.children.length === 0);
  assert.equal(rows.length, 4);
  assert.equal(rows.find(e => e.textContent.startsWith("Beta")).style.color, "rgb(255, 122, 122)");
  assert.equal(rows.find(e => e.textContent.startsWith("Alpha")).style.color, "rgb(122, 223, 154)");
  await c.click("Back");
  assert.ok(c.has("Sort: Custom"));
});

t("a whole-batch error is readable and leaves Back available", async () => {
  const c = boot();
  c.R.batch_plan = plan;
  c.R.batch_apply = () => ({ error: "Busy: another check or update is running" });
  await c.open("modules");
  await c.click("Update all");
  await c.click("Update 2");
  assert.ok(c.text().includes("Failed: Busy: another check or update is running"));
  assert.ok(c.has("Back"));
});

t("progress: steps and states are listed, a percent appears only when measured is real", async () => {
  const c = boot();
  c.R.batch_plan = plan;
  let release;
  c.R.batch_apply = () => new Promise(r => { release = r; });
  await c.open("modules");
  await c.click("Update all");
  await c.click("Update 2");
  const ev = (stage, index, state, measured, extra) => Object.assign({ job: 1, id: "a", stage, index, total: 6, label: stage[0].toUpperCase() + stage.slice(1), state, measured, error: null }, extra);
  c.progress(ev("check", 1, "running", null));
  assert.ok(c.text().includes("Alpha: Step 1 of 6: Check"));
  c.progress(ev("check", 1, "ok", null));
  c.progress(ev("download", 2, "running", null));
  assert.ok(c.text().includes("Step 2 of 6: Download"));
  assert.ok(c.text().includes("Check - Done"));
  assert.ok(c.text().includes("Download - Running"));
  assert.ok(!/\d+%/.test(c.text()));
  const bar = () => [...c.box.querySelectorAll("div")].find(e => e.style.height === "14px" && e.style.borderRadius === "7px");
  assert.equal(bar().style.display, "none");
  c.progress(ev("download", 2, "running", { done: 50, total: 200 }));
  assert.ok(c.text().includes("25%"));
  assert.equal(bar().style.display, "block");
  assert.equal(bar().firstChild.style.width, "25%");
  c.progress(ev("download", 2, "running", { done: 10, total: 0 }));
  assert.ok(!/\d+%/.test(c.text()));
  assert.equal(bar().style.display, "none");
  c.progress(ev("download", 2, "running", { done: 999, total: 10 }));
  assert.ok(c.text().includes("100%"));
  c.progress(ev("download", 2, "ok", null));
  assert.ok(!/\d+%/.test(c.text()));
  c.progress(ev("verify", 3, "fail", null, { error: "hash mismatch" }));
  assert.ok(c.text().includes("Verify - Failed: hash mismatch"));
  c.progress({ job: 2, id: "b", stage: "check", index: 1, total: 6, label: "Check", state: "running", measured: null, error: null });
  assert.ok(c.text().includes("Beta: Step 1 of 6: Check"));
  assert.ok(!c.text().includes("Download - "));
  c.progress({ nonsense: true });
  c.progress(null);
  release({ results: [], ok: 0, failed: 0 });
  await settle();
});

t("progress events are ignored once the job is over", async () => {
  const c = boot();
  c.R.update = () => ({ ok: true });
  await c.open("modules");
  await c.click("Update");
  await c.click("Install");
  const before = c.text();
  c.progress({ job: 9, id: "a", stage: "check", index: 1, total: 6, label: "Check", state: "running", measured: null, error: null });
  assert.equal(c.text(), before);
});

t("after an update finishes, focus lands on Back so panel keys keep working", async () => {
  const c = boot();
  c.R.check = () => checked("n");
  c.R.update = () => ({ ok: true, version: "2.0.0" });
  await c.open("modules");
  await c.click("Check for updates");
  await c.click("Update");
  await c.click("Install");
  assert.ok(c.text().includes("Updated Alpha to v2.0.0"));
  assert.strictEqual(c.d.activeElement, c.find("Back"));
});

t("after a batch update finishes, focus lands on Back", async () => {
  const c = boot();
  c.R.batch_plan = () => ({ items: [{ id: "a", name: "Alpha", eligible: true, from: "1.0.0", to: "2.0.0" }] });
  c.R.batch_apply = () => ({ results: [{ id: "a", name: "Alpha", state: "ok", to: "2.0.0" }], ok: 1, failed: 0 });
  await c.open("modules");
  await c.click("Update all");
  await c.click("Update 1");
  assert.strictEqual(c.d.activeElement, c.find("Back"));
});

t("a late update result does not replace an open dialog; it shows as a toast", async () => {
  const c = boot();
  c.R.check = () => checked("n");
  await c.open("modules");
  await c.click("Check for updates");
  await c.click("Update");
  c.env.event("_core", "update_result", { ok: 1, failed: 0, results: [{ id: "b", name: "Beta", state: "ok", to: "3.0.0" }] });
  await settle();
  assert.ok(c.has("Install"));
  assert.ok(c.d.body.textContent.includes("1 updated, 0 failed"));
});

t("hold: a second tap while a call is running is ignored", async () => {
  const c = boot();
  let release;
  c.R.mod_sort = () => new Promise(r => { release = r; });
  await c.open("modules");
  const b = c.find("Sort: Custom");
  b.click();
  b.click();
  await settle();
  assert.equal(c.sent("mod_sort").length, 1);
  release(Object.assign(defaults().state_get, { sort: "name" }));
  await settle();
  assert.ok(c.has("Sort: Name"));
});

t("an update can continue after Back without taking over the new view", async () => {
  const c = boot();
  let release;
  c.R.update = () => new Promise(r => { release = r; });
  await c.open("modules");
  await c.click("Update");
  await c.click("Install");
  assert.ok(c.text().includes("You can go back while this operation continues."));
  await c.click("Back");
  await c.click("More");
  assert.ok(c.has("Less"));
  release({ ok: "a", version: "2.0.0" });
  await settle();
  assert.ok(c.has("Less"));
  assert.ok(!c.text().includes("Updated Alpha"));
});

t("measured progress has accessible values and unmeasured progress drops its value", async () => {
  const c = boot();
  let release;
  c.R.update = () => new Promise(r => { release = r; });
  await c.open("modules");
  await c.click("Update");
  await c.click("Install");
  c.progress({ job: 1, id: "a", stage: "download", index: 2, total: 6, label: "Downloading", state: "running", measured: { done: 1, total: 4 } });
  const bar = c.box.querySelector('[role="progressbar"]');
  assert.equal(bar.getAttribute("aria-valuenow"), "25");
  assert.equal(bar.getAttribute("aria-valuemin"), "0");
  assert.equal(bar.getAttribute("aria-valuemax"), "100");
  assert.equal(bar.getAttribute("aria-label"), "Downloading");
  assert.equal(c.box.querySelector('[role="status"]').getAttribute("aria-live"), "polite");
  c.progress({ job: 1, id: "a", stage: "verify", index: 3, total: 6, label: "Verifying", state: "running", measured: null });
  assert.equal(bar.hasAttribute("aria-valuenow"), false);
  release({ ok: "a" });
  await settle();
});

t("batch plans require explicit eligibility rather than truthy assessment data", async () => {
  const c = boot({ batch_plan: { items: [{ id: "a", name: "Alpha", from: "1.0.0", to: "2.0.0", eligible: "false", reason: "Not eligible" }] } });
  await c.open("modules");
  await c.click("Update all");
  assert.equal(c.find("Update 0").getAttribute("aria-disabled"), "true");
  await c.click("Update 0");
  assert.equal(c.sent("batch_apply").length, 0);
});

t("a module update completion cannot replace the separate Decky Store tab", async () => {
  const files = FILES.slice(0, -1).concat("fy-catalog.js", FILES.slice(-1));
  const c = boot({
    catalog_sources: { sources: [], decky_sources: [{ id: "decky_stable", label: "Decky Store" }] },
    catalog_list: { rows: [], total: 0, origin: "downloaded", stale: false, source: { id: "decky_stable" } },
  }, "off", files);
  let release;
  c.R.update = () => new Promise(r => { release = r; });
  await c.open("modules");
  await c.click("Update");
  await c.click("Install");
  const K = c.FY._k(TOK);
  let navigation;
  const setNavigation = K.setPageNavigation;
  K.panelLayout = () => "compact";
  K.setPageNavigation = value => { navigation = value; return setNavigation(value); };
  const optionalStore = require("./optional-store-fixture.cjs");
  optionalStore.install(c.env);
  c.R.decky_runtime_status = optionalStore.status;
  await c.open("decky_store");
  const shown = c.text();
  assert.equal(navigation.title, "Decky Store");
  release({ ok: "a", version: "2.0.0" });
  await settle();
  assert.equal(c.text(), shown);
  assert.ok(!c.text().includes("Updated Alpha"));
});

t("ordinary update rejects empty or unrecognised completion replies", async () => {
  for (const reply of [null, {}, [], { ok: false }, { ok: {} }, { ok: 1 }, { current: "false" }, { staged: "yes" }, { staged: true }]) {
    const c = boot({ update: reply });
    await c.open("modules");
    await c.click("Update");
    await c.click("Install");
    assert.equal(c.sent("update").length, 1);
    assert.ok(c.text().includes("Failed: No answer from Framey"));
    assert.ok(!c.text().includes("Updated Alpha"));
    assert.ok(!c.w.sessionStorage.fyRes);
  }
});

t("ordinary update preserves explicit boolean and module-id successes", async () => {
  for (const marker of [{ ok: true }, { ok: "a" }]) {
    const c = boot({ update: Object.assign({ version: "2.0.0" }, marker) });
    await c.open("modules");
    await c.click("Update");
    await c.click("Install");
    assert.ok(c.text().includes("Updated Alpha to v2.0.0"));
    assert.ok(!c.text().includes("Failed:"));
  }
});

t("ordinary update preserves the already-current result", async () => {
  const c = boot({ update: { current: true } });
  await c.open("modules");
  await c.click("Update");
  await c.click("Install");
  assert.ok(c.text().includes("Already up to date"));
  assert.ok(!c.text().includes("Updated Alpha"));
});

t("ordinary update preserves a backend error rather than claiming success", async () => {
  const c = boot({ update: { error: "The package could not be verified", ok: true } });
  await c.open("modules");
  await c.click("Update");
  await c.click("Install");
  assert.ok(c.text().includes("Failed: The package could not be verified"));
  assert.ok(!c.text().includes("Updated Alpha"));
});

t("an update failure offers a review action with the module context", async () => {
  const c = boot({ update: { error: "Package verification failed" } });
  const reports = [];
  c.env.window.__S.K.report = context => { reports.push(context); return Promise.resolve({ closed: true }); };
  await c.open("modules");
  await c.click("Update");
  await c.click("Install");
  assert.ok(c.has("Back") && c.has("Report to Framey"));
  assert.equal(reports.length, 0);
  await c.click("Report to Framey");
  assert.equal(reports[0].plugin.name, "Alpha");
  assert.equal(reports[0].plugin.version, "1.0.0");
  assert.equal(reports[0].error, "Package verification failed");
  assert.equal(reports[0].code, "plugin_update_failed");
});

run();
