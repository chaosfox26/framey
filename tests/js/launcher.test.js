"use strict";
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { makeDom, TOK } = require("./harness");
const boot = (t, requireTrusted = false) => {
  const e = makeDom({ loadFiles: ["fy-api.js", "fy-pages.js"], before(w) {
    w.FY_RUNTIME = { panel_layout: "compact", trusted_input: requireTrusted ? "require" : "off" };
    w.matchMedia = () => ({ matches: false });
  } });
  t.after(() => e.window.close());
  e.FY = e.window.Framey; e.K = e.FY._k(TOK);
  e.panel = e.document.querySelector('[role="region"][aria-label="Framey"]');
  e.menu = () => e.panel.querySelector('[role="toolbar"][aria-label="Framey launcher"]');
  e.buttons = () => [...e.menu().querySelectorAll('[role="button"]')];
  e.tile = route => e.buttons().find(node => node.dataset.fyLaunch === route);
  e.button = label => e.buttons().find(node => node.getAttribute("aria-label") === label);
  return e;
};
const plugin = (e, id, render = () => {}) => e.window.__bindFramey(id, "fixture-token-" + id, { name: "Plugin " + id }).register({ render });
const flush = () => new Promise(resolve => setImmediate(resolve));

test("ordinary compact opening is a launcher rather than the full navigation panel", t => {
  const e = boot(t);
  e.FY.toggle();
  assert.equal(e.K.tab(), "#launcher");
  assert.ok(e.menu());
  assert.equal(e.panel.dataset.fyLauncher, "true");
  assert.equal(e.panel.style.height, "72px");
  assert.equal(e.K.openLauncher instanceof e.window.Function, true);
  assert.equal(e.FY.openLauncher, undefined);
});

test("a tile shows whole signs, also a flag, a family, and beside a second one that begins alike", t => {
  const e = boot(t);
  for (const id of ["a", "b", "c", "d"]) plugin(e, id);
  e.K.openLauncher();
  const names = { a: "🌙 Night", b: "🇯🇵 Map", c: "👩‍👩‍👧 Home", d: "🌙 Lamp" };
  e.answer(e.sent("state_get").at(-1), { order: ["a", "b", "c", "d"], hidden: [], names });
  const shown = {};
  for (let batch = 0; batch < 3; batch++) {
    e.buttons().filter(n => names[n.dataset.fyLaunch]).forEach(n => (shown[n.dataset.fyLaunch] = n.querySelector(".fy-launcher-mark").textContent));
    e.button("Next shortcuts")?.click();
  }
  assert.deepEqual(shown, { a: "🌙N", b: "🇯🇵", c: "👩‍👩‍👧", d: "🌙L" });
});

test("paged launcher grows with ordered plugin menus and preserves core destinations", t => {
  const e = boot(t);
  for (let i = 0; i < 9; i++) {
    const api = plugin(e, "p" + i);
    if (i === 0) api.pages.register({ id: "advanced", title: "Advanced fan options", render() {} });
  }
  e.K.openLauncher();
  e.answer(e.sent("state_get").at(-1), { order: ["p8", "p0"], hidden: ["p4"] });
  const routes = [];
  for (let batch = 0; batch < 7; batch++) {
    routes.push(...e.buttons().filter(node => node.dataset.fyLaunch).map(node => node.dataset.fyLaunch));
    const next = e.button("Next shortcuts");
    if (!next || next.getAttribute("aria-disabled") === "true") break;
    next.click();
  }
  assert.deepEqual(routes, ["p8", "p0", "p0:advanced", "p1", "p2", "p3", "p5", "p6", "p7", "#discover", "#decky-store", "#settings", "#modules"]);
});

test("a press is sent on at once, only once, and shows it is working", async t => {
  const e = boot(t); let renders = 0;
  plugin(e, "p", () => renders++);
  e.K.openLauncher();
  e.tile("p").click(); e.tile("p").click();
  assert.equal(e.sent("panel_launch").length, 1);
  assert.equal(e.menu().getAttribute("aria-busy"), "true");
  assert.equal(e.tile("p").dataset.busy, "true");
  assert.deepEqual(JSON.parse(JSON.stringify(e.sent("panel_launch")[0].arg)), { route: "p" });
  e.answer(e.sent("panel_launch")[0], { ok: true });
  await flush();
  assert.equal(e.K.tab(), "#launcher");
  assert.equal(renders, 0);
  assert.ok(e.tile("p"), "the tray stays until the window replaces it");
});

test("a launcher that opens again after a launch is not still marked busy", async t => {
  const e = boot(t);
  e.K.openLauncher();
  e.tile("#discover").click();
  e.answer(e.sent("panel_launch")[0], { ok: true });
  await flush();
  e.K.closePanel(); e.K.openLauncher();
  assert.equal(e.menu().hasAttribute("aria-busy"), false);
  e.tile("#discover").click();
  assert.equal(e.sent("panel_launch").length, 2);
});

test("Escape closes the strip of tiles, also while a page opens and after one did not open", async t => {
  const e = boot(t);
  plugin(e, "p");
  const escape = () => e.document.activeElement.dispatchEvent(new e.window.KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }));
  const closes = when => {
    assert.ok(e.panel.contains(e.document.activeElement), when + ": the focus is on the strip");
    escape();
    assert.equal(e.FY.panelOpen, false, when);
    assert.equal(e.K.tab(), "#launcher", when + ": no other page was opened");
  };
  e.K.openLauncher();
  closes("just opened");
  e.K.openLauncher(); e.tile("p").focus(); e.tile("p").click();
  closes("while a page opens");
  e.K.openLauncher(); e.tile("p").focus(); e.tile("p").click();
  e.answer(e.sent("panel_launch").at(-1), { error: "target unavailable" });
  await flush();
  assert.ok(e.button("Retry opening page"));
  closes("after a page did not open");
});

test("failed launch stays in the launcher with a bounded recovery action", async t => {
  const e = boot(t);
  e.K.openLauncher();
  e.tile("#discover").click();
  e.answer(e.sent("panel_launch")[0], { error: "fixture-sensitive-native-details" });
  await flush();
  assert.equal(e.K.tab(), "#launcher");
  assert.equal(e.menu().textContent.includes("fixture-sensitive"), false);
  assert.ok(e.button("Retry opening page"));
  e.button("Retry opening page").click();
  assert.equal(e.sent("panel_launch").length, 2);
});

test("an untrusted press opens nothing, and a late refusal does not disturb a closed launcher", async t => {
  const strict = boot(t, true);
  strict.K.openLauncher();
  strict.tile("#discover").click();
  assert.equal(strict.sent("panel_launch").length, 0);
  const e = boot(t);
  e.K.openLauncher(); e.tile("#discover").click();
  e.K.closePanel();
  e.answer(e.sent("panel_launch")[0], { error: "too late" });
  await flush();
  assert.equal(e.button("Retry opening page"), undefined);
  e.K.openLauncher();
  assert.ok(e.tile("#discover"));
});

test("tiles that share a first letter show two letters, so none look the same", t => {
  const e = boot(t);
  const names = { a: "Sleep Timer", b: "Storm", c: "Power", d: "Night Clock", e: "Night Lamp", f: "Made up 1", g: "Made up 2" };
  for (const [id, name] of Object.entries(names)) e.window.__bindFramey(id, "fixture-token-" + id, { name }).register({ render() {} });
  e.K.openLauncher();
  const marks = {};
  for (let batch = 0; batch < 5; batch++) {
    e.buttons().filter(node => names[node.dataset.fyLaunch]).forEach(node => { marks[node.dataset.fyLaunch] = node.querySelector(".fy-launcher-mark").textContent; });
    e.button("Next shortcuts").click();
  }
  assert.deepEqual(marks, { a: "Sl", b: "St", c: "P", d: "NC", e: "NL", f: "M1", g: "M2" });
});

test("the opening animation plays once, when the strip opens, and never again while it is used", t => {
  const e = boot(t);
  for (let i = 0; i < 9; i++) plugin(e, "p" + i);
  e.K.openLauncher();
  assert.equal(e.menu().dataset.phase, "opening");
  e.answer(e.sent("state_get").at(-1), { order: ["p8"], hidden: [] });
  assert.equal(e.menu().dataset.phase, "opening", "being drawn again does not cut it short");
  const sheet = [...e.document.querySelectorAll("style")].map(node => node.textContent).join("");
  assert.match(sheet, /\[data-phase="opening"\]\{animation:fy-tray-open/);
  assert.match(sheet, /@keyframes fy-tray-open/);
  const ended = new e.window.Event("animationend"); ended.animationName = "fy-tray-open";
  e.menu().dispatchEvent(ended);
  assert.equal(e.menu().dataset.phase, "ready");
  e.button("Next shortcuts").click();
  assert.equal(e.menu().dataset.phase, "ready");
  e.K.closePanel(); e.K.openLauncher();
  assert.equal(e.menu().dataset.phase, "opening");
});

test("submenu shortcuts identify their owning plugin", t => {
  const e = boot(t);
  plugin(e, "sound").pages.register({ id: "advanced", title: "Advanced", render() {} });
  e.K.openLauncher();
  assert.equal(e.tile("sound:advanced").getAttribute("aria-label"), "Plugin sound / Advanced");
});

test("six or fewer shortcuts are all on screen, with no arrows", t => {
  const e = boot(t); plugin(e, "fan");
  Object.defineProperty(e.window,"innerWidth",{value:462,configurable:true}); e.K.openLauncher();
  assert.deepEqual(e.buttons().map(n=>n.dataset.fyLaunch),["fan","#discover","#decky-store","#settings","#modules"]);
  assert.equal(e.button("Next shortcuts"),undefined);
  assert.equal(e.panel.style.left,"50%");
  assert.equal(e.panel.style.width,"348px");
});

test("with a Framey window, five plugins are one press away", t => {
  const e = boot(t);
  e.FY.pages.home = { render() {} };
  for (let i = 0; i < 5; i++) plugin(e, "p" + i);
  Object.defineProperty(e.window,"innerWidth",{value:462,configurable:true}); e.K.openLauncher();
  assert.deepEqual(e.buttons().map(n=>n.dataset.fyLaunch),["#home","p0","p1","p2","p3","p4"]);
});

test("a longer strip keeps its width, shows four shortcuts a page and reaches them all", t => {
  const e=boot(t); assert.equal(e.K.launcherWidth(),462);
  for(let i=0;i<10;i++) plugin(e,"p"+i);
  Object.defineProperty(e.window,"innerWidth",{value:462,configurable:true}); e.K.openLauncher();
  const seen=[], width=e.panel.style.width;
  for (let i=0;i<10;i++) {
    const shown=e.buttons().filter(n=>n.dataset.fyLaunch).map(n=>n.dataset.fyLaunch);
    assert.ok(shown.length<=4); assert.equal(e.panel.style.width,width);
    seen.push(...shown);
    if (e.button("Next shortcuts").getAttribute("aria-disabled")==="true") break;
    e.button("Next shortcuts").click();
  }
  assert.equal(seen.length,14);
});

test("returning from launch recovery restores the selected shortcut on a later batch", async t => {
  const e = boot(t);
  for (let i = 0; i < 8; i++) plugin(e, "p" + i);
  e.K.openLauncher();
  while (!e.tile("#settings")) e.button("Next shortcuts").click();
  e.tile("#settings").click();
  e.answer(e.sent("panel_launch")[0], { error: "target unavailable" });
  await flush();
  e.button("Back to shortcuts").focus();
  e.button("Back to shortcuts").dispatchEvent(new e.window.KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
  assert.equal(e.document.activeElement.dataset.fyLaunch, "#settings");
  e.document.activeElement.dispatchEvent(new e.window.KeyboardEvent("keydown", { key: "ArrowLeft", bubbles: true, cancelable: true }));
  assert.equal(e.document.activeElement.dataset.fyLaunch, "#decky-store");
});
