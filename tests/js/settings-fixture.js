"use strict";
// Shared set-up for the settings*.test.js files: a panel with made-up replies.
const assert = require("assert");
const { makeDom } = require("./harness");

const FILES = ["fy-api.js", "fy-ui.js", "fy-pages.js", "fy-strings-en.js", "fy-modules.js", "fy-settings.js"];
const prefs = (over = {}) => Object.assign({ autocheck: false, notify_loader: false, notify_plugins: false, channel: "stable", lang: "", safe: false, dev: { enabled: false } }, over);
const stateOf = over => ({ order: [], sort: "custom", hidden: [], frozen: {}, prefs: prefs(over), safe: !!(over && over.safe) });
const defaults = () => ({
  loader: { commit: "1234567", kept: false },
  state_get: stateOf(),
  autocheck_status: { enabled: false, last: 0, next_ok: 0, fails: 0 },
  loader_check: () => checked(),
  panel_status: { mode: "compact", layout: "compact", placements: { compact: true, window: false }, available: true, active: false },
});
const settle = async () => { for (let i = 0; i < 10; i++) await new Promise(r => setImmediate(r)); };

const boot = (over = {}, trusted = "off", connected = false) => {
  const calls = [];
  const R = Object.assign(defaults(), over);
  const env = makeDom({
    before(w) {
      w.FY_RUNTIME = { version: "1.1.0", api: 1, platform: "linux-aarch64", lang: "en", trusted_input: trusted, panel_layout: "compact" };
      w.fyCall = s => {
        const c = JSON.parse(s);
        calls.push(c);
        if (!c.id) return;
        const f = c.method in R ? R[c.method] : { error: "unhandled " + c.method };
        Promise.resolve(typeof f === "function" ? f(c.arg, c) : f).then(v => w.Framey._reply(c.gen, c.id, v === undefined ? null : JSON.parse(JSON.stringify(v))));
      };
    },
    loadFiles: FILES,
  });
  const FY = env.window.Framey;
  let navigation = null;
  const setNavigation = env.window.__S.K.setPageNavigation;
  const clearNavigation = env.window.__S.K.clearPageNavigation;
  env.window.__S.K.setPageNavigation = value => { navigation = value; return setNavigation(value); };
  env.window.__S.K.clearPageNavigation = () => { navigation = null; return clearNavigation(); };
  const box = connected ? env.document.querySelector(".fy-panel [role=tabpanel]") : FY.el("");
  if (!connected) env.document.body.append(box);
  const sent = m => calls.filter(c => c.method === m);
  const last = m => sent(m).slice(-1)[0];
  const all = () => [...box.querySelectorAll('[role="button"],[role="switch"],[role="option"],[role="slider"]')];
  const scan = read => {
    if (!navigation) return [read()];
    const first = navigation.index;
    const values = [];
    for (let index = 0, count = navigation.count; index < count; index++) {
      navigation.onPage(index);
      values.push(read());
    }
    navigation.onPage(first);
    return values;
  };
  const localFind = (label, n = 0) => {
    let hit = all().filter(e => e.getAttribute("aria-label") === label)[n];
    if (hit || !navigation) return hit;
    const first = navigation.index;
    for (let index = 0, count = navigation.count; index < count; index++) {
      navigation.onPage(index);
      hit = all().filter(e => e.getAttribute("aria-label") === label)[n];
      if (hit) return hit;
    }
    navigation.onPage(first);
  };
  const go = category => {
    if (navigation && navigation.title === category) return;
    for (let depth = 0; navigation && navigation.onBack && navigation.title !== category && depth < 3; depth++) navigation.onBack();
    if (navigation && navigation.title === category) return;
    if (category === "Panel status") { go("Support"); const item = localFind("Panel status"); if (item) item.click(); return; }
    const item = localFind(category);
    if (item) item.click();
  };
  const categories = {
    "Check for updates": "Updates", Update: "Updates", "Release notes": "Updates", History: "Updates", "Keep this version": "Updates", "Go back a version": "Updates",
    "Panel status": "Support",
    "Check automatically": "Preferences", "Tell me about Framey updates": "Preferences", "Tell me about plugin updates": "Preferences",
    "Counts as recent": "Upkeep checks", "Check if plugins are still maintained": "Upkeep checks", "Plugins running at once": "Memory",
    "Developer tools": "Developer", Diagnostics: "Developer", "Reload plugins": "Support", "Report to Framey": "Support",
  };
  const find = (label, n = 0) => {
    let hit = localFind(label, n);
    if (!hit && navigation && categories[label]) { go(categories[label]); hit = localFind(label, n); }
    if (!hit) throw new Error("no control '" + label + "' in: " + all().map(e => e.getAttribute("aria-label")).join(" | "));
    return hit;
  };
  const has = label => {
    try { return !!find(label); } catch { return false; }
  };
  const click = async (label, n = 0) => { find(label, n).click(); await settle(); };
  const open = async (category = "Updates") => {
    if (connected) FY.open("#settings");
    else FY.pages.settings.render(box, {});
    await settle();
    if (category) go(category);
    await settle();
  };
  const progress = ev => env.event("_core", "progress", ev);
  return { env, FY, w: env.window, d: env.document, box, calls, R, sent, last, find, has, click, open, all, text: () => scan(() => box.textContent).join(" "), visibleText: () => box.textContent, scan, go, progress };
};

const cand = (over = {}) => Object.assign({ tag: "v1.2.0", commit: "abcdef0123456789abcdef0123456789abcdef01", prerelease: false, published: "2026-10-01T12:00:00Z", label: "", channel: "stable" }, over);
const checked = (over = {}) => {
  const candidate = cand(over.candidate);
  return {
    loader: Object.assign({ state: "update", latest: candidate.tag, installed: "1234567", candidate, downgrade: false, notes: "Fixes and polish." }, over.loader),
    candidate,
    installed: { version: "1.1.0", commit: "1234567", tag: "" },
  };
};

const panelSection = c => { c.go("Panel status"); return c.box.querySelector('[role="group"][aria-label="Panel diagnostics"]'); };
const panelEvent = (c, status) => c.env.event("_core", "panel_mode", status);
const modernPanel = (mode, over = {}) => Object.assign({ mode, layout: mode, placements: { compact: true, window: true }, available: true, active: false }, over);
const captureReports = c => {
  const reports = [];
  c.w.__S.K.report = context => {
    reports.push(JSON.parse(JSON.stringify(context)));
    return Promise.resolve({ closed: true });
  };
  return reports;
};

module.exports = { assert, makeDom, FILES, prefs, stateOf, defaults, settle, boot, cand, checked, panelSection, panelEvent, modernPanel, captureReports };
