"use strict";
// Shared set-up for the modules*.test.js files: a panel with made-up replies.
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const { makeDom, ROOT, TOK, PAGE_PARTS, SETTINGS_PARTS } = require("./harness");
const PAGE_FILES = [...PAGE_PARTS, "fy-modules.js", ...SETTINGS_PARTS, "fy-settings.js"];

const FILES = ["fy-api.js", "fy-ui.js", "fy-pages.js", "fy-strings-en.js", "fy-modules.js", "fy-settings.js"];
const mod = (id, name, extra) => Object.assign({ id, name, version: "1.0.0", commit: id + "abc123".slice(0, 6), enabled: true, nosource: "", pending: false, compat: { badge: "ok", msg: "" }, fail: null, stuck: false, linked: false }, extra);
const defaults = () => ({
  list: [mod("a", "Alpha"), mod("b", "Beta")],
  store: [],
  state_get: { order: ["a", "b"], sort: "custom", hidden: [], frozen: {}, prefs: { channel: "stable" }, safe: false },
});
const settle = async () => { for (let i = 0; i < 10; i++) await new Promise(r => setImmediate(r)); };

const boot = (over = {}, trusted = "off", files = FILES) => {
  const calls = [];
  const R = Object.assign(defaults(), over);
  const env = makeDom({
    before(w) {
      w.FY_RUNTIME = { version: "1.1.0", api: 1, platform: "linux-aarch64", lang: "en", trusted_input: trusted };
      w.fyCall = s => {
        const c = JSON.parse(s);
        calls.push(c);
        if (!c.id) return;
        const f = c.method in R ? R[c.method] : { error: "unhandled " + c.method };
        Promise.resolve(typeof f === "function" ? f(c.arg, c) : f).then(v => w.Framey._reply(c.gen, c.id, v === undefined ? null : JSON.parse(JSON.stringify(v))));
      };
    },
    loadFiles: files,
  });
  const FY = env.window.Framey;
  const box = FY.el("");
  env.document.body.append(box);
  const sent = m => calls.filter(c => c.method === m);
  const last = m => sent(m).slice(-1)[0];
  const open = async which => {
    FY.pages[which].render(box, {});
    await settle();
  };
  const all = () => [...box.querySelectorAll('[role="button"],[role="switch"],[role="option"]')];
  const find = (label, n = 0) => {
    const hit = all().filter(e => e.getAttribute("aria-label") === label);
    if (!hit[n]) throw new Error("no control '" + label + "' in: " + all().map(e => e.getAttribute("aria-label")).join(" | "));
    return hit[n];
  };
  const has = label => all().some(e => e.getAttribute("aria-label") === label);
  const click = async (label, n = 0) => {
    find(label, n).click();
    await settle();
  };
  const text = () => box.textContent;
  const progress = ev => env.event("_core", "progress", ev);
  return { env, FY, w: env.window, d: env.document, box, calls, R, sent, last, open, find, has, click, text, all, progress };
};

const checked = notes => ({ checked: { a: { state: "update", latest: "v2.0.0", notes }, b: { state: "current" } } });
const plan = () => ({
  items: [
    { id: "a", name: "Alpha", from: "1.0.0", to: "1.1.0", eligible: true, reason: "" },
    { id: "b", name: "Beta", from: "0.9.0", to: "abc1234", eligible: true, reason: "" },
    { id: "c", name: "Gamma", from: "1.0.0", to: "", eligible: false, reason: "frozen" },
  ],
});
const versions = () => ({
  versions: [
    { tag: "v2.0.0", version: "2.0.0", commit: "c2", prerelease: false, published: "2026-09-01T10:00:00Z", current: false, compat: { badge: "unknown", msg: "Checked before install" }, downgrade: false, eligible: true, reason: "", label: "" },
    { tag: "v1.0.0", version: "1.0.0", commit: "c1", prerelease: false, published: "2026-08-01T10:00:00Z", current: true, compat: { badge: "ok", msg: "" }, downgrade: false, eligible: false, reason: "Installed: use Repair to reinstall it", label: "" },
    { tag: "v0.9.0", version: "0.9.0", commit: "c0", prerelease: false, published: "2026-07-01T10:00:00Z", current: false, compat: { badge: "unknown", msg: "Checked before install" }, downgrade: true, eligible: true, reason: "", label: "" },
    { tag: "v2.1.0-rc.1", version: "2.1.0-rc.1", commit: "cr", prerelease: true, published: "", current: false, compat: { badge: "unknown", msg: "" }, downgrade: false, eligible: false, reason: "This is a test version. To install it, turn on Plugin test versions in Settings > Updates.", label: "Early test version" },
  ],
  more: false,
});

module.exports = { assert, fs, path, makeDom, ROOT, TOK, PAGE_PARTS, SETTINGS_PARTS, PAGE_FILES, FILES, mod, defaults, settle, boot, checked, plan, versions };
