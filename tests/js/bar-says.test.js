"use strict";
// When a press does not open Framey, the button is the only thing on screen that can say why.
const assert = require("assert");
const { test } = require("node:test");
const { makeDom } = require("./harness");

const WHY = "SteamVR did not answer. Press again.";
const [WIDTH, HEIGHT, LETTER, LINE] = [1200, 80, 8, 18];

// Steam's bar as on the headset: one element over all of it, with Steam's own buttons in it.
// An item is [left, top, width, height], and a fifth value for one with nothing to see or press.
const boot = (items = [], buttonLeft = 60) => {
  const seen = [];
  const env = makeDom({
    before(window) {
      window.FY_ICON_URL = "icon.svg";
      Object.defineProperty(window, "innerWidth", { value: WIDTH });
      Object.defineProperty(window, "innerHeight", { value: HEIGHT });
      const { document } = window;
      const rect = (left, top, width, height) => ({ left, top, width, height, right: left + width, bottom: top + height });
      const isLabel = element => element.tagName === "SPAN" && !!element.closest(".fy-bb");
      window.Element.prototype.getBoundingClientRect = function () {
        if (this.dataset.at) return rect(...this.dataset.at.split(" ").map(Number));
        if (this.closest(".fy-bb")) return rect(buttonLeft, 16, 48, 48);
        return this.tagName === "IMG" ? rect(8, 16, 48, 48) : rect(0, 0, WIDTH, HEIGHT);
      };
      Object.defineProperty(window.HTMLElement.prototype, "offsetWidth", {
        get() {
          if (isLabel(this)) seen.push(this.parentElement.className);
          return isLabel(this) ? this.textContent.length * LETTER + 12 : 48;
        },
      });
      Object.defineProperty(window.HTMLElement.prototype, "offsetHeight", { get() { return isLabel(this) ? LINE : 48; } });
      document.elementsFromPoint = (x, y) =>
        [...document.querySelectorAll("body *")].reverse().filter(element => {
          const b = element.getBoundingClientRect();
          return !isLabel(element) && x >= b.left && x < b.right && y >= b.top && y < b.bottom;
        }).concat(document.body, document.documentElement);
      document.elementFromPoint = (x, y) => document.elementsFromPoint(x, y)[0];
      const root = document.createElement("div");
      const avatar = document.createElement("img");
      avatar.className = "avatar";
      root.append(avatar, ...items.map(item => {
        const element = document.createElement("div");
        element.dataset.at = item.slice(0, 4).join(" ");
        element.style.cursor = item[4] ? "" : "pointer";
        return element;
      }));
      if (!items.length) root.append(document.createElement("b"));
      document.body.append(root);
    },
    loadFiles: ["bar.js"],
  });
  env.seen = seen;
  env.bar = env.window.FYBar;
  env.button = env.bar.button;
  env.label = () => {
    const label = env.button.querySelector("span");
    const width = label.textContent.length * LETTER + 12;
    const left = buttonLeft + 24 - width / 2 + parseFloat(label.style.getPropertyValue("--x"));
    const top = 60 + parseFloat(label.style.getPropertyValue("--y"));
    return { left, top, right: left + width, bottom: top + LINE };
  };
  env.close = () => { env.bar.dispose(); env.window.close(); };
  return env;
};
const inside = label => label.left >= 0 && label.right <= WIDTH && label.top >= 0 && label.bottom <= HEIGHT;
const covers = (label, [left, top, width, height]) =>
  label.left < left + width && label.right > left && label.top < top + height && label.bottom > top;

test("the reason is shown at the button for a while, as plain words", () => {
  const env = boot();
  try {
    env.bar.say(WHY);
    assert.equal(env.button.textContent, WHY);
    assert.equal(env.button.getAttribute("aria-label"), WHY);
    assert.ok(env.button.classList.contains("fy-note"), "shown without pointing at it");
    assert.ok(inside(env.label()), JSON.stringify(env.label()));
    env.clock.tick(15000);
    assert.equal(env.button.textContent, "Framey");
    assert.equal(env.button.getAttribute("aria-label"), "Framey");
    assert.ok(!env.button.classList.contains("fy-note"));
    env.bar.say("<b>x</b>");
    assert.equal(env.button.querySelector("b"), null);
  } finally { env.close(); }
});

test("the reason goes away as soon as Framey opens, and at the next press", () => {
  const env = boot();
  try {
    for (const next of [() => env.bar.set(true), () => env.button.click(), () => env.bar.busy(true)]) {
      env.bar.set(false);
      env.bar.say(WHY);
      next();
      assert.ok(!env.button.textContent.includes(WHY), env.button.textContent);
      assert.ok(!env.button.classList.contains("fy-note"));
      env.bar.busy(false);
      assert.equal(env.clock.pending(), 0, "nothing keeps running");
    }
    env.bar.say(WHY);
    env.bar.set(false);
    assert.equal(env.button.textContent, WHY, "nothing opened, so it stays");
  } finally { env.close(); }
});

test("the light that comes on at a press does not wipe the words Opening Framey", () => {
  const env = boot();
  try {
    env.bar.say(WHY);
    env.bar.busy(true);
    env.bar.set(true);
    assert.equal(env.button.textContent, "Opening Framey");
    env.bar.busy(false);
    assert.equal(env.button.textContent, "Framey");
  } finally { env.close(); }
});

test("the same reason twice in a row is shown as new", () => {
  const env = boot();
  try {
    env.bar.say(WHY);
    env.clock.tick(5000);
    env.seen.length = 0;
    env.bar.say(WHY);
    assert.ok(!env.seen[0].includes("fy-note"), "it is taken away first, so the browser starts it again");
    assert.ok(env.button.classList.contains("fy-note"));
    env.clock.tick(14000);
    assert.equal(env.button.textContent, WHY, "its own full time");
    env.clock.tick(1000);
    assert.equal(env.button.textContent, "Framey");
    const style = env.document.getElementById("fy-bar-style").textContent;
    assert.match(style, /\.fy-note>span\{[^}]*animation:fy-say /);
    assert.match(style, /@keyframes fy-say\{0%,\d+%\{opacity:0\}/, "a moment of nothing, then it lights up");
  } finally { env.close(); }
});

test("the reason does not cover Steam's own buttons", () => {
  const row = (from, to) => Array.from({ length: Math.floor((to - from) / 60) }, (_, n) => [from + n * 60, 16, 48, 48]);
  const bars = { "a row beside it": row(120, 600), "two rows": row(120, 420).concat(row(840, 1190)), "tall buttons": [[120, 0, 300, 80]] };
  for (const [name, items] of Object.entries(bars)) {
    const env = boot(items);
    try {
      env.bar.say(WHY);
      const label = env.label();
      assert.ok(inside(label), name + JSON.stringify(label));
      for (const item of items) assert.ok(!covers(label, item), name + ": " + JSON.stringify([label, item]));
      assert.ok(!covers(label, [8, 16, 48, 48]), name + ": the picture");
      assert.ok(!covers(label, [60, 16, 48, 40]), name + ": Framey's own button");
    } finally { env.close(); }
  }
});

// By Steam's files: tabs at the left, one empty element that takes the room that is left, and a
// tray with the buttons and the picture. The wrappers and the empty element are not worth sparing.
const steamsBar = leftTabs => {
  const start = leftTabs ? leftTabs * 80 + 15 : 0;
  const tabs = (from, count) => Array.from({ length: count }, (_, n) => [from + 80 * n, 0, 80, 80]);
  const buttons = [890, 950, 1070].map(left => [left, 16, 48, 48]).concat([[1130, 16, 60, 48]]);
  const wrappers = [[start, 0, 1200 - start, 80], [start, 0, 240, 80], [start + 240, 0, 630 - start, 80], [870, 0, 330, 80]];
  return { wrappers: wrappers.map(at => [...at, "empty"]), things: [...tabs(0, leftTabs), ...tabs(start, 3), ...buttons] };
};

test("in a bar built like Steam's the reason goes to the empty room", () => {
  for (const leftTabs of [0, 1, 2]) {
    const { wrappers, things } = steamsBar(leftTabs);
    const env = boot([...wrappers, ...things], 1010);
    try {
      env.bar.say(WHY);
      const label = env.label();
      assert.ok(inside(label));
      assert.deepEqual(things.filter(thing => covers(label, thing)), [], leftTabs + JSON.stringify(label));
    } finally { env.close(); }
  }
});

test("words and pictures of Steam's are spared even where they cannot be pressed", () => {
  for (const kind of ["text", "picture", "background"]) {
    const env = boot([[120, 0, 500, 80, "plain"]]);
    try {
      const item = env.document.querySelector("[data-at]");
      if (kind === "text") item.textContent = "12:30";
      if (kind === "background") item.style.backgroundImage = "url(x.png)";
      if (kind === "picture") {
        const picture = env.document.createElement("img");
        picture.dataset.at = "120 0 500 80";
        item.append(picture);
      }
      env.bar.say(WHY);
      assert.ok(!covers(env.label(), [120, 0, 500, 80]), kind + JSON.stringify(env.label()));
    } finally { env.close(); }
  }
});

test("after the reason the button is called what it was called before", () => {
  const env = boot();
  try {
    env.button.setAttribute("aria-label", "Framey, 2 updates");
    env.bar.say(WHY);
    env.bar.say(WHY);
    env.clock.tick(15000);
    assert.equal(env.button.getAttribute("aria-label"), "Framey, 2 updates");
    env.bar.say(WHY);
    env.button.setAttribute("aria-label", "Framey, 3 updates");
    env.clock.tick(15000);
    assert.equal(env.button.getAttribute("aria-label"), "Framey, 3 updates", "newer news stays");
  } finally { env.close(); }
});

test("on a full bar the reason is still shown, inside the bar", () => {
  const env = boot([[110, 0, 540, 80], [650, 0, 550, 80]]);
  try {
    env.bar.say(WHY);
    assert.ok(env.button.classList.contains("fy-note"));
    assert.ok(inside(env.label()), JSON.stringify(env.label()));
  } finally { env.close(); }
});

/* The next Framey's button, in a page where this was left "ago" milliseconds before. */
const nextButton = (ago, page) => {
  const env = boot();
  const calls = [];
  env.onCall(raw => calls.push(JSON.parse(raw)));
  if (ago !== null) env.window.sessionStorage.fyReopen = env.window.Date.now() - ago;
  if (page !== undefined) env.window.sessionStorage.fyReopenPage = page;
  env.bar.dispose();
  env.load("bar.js");
  env.asked = () => calls.filter(call => call.method === "toggle" && call.arg.again);
  return env;
};
test("after a restart from its window, Framey is asked once to open again", () => {
  const env = nextButton(8000);
  try {
    assert.equal(env.asked().length, 1);
    assert.ok(env.asked()[0].arg.anchor_x > 0 && env.asked()[0].arg.anchor_x < 0.2, "above the button");
    env.window.FYBar.dispose();
    env.load("bar.js");
    assert.equal(env.asked().length, 1, "not a second time");
  } finally {
    env.window.FYBar.dispose();
    env.window.close();
  }
});
test("the page where the person was goes along, once", () => {
  for (const [page, sent] of [["#home", "#home"], ["", ""], [undefined, ""]]) {
    const env = nextButton(8000, page);
    try {
      assert.equal(env.asked()[0].arg.page, sent);
      assert.equal(env.window.sessionStorage.fyReopenPage, undefined);
    } finally {
      env.window.FYBar.dispose();
      env.window.close();
    }
  }
});
test("nothing opens by itself after an ordinary start, or long after such a restart", () => {
  for (const ago of [null, 180000, -5000]) {
    const env = nextButton(ago);
    try {
      assert.equal(env.asked().length, 0);
      assert.equal(env.window.sessionStorage.fyReopen, undefined);
    } finally {
      env.window.FYBar.dispose();
      env.window.close();
    }
  }
});
