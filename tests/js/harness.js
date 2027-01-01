"use strict";
require("./guard");
const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");

const ROOT = path.resolve(__dirname, "..", "..");
const TOK = "core-token-for-tests";
/* Some pages are several files. Tests ask for them together, by the first or the page's own name, and get them in the
   order framey.py loads them. A file that is not in this copy yet is left out. */
const here = files => files.filter(file => fs.existsSync(path.join(ROOT, file)));
const START = here(["inject.js", "fy-registry.js", "fy-old-plugins.js", "fy-shell.js", "fy-launcher.js"]);
const PAGE_PARTS = here(["fy-page-kit.js", "fy-window-kit.js", "fy-page-results.js", "fy-versions.js", "fy-upstream.js", "fy-plugin-actions.js", "fy-plugins-window.js"]);
const SETTINGS_PARTS = here(["fy-settings-updates.js", "fy-settings-decky.js", "fy-settings-panel.js", "fy-settings-window.js"]);
const STORE_PARTS = here(["fy-store-data.js", "fy-store-job.js", "fy-store-view.js", "fy-store-panel.js", "fy-store-window.js", "fy-catalog.js", "fy-decky-store.js"]);
const PARTS = {
  "fy-api.js": here(["fy-api.js", "fy-move.js", "fy-notes.js"]),
  "fy-modules.js": [...PAGE_PARTS, "fy-modules.js"],
  "fy-settings.js": [...PAGE_PARTS, ...SETTINGS_PARTS, "fy-settings.js"],
  "fy-catalog.js": STORE_PARTS,
};
const LAZY = { picker: "fy-picker.js", dev: "fy-dev.js", search: "fy-search.js", stick: "fy-stick.js" };
/* The families of controls: the service loads one when a page asks for it. */
fs.readdirSync(path.join(__dirname, "../..")).forEach(file => { const name = /^fy-ui-(\w+)\.js$/.exec(file); if (name) LAZY[name[1]] = file; });
const nativeLike = f => (typeof f === "function" ? f.bind(null) : f);
const winOf = new WeakMap();

const jsdom = () => {
  const base = process.env.FRAMEY_JSDOM;
  try {
    return require(base ? require.resolve("jsdom", { paths: [base] }) : "jsdom");
  } catch (e) {
    throw new Error("jsdom not found: set FRAMEY_JSDOM (or NODE_PATH) to a folder whose node_modules holds jsdom 30.1.2 (npm i jsdom@30.1.2 --prefix <folder>)");
  }
};

const makeDom = (options = {}) => {
  const { JSDOM } = jsdom();
  const dom = new JSDOM("<!doctype html><html><head></head><body></body></html>", {
    url: "https://steamloopback.host/",
    runScripts: "outside-only",
    pretendToBeVisual: true,
  });
  const { window } = dom;
  const { document } = window;
  const calls = [];
  const timers = new Map();
  let tid = 0;
  let now = 0;
  const clock = {
    tick(ms) {
      const end = now + ms;
      for (;;) {
        const due = [...timers.entries()].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at || a[0] - b[0])[0];
        if (!due) break;
        timers.delete(due[0]);
        now = Math.max(now, due[1].at);
        due[1].fn();
      }
      now = end;
    },
    pending: () => timers.size,
  };
  if (options.fakeTimers !== false) {
    window.setTimeout = (fn, ms) => {
      timers.set(++tid, { fn, at: now + (ms | 0) });
      return tid;
    };
    window.clearTimeout = id => { timers.delete(id); };
  }
  window.fyCall = s => { calls.push(JSON.parse(s)); };
  if (options.before) options.before(window);
  let handler = window.fyCall;
  window.fyCall = nativeLike(s => handler(s));
  const text = file => fs.readFileSync(path.isAbsolute(file) ? file : path.join(ROOT, file), "utf8");
  const wrap = src => "(function(__fyt,__FY,__trusted,__byPerson){" + src + "\n})(" + JSON.stringify(TOK) + ",window.__S.FY,window.__S.trusted,window.__S.byPerson)";
  const ev = window.eval;
  const load = file => (PARTS[file] || [file]).filter(part => !(options.without || []).includes(part)).forEach(loadOnly);
  const loadOnly = file => {
    if (file === "inject.js") { if (!window.Framey) (0, ev)("(function(__fyt){" + START.filter(file => !(options.without || []).includes(file)).map(text).join("\n") + "\n;window.__S={FY:__FY,trusted:__trusted,byPerson:__byPerson,K:__FY&&__FY._k(__fyt)};window.__bindFramey=(...a)=>window.__S.K.bind(...a);})(" + JSON.stringify(TOK) + ")"); }
    else (0, ev)(wrap(text(file)));
  };
  const env = {
    window,
    document,
    calls,
    clock,
    load,
    loadOnly,
    /* As send_part in fy_frontend.py brings a part of several files: read as one. */
    loadAsOne: (...files) => (0, ev)(wrap(files.map(text).join("\n"))),
    answer(call, value) {
      window.Framey._reply(call.gen, call.id, value);
    },
    event(plugin, name, payload, dropped) {
      window.__S.K.event(plugin, name, payload, dropped);
    },
    plugin(id, meta = {}) {
      const h = window.__bindFramey(id, "tok-" + id + "-0000", Object.assign({ name: id, short: id, version: "1.0.0" }, meta));
      return h.register({ render() {} });
    },
    wrap,
    onCall(f) { handler = f; },
    loadPlugin(id, file, meta) {
      (0, ev)("(function(Framey){" + text(file) + "\n})(window.__bindFramey(" + JSON.stringify(id) + "," + JSON.stringify("tok-" + id + "-0000") + "," + JSON.stringify(Object.assign({ id }, meta)) + "))");
    },
    /* As fy_session.py does it for a plugin made for 1.0; `source` is the text of its main.js. */
    loadOld(id, source, meta) {
      window.__S.K.admit(id, "tok-" + id + "-0000", Object.assign({ id, name: id }, meta));
      (0, ev)("Framey._run(" + JSON.stringify(id) + ");{" + source + "\n}");
    },
    serve(name) {
      const c = calls.filter(x => x.method === "asset" && x.arg && x.arg.name === name).pop();
      load(LAZY[name]);
      if (c) window.Framey._reply(c.gen, c.id, { ok: true });
    },
    record(id) {
      return window.Framey.plugins.find(p => p.id === id);
    },
    sent(method) {
      return calls.filter(c => c.method === method);
    },
  };
  load("inject.js");
  winOf.set(window.Framey, window);
  (options.loadFiles || []).forEach(load);
  return env;
};

const registerAs = (FY, o, meta) =>
  winOf.get(FY).__bindFramey(o.id, "tok-" + o.id + "-0000", { name: o.name, short: o.short, ...meta }).register(o);

const readLoaderConstants = (names, ...files) => {
  if (!files.length) files = ["framey.py", "fy_frontend.py"];
  const program = `
import ast, json, sys
from pathlib import Path
files, names = json.loads(sys.argv[1]), sys.argv[2:]
assignments = {
    target.id: statement.value
    for file in files for statement in ast.parse(Path(file).read_text()).body if isinstance(statement, ast.Assign)
    for target in statement.targets if isinstance(target, ast.Name)
}
def value(node):
    if isinstance(node, ast.Name):
        return value(assignments[node.id])
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return value(node.left) + value(node.right)
    return ast.literal_eval(node)
print(json.dumps({name: value(assignments[name]) for name in names}))
`;
  const result = spawnSync(process.env.FRAMEY_PYTHON || "python3", ["-I", "-c", program, JSON.stringify(files.map(file => path.join(ROOT, file))), ...names], {
    encoding: "utf8",
    timeout: 10000,
    maxBuffer: 1024 * 1024,
  });
  if (result.error || result.status !== 0) throw result.error || new Error(result.stderr || "Could not read loader constants");
  return JSON.parse(result.stdout);
};

/* A press by a person. Only the browser can mark an event as real, so the mark goes where jsdom keeps its own. */
const byPerson = event => {
  const base = process.env.FRAMEY_JSDOM;
  const home = path.dirname(require.resolve("jsdom/package.json", base ? { paths: [base] } : {}));
  require(path.join(home, "lib/generated/idl/utils.js")).implForWrapper(event).isTrusted = true;
  return event;
};

module.exports = { byPerson, makeDom, ROOT, TOK, START, PAGE_PARTS, SETTINGS_PARTS, STORE_PARTS, nativeLike, registerAs, readLoaderConstants };
