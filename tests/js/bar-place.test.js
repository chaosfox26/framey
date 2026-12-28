"use strict";
// When Steam reshapes its bottom bar, the button's usual place is gone. Framey must still show
// a button and say why, or tell the loader that it cannot.
const assert = require("assert");
const { test } = require("node:test");
const { makeDom } = require("./harness");

const MINUTE = 60000;
const NOTE = "Steam's bar has changed. Framey's button is here for now.";

const boot = () => {
  const steam = { width: 1200, height: 96, hidden: false };
  const env = makeDom({
    before(window) {
      window.FY_ICON_URL = "icon.svg";
      Object.defineProperty(window, "innerWidth", { get: () => steam.width });
      Object.defineProperty(window, "innerHeight", { get: () => steam.height });
      Object.defineProperty(window.document, "hidden", { get: () => steam.hidden });
      window.Element.prototype.getBoundingClientRect = function () {
        if (this.classList.contains("fy-bb")) {
          const left = parseFloat(this.style.left) || 0;
          const top = parseFloat(this.style.top) || 0;
          return { left, top, right: left + 48, bottom: top + 48, width: 48, height: 48 };
        }
        const [left, width] = this.dataset.at ? this.dataset.at.split(" ").map(Number) : [0, steam.width];
        if (this.tagName === "IMG") return { left: 0, top: 0, right: 48, bottom: 48, width: 48, height: 48 };
        return { left, top: 0, right: left + width, bottom: steam.height, width, height: steam.height };
      };
      // As in the real bar: one element of Steam's covers the whole page, with its buttons in it.
      window.document.elementsFromPoint = (x, y) => {
        if (x < 0 || y < 0 || x >= steam.width || y >= steam.height) return [];
        const at = element => {
          const b = element.getBoundingClientRect();
          return x >= b.left && x < b.right && y >= b.top && y < b.bottom;
        };
        const root = window.document.querySelector("#popup_target");
        const button = [...window.document.querySelectorAll(".fy-bb")].filter(at);
        const steams = [...root.children].filter(at).concat(root, window.document.body, window.document.documentElement);
        return steam.buried ? steams.concat(button) : button.concat(steams);
      };
      window.document.elementFromPoint = (x, y) => window.document.elementsFromPoint(x, y)[0] || null;
      const reshaped = window.document.createElement("div");
      reshaped.id = "popup_target";
      window.document.body.append(reshaped);
    },
    loadFiles: ["bar.js"],
  });
  env.steam = steam;
  env.put = (left, width) => {
    const item = env.document.createElement("div");
    item.dataset.at = left + " " + width;
    env.document.querySelector("#popup_target").append(item);
    return item;
  };
  env.left = () => parseFloat(env.button().style.left);
  env.resize = async width => {
    env.steam.width = width;
    env.window.dispatchEvent(new env.window.Event("resize"));
    env.clock.tick(300);
    await env.settle();
  };
  env.button = () => env.document.querySelector(".fy-bb");
  env.told = () => env.sent("toggle").filter(call => call.arg && "place" in call.arg).map(call => call.arg.place);
  env.usualPlace = () => usual(env.window);
  env.settle = () => new Promise(resolve => setImmediate(resolve));
  env.close = () => {
    env.window.FYBar.dispose();
    env.window.close();
  };
  return env;
};

const usual = window => {
  const host = window.document.createElement("div");
  const avatar = window.document.createElement("img");
  avatar.className = "avatar";
  host.append(avatar, window.document.createElement("span"));
  window.document.body.append(host);
  return host;
};

test("without its usual place the button appears elsewhere on the bar after a minute, and says why", () => {
  const env = boot();
  try {
    env.clock.tick(MINUTE - 1);
    assert.equal(env.button(), null, "Steam may still be loading");
    assert.deepEqual(env.told(), []);
    env.clock.tick(1);
    const button = env.button();
    assert.ok(button, "a button to press");
    assert.equal(button.style.position, "fixed");
    assert.ok(button.textContent.includes(NOTE), button.textContent);
    assert.equal(button.getAttribute("aria-label"), NOTE);
    assert.deepEqual(env.told(), ["moved"]);
    button.click();
    const presses = env.sent("toggle").filter(call => "anchor_x" in call.arg);
    assert.equal(presses.length, 1, "it works like the usual button");
    env.clock.tick(10 * MINUTE);
    assert.equal(button.textContent, "Framey", "the note does not stay for ever");
    assert.equal(button.getAttribute("aria-label"), "Framey");
    assert.deepEqual(env.told(), ["moved"], "told once");
    assert.equal(env.clock.pending(), 0, "nothing keeps running");
  } finally { env.close(); }
});

test("it takes a spot that Steam leaves free", () => {
  const env = boot();
  try {
    env.put(1100, 100);  // A button of Steam's at the right edge.
    env.put(1030, 20);
    env.clock.tick(MINUTE);
    assert.ok(env.left() >= 0 && env.left() + 48 <= 1030, env.button().style.left);
    assert.deepEqual(env.told(), ["moved"]);
  } finally { env.close(); }
});

test("on a full bar it covers nothing of Steam's, and the loader is told", async () => {
  const env = boot();
  try {
    for (let left = 0; left < 1200; left += 60) env.put(left, 40);
    env.clock.tick(MINUTE);
    assert.equal(env.button(), null);
    assert.deepEqual(env.told(), ["missing"]);
    await env.settle();
    env.clock.tick(5 * MINUTE);
    assert.deepEqual(env.told(), ["missing"], "told once");
    assert.equal(env.clock.pending(), 0, "nothing keeps running");
  } finally { env.close(); }
});

test("when the bar becomes narrower the moved button stays inside it", async () => {
  const env = boot();
  try {
    env.clock.tick(MINUTE);
    await env.settle();
    env.clock.tick(1000);
    await env.resize(900);
    assert.ok(env.left() >= 0 && env.left() + 48 <= 900, env.button().style.left);
    const left = env.left();
    await env.resize(1200);
    assert.equal(env.left(), left, "it does not jump about without a reason");
    assert.deepEqual(env.told(), ["moved"]);
    env.clock.tick(MINUTE);
    assert.equal(env.clock.pending(), 0);
  } finally { env.close(); }
});

test("when Steam puts something under the moved button, the button makes room", async () => {
  const env = boot();
  try {
    env.clock.tick(MINUTE);
    await env.settle();
    env.clock.tick(1000);
    const item = env.put(1100, 100);
    await env.settle();
    env.clock.tick(300);
    assert.ok(env.left() + 48 <= 1100, env.button().style.left);
    env.steam.width = 1200;
    item.dataset.at = "0 1000";
    env.put(1000, 200);
    await env.settle();
    env.clock.tick(300);
    assert.equal(env.button(), null, "no free spot is left");
    assert.deepEqual(env.told(), ["moved", "missing"]);
    await env.settle();
    env.clock.tick(5 * MINUTE);
    assert.equal(env.clock.pending(), 0);
  } finally { env.close(); }
});

test("a button nobody could see is not left behind, and the loader is told", async () => {
  const env = boot();
  try {
    env.steam.buried = true;
    env.clock.tick(MINUTE);
    assert.equal(env.button(), null);
    assert.deepEqual(env.told(), ["missing"]);
    for (let look = 0; look < 5; look++) {
      await env.settle();
      env.clock.tick(MINUTE);
    }
    assert.deepEqual(env.told(), ["missing"], "told once");
    assert.equal(env.clock.pending(), 0);
  } finally { env.close(); }
});

test("when the usual place comes back the button goes there", async () => {
  const env = boot();
  try {
    env.clock.tick(MINUTE);
    const host = env.usualPlace();
    await env.settle();
    env.clock.tick(300);
    const button = env.button();
    assert.equal(host.children[1], button);
    assert.equal(button.style.position, "");
    assert.equal(button.getAttribute("aria-label"), "Framey");
    assert.equal(button.textContent, "Framey");
    assert.equal(env.document.querySelectorAll(".fy-bb").length, 1);
  } finally { env.close(); }
});

test("a bar that is ready in time never moves the button or tells anyone", async () => {
  const env = boot();
  try {
    env.clock.tick(MINUTE / 2);
    const host = env.usualPlace();
    await env.settle();
    env.clock.tick(MINUTE);
    assert.equal(host.children[1], env.button());
    assert.deepEqual(env.told(), []);
    assert.equal(env.clock.pending(), 0);
  } finally { env.close(); }
});

test("a bar that only hides its picture for a while is not a changed bar", async () => {
  const env = boot();
  try {
    const host = env.usualPlace();
    await env.settle();
    env.clock.tick(300);
    assert.equal(host.children[1], env.button());
    host.remove();  // For example while Steam shows its lock screen.
    await env.settle();
    env.clock.tick(5 * MINUTE);
    assert.equal(env.button(), null);
    assert.deepEqual(env.told(), []);
    assert.equal(env.clock.pending(), 0);
    env.usualPlace();
    await env.settle();
    env.clock.tick(300);
    assert.ok(env.button());
  } finally { env.close(); }
});

test("a small bar still gets a button", () => {
  const env = boot();
  try {
    env.steam.height = 40;
    env.clock.tick(MINUTE);
    assert.ok(env.button());
  } finally { env.close(); }
});

test("a hidden bar does nothing until it is shown", () => {
  const env = boot();
  try {
    env.steam.hidden = true;
    env.clock.tick(MINUTE);
    assert.equal(env.button(), null);
    assert.equal(env.clock.pending(), 0, "a hidden page does no work");
    assert.deepEqual(env.told(), []);
    env.steam.hidden = false;
    env.document.dispatchEvent(new env.window.Event("visibilitychange"));
    env.clock.tick(MINUTE);
    assert.ok(env.button());
    assert.deepEqual(env.told(), ["moved"]);
  } finally { env.close(); }
});

test("if Steam redraws the page, the moved button returns without telling again", async () => {
  const env = boot();
  try {
    env.clock.tick(MINUTE);
    env.button().remove();
    await env.settle();
    env.clock.tick(1000);
    assert.ok(env.button());
    assert.deepEqual(env.told(), ["moved"]);
  } finally { env.close(); }
});

test("leaving takes the moved button and its waits away", () => {
  const env = boot();
  env.clock.tick(MINUTE);
  env.window.FYBar.dispose();
  assert.equal(env.button(), null);
  assert.equal(env.clock.pending(), 0);
  env.window.close();
});
