"use strict";
// Shared set-up for the fixes*.test.js files: a panel with made-up replies.
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const { makeDom, ROOT, TOK, registerAs } = require("./harness");
const { findShortcut, shortcutLabels, pagedControl, pagedText } = require("./panel-navigation-helpers");

const FILES = ["fy-api.js", "fy-ui.js", "fy-pages.js", "fy-strings-en.js", "fy-modules.js", "fy-settings.js"];
const CATALOG_FILES = FILES.flatMap(file => file === "fy-settings.js" ? ["fy-catalog.js", file] : [file]);
const RM = "document.querySelectorAll('[data-fy]').forEach(e=>e.remove());";
const WIPE = RM + "delete window.Framey";
const flush = () => new Promise(r => setImmediate(r));
const settle = async () => { for (let i = 0; i < 8; i++) await flush(); };
const read = f => fs.readFileSync(path.join(ROOT, f), "utf8");

const boot = (options = {}) => {
  const answers = Object.assign({
    state_get: { order: [], hidden: [], sort: "custom", frozen: {}, prefs: {}, safe: false },
    list: [{ id: "alpha", name: "Alpha", version: "1.0.0", commit: "abc1234", enabled: true, nosource: "", pending: false, compat: { badge: "ok", msg: "" }, fail: null, stuck: false, linked: false }],
    store: [],
    fetch: { status: 200, text: "" },
    resource: { url: "http://127.0.0.1:1/m/x" },
  }, options.answers);
  const env = makeDom({ loadFiles: options.files || FILES, before: options.before });
  env.onCall(s => {
    const c = JSON.parse(s);
    env.calls.push(c);
    if (!c.id) return;
    const f = c.method in answers ? answers[c.method] : { error: "unhandled " + c.method };
    Promise.resolve(typeof f === "function" ? f(c.arg, c) : f).then(v => env.window.Framey && env.window.Framey._reply(c.gen, c.id, v === undefined ? null : JSON.parse(JSON.stringify(v))));
  });
  env.answers = answers;
  env.FY = env.window.Framey;
  env.K = () => env.window.Framey._k(TOK);
  env.panel = () => [...env.document.body.children].find(c => c.classList.contains("fy-panel"));
  env.content = () => env.panel().querySelector('[role="tabpanel"]');
  env.rail = () => env.panel().children[1];
  env.tabs = () => [...env.rail().children];
  env.tab = name => env.tabs().find(t => t.textContent === name) || findShortcut(env.panel(), { Modules: "Plugin tools" }[name] || name);
  env.goto = name => {
    env.tab("Plugins").click();
    env.tab(name).click();
  };
  env.key = (el, k, extra) => {
    const ev = new env.window.KeyboardEvent("keydown", Object.assign({ key: k, bubbles: true, cancelable: true }, extra));
    el.dispatchEvent(ev);
    return ev;
  };
  env.control = label => pagedControl(env.panel(), label);
  return env;
};

const eventPayload = (over = {}) => Object.assign({
  method: "batch_apply", id: null, ok: 1, failed: 2,
  results: [
    { id: "alpha", name: "Alpha", state: "ok", from: "1.0.0", to: "1.1.0" },
    { id: "beta", name: "Beta", state: "failed", error: "download failed" },
    { id: "gamma", name: "Gamma", state: "failed", error: "start failed" },
    { id: "delta", name: "Delta", state: "skipped", reason: "frozen" },
  ],
}, over);

module.exports = { assert, fs, path, makeDom, ROOT, TOK, registerAs, findShortcut, shortcutLabels, pagedControl, pagedText, FILES, CATALOG_FILES, RM, WIPE, flush, settle, read, boot, eventPayload };
