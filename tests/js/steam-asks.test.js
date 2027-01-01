"use strict";
/* What a plugin's page may ask of Steam: places open only right after the person's own press on that plugin. */
const { t, run, assert, makeDom, json } = require("./api-fixture");
const { byPerson } = require("./harness");

const FILES = ["fy-api.js", "fy-steam-asks.js"];
/* The clock moves by hand, and the page's own press listeners are kept, so a test can send a real press to them. */
const fresh = (mode, files = FILES) => {
  const heard = [];
  let now = 1000;
  const e = makeDom({
    loadFiles: files,
    before: w => {
      const add = w.addEventListener.bind(w);
      w.addEventListener = (kind, fn, capture) => {
        if (capture === true) heard.push([kind, fn]);
        return add(kind, fn, capture);
      };
      const remove = w.removeEventListener.bind(w);
      w.removeEventListener = (kind, fn, capture) => {
        const index = heard.findIndex(([k, f]) => capture === true && k === kind && f === fn);
        if (index >= 0) heard.splice(index, 1);
        return remove(kind, fn, capture);
      };
      w.performance.now = () => now;
      if (mode) w.FY_RUNTIME = { trusted_input: mode };
    },
  });
  e.wait = ms => { now += ms; };
  e.heard = () => heard.map(([kind]) => kind).sort();
  e.real = (node, kind = "click", key, more = { detail: kind === "click" ? 1 : 0 }) =>
    heard.filter(([wanted]) => wanted === kind).forEach(([, fn]) => {
      const Kind = kind.startsWith("key") ? e.window.KeyboardEvent : e.window.MouseEvent;
      const event = byPerson(new Kind(kind, { ...(key && { key }), ...more }));
      event.composedPath = () => { const all = []; for (let n = node; n; n = n.parentNode) all.push(n); return all; };
      fn(event);
    });
  e.control = owner => {
    const node = e.document.createElement("button");
    node.dataset.fy = owner;
    e.document.body.append(node);
    return node;
  };
  return e;
};
const refused = (promise, code) => assert.rejects(promise, error => error.code === code && error.message.length > 10);

t("steam.open: a press on the plugin opens the place, with the plugin's own token", async () => {
  const e = fresh();
  const api = e.plugin("lamp");
  e.real(e.control("lamp"));
  const pending = api.steam.open("game", { appId: 42 });
  const [call] = e.sent("steam_open");
  assert.strictEqual(call.t, "tok-lamp-0000");
  assert.deepStrictEqual(json(call.arg), { place: "game", appId: 42, pid: "lamp" });
  e.answer(call, { opened: true });
  assert.deepStrictEqual(json(await pending), { opened: true });
});

t("steam.open: what Steam could not say stays unsaid, and a refusal keeps its code and words", async () => {
  const e = fresh();
  const api = e.plugin("lamp");
  const button = e.control("lamp");
  e.real(button);
  const unsure = api.steam.open("library");
  e.answer(e.sent("steam_open")[0], { opened: null });
  assert.deepStrictEqual(json(await unsure), { opened: null });
  e.real(button);
  const gone = api.steam.open("library");
  e.answer(e.sent("steam_open")[1], { error: "This version of Steam does not let Framey open its places", code: "place_gone" });
  await refused(gone, "place_gone");
});

t("steam.open: nothing opens without a press, after another plugin's press, twice for one press, or too late", async () => {
  const e = fresh();
  const lamp = e.plugin("lamp");
  const clock = e.plugin("clock");
  await refused(lamp.steam.open("library"), "not_pressed");
  e.real(e.control("clock"));
  await refused(lamp.steam.open("library"), "not_pressed");
  clock.steam.open("library").catch(() => {});
  await refused(clock.steam.open("library"), "not_pressed");
  e.real(e.control("clock"));
  e.wait(5001);
  await refused(clock.steam.open("library"), "not_pressed");
  assert.strictEqual(e.sent("steam_open").length, 1);
});

t("steam.open: a game that is not in the library leaves the press for its store page", async () => {
  const e = fresh();
  const api = e.plugin("lamp");
  e.real(e.control("lamp"));
  const chain = api.steam.open("game", { appId: 9 }).catch(error => {
    assert.strictEqual(error.code, "not_in_library");
    return api.steam.open("store", { appId: 9 });
  });
  e.answer(e.sent("steam_open")[0], { error: "That game is not in this Steam library", code: "not_in_library" });
  await new Promise(done => setImmediate(done));
  assert.deepStrictEqual(json(e.sent("steam_open")[1].arg), { place: "store", appId: 9, pid: "lamp" });
  e.answer(e.sent("steam_open")[1], { opened: true });
  assert.deepStrictEqual(json(await chain), { opened: true });
  await refused(api.steam.open("library"), "not_pressed");
});

t("steam.open: Enter and Space are presses, other keys are not", async () => {
  const e = fresh();
  const api = e.plugin("lamp");
  const button = e.control("lamp");
  e.real(button, "keydown", "ArrowDown");
  await refused(api.steam.open("library"), "not_pressed");
  ["Enter", " "].forEach(key => {
    e.real(button, "keydown", key);
    api.steam.open("library").catch(() => {});
  });
  assert.strictEqual(e.sent("steam_open").length, 2);
});

t("steam.open: a script's click never counts, unless trusted_input is off", async () => {
  for (const mode of [undefined, "require"]) {
    const e = fresh(mode);
    const api = e.plugin("lamp");
    e.control("lamp").click();
    await refused(api.steam.open("library"), "not_pressed");
    assert.strictEqual(e.sent("steam_open").length, 0, "also before the first real press");
  }
  const loose = fresh("off");
  const looseApi = loose.plugin("lamp");
  loose.control("lamp").click();
  looseApi.steam.open("library").catch(() => {});
  assert.strictEqual(loose.sent("steam_open").length, 1);
});

t("steam.open: a script cannot turn the check of presses off for itself", async () => {
  /* The setting is in loader.json. Its copy in the page can be written by every script there. */
  for (const early of [true, false]) {
    const e = fresh(undefined, ["fy-api.js"]);
    const write = () => { e.window.FY_RUNTIME = { trusted_input: "off" }; };
    if (early) write();
    e.load("fy-steam-asks.js");
    if (!early) write();
    const api = e.plugin("lamp");
    e.control("lamp").click();
    await refused(api.steam.open("library"), "not_pressed");
    assert.strictEqual(e.sent("steam_open").length, 0);
  }
});

const typed = { detail: 0 }; // How a browser marks the click that it makes from a key press.

t("steam.open: a key held down is one press", async () => {
  const e = fresh();
  const api = e.plugin("lamp");
  const button = e.control("lamp");
  e.real(button, "keydown", "Enter");
  e.real(button, "click", undefined, typed);
  api.steam.open("library").catch(() => {});
  for (let again = 0; again < 3; again++) {
    e.real(button, "keydown", "Enter", { repeat: true });
    e.real(button, "click", undefined, typed);
    await refused(api.steam.open("library"), "not_pressed");
  }
  assert.strictEqual(e.sent("steam_open").length, 1);
});

t("steam.open: a key press and the click it makes are one press", async () => {
  for (const key of ["Enter", " "]) {
    const e = fresh();
    const api = e.plugin("lamp");
    const button = e.control("lamp");
    e.real(button, "keydown", key);
    api.steam.open("library").catch(() => {});
    e.real(button, "click", undefined, typed);
    await refused(api.steam.open("library"), "not_pressed");
    e.real(button, "keydown", key);
    e.real(button, "click", undefined, typed);
    api.steam.open("library").catch(() => {});
    assert.strictEqual(e.sent("steam_open").length, 2, "the next press is a new one, also when the click uses it");
    e.real(button);
    api.steam.open("library").catch(() => {});
    assert.strictEqual(e.sent("steam_open").length, 3, "a pointer's click always counts");
    e.real(button, "click", undefined, typed);
    api.steam.open("library").catch(() => {});
    assert.strictEqual(e.sent("steam_open").length, 4, "one key press explains one click, not every later one");
    e.real(button, "keydown", key);
    api.steam.open("library").catch(() => {});
    e.real(button);
    api.steam.open("library").catch(() => {});
    assert.strictEqual(e.sent("steam_open").length, 6, "a pointer's click is never the key's");
  }
});

t("steam.open: only a game that is not in the library gives the press back", async () => {
  const e = fresh();
  const api = e.plugin("lamp");
  const button = e.control("lamp");
  for (const code of ["place_gone", "timeout", "rate_limited", undefined]) {
    e.real(button);
    const pending = api.steam.open("game", { appId: 9 });
    e.answer(e.sent("steam_open").at(-1), { error: "Steam did not open it", code });
    await assert.rejects(pending);
    await refused(api.steam.open("store", { appId: 9 }), "not_pressed");
  }
});

t("steam.open: an unmarked part of the plugin's page counts, Framey's own buttons around it do not", async () => {
  const e = fresh();
  const h = e.window.__bindFramey("lamp", "tok-lamp-0000", { name: "Lamp" });
  let inside;
  const api = h.register({ render(box) { inside = e.document.createElement("p"); box.append(inside); } });
  e.window.Framey.open("lamp");
  assert.ok(inside, "the page was drawn");
  delete inside.dataset.fy;
  e.real(inside);
  api.steam.open("library").catch(() => {});
  assert.strictEqual(e.sent("steam_open").length, 1);
  e.real(e.document.querySelector(".fy-panel-header"));
  await refused(api.steam.open("library"), "not_pressed");
});

t("steam.open: steam.read stays, and without this file everything else works", async () => {
  const e = fresh();
  assert.deepStrictEqual(Object.keys(e.plugin("lamp").steam), ["read", "open", "notify"]);
  const without = fresh(undefined, ["fy-api.js"]);
  assert.deepStrictEqual(Object.keys(without.plugin("lamp").steam), ["read"]);
});

t("steam.notify: needs no press, sends only the words, and says requested", async () => {
  const e = fresh();
  const api = e.plugin("lamp");
  const pending = api.steam.notify({ title: "Tea", body: "Ready", pid: "clock", name: "Steam" });
  const [call] = e.sent("steam_notify");
  assert.strictEqual(call.t, "tok-lamp-0000");
  assert.deepStrictEqual(json(call.arg), { title: "Tea", body: "Ready", pid: "lamp" });
  e.answer(call, { requested: true });
  assert.deepStrictEqual(json(await pending), { requested: true });
});

t("steam.notify: a refusal keeps its code and words", async () => {
  const e = fresh();
  const pending = e.plugin("lamp").steam.notify();
  e.answer(e.sent("steam_notify")[0], { error: "Messages from this plugin are turned off in Framey", code: "turned_off" });
  await refused(pending, "turned_off");
});

t("steam.notify: a picture, a press and how it comes go along by their names", async () => {
  const e = fresh();
  const more = { picture: "done.png", press: { page: "timers" }, sound: false, popup: false, duration: 8000 };
  e.plugin("lamp").steam.notify({ title: "Tea", ...more, told: "x", heard: "y", key: "z" }).catch(() => {});
  assert.deepStrictEqual(json(e.sent("steam_notify")[0].arg), { title: "Tea", ...more, pid: "lamp" }, "and nothing else");
});

t("steam.notify: a press on it is told to its own plugin, and opens one place", async () => {
  const e = fresh();
  const [lamp, clock] = [e.plugin("lamp"), e.plugin("clock")];
  const pressed = [];
  lamp.steam.notify({ title: "Tea", onPress: () => pressed.push("lamp") }).catch(() => {});
  const { told } = e.sent("steam_notify")[0].arg;
  assert.ok(/^[A-Za-z0-9_-]{1,40}$/.test(told));
  const press = (plugin, name) => e.window.__S.K.event("_core", "steam_press", { plugin, told: name });
  press("clock", told);
  press("lamp", "somethingelse");
  e.window.__S.K.event("lamp", "steam_press", { plugin: "lamp", told });
  assert.deepStrictEqual([pressed, e.sent("steam_notify").length], [[], 1]);
  press("lamp", told);
  assert.deepStrictEqual(pressed, ["lamp"]);
  assert.deepStrictEqual(json(e.sent("steam_notify")[1].arg), { heard: told, pid: "lamp" });
  await refused(clock.steam.open("library"), "not_pressed");
  lamp.steam.open("library").catch(() => {});
  await refused(lamp.steam.open("library"), "not_pressed");
  assert.strictEqual(e.sent("steam_open").length, 1);
});

t("steam.notify: only the last few messages are told of a press, and a mistake in one stops nothing", async () => {
  const e = fresh();
  const api = e.plugin("lamp");
  const pressed = [];
  for (let n = 0; n < 13; n++)
    api.steam.notify({ title: "Tea", onPress: () => { pressed.push(n); throw new Error("made up"); } }).catch(() => {});
  const names = e.sent("steam_notify").map(call => call.arg.told);
  for (const name of [names[0], names[12], names[12]]) e.window.__S.K.event("_core", "steam_press", { plugin: "lamp", told: name });
  assert.deepStrictEqual(pressed, [12, 12]);
});

t("steam.open: a page, a collection and a text go along by their names", async () => {
  const e = fresh();
  const api = e.plugin("lamp");
  for (const [place, more] of [["settings", { page: "storage" }], ["collection", { id: "uc-1" }], ["search", { text: "tea" }]]) {
    e.real(e.control("lamp"));
    api.steam.open(place, { ...more, address: "steam://run/42", anywhere: true }).catch(() => {});
    assert.deepStrictEqual(json(e.sent("steam_open").at(-1).arg), { place, ...more, pid: "lamp" }, "and nothing else");
  }
});

/* The page of a Decky plugin: a frame of its own in the part of Framey's page that belongs to it. */
const framed = (e, id) => {
  const frame = e.document.createElement("iframe");
  e.control(id).append(frame);
  const page = frame.contentWindow, button = page.document.body.appendChild(page.document.createElement("button"));
  const press = (by, person = true) => {
    const event = new page.MouseEvent("click", { bubbles: true, detail: 1, view: page });
    const hear = ev => by._pressed(person ? byPerson(ev) : ev); // Sending it out is what takes the browser's word away.
    page.addEventListener("click", hear, true);
    button.dispatchEvent(event);
    page.removeEventListener("click", hear, true);
    return event;
  };
  return press;
};

t("a press in the frame of a Decky plugin counts for that plugin, and only when a person made it", async () => {
  const e = fresh();
  const [decky, other] = [e.plugin("decky"), e.plugin("other")];
  const press = framed(e, "decky");
  press(decky, false);
  await refused(decky._toPlace({ address: "/library" }), "not_pressed");
  press(decky);
  await refused(other._toPlace({ address: "/library" }), "not_pressed");
  decky._toPlace({ address: "/library/app/42" }).catch(() => {});
  assert.deepStrictEqual(json(e.sent("steam_open")[0].arg), { address: "/library/app/42", pid: "decky" });
  await refused(decky._toPlace({ address: "/library" }), "not_pressed");
});

t("a press in a frame counts only while it happens, and only for the plugin whose page it is on", async () => {
  const e = fresh();
  const [lamp, clock] = [e.plugin("lamp"), e.plugin("clock")];
  const press = framed(e, "clock");
  const old = press(clock);
  await refused(lamp._toPlace({ address: "/library" }), "not_pressed");
  press(lamp);
  await refused(lamp._toPlace({ address: "/library" }), "not_pressed");
  e.wait(6000);
  clock._pressed(byPerson(old));
  await refused(clock._toPlace({ address: "/library" }), "not_pressed");
  lamp._pressed(byPerson(new e.window.MouseEvent("click", { detail: 1, view: e.window })));
  await refused(lamp._toPlace({ address: "/library" }), "not_pressed");
  assert.strictEqual(e.sent("steam_open").length, 0);
});

t("a missing part of Framey is a refusal with a code too", async () => {
  const e = fresh();
  const api = e.plugin("lamp");
  e.real(e.control("lamp"));
  const place = api.steam.open("library"), message = api.steam.notify({ title: "Tea" });
  e.answer(e.sent("steam_open")[0], { error: "fy_steam_places unavailable" });
  e.answer(e.sent("steam_notify")[0], { error: "fy_steam_messages unavailable" });
  await refused(place, "unavailable");
  await refused(message, "unavailable");
});

t("steam.open: a page that ended takes its listeners along and answers nobody", async () => {
  const without = fresh(undefined, ["fy-api.js"]);
  const e = fresh();
  assert.deepStrictEqual(e.heard(), [...without.heard(), "click", "keydown"].sort());
  const api = e.plugin("lamp");
  e.real(e.control("lamp"));
  const pending = api.steam.open("library");
  e.window.__S.K.dispose();
  await assert.rejects(pending);
  without.window.__S.K.dispose();
  assert.deepStrictEqual(e.heard(), without.heard());
});

run();
