"use strict";
const { assert, mod, defaults, settle, boot, checked } = require("./modules-fixture.js");
const { t, run } = require("./runner");

t("prototype-colliding module IDs do not display inherited note text", async () => {
  const c = boot({ list: [mod("__proto__", "Prototype Module"), mod("constructor", "Constructor Module")] });
  c.w.Object.prototype[0] = "Inherited note text";
  await c.open("modules");
  assert.ok(c.text().includes("Prototype Module"));
  assert.ok(c.text().includes("Constructor Module"));
  assert.ok(!c.text().includes("Inherited note text"));
});

t("unavailable list shows the loader error, nothing else breaks", async () => {
  const c = boot({ list: { error: "loader busy" } });
  await c.open("modules");
  assert.ok(c.text().includes("loader busy"));
});

t("module names are plain text, never markup", async () => {
  const c = boot({ list: [mod("a", "<img src=x onerror=alert(1)>")] });
  await c.open("modules");
  assert.equal(c.box.querySelectorAll("img").length, 0);
  assert.ok(c.text().includes("<img src=x onerror=alert(1)>"));
});

t("no timer or listener is created by the page itself", async () => {
  const c = boot();
  const before = c.env.clock.pending();
  await c.open("modules");
  assert.equal(c.env.clock.pending(), before);
});

t("sort toggle: Custom to Name and back, and Move buttons exist only in custom order", async () => {
  const c = boot();
  await c.open("modules");
  assert.ok(c.has("Sort: Custom"));
  await c.click("More");
  assert.ok(c.has("Move up") && c.has("Move down"));
  c.R.mod_sort = a => Object.assign(defaults().state_get, { sort: a });
  await c.click("Sort: Custom");
  assert.deepEqual(c.last("mod_sort").arg, "name");
  assert.ok(c.has("Sort: Name"));
  assert.ok(!c.has("Move up") && !c.has("Move down"));
  await c.click("Sort: Name");
  assert.deepEqual(c.last("mod_sort").arg, "custom");
  assert.ok(c.has("Sort: Custom"));
});

t("Move up and Move down send a delta, re-order the cards and keep the card open", async () => {
  const c = boot();
  await c.open("modules");
  await c.click("More");
  assert.equal(c.find("Move up").getAttribute("aria-disabled"), "true");
  assert.equal(c.find("Move down").getAttribute("aria-disabled"), "false");
  c.R.mod_order = () => Object.assign(defaults().state_get, { order: ["b", "a"] });
  await c.click("Move down");
  assert.deepEqual(c.last("mod_order").arg, { id: "a", delta: 1 });
  const titles = [...c.box.querySelectorAll("div")].map(e => e.textContent).filter(s => /^(Alpha|Beta)  v1\.0\.0$/.test(s));
  assert.deepEqual(titles, ["Beta  v1.0.0", "Alpha  v1.0.0"]);
  assert.ok(c.has("Move up") && c.has("Less"));
  assert.equal(c.find("Move down").getAttribute("aria-disabled"), "true");
  assert.equal(c.find("Move up").getAttribute("aria-disabled"), "false");
  assert.equal(c.sent("list").length, 1);
});

t("controls are keyboard operable: Enter and Space press them, they are real focus targets", async () => {
  const c = boot();
  await c.open("modules");
  const b = c.find("More");
  assert.equal(b.getAttribute("tabindex"), "0");
  b.dispatchEvent(new c.w.KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
  await settle();
  assert.ok(c.has("Less"));
  c.find("Less").dispatchEvent(new c.w.KeyboardEvent("keydown", { key: " ", bubbles: true, cancelable: true }));
  await settle();
  assert.ok(c.has("More"));
});

t("hide and show keep the module (not disabled) and mark it Hidden", async () => {
  const c = boot();
  await c.open("modules");
  await c.click("More");
  assert.ok(!c.text().includes("Hidden"));
  c.R.mod_hide = a => Object.assign(defaults().state_get, { hidden: a.hidden ? [a.id] : [] });
  await c.click("Hide from the launcher");
  assert.deepEqual(c.last("mod_hide").arg, { id: "a", hidden: true });
  assert.ok(c.text().includes("Hidden from the launcher"));
  assert.ok(c.has("Show in the launcher") && !c.has("Hide from the launcher"));
  assert.equal(c.sent("disable").length, 0);
  assert.equal(c.find("Turned on").getAttribute("aria-checked"), "true");
  await c.click("Show in the launcher");
  assert.deepEqual(c.last("mod_hide").arg, { id: "a", hidden: false });
  assert.ok(!c.text().includes("Hidden:"));
});

t("Reload is available on every card and reloads only that module", async () => {
  const c = boot();
  c.R.reload_one = () => ({ ok: true });
  await c.open("modules");
  await c.click("More", 1);
  await c.click("Reload");
  assert.deepEqual(c.sent("reload_one").map(x => x.arg), ["b"]);
});

t("repair: confirm screen, keeps settings, shows the stage that failed", async () => {
  const c = boot();
  c.R.repair = () => ({ ok: "a" });
  await c.open("modules");
  await c.click("More");
  await c.click("Repair");
  assert.ok(c.text().includes("Your settings and data are kept."));
  assert.equal(c.sent("repair").length, 0);
  await c.click("Repair", 0);
  assert.deepEqual(c.last("repair").arg, { id: "a", reset: false, confirm: false });
  assert.ok(c.text().includes("Repaired Alpha"));
  await c.click("Back");
  await c.click("Repair");
  c.R.repair = () => ({ error: "hash mismatch", stage: "verify" });
  await c.click("Repair", 0);
  assert.ok(c.text().includes("Failed: hash mismatch"));
  assert.ok(c.text().includes("Failed at step: verify"));
});

t("repair and reset needs a second confirmation from the loader", async () => {
  const c = boot();
  c.R.repair = a => (a.confirm ? { ok: "a" } : { confirm: "Reset also deletes this module's saved settings and cannot be undone." });
  await c.open("modules");
  await c.click("More");
  await c.click("Repair");
  await c.click("Repair and reset settings");
  assert.deepEqual(c.last("repair").arg, { id: "a", reset: true, confirm: false });
  assert.ok(c.text().includes("cannot be undone"));
  await c.click("Reset and repair");
  assert.deepEqual(c.last("repair").arg, { id: "a", reset: true, confirm: true });
  assert.ok(c.text().includes("Repaired Alpha"));
});

t("Remove keeps data; Remove and delete data says what is deleted and purges", async () => {
  const c = boot();
  c.R.uninstall = () => ({ ok: true });
  await c.open("modules");
  await c.click("More");
  await c.click("Remove");
  assert.ok(c.text().includes("Its settings and data are kept."));
  assert.equal(c.sent("uninstall").length, 0);
  await c.click("Cancel");
  assert.equal(c.sent("uninstall").length, 0);
  await c.click("Remove");
  await c.click("Remove", 0);
  assert.deepEqual(c.last("uninstall").arg, { id: "a", purge: false });
  await c.click("More");
  await c.click("Remove and delete data");
  assert.ok(c.text().includes("This cannot be undone."));
  assert.equal(c.sent("uninstall").length, 1);
  await c.click("Delete everything");
  assert.deepEqual(c.last("uninstall").arg, { id: "a", purge: true });
  assert.equal(c.sent("uninstall").length, 2);
});

t("removing a linked module repeats the linked-module warning", async () => {
  const c = boot({ list: [mod("a", "Alpha", { linked: true })] });
  await c.open("modules");
  await c.click("More");
  await c.click("Remove");
  assert.ok(c.text().includes("This plugin is linked from another folder. Framey only stops using it."));
});

t("failed module: readable error, stage, and Disable / Reload / Recover / Remove", async () => {
  const fail = { what: "backend", msg: "ImportError: no module named x", at: 1760000000, stage: "startup" };
  const c = boot({ list: [mod("a", "Alpha", { fail }), mod("b", "Beta", { stuck: true })] });
  c.R.disable = () => ({ ok: true });
  c.R.reload_one = () => ({ ok: true });
  c.R.repair = () => ({ ok: "a" });
  await c.open("modules");
  const s = c.text();
  assert.ok(s.includes("Failed: backend (startup)"));
  assert.ok(s.includes("ImportError: no module named x"));
  assert.ok(s.includes("Failed: backend"));
  assert.ok(s.includes("The plugin is not responding."));
  ["Turn off", "Reload", "Repair", "Remove"].forEach(l => assert.ok(c.has(l), l));
  await c.click("Turn off");
  assert.equal(c.last("disable").arg, "a");
  await c.click("Reload");
  assert.equal(c.last("reload_one").arg, "a");
  await c.click("Repair");
  assert.ok(c.text().includes("Reinstalls the installed version"));
  await c.click("Repair", 0);
  assert.deepEqual(c.last("repair").arg, { id: "a", reset: false, confirm: false });
  await c.click("Back");
  await c.click("Remove");
  assert.ok(c.text().includes("Remove Alpha?"));
});

t("enable switch calls enable/disable and shows errors without breaking", async () => {
  const c = boot();
  c.R.disable = () => ({ ok: true });
  await c.open("modules");
  await c.click("Turned on");
  assert.equal(c.last("disable").arg, "a");
  c.R.disable = () => ({ error: "unknown plugin" });
  await c.click("Turned on");
  assert.ok(c.d.body.textContent.includes("unknown plugin"));
});

t("core switches ignore synthetic clicks only when trusted_input is require", async () => {
  const strict = boot({}, "require");
  strict.R.disable = () => ({ ok: true });
  await strict.open("modules");
  await strict.click("Turned on");
  assert.equal(strict.sent("disable").length, 0);
  const open = boot();
  open.R.disable = () => ({ ok: true });
  await open.open("modules");
  await open.click("Turned on");
  assert.equal(open.last("disable").arg, "a");
});

t("trusted_input require: synthetic clicks on Disable, Restore and Enabled do nothing", async () => {
  const c = boot({ list: [mod("a", "Alpha", { held: true, version: "1.0.0", fail: { what: "backend", msg: "x" } })] }, "require");
  c.R.disable = () => ({ ok: true });
  c.R.rollback = () => ({ ok: "a" });
  c.R.enable = () => ({ ok: true });
  await c.open("modules");
  await c.click("Turn off");
  await c.click("Restore previous version");
  await c.click("Turned on");
  assert.equal(c.sent("disable").length, 0);
  assert.equal(c.sent("rollback").length, 0);
  assert.equal(c.sent("enable").length, 0);
  assert.ok(c.has("Turn off") && c.has("Restore previous version"));
});

t("safe-mode banner appears only in safe mode and points at the file; there is no exit button", async () => {
  const c = boot();
  await c.open("modules");
  assert.ok(!c.text().includes("Safe mode is on"));
  const s = boot({ state_get: Object.assign(defaults().state_get, { safe: true }) });
  await s.open("modules");
  assert.ok(s.text().includes("Safe mode is on"));
  assert.ok(s.text().includes("No plugins are loaded and nothing runs in the background."));
  assert.ok(s.text().includes("~/.config/framey/safe"));
  assert.throws(() => s.find("Turn off safe mode"));
  assert.equal(s.sent("prefs_set").length, 0);
});

t("local store and link install still work", async () => {
  const c = boot({ store: [{ id: "s1", name: "Shelf", version: "0.1", installed: false, linked: false }] });
  c.R.add = () => ({ ok: "s1" });
  c.R.install = () => ({ ok: "web" });
  await c.open("modules");
  assert.ok(c.text().includes("Local store folder"));
  assert.ok(c.text().includes("Shelf  v0.1"));
  await c.click("Install", 0);
  assert.equal(c.last("add").arg, "s1");
  const input = c.box.querySelector("input");
  input.value = "https://example.com/m.zip";
  await c.click("Install", 1);
  assert.equal(c.sent("install").length, 0);
  await c.click("Install");
  assert.equal(c.last("install").arg, "https://example.com/m.zip");
  c.R.install = () => ({ error: "not a zip" });
  c.box.querySelector("input").value = "https://example.com/m.zip";
  await c.click("Install", 1);
  await c.click("Install");
  assert.ok(c.text().includes("Failed: not a zip"));
});

t("install from a link asks first, names the host, and Cancel has focus", async () => {
  const c = boot();
  c.R.install = () => ({ ok: "web" });
  await c.open("modules");
  c.box.querySelector("input").value = "https://example.com/m.zip";
  await c.click("Install");
  assert.equal(c.sent("install").length, 0);
  assert.ok(c.text().includes("example.com"));
  assert.ok(c.text().includes("The plugin and its backend run code with your user permissions."));
  assert.strictEqual(c.d.activeElement, c.find("Cancel"));
  await c.click("Cancel");
  assert.equal(c.sent("install").length, 0);
});

t("an old Modules draw cannot replace Settings on the same container", async () => {
  const c = boot();
  let release;
  c.R.list = () => new Promise(r => { release = r; });
  await c.open("modules");
  c.R.loader = {};
  await c.open("settings");
  const shown = c.text();
  release([mod("a", "Late module")]);
  await settle();
  assert.equal(c.text(), shown);
  assert.ok(!c.text().includes("Late module"));
});

t("module navigation leaves arrow keys to text editing controls", async () => {
  const c = boot();
  await c.open("modules");
  const input = c.box.querySelector("input");
  input.tabIndex = 0;
  input.focus();
  const key = new c.w.KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true, cancelable: true });
  input.dispatchEvent(key);
  assert.equal(key.defaultPrevented, false);
  assert.equal(c.d.activeElement, input);
});

t("removing a protected interface explains that privileged components remain", async () => {
  const c = boot({ list: [mod("a", "Alpha", { privileged: { helper: "/etc/example/update" } })] });
  await c.open("modules");
  await c.click("More");
  await c.click("Remove");
  assert.ok(c.text().includes("does not remove its system helper or put system settings back"));
  assert.equal(c.sent("uninstall").length, 0);
});

t("a settings repair reply cannot close a newer dialog after Cancel", async () => {
  const c = boot({ status: { settings_state: "corrupt" } });
  let release;
  c.R.settings_repair = () => new Promise(r => { release = r; });
  await c.open("modules");
  await c.click("Repair settings");
  await c.click("Repair");
  await c.click("Cancel");
  await c.click("More");
  await c.click("Remove");
  const shown = c.text();
  const draws = c.sent("list").length;
  release({ ok: true });
  await settle();
  assert.equal(c.text(), shown);
  assert.equal(c.sent("list").length, draws);
  assert.ok(!c.d.body.textContent.includes("Settings repaired"));
});

t("plugin code cannot replace, delete or add to the built-in Modules and Settings pages", async () => {
  const { w, FY, all, open, text } = boot();
  const pages = FY.pages;
  const modules = pages.modules;
  const settings = pages.settings;
  w.eval("(function(F){F.pages={};F.pages.modules={render(){}};F.pages.extra={render(){}};delete F.pages.settings;F.pages.settings=null;try{Object.defineProperty(F.pages,'modules',{value:{render(){}}})}catch(x){}})(window.Framey)");
  assert.strictEqual(FY.pages, pages);
  assert.strictEqual(FY.pages.modules, modules);
  assert.strictEqual(FY.pages.settings, settings);
  assert.ok(!("extra" in FY.pages));
  assert.ok(Object.isFrozen(FY.pages));
  await open("modules");
  assert.ok(all().length > 0, "the built-in Modules page still renders");
  assert.ok(text().length > 0);
});

const toasts = c => [...c.d.querySelectorAll('[role="status"],[role="alert"]')].filter(e => !c.box.contains(e)).map(e => e.textContent).join(" | ");

t("leaving while a quick action runs still reports its failure, and only its failure", async () => {
  for (const [reply, shown] of [[{ error: "disk is full" }, true], [{ ok: true }, false]]) {
    const c = boot();
    let release;
    c.R.reload_one = () => new Promise(r => { release = r; });
    await c.open("modules");
    await c.click("More");
    await c.click("Reload");
    await c.open("settings");
    release(reply);
    await settle();
    assert.equal(toasts(c).includes("disk is full"), shown);
    assert.ok(!c.has("Reload"));
  }
});

t("leaving while a link installs still reports its failure", async () => {
  const c = boot();
  let release;
  c.R.install = () => new Promise(r => { release = r; });
  await c.open("modules");
  c.box.querySelector("input").value = "https://example.org/p.zip";
  await c.click("Install");
  await c.click("Install");
  await c.click("Back");
  release({ error: "not a plugin" });
  await settle();
  assert.ok(toasts(c).includes("not a plugin"));
  assert.ok(!c.text().includes("not a plugin"));
});

t("a failed update is announced by the loader, so leaving does not announce it twice; a busy one still is", async () => {
  for (const [reply, shown] of [[{ error: "update broke" }, false], [{ error: "update broke", busy: true }, true]]) {
    const c = boot();
    let release;
    c.R.update = () => new Promise(r => { release = r; });
    await c.open("modules");
    await c.click("Update");
    await c.click("Install");
    await c.click("Back");
    release(reply);
    await settle();
    assert.equal(toasts(c).includes("update broke"), shown);
  }
});

run();
