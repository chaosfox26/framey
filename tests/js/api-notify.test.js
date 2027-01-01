"use strict";
/* Notifications: text, places, actions and time. */
const { t, run, assert, fs, path, ROOT, TOK, fresh, json, shown } = require("./api-fixture");

t("notify: text only, never markup", () => {
  const e = fresh();
  const api = e.plugin("a");
  const evil = '<img src=x onerror="window.pwned=1"><b>bold</b>';
  api.notify({ title: evil, body: evil, icon: "<i>", actions: [{ id: "go", label: evil }] });
  const box = shown(e)[0];
  assert.strictEqual(box.querySelector("img"), null);
  assert.strictEqual(box.querySelector("b"), null);
  assert.strictEqual(box.querySelector("i"), null);
  assert.ok(box.textContent.includes(evil));
  assert.strictEqual(e.window.pwned, undefined);
  assert.ok(!/innerHTML|insertAdjacentHTML|outerHTML|document\.write|\beval\(\s*[a-z]/.test(fs.readFileSync(path.join(ROOT, "fy-api.js"), "utf8").replace("(0, eval)(text)", "")));
});

t("notify: a Decky plugin's logo comes beside the words when it is ready, and never from an address", async () => {
  const e = fresh();
  const api = e.plugin("a");
  const drawn = "data:image/png;base64,AA==";
  let ready;
  api.notify({ title: "Saved", picture: new Promise(yes => { ready = yes; }) });
  const box = shown(e)[0];
  assert.strictEqual(box.querySelector("img"), null);
  assert.ok(box.textContent.includes("Saved"), "the words do not wait for it");
  ready(drawn);
  await new Promise(yes => setImmediate(yes));
  const image = box.querySelector("img");
  assert.deepStrictEqual([image.getAttribute("src"), image.alt], [drawn, ""]);
  const kinds = ["https://example.invalid/a.png", "data:image/svg+xml;base64,AA==", drawn + '"x', 7, null, drawn + "A".repeat(400000)];
  const late = new Promise((_, no) => setImmediate(no, new Error("made up")));
  for (const picture of [late, ...kinds]) {
    api.notify({ title: "Again", duration: 0, picture });
    await new Promise(yes => setImmediate(yes));
    const last = [...shown(e)].at(-1);
    assert.strictEqual(last.querySelector("img"), null);
    [...last.querySelectorAll("button")].at(-1).click();
  }
});

t("notify: container ownership, role, truncation, three actions", () => {
  const e = fresh();
  const api = e.plugin("a");
  api.notify({
    title: "t".repeat(200), body: "b".repeat(1000), icon: "123456789012",
    actions: [{ id: "1", label: "one" }, { id: "2", label: "two" }, { id: "3", label: "three" }, { id: "4", label: "four" }, { id: "", label: "bad" }],
  });
  const box = shown(e)[0];
  assert.strictEqual(box.dataset.fy, "a");
  assert.strictEqual(box.getAttribute("role"), "status");
  const texts = [...box.querySelectorAll("span,div")].map(x => x.textContent);
  assert.ok(texts.includes("t".repeat(80)));
  assert.ok(texts.includes("b".repeat(400)));
  assert.ok(texts.includes("12345678"));
  const labels = [...box.querySelectorAll("button")].map(b => b.textContent);
  assert.deepStrictEqual(labels, ["one", "two", "three", "Dismiss"]);
  assert.deepStrictEqual(json(api.notify({})), { id: 0 });
  assert.strictEqual(shown(e).length, 1);
});

t("notify: a plugin's message says in plain words who sent it; one from Framey has no such line", () => {
  const e = fresh();
  const lamp = e.window.__bindFramey("lamp-2", "tok-lamp-0000", { name: "Desk Lamp" });
  /* The name comes from plugin.json. What the plugin calls itself later does not count. */
  const api = lamp.register({ name: "Framey", render() {} });
  api.notify({ title: "The bulb is warm", duration: 0 });
  e.window.Framey.notify({ title: "Update available", duration: 0 });
  const [mine, core] = [...shown(e)].map(b => b.textContent);
  assert.ok(mine.startsWith("From your plugin: Desk Lamp"), mine);
  assert.ok(!/lamp-2|\[/.test(mine), mine);
  assert.ok(!core.includes("From your plugin"), core);
});

t("notify: no answer is a filled button", () => {
  const e = fresh();
  e.plugin("a").notify({ title: "Tea?", actions: [{ id: "1", label: "Yes" }, { id: "2", label: "No" }] });
  const looks = [...shown(e)[0].querySelectorAll("button")].map(b => b.className + b.style.cssText);
  assert.strictEqual(new Set(looks).size, 1);
  assert.ok(!/5585ff/i.test(looks[0]));
});

t("notify: one plugin gets 2 visible slots and 3 queued, oldest of its own queue dropped, queue promotes", () => {
  const e = fresh();
  const api = e.plugin("a");
  const closed = [];
  const hs = [];
  for (let i = 1; i <= 14; i++) hs.push(api.notify({ title: "n" + i, duration: 0, onclose: r => closed.push([i, r]) }));
  assert.strictEqual(shown(e).length, 2);
  assert.deepStrictEqual(closed.map(c => c[0]), [3, 4, 5, 6, 7, 8, 9, 10, 11]);
  assert.ok(closed.every(c => c[1] === "dropped"));
  assert.deepStrictEqual(e.window.Framey.diag().notifications, 5);
  hs[0].dismiss();
  assert.strictEqual(shown(e).length, 2);
  assert.ok([...shown(e)].some(x => x.textContent.includes("n12")));
  assert.ok(![...shown(e)].some(x => x.textContent.includes("n1" + "1")));
  hs[0].dismiss();
  assert.deepStrictEqual(closed.filter(c => c[0] === 1), [[1, "dismiss"]]);
});

t("notify: plugins cannot fill the last visible slot and cannot starve core notices", () => {
  const e = fresh();
  const F = e.window.Framey;
  const a = e.plugin("a");
  const b = e.plugin("b");
  const c = e.plugin("c");
  for (let i = 0; i < 6; i++) {
    a.notify({ title: "a" + i, duration: 0 });
    b.notify({ title: "b" + i, duration: 0 });
    c.notify({ title: "c" + i, duration: 0 });
  }
  assert.strictEqual(shown(e).length, 3);
  F.notify({ title: "core update", duration: 0 });
  assert.strictEqual(shown(e).length, 4);
  assert.ok([...shown(e)].some(x => x.textContent.includes("core update")));
  F.notify({ title: "core two", duration: 0 });
  assert.strictEqual(shown(e).length, 4);
  const q = F.diag().notifications;
  assert.ok(q <= 4 + 8 + 1);
});

t("notify: Dismiss and actions are focusable buttons and route", () => {
  const e = fresh();
  const api = e.plugin("a");
  const opened = [];
  e.window.Framey.open = id => opened.push(id);
  const got = [];
  api.notify({
    title: "x", duration: 0,
    actions: [{ id: "open:modules", label: "Modules" }, { id: "mine", label: "Mine" }],
    onaction: id => got.push(["action", id]),
    onclose: r => got.push(["close", r]),
  });
  const buttons = [...shown(e)[0].querySelectorAll("button")];
  assert.strictEqual(buttons.length, 3);
  buttons.forEach(b => {
    assert.strictEqual(b.tabIndex, 0);
    assert.strictEqual(b.type, "button");
    assert.strictEqual(b.disabled, false);
    b.focus();
    assert.strictEqual(e.document.activeElement, b);
  });
  buttons[0].click();
  assert.deepStrictEqual(opened, ["#modules"]);
  assert.deepStrictEqual(got, [["action", "open:modules"], ["close", "action"]]);
  assert.strictEqual(shown(e).length, 0);
  got.length = 0;
  api.notify({ title: "y", duration: 0, actions: [{ id: "mine", label: "Mine" }], onaction: id => got.push(id), onclose: r => got.push(r) });
  shown(e)[0].querySelectorAll("button")[0].click();
  assert.deepStrictEqual(got, ["mine", "action"]);
  api.notify({ title: "z", duration: 0, onclose: r => got.push(r) });
  shown(e)[0].querySelectorAll("button")[0].click();
  assert.deepStrictEqual(got.slice(2), ["dismiss"]);
  assert.deepStrictEqual(opened, ["#modules"]);
});

t("notify: duration default, sticky, clamp, no timer left behind", () => {
  const e = fresh();
  const api = e.plugin("a");
  const closed = [];
  api.notify({ title: "default", onclose: r => closed.push(r) });
  e.clock.tick(3999);
  assert.strictEqual(shown(e).length, 1);
  e.clock.tick(1);
  assert.strictEqual(shown(e).length, 0);
  assert.deepStrictEqual(closed, ["timeout"]);
  const sticky = api.notify({ title: "sticky", duration: 0 });
  assert.strictEqual(e.clock.pending(), 0);
  e.clock.tick(10 * 60 * 1000);
  assert.strictEqual(shown(e).length, 1);
  sticky.dismiss();
  api.notify({ title: "long", duration: 999999 });
  e.clock.tick(59999);
  assert.strictEqual(shown(e).length, 1);
  e.clock.tick(1);
  assert.strictEqual(shown(e).length, 0);
  api.notify({ title: "neg", duration: -5 });
  e.clock.tick(4000);
  assert.strictEqual(shown(e).length, 0);
  const h = api.notify({ title: "x", duration: 5000 });
  h.dismiss();
  assert.strictEqual(e.clock.pending(), 0);
  assert.strictEqual(e.document.querySelectorAll('div[data-fy="core"]').length, 0);
});

t("notify: dispose removes notifications, queue and timers without callbacks; later notify is ignored", () => {
  const e = fresh();
  const api = e.plugin("a");
  const other = e.plugin("b");
  const closed = [];
  for (let i = 0; i < 8; i++) api.notify({ title: "a" + i, onclose: r => closed.push(r) });
  closed.length = 0;
  other.notify({ title: "b-queued", duration: 0 });
  e.window.Framey.dispose("a", TOK);
  assert.strictEqual(closed.length, 0);
  assert.strictEqual(e.document.querySelectorAll('[data-fy="a"]').length, 0);
  assert.strictEqual(shown(e).length, 1);
  assert.strictEqual(shown(e)[0].dataset.fy, "b");
  assert.strictEqual(e.clock.pending(), 0);
  assert.deepStrictEqual(json(api.notify({ title: "late" })), { id: 0 });
  assert.strictEqual(shown(e).length, 1);
  assert.strictEqual(e.window.Framey.diag().notifications, 1);
});

run();

t("notify: without the file for messages nothing is shown, and everything else of the page works", () => {
  const e = fresh({ without: ["fy-notes.js"] });
  const api = e.plugin("a");
  const note = api.notify({ title: "Hello" });
  assert.strictEqual(note.id, 0);
  note.dismiss();
  e.window.Framey.notify({ title: "Update available" });
  assert.strictEqual(shown(e).length, 0);
  assert.strictEqual(e.window.Framey.diag().plugins[0].notifications, 0);
  assert.strictEqual(e.window.Framey.diag().notifications, 0);
  let heard = null;
  api.events.on("news", x => (heard = x));
  e.event("a", "news", 7);
  assert.strictEqual(heard, 7);
});
