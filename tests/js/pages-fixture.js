/* What both pages tests need: a page with fy-pages.js loaded, and small helpers. */
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const { makeDom, TOK, readLoaderConstants } = require("./harness");

const root = path.join(__dirname, "..", "..");
const read = f => fs.readFileSync(path.join(root, f), "utf8");
const norm = x => (x === undefined ? x : JSON.parse(JSON.stringify(x)));
const eq = (a, b) => assert.deepStrictEqual(norm(a), norm(b));
const RM = "document.querySelectorAll('[data-fy]').forEach(e=>e.remove());";

const make = () => {
  const h = makeDom({ loadFiles: ["fy-pages.js"] });
  const w = h.window;
  const env = { w, d: w.document, calls: h.calls, opened: [], redraws: 0, keys: [] };
  const FY = (env.FY = w.Framey);
  FY.open = id => env.opened.push(id);
  FY.redraw = key => { env.redraws++; env.keys.push(key); };
  env.plugin = (id, pre) => {
    const p = { render() {} };
    if (pre) pre(p);
    const api = w.__bindFramey(id, "tok-" + id + "-0000", { id, name: id, short: id }).register(p);
    api.p = FY.plugins.find(x => x.api === api);
    return api;
  };
  env.fy = () => [...env.d.querySelectorAll("[data-fy]")];
  env.calls_for = m => env.calls.filter(c => c.method === m).map(c => c.arg);
  return env;
};
const { test, run } = require("./in-order")();

module.exports = { assert, fs, path, makeDom, TOK, readLoaderConstants, root, read, norm, eq, RM, make, test, run };
