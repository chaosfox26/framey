"use strict";
// The picker with a made-up folder tree and a counted set of timers and listeners.
const { makeDom, registerAs, TOK } = require("./harness");

const node = (dirs, files, links) => ({ dirs: dirs || {}, files: files || [], links: links || [] });
const newTree = () => ({
  data: node({ Downloads: node({ old: node() }, ["a.png", "b.txt", "c.PNG"], ["lnk"]), Empty: node(), "<b>x</b>": node() }, ["readme.md"]),
  media: node({ usb: node({}, ["x.mp3"]) }),
});

const boot = (opts = {}) => {
  const spy = { timers: 0, listeners: 0 };
  const sim = { calls: null, tree: newTree(), errors: {}, delay: {}, raw: {}, extra: {} };
  const answer = a => {
    if (a.path in sim.raw) return sim.raw[a.path];
    if (a.path in sim.errors) return { error: sim.errors[a.path], code: "denied" };
    if (a.root === undefined) return { root: "", path: "", parent: null, entries: [], truncated: false, roots: Object.keys(sim.tree).map(id => ({ id, label: id })) };
    const name = a.root;
    const top = sim.tree[name];
    if (!top) return { error: "That location is not available", code: "bad_root" };
    const parts = a.path ? a.path.split("/") : [];
    let cur = top;
    for (const p of parts) {
      cur = cur.dirs[p];
      if (!cur) return { error: "That folder does not exist", code: "not_found" };
    }
    let entries = [
      ...Object.keys(cur.dirs).sort().map(n => ({ name: n, type: "dir", size: null, mtime: 1 })),
      ...cur.files.slice().sort().map(n => ({ name: n, type: "file", size: 5, mtime: 1 })),
      ...cur.links.map(n => ({ name: n, type: "link", size: null, mtime: 1 })),
    ];
    if (a.dirs_only) entries = entries.filter(e => e.type === "dir");
    if (a.exts) entries = entries.filter(e => e.type !== "file" || a.exts.includes(e.name.split(".").pop().toLowerCase()));
    const out = { root: name, path: a.path, parent: parts.length ? parts.slice(0, -1).join("/") : null, entries, truncated: !!sim.extra.truncated };
    if (!a.path) out.roots = Object.keys(sim.tree).map(id => ({ id, label: id }));
    return out;
  };
  const env = makeDom({
    loadFiles: ["fy-api.js", "fy-strings-en.js"],
    before(w) {
      ["setTimeout", "setInterval", "requestAnimationFrame"].forEach(k => {
        const f = w[k];
        w[k] = (...a) => { spy.timers++; return f.apply(w, a); };
      });
      const log = w.fyCall;
      w.fyCall = s => {
        log(s);
        const m = JSON.parse(s);
        if (m.method !== "files_list") return;
        Promise.resolve(sim.delay[m.arg.path]).then(() => {
          const r = answer(m.arg);
          w.Framey._reply(m.gen, m.id, r === undefined ? undefined : JSON.parse(JSON.stringify(r)));
        });
      };
    },
  });
  sim.calls = env.calls;
  const w = env.window, d = env.document, FY = w.Framey, load = env.load;
  Object.defineProperty(d.documentElement, "clientHeight", { get: () => w.innerHeight });
  [d, w].forEach(t => {
    const f = t.addEventListener.bind(t);
    t.addEventListener = (...a) => { spy.listeners++; return f(...a); };
  });
  load("fy-ui.js");
  if (!opts.lazy) load("fy-picker.js");
  const api = env.plugin("t");
  if (opts.cleanup) {
    api.cleanups = [];
    api.cleanup = fn => api.cleanups.push(fn);
  }
  const key = (e, k) => {
    const ev = new w.KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true });
    e.dispatchEvent(ev);
    return ev;
  };
  const view = () => d.querySelector('[role="dialog"]');
  const buttons = () => [...view().querySelectorAll('[role="button"]')];
  const button = label => buttons().find(b => b.textContent === label);
  const rows = () => [...view().querySelectorAll('[role="option"]')];
  const labels = () => rows().map(r => r.firstChild.textContent);
  const row = n => rows().find(r => r.firstChild.textContent === n);
  const errLine = () => view().querySelector('[role="alert"]');
  return { w, d, FY, api, sim, spy, clock: env.clock, load, key, view, buttons, button, rows, labels, row, errLine };
};

const tick = () => new Promise(r => setImmediate(r));
const settle = async () => { for (let i = 0; i < 4; i++) await tick(); };
module.exports = { boot, node, newTree, tick, settle, registerAs, TOK };
