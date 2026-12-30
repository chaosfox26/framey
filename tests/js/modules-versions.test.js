"use strict";
const { assert, mod, defaults, settle, boot, checked, plan, versions } = require("./modules-fixture.js");
const { t, run } = require("./runner");

t("renders cards in the saved order with name, version, commit and compatibility", async () => {
  const c = boot();
  c.R.state_get = Object.assign(defaults().state_get, { order: ["b", "a"] });
  await c.open("modules");
  const titles = [...c.box.querySelectorAll("div")].map(e => e.textContent).filter(s => /^(Alpha|Beta)  v1\.0\.0$/.test(s));
  assert.deepEqual(titles, ["Beta  v1.0.0", "Alpha  v1.0.0"]);
  assert.ok(c.text().includes("Should work"));
  assert.ok(c.text().includes("Build "));
  assert.deepEqual(c.calls.map(x => x.method).sort(), ["list", "maint_get", "maint_prefs", "state_get", "status", "store"]);
});

t("freeze shows the version it froze at; Unfreeze removes it", async () => {
  const frozen = () => Object.assign(defaults().state_get, { frozen: { a: { at: 5, version: "1.0.0" } } });
  const c = boot({ state_get: frozen() });
  await c.open("modules");
  assert.ok(c.text().includes("Staying on v1.0.0"));
  await c.click("More");
  assert.ok(c.has("Allow updates again"));
  c.R.mod_freeze = () => defaults().state_get;
  await c.click("Allow updates again");
  assert.deepEqual(c.last("mod_freeze").arg, { id: "a", frozen: false });
  assert.ok(!c.text().includes("Staying on"));
  c.R.mod_freeze = () => frozen();
  await c.click("Stay on this version");
  assert.deepEqual(c.last("mod_freeze").arg, { id: "a", frozen: true });
  assert.ok(c.text().includes("Staying on v1.0.0"));
});

t("single update: the first tap only asks, with versions and notes; nothing is installed", async () => {
  const c = boot();
  c.R.check = () => checked("Fixes the fan curve");
  c.R.update = () => ({ ok: true, version: "2.0.0" });
  await c.open("modules");
  await c.click("Check for updates");
  await c.click("Update");
  assert.equal(c.sent("update").length, 0);
  assert.ok(c.text().includes("Alpha: v1.0.0 to v2.0.0"));
  assert.ok(c.text().includes("Release notes:\nFixes the fan curve"));
  assert.ok(c.has("Install") && c.has("Cancel"));
  ["Install", "Cancel"].forEach(l => assert.ok(c.find(l).classList.contains("fy-c") && c.find(l).className.includes("fy-b")));
  assert.equal(c.sent("check").length, 1);
});

t("Update all previews names with installed and target versions, then applies only the eligible ones", async () => {
  const c = boot();
  c.R.batch_plan = plan;
  await c.open("modules");
  await c.click("Update all");
  assert.equal(c.sent("batch_plan").length, 1);
  const s = c.text();
  assert.ok(s.includes("2 plugins will be updated"));
  assert.ok(s.includes("Alpha: v1.0.0 to v1.1.0"));
  assert.ok(s.includes("Beta: v0.9.0 to abc1234"));
  assert.ok(s.includes("Gamma: not included. frozen"));
  assert.equal(c.sent("batch_apply").length, 0);
  assert.ok(c.has("Update 2"));
  let release;
  c.R.batch_apply = () => new Promise(r => { release = r; });
  await c.click("Update 2");
  assert.deepEqual(c.last("batch_apply").arg, { ids: ["a", "b"] });
  assert.ok(c.text().includes("Updating plugins"));
  release({ results: [], ok: 0, failed: 0 });
  await settle();
});

t("version list shows installed, older and blocked entries; notes show 'No release notes' when empty", async () => {
  const c = boot();
  c.R.ver_list = versions;
  c.R.notes = () => ({ notes: "", url: "" });
  await c.open("modules");
  await c.click("More");
  await c.click("Versions");
  assert.deepEqual(c.last("ver_list").arg, { id: "a", page: 1 });
  assert.ok(c.text().includes("Versions of Alpha"));
  assert.ok(c.has("1.0.0  installed"));
  assert.ok(c.has("2.1.0-rc.1  Early test version"));
  assert.ok(c.text().includes("2026-09-01"));
  assert.ok(c.text().includes("Older version"));
  await c.click("2.0.0");
  await c.click("Release notes");
  assert.deepEqual(c.last("notes").arg, { id: "a", tag: "v2.0.0" });
  assert.ok(c.text().includes("No release notes"));
  await c.click("Back");
  assert.ok(c.has("Install this version"));
  await c.click("Back");
  assert.ok(c.has("2.0.0"));
});

t("a blocked version explains why and its install button is disabled", async () => {
  const c = boot();
  c.R.ver_list = versions;
  await c.open("modules");
  await c.click("More");
  await c.click("Versions");
  await c.click("2.1.0-rc.1  Early test version");
  assert.ok(c.text().includes("This is a test version. To install it, turn on Plugin test versions in Settings > Updates."));
  assert.equal(c.find("Install this version").getAttribute("aria-disabled"), "true");
  await c.click("Install this version");
  assert.equal(c.sent("ver_install").length, 0);
});

t("a downgrade explains the migration limits and needs an explicit confirm", async () => {
  const c = boot();
  c.R.ver_list = versions;
  c.R.ver_install = a => ({ ok: "a", version: "0.9.0" });
  await c.open("modules");
  await c.click("More");
  await c.click("Versions");
  await c.click("0.9.0");
  assert.ok(c.text().includes("Changes that newer versions made to your data are not undone"));
  await c.click("Go back to this version");
  assert.equal(c.sent("ver_install").length, 0);
  assert.ok(c.text().includes("changes that newer versions made to it are not undone"));
  assert.ok(c.text().includes("The current copy is kept until you remove the saved version."));
  await c.click("Cancel");
  assert.equal(c.sent("ver_install").length, 0);
  assert.ok(c.has("Go back to this version"));
  await c.click("Go back to this version");
  await c.click("Go back to this version");
  assert.deepEqual(c.last("ver_install").arg, { id: "a", tag: "v0.9.0", confirm: true });
  assert.ok(c.text().includes("Installed 0.9.0"));
});

t("a confirm reply from the loader is shown and answered with confirm:true", async () => {
  const c = boot();
  c.R.ver_list = () => ({ versions: [versions().versions[0]], more: false });
  c.R.ver_install = a => (a.confirm ? { ok: "a", version: "2.0.0" } : { confirm: "Please confirm this unusual change." });
  await c.open("modules");
  await c.click("More");
  await c.click("Versions");
  await c.click("2.0.0");
  await c.click("Install this version");
  assert.ok(c.text().includes("Please confirm this unusual change."));
  await c.click("Go back to this version");
  assert.deepEqual(c.sent("ver_install").map(x => x.arg.confirm), [false, true]);
});

t("installing a version of a frozen module asks to unfreeze first", async () => {
  const c = boot({ state_get: Object.assign(defaults().state_get, { frozen: { a: { at: 5, version: "1.0.0" } } }) });
  c.R.ver_list = versions;
  c.R.mod_freeze = () => defaults().state_get;
  c.R.ver_install = () => ({ ok: "a", version: "2.0.0" });
  await c.open("modules");
  await c.click("More");
  await c.click("Versions");
  await c.click("2.0.0");
  await c.click("Install this version");
  assert.equal(c.sent("ver_install").length, 0);
  assert.ok(c.text().includes("You asked Alpha to stay on v1.0.0"));
  await c.click("Allow updates and continue");
  assert.equal(c.sent("ver_install").length, 1);
});

t("version history pages: Show more versions asks for page 2 and appends", async () => {
  const c = boot();
  let n = 0;
  c.R.ver_list = a => (a.page === 1 ? { versions: [versions().versions[0]], more: true } : { versions: [versions().versions[2]], more: false, note: "History is limited." });
  await c.open("modules");
  await c.click("More");
  await c.click("Versions");
  assert.ok(c.has("Show more versions"));
  await c.click("Show more versions");
  assert.deepEqual(c.sent("ver_list").map(x => x.arg.page), [1, 2]);
  assert.ok(c.has("2.0.0") && c.has("0.9.0"));
  assert.ok(!c.has("Show more versions"));
  assert.ok(c.text().includes("History is limited."));
});

t("version list error is readable", async () => {
  const c = boot();
  c.R.ver_list = () => ({ error: "GitHub rate limit reached" });
  await c.open("modules");
  await c.click("More");
  await c.click("Versions");
  assert.ok(c.text().includes("GitHub rate limit reached"));
  assert.ok(c.has("Back"));
});

t("partial update box keeps Retry, Check again and Restore previous version", async () => {
  const c = boot({ list: [mod("a", "Alpha", { pending: true })] });
  c.R.finish = () => ({ pending: true });
  c.R.retry = () => ({ ok: true });
  c.R.rollback = () => ({ ok: true });
  await c.open("modules");
  assert.ok(c.text().includes("Update not finished"));
  assert.ok(!c.has("Update"));
  await c.click("Check again");
  assert.equal(c.last("finish").arg, "a");
  assert.ok(c.text().includes("Still incomplete"));
  await c.click("Back");
  await c.click("Retry protected step");
  assert.ok(c.text().includes("Update complete"));
  await c.click("Back");
  await c.click("Restore previous version");
  assert.ok(c.text().includes("Restored previous version of Alpha"));
});

t("held previous version: Restore asks first, then calls rollback once", async () => {
  const c = boot({ list: [mod("a", "Alpha", { held: true, version: "1.0.0" })] });
  c.R.rollback = () => ({ ok: "a" });
  await c.open("modules");
  assert.ok(c.text().includes("Older version installed") && c.text().includes("Alpha was set back to v1.0.0"));
  assert.ok(!c.text().includes("Update not finished") && !c.has("Retry protected step") && !c.has("Check again"));
  await c.click("Restore previous version");
  assert.equal(c.sent("rollback").length, 0);
  assert.ok(c.text().includes("Restore the previous version of Alpha?"));
  await c.click("Cancel");
  assert.equal(c.sent("rollback").length, 0);
  await c.click("Restore previous version");
  await c.click("Restore");
  assert.equal(c.sent("rollback").length, 1);
  assert.equal(c.sent("finish").length, 0);
  assert.equal(c.last("rollback").arg, "a");
  assert.ok(c.text().includes("Restored previous version of Alpha"));
});

t("held previous version: Keep this version calls finish once and never rollback", async () => {
  const c = boot({ list: [mod("a", "Alpha", { held: true })] });
  c.R.finish = () => ({ ok: "a" });
  await c.open("modules");
  await c.click("Keep this version");
  assert.equal(c.sent("finish").length, 1);
  assert.equal(c.last("finish").arg, "a");
  assert.equal(c.sent("rollback").length, 0);
  assert.ok(c.text().includes("Keeping this version of Alpha"));
});

t("held previous version: an error reply is shown and a plain card has no box", async () => {
  const c = boot({ list: [mod("a", "Alpha", { held: true }), mod("b", "Beta")] });
  c.R.rollback = () => ({ error: "roll back failed: busy" });
  await c.open("modules");
  assert.equal(c.all().filter(e => e.getAttribute("aria-label") === "Restore previous version").length, 1);
  await c.click("Restore previous version");
  await c.click("Restore");
  assert.ok(c.text().includes("roll back failed: busy"));
  assert.ok(!c.text().includes("Restored previous version"));
});

t("held previous version: hostile names and ids stay text", async () => {
  const bad = '<img src=x onerror="window.pwn=1"><b>x</b>';
  const c = boot({ list: [mod("a", bad, { held: true })] });
  c.R.rollback = () => ({ ok: "a" });
  await c.open("modules");
  assert.equal(c.box.querySelectorAll("img,b").length, 0);
  assert.ok(c.text().includes(bad));
  await c.click("Restore previous version");
  assert.equal(c.box.querySelectorAll("img,b").length, 0);
  assert.ok(c.text().includes(bad));
  await c.click("Restore");
  assert.equal(c.box.querySelectorAll("img,b").length, 0);
  assert.equal(c.w.pwn, undefined);
});

t("held previous version: a protected row keeps the partial box and no held box", async () => {
  const c = boot({ list: [mod("a", "Alpha", { pending: true, held: true })] });
  await c.open("modules");
  assert.ok(c.text().includes("Update not finished"));
  assert.ok(!c.text().includes("Older version installed") && !c.has("Keep this version"));
  assert.equal(c.all().filter(e => e.getAttribute("aria-label") === "Restore previous version").length, 1);
});

t("Back leaves a pending version lookup and its late reply cannot reopen the list", async () => {
  const c = boot();
  let release;
  c.R.ver_list = () => new Promise(r => { release = r; });
  await c.open("modules");
  await c.click("More");
  await c.click("Versions");
  assert.ok(c.has("Back"));
  assert.equal(c.box.style.opacity, "0.5");
  await c.click("Back");
  assert.ok(c.has("More"));
  assert.equal(c.box.style.opacity, "1");
  release(versions());
  await settle();
  assert.ok(c.has("More"));
  assert.ok(!c.has("2.0.0"));
});

t("Back leaves pending release notes and ignores their late reply", async () => {
  const c = boot({ ver_list: versions });
  let release;
  c.R.notes = () => new Promise(r => { release = r; });
  await c.open("modules");
  await c.click("More");
  await c.click("Versions");
  await c.click("2.0.0");
  await c.click("Release notes");
  await c.click("Back");
  assert.ok(c.has("Install this version"));
  release({ notes: "late notes that belong to the closed view" });
  await settle();
  assert.ok(c.has("Install this version"));
  assert.ok(!c.text().includes("late notes that belong to the closed view"));
});

t("an empty version-install reply never claims installation succeeded", async () => {
  const c = boot({ ver_list: versions, ver_install: {} });
  await c.open("modules");
  await c.click("More");
  await c.click("Versions");
  await c.click("2.0.0");
  await c.click("Install this version");
  assert.ok(c.text().includes("Failed: No answer from Framey"));
  assert.ok(!c.text().includes("Installed 2.0.0"));
});

t("a compatibility assessment alone cannot enable a version installation", async () => {
  for (const flag of [undefined, "true", "false", 1]) {
    const entry = Object.assign({}, versions().versions[0], { compat: { badge: "ok", msg: "Meets declared requirements" }, eligible: flag });
    const c = boot({ ver_list: { versions: [entry], more: false } });
    await c.open("modules");
    await c.click("More");
    await c.click("Versions");
    await c.click("2.0.0");
    assert.equal(c.find("Install this version").getAttribute("aria-disabled"), "true");
    await c.click("Install this version");
    assert.equal(c.sent("ver_install").length, 0);
    assert.ok(c.text().includes("Unavailable"));
  }
});

t("a detached version button cannot start another installation after completion", async () => {
  const c = boot({ ver_list: versions, ver_install: { ok: "a", version: "2.0.0" } });
  await c.open("modules");
  await c.click("More");
  await c.click("Versions");
  await c.click("2.0.0");
  const original = c.find("Install this version");
  original.click();
  await settle();
  original.click();
  await settle();
  assert.equal(c.sent("ver_install").length, 1);
});

run();
