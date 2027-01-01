"use strict";
/* What a plugin's page hears of the headset: sleep, waking, power and the network (fy-headset.js), and the same in a
 * plugin's room inside Steam (room-api.js). */
const { t, run, assert, makeDom, json, TOK } = require("./api-fixture");
const { createFrameyHeadset } = require("../../fy-headset.js");

const fresh = () => makeDom({ loadFiles: ["fy-api.js", "fy-headset.js"] });
const later = () => new Promise(done => setImmediate(done));
const tell = (e, to, kind, value, number = 1) => e.event("_core", "headset", { to, kind, value, number });

t("headset: a page that wants nothing asks for nothing", async () => {
  const e = fresh();
  e.plugin("lamp");
  await later();
  assert.strictEqual(e.sent("headset_listen").length, 0);
});

t("headset: several wishes at once are one question, and each end is told", async () => {
  const e = fresh();
  const { headset } = e.plugin("lamp");
  const off = headset.onSleep(() => {});
  const other = headset.onSleep(() => {});
  headset.onWake(() => {});
  await later();
  assert.deepStrictEqual(json(e.sent("headset_listen").map(x => x.arg)), [{ kinds: ["sleep", "wake"], pid: "lamp" }]);
  other();
  other();
  await later();
  assert.strictEqual(e.sent("headset_listen").length, 1, "one of two that want it is left");
  off();
  await later();
  assert.deepStrictEqual(json(e.sent("headset_listen")[1].arg), { kinds: ["wake"], pid: "lamp" });
  assert.throws(() => headset.onSleep("no function"), /function/);
});

t("headset: the service hears when the functions are through, also slow and failing ones", async () => {
  const e = fresh();
  const { headset } = e.plugin("lamp");
  let finish;
  const heard = [];
  headset.onSleep(() => { throw new Error("my own mistake"); });
  headset.onSleep(() => new Promise(done => (finish = done)));
  headset.onWake(slept => void heard.push(slept));
  tell(e, "lamp", "sleep", null, 7);
  await later();
  assert.strictEqual(e.sent("headset_heard").length, 0, "one is still at work");
  finish();
  await later();
  assert.deepStrictEqual(json(e.sent("headset_heard")[0].arg), { number: 7, error: "my own mistake", pid: "lamp" });
  tell(e, "lamp", "wake", 3600, 8);
  await later();
  assert.deepStrictEqual(heard, [3600]);
  assert.deepStrictEqual(json(e.sent("headset_heard")[1].arg), { number: 8, error: "", pid: "lamp" });
});

t("headset: every plugin hears only its own news, and none after its end", async () => {
  const e = fresh();
  const heard = [];
  const lamp = e.plugin("lamp");
  lamp.headset.onPower(now => { heard.push(["lamp", json(now)]); now.charge = 0; });
  lamp.headset.onPower(now => heard.push(["lamp too", json(now)]));
  e.plugin("clock").headset.onPower(now => heard.push(["clock", json(now)]));
  tell(e, "lamp", "power", { plugged: true, charge: 40 });
  await later();
  assert.deepStrictEqual(heard, [
    ["lamp", { plugged: true, charge: 40 }],
    ["lamp too", { plugged: true, charge: 40 }],
  ]);
  e.window.Framey.dispose("lamp", TOK);
  tell(e, "lamp", "power", { plugged: false, charge: 40 });
  tell(e, "clock", "dreams", 1);
  await later();
  assert.strictEqual(heard.length, 2);
  assert.doesNotThrow(() => lamp.headset.onSleep(() => {})());
});

t("headset: a page that Framey refused asks again, a few times", async () => {
  const waits = [];
  const world = { Promise, TypeError, setTimeout: (fn, ms) => (waits.push([fn, ms]), waits.length), clearTimeout: () => {} };
  let asked = 0,
    busy = true;
  const ask = () => (asked++, busy ? Promise.reject(new Error("busy")) : Promise.resolve());
  const one = createFrameyHeadset({ ask, world });
  one.api.onSleep(() => {});
  await later();
  assert.deepStrictEqual([asked, waits.at(-1)[1]], [1, 1000]);
  busy = false;
  waits.at(-1)[0]();
  await later();
  assert.deepStrictEqual([asked, waits.length], [2, 1], "heard now, so no more questions");
  busy = true;
  const two = createFrameyHeadset({ ask, world });
  two.api.onSleep(() => {});
  await later();
  for (let n = 1; n < waits.length; n++) (waits[n][0](), await later());
  assert.deepStrictEqual(waits.map(x => x[1]), [1000, 1000, 5000, 30000]);
  assert.strictEqual(asked, 6, "then it is quiet");
  assert.strictEqual(two.close(), true);
});

t("headset: a page that ends says so, because the next one has the same key", async () => {
  const e = fresh();
  const asked = () => json(e.sent("headset_listen").map(x => x.arg.kinds));
  e.plugin("clock");
  e.window.Framey.dispose("clock", TOK);
  await later();
  assert.deepStrictEqual(asked(), [], "it never wanted anything");
  e.plugin("lamp").headset.onSleep(() => {});
  await later();
  e.window.Framey.dispose("lamp", TOK);
  await later();
  assert.deepStrictEqual(asked(), [["sleep"], []]);
  const said = e.sent("headset_listen");
  assert.strictEqual(said[1].arg.pid, "lamp");
  assert.strictEqual(said[1].t, said[0].t, "with its own key");
});

t("headset: the card Good night says how long it was, when that is known", async () => {
  const code = require("fs").readFileSync(require("path").join(__dirname, "../../starters/awake.js"), "utf8");
  for (const [slept, words] of [[3600 * 7, "Good morning after 7 h"], [600, "Good morning"], [null, "Good morning"]]) {
    let wake, page;
    const line = {};
    const Framey = {
      register: it => ((page = it), { headset: { onSleep: () => {}, onWake: fn => (wake = fn) } }),
      el: () => line,
    };
    new Function("Framey", code)(Framey);
    page.render({ append: () => {} });
    wake(slept);
    assert.strictEqual(line.textContent, words);
  }
});

t("headset: sixty plugins may listen at once", async () => {
  const e = fresh();
  let heard = 0;
  for (let n = 0; n < 60; n++) e.plugin("p" + n).headset.onNetwork(() => void heard++);
  for (let n = 0; n < 60; n++) tell(e, "p" + n, "network", false);
  await later();
  assert.strictEqual(heard, 60);
});

t("headset: what is not known is null, also when that part of Framey is missing", async () => {
  const answers = [{ sleep: true, plugged: false, charge: 12, online: true }, { sleep: "yes", charge: "12" }];
  const e = { ask: () => Promise.resolve(answers.shift()) };
  const made = () => createFrameyHeadset({ ask: (...a) => e.ask(...a), world: globalThis }).api.state();
  assert.deepStrictEqual(await made(), { sleep: true, plugged: false, charge: 12, online: true });
  const nothing = { sleep: false, plugged: null, charge: null, online: null };
  assert.deepStrictEqual(await made(), nothing);
  e.ask = () => Promise.reject(new Error("fy_headset unavailable"));
  assert.deepStrictEqual(await made(), nothing);
});

t("headset: the same in a room inside Steam", async () => {
  globalThis.createFrameyHeadset = createFrameyHeadset;
  globalThis.createFrameySteamNews = require("../../fy-steam-news.js").createFrameySteamNews;
  const { createFrameyRoomApi } = require("../../inside_steam/room-api.js");
  const sent = [];
  const room = createFrameyRoomApi({ id: "lamp", key: "k", world: globalThis, send: text => sent.push(JSON.parse(text)) });
  const heard = [];
  const answer = () => room.hear(JSON.stringify({ n: sent.at(-1).n, out: { ok: true } }));
  room.api.headset.onWake(slept => void heard.push(slept));
  await later();
  assert.deepStrictEqual([sent[0].core, sent[0].a], ["headset_listen", { kinds: ["wake"], room: true }]);
  answer();
  room.hear(JSON.stringify({ event: "framey headset", payload: { kind: "wake", value: 60, number: 3 } }));
  await later();
  assert.deepStrictEqual(heard, [60]);
  assert.deepStrictEqual([sent[1].core, sent[1].a], ["headset_heard", { number: 3, error: "", room: true }]);
  answer();
  room.close();
  room.hear(JSON.stringify({ event: "framey headset", payload: { kind: "wake", value: 61, number: 4 } }));
  await later();
  assert.deepStrictEqual(heard, [60]);
});

run();
