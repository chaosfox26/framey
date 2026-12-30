"use strict";
const { PAGE_FILES, assert, fs, path, ROOT, boot } = require("./modules-fixture.js");
const { t, run } = require("./runner");

t("strings: every key used by the pages exists in the English table, none is unused", async () => {
  const c = boot();
  const used = new Set();
  [...PAGE_FILES, "fy-try-build.js", "fy-dev-window.js", "fy-catalog.js", "fy-decky-store.js"].forEach(f => {
    const src = fs.readFileSync(path.join(ROOT, f), "utf8");
    for (const m of src.matchAll(/"((?:[cdmpvs]|mt)\.[a-z_]+)"/g)) used.add(m[1]);
  });
  ["p.running", "p.ok", "p.fail"].forEach(k => used.add(k));
  const src = fs.readFileSync(path.join(ROOT, "fy-strings-en.js"), "utf8");
  const keys = new Set([...src.matchAll(/^\s+"((?:[cdmpvs]|mt)\.[a-z_]+)":/gm)].map(m => m[1]));
  const base = k => k.replace(/_(zero|one|other)$/, "");
  const defined = new Set([...keys].map(base));
  const missing = [...used].filter(k => !defined.has(base(k)));
  assert.deepEqual(missing, []);
  const unused = [...keys].filter(k => !used.has(base(k)) && !used.has(k));
  assert.deepEqual(unused, []);
  keys.forEach(k => assert.equal(c.FY.i18n.t("core", k, { count: 1 }) === k, false, k));
  assert.ok(c.FY.i18n.t("core", "m.n_updates", { count: 2 }) === "2 updates available");
  assert.ok(c.FY.i18n.t("core", "m.n_updates", { count: 1 }) === "1 update available");
  assert.ok(c.FY.i18n.t("core", "m.plan_count", { count: 0 }) === "Nothing to update");
});

t("strings: fallback to English for another language, to the key for unknown keys; only en and words/ ship", async () => {
  const c = boot();
  c.FY.i18n.setLang("pt-BR");
  assert.equal(c.FY.i18n.t("core", "c.back"), "Back");
  assert.equal(c.FY.i18n.t("core", "no.such.key"), "no.such.key");
  const bad = [], spoken = ["en.json", ...fs.readdirSync(path.join(ROOT, "words"))];
  const walk = d => fs.readdirSync(d, { withFileTypes: true }).forEach(e => {
    if (e.name === "node_modules" || e.name === ".git") return;
    const p = path.join(d, e.name);
    if (e.isDirectory()) return walk(p);
    if (/^fy-strings-(?!en\.)/.test(e.name) || (/[\\/]locales[\\/]/.test(p) && !spoken.includes(e.name) && !p.includes("fixtures"))) bad.push(p);
  });
  walk(ROOT);
  assert.deepEqual(bad.filter(p => !/examples/.test(p)), []);
});

t("ways out: Back and Cancel are asked for by key, never by their word", async () => {
  const files = fs.readdirSync(ROOT).filter(f => /^fy-.*\.js$/.test(f));
  const wrong = files.filter(f => /(?:btn|button)\(T\("c\.(?:back|cancel)"\)|[!=]== T\("c\./.test(fs.readFileSync(path.join(ROOT, f), "utf8")));
  assert.deepEqual(wrong, []);
});

t("source hygiene: comments stand on their own line, no innerHTML, no timers or intervals in the page files", async () => {
  [...PAGE_FILES, "fy-dev-window.js", "fy-badge.js", "fy-strings-en.js"].forEach(f => {
    const src = fs.readFileSync(path.join(ROOT, f), "utf8").replace(/^\s*\/\*[^\n]*\*\/$/gm, "");
    assert.ok(!/(^|[^:"'\\])\/\/[^\n]*$/m.test(src.replace(/"(?:[^"\\]|\\.)*"/g, '""')), f + " comment");
    assert.ok(!/\/\*/.test(src.replace(/"(?:[^"\\]|\\.)*"/g, '""')), f + " block comment");
    assert.ok(!/innerHTML|outerHTML|insertAdjacentHTML|document\.write/.test(src), f + " html injection");
    assert.ok(!/setInterval|setTimeout|requestAnimationFrame|MutationObserver|addEventListener/.test(src), f + " timer or listener");
  });
});

run();
