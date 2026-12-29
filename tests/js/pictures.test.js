"use strict";
/* Tiles: a shape and a letter for every plugin, and its own picture once it has come. */
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { makeDom, TOK } = require("./harness");

const turns = async () => {
	for (let i = 0; i < 12; i++) await new Promise(resolve => setImmediate(resolve));
};
/* This browser cannot draw. A picture is as big as its address says, and drawing it gives an address of its own. */
const open = (t, { loads = () => true } = {}) => {
	const env = makeDom({
		loadFiles: ["fy-api.js", "fy-pictures.js"],
		before(window) {
			const image = window.HTMLImageElement.prototype;
			const side = at => ({
				get() {
					return Number((/(\d+)x(\d+)/.exec(this.src) || [])[at]) || 0;
				},
			});
			Object.defineProperty(image, "naturalWidth", side(1));
			Object.defineProperty(image, "naturalHeight", side(2));
			image.decode = function () {
				return Promise.resolve(loads(this.src)).then(good => {
					if (!good) throw new Error("cannot be read");
				});
			};
			window.HTMLCanvasElement.prototype.getContext = function () {
				return { drawImage: image => (this.drawn = image.src) };
			};
			window.HTMLCanvasElement.prototype.toDataURL = function () {
				return "data:image/webp,small-" + this.width + "x" + this.height + "-" + this.drawn.split(",")[1];
			};
		},
	});
	t.after(() => env.window.close());
	env.pictures = env.window.Framey._k(TOK).pictures;
	env.window.Framey.toggle();
	env.tile = (item, attach = true) => {
		const e = env.document.createElement("span");
		e.textContent = "L";
		if (attach) env.document.body.append(e);
		env.pictures.dress(e, item);
		return e;
	};
	env.asked = () => env.sent("picture").map(call => JSON.parse(JSON.stringify(call.arg)));
	env.reply = async value => {
		env.answer(env.sent("picture").at(-1), value);
		await turns();
	};
	env.shown = e => e.querySelector("img")?.getAttribute("src");
	return env;
};
const lamp = { id: "lamp", icon: "assets/icon.png" };
const BIG = "data:image/png,1280x800";

test("plugins with the same letter look different, and one plugin always looks the same", async t => {
	const env = open(t);
	const look = id => env.tile({ id }).querySelector("svg").outerHTML;
	const names = ["lamp", "lantern", "library", "lists", "light", "locker", "loop", "lab", "level", "layers"];
	assert.ok(new Set(names.map(look)).size >= 9);
	assert.equal(look("lamp"), look("lamp"));
	assert.equal(env.tile({ id: "lamp" }).textContent, "L");
	await turns();
	assert.deepEqual(env.asked(), []);
});

test("a plugin with an icon shows it, and the small copy is used again without asking", async t => {
	const env = open(t);
	const first = env.tile(lamp);
	await turns();
	assert.deepEqual(env.asked(), [{ plugin: "lamp" }]);
	assert.equal(env.shown(first), undefined);
	await env.reply({ url: "data:image/png,500x500" });
	assert.equal(env.shown(first), "data:image/webp,small-152x152-500x500");
	assert.equal(first.querySelector("img").alt, "");
	assert.equal(env.shown(env.tile(lamp)), env.shown(first));
	assert.equal(env.asked().length, 1);
});

test("whatever a 1.0 plugin has in that field, Framey only asks about a picture file", async t => {
	const env = open(t);
	for (const icon of [undefined, null, 5, {}, "", "battery", "icon.svg", "\u{1F50B}"]) env.tile({ id: "lamp", icon });
	await turns();
	assert.deepEqual(env.asked(), []);
});

test("Store pictures are asked for one at a time, and never for a card that is gone", async t => {
	const env = open(t);
	const card = id => env.tile({ id, store: { source: "decky_stable", id } });
	const [one, two, three] = ["a", "b", "c"].map(card);
	await turns();
	assert.deepEqual(env.asked(), [{ source: "decky_stable", id: "a" }]);
	two.remove();
	await env.reply({ url: BIG });
	assert.equal(env.shown(one), "data:image/webp,small-244x152-1280x800");
	assert.deepEqual(env.asked().slice(1), [{ source: "decky_stable", id: "c" }]);
	await env.reply({ none: "none" });
	assert.equal(env.shown(three), undefined);
	assert.equal(three.textContent, "L");
});

test("nothing is asked while the window is hidden, and it goes on when it is shown", async t => {
	const env = open(t);
	env.window.Framey.toggle();
	assert.equal(env.window.Framey.panelOpen, false);
	env.tile(lamp);
	await turns();
	assert.deepEqual(env.asked(), []);
	env.window.Framey.toggle();
	await turns();
	assert.deepEqual(env.asked(), [{ plugin: "lamp" }]);
});

test("no picture, an answer that is wrong and a picture that cannot be read all leave the tile", async t => {
	const env = open(t, { loads: src => !src.includes("broken") });
	const answers = [{ none: "bad" }, { error: "fy_pictures unavailable" }, null, { url: 5 }, { url: "data:,broken" }];
	answers.push({ url: "https://elsewhere.example/500x500" });
	for (const [at, answer] of answers.entries()) {
		const e = env.tile({ id: "p" + at, icon: "icon.png" });
		await turns();
		assert.equal(env.asked().length, at + 1);
		await env.reply(answer);
		assert.equal(e.querySelector("img"), null);
		assert.equal(e.textContent, "L");
	}
});

test("a refusal is not asked about again on every page, one that only has to wait is", async t => {
	const env = open(t);
	env.tile(lamp);
	await turns();
	await env.reply({ none: "bad" });
	env.tile(lamp);
	await turns();
	assert.equal(env.asked().length, 1);
	const other = { id: "other", icon: "icon.png" };
	env.tile(other);
	await turns();
	await env.reply({ none: "later" });
	env.tile(other);
	await turns();
	assert.equal(env.asked().length, 3);
});

test("only a limited number of small copies is kept", async t => {
	const env = open(t);
	for (let i = 0; i < 81; i++) {
		env.tile({ id: "p" + i, icon: "icon.png" });
		await turns();
		await env.reply({ url: "data:image/png,9x9" });
	}
	env.tile({ id: "p80", icon: "icon.png" });
	await turns();
	assert.equal(env.asked().length, 81);
	env.tile({ id: "p0", icon: "icon.png" });
	await turns();
	assert.equal(env.asked().length, 82);
});

test("an update or a reload asks for the picture again, and the old one is not shown meanwhile", async t => {
	const env = open(t);
	const load = () => {
		env.window.__bindFramey("lamp", "tok-lamp-0000", { name: "Lamp" }).register({ render() {} });
	};
	const show = async (item, answer) => {
		const before = env.asked().length,
			e = env.tile({ ...lamp, version: "1.0.0", ...item });
		assert.equal(env.shown(e), undefined);
		await turns();
		assert.equal(env.asked().length, before + 1);
		await env.reply(answer);
		return env.shown(e);
	};
	load();
	assert.match(await show({}, { url: "data:image/png,1x1" }), /1x1$/);
	assert.match(await show({ version: "1.0.1" }, { url: "data:image/png,2x2" }), /2x2$/);
	assert.equal(await show({ version: "1.0.1", icon: "new.png" }, { none: "bad" }), undefined);
	load();
	assert.match(await show({ version: "1.0.1", icon: "new.png" }, { url: "data:image/png,3x3" }), /3x3$/);
	assert.match(env.shown(env.tile({ ...lamp, version: "1.0.1", icon: "new.png" })), /3x3$/);
	const store = { source: "stable", id: "rain" };
	assert.match(await show({ id: "rain", store }, { url: "data:image/png,4x4" }), /4x4$/);
	assert.match(await show({ id: "rain", store, version: "2.0.0" }, { url: "data:image/png,5x5" }), /5x5$/);
	assert.deepEqual(env.asked().at(-1), store);
});

test("a picture that never finishes drawing does not hold up the others", async t => {
	const env = open(t, { loads: src => (src.includes("slow") ? new Promise(() => {}) : true) });
	const slow = env.tile({ id: "slow", icon: "icon.png" }),
		next = env.tile(lamp);
	await turns();
	await env.reply({ url: "data:image/png,slow" });
	assert.equal(env.asked().length, 1);
	env.clock.tick(10001);
	await turns();
	assert.equal(env.shown(slow), undefined);
	await env.reply({ url: "data:image/png,9x9" });
	assert.match(env.shown(next), /9x9$/);
	env.tile({ id: "slow", icon: "icon.png" });
	await turns();
	assert.equal(env.asked().length, 2, "it is not tried again on every page");
});

test("the large picture is made for its frame and is not kept", async t => {
	const env = open(t);
	const large = env.pictures.large({ source: "decky_stable", id: "a" });
	await turns();
	await env.reply({ url: BIG });
	assert.equal(await large, "data:image/webp,small-1072x670-1280x800");
	const none = env.pictures.large({ source: "decky_stable", id: "a" });
	await turns();
	assert.equal(env.asked().length, 2);
	await env.reply({ none: "later" });
	assert.equal(await none, "");
});
