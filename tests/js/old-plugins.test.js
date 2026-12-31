"use strict";
/* What a plugin made for Framey 1.0 finds in the page. Every piece of code in here that stands for such a plugin is made
   up, and uses the calls that the known ones and the 1.0 guide use. */
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { makeDom, TOK } = require("./harness");

const boot = (t, without = []) => {
	const env = makeDom({ loadFiles: ["fy-api.js", "fy-ui.js", "fy-pages.js"], without });
	t.after(() => env.window.close());
	env.FY = env.window.Framey;
	env.settle = () => new Promise(resolve => setImmediate(resolve));
	return env;
};
const draw = (env, id) => {
	const box = env.document.createElement("div");
	env.record(id).render(box, undefined);
	return box.textContent;
};

test("window.Framey and Framey are one object, which registers, calls and stays the same", async t => {
	const env = boot(t);
	env.loadOld(
		"lamp",
		`const loader = window.Framey;
		window.same = () => window.Framey === loader && Framey === loader;
		loader.register({ render(box) { box.textContent = "Lamp page"; } });
		loader.call("lamp", "start", { on: true }).then(r => (window.reply = r));`,
		{ short: "Glow" },
	);
	assert.equal(draw(env, "lamp"), "Lamp page");
	assert.equal(env.record("lamp").short, "Glow");
	const [call] = env.sent("start");
	assert.equal(call.plugin, "lamp");
	assert.equal(call.t, "tok-lamp-0000");
	env.answer(call, { ok: 1 });
	await env.settle();
	assert.deepEqual({ ...env.window.reply }, { ok: 1 });
	assert.equal(env.window.same(), true);
});

test("other plugins coming and going leave the object and the marks of an old one alone", t => {
	const env = boot(t);
	env.loadOld(
		"lamp",
		`const loader = window.Framey;
		const mark = document.createElement("span");
		mark.setAttribute("data-fy", "");
		document.documentElement.append(mark);
		window.active = () => mark.isConnected && window.Framey === loader;
		loader.register({ render() {} });`,
	);
	env.plugin("modern");
	assert.equal(env.window.active(), true);
	env.FY.dispose("modern", TOK);
	assert.ok(!env.record("modern") || env.record("modern").dead, "the other one has really ended");
	assert.equal(env.window.active(), true);
	env.plugin("modern");
	assert.throws(() => (env.window.Framey = {}), /read only/, "nobody can put another object in its place");
	assert.equal(env.window.active(), true);
});

test("a call may take as long as it likes", async t => {
	const env = boot(t);
	env.loadOld("lamp", `Framey.register({ render() {} }); Framey.call("lamp", "slow").then(r => (window.reply = r));`);
	env.clock.tick(3600000);
	await env.settle();
	assert.equal(env.window.reply, undefined, "no answer is made up");
	env.answer(env.sent("slow")[0], "late");
	await env.settle();
	assert.equal(env.window.reply, "late");
});

test("a long answer that comes in parts is put together", async t => {
	const env = boot(t);
	env.loadOld("lamp", `Framey.register({ render() {} }); window.ask = m => Framey.call("lamp", m).then(r => (window.reply = r));`);
	env.window.ask("one");
	const one = env.sent("one")[0];
	env.FY._part(one.gen, one.id, '{"text":"ab');
	env.FY._part("another start", one.id, "never");
	env.FY._part(one.gen, one.id, 'cd"}');
	env.answer(one, null);
	await env.settle();
	assert.equal(env.window.reply.text, "abcd");
	env.window.ask("two");
	const two = env.sent("two")[0];
	env.FY._part(two.gen, two.id, '{"text":');
	env.answer(two, { error: "it ended" });
	await env.settle();
	assert.equal(env.window.reply.error, "it ended");
});

test("numbers that JSON does not have arrive as in 1.0, and a text that looks like one stays a text", async t => {
	const env = boot(t);
	env.loadOld("lamp", `Framey.register({ render() {} }); window.ask = m => Framey.call("lamp", m).then(r => (window.reply = r));`);
	env.window.ask("one");
	const one = env.sent("one")[0];
	env.FY._part(one.gen, one.id, '{"n":[NaN,-Infinity,Infinity,1.5],"NaN":"NaN \\"Infinity\\" \\\\"');
	env.FY._part(one.gen, one.id, ',"no":null}');
	env.answer(one, null);
	await env.settle();
	const { n, NaN: text, no } = env.window.reply;
	assert.deepEqual([...n], [NaN, -Infinity, Infinity, 1.5]);
	assert.equal(text, 'NaN "Infinity" \\');
	assert.equal(no, null);
});

test("the list of plugins says who is there", t => {
	const env = boot(t);
	env.plugin("other");
	env.loadOld("lamp", `Framey.register({ render() {} }); window.there = id => Framey.plugins.some(p => p.id === id);`);
	assert.equal(env.window.there("lamp"), true);
	assert.equal(env.window.there("other"), true);
	assert.equal(env.window.there("gone"), false);
});

test("a name that changes later is the name shown", t => {
	const env = boot(t);
	env.loadOld("lamp", `window.mine = { name: "Lamp", render() {} }; Framey.register(window.mine);`, { short: "Lamp" });
	env.window.mine.name = "Lampe";
	env.window.mine.short = "Licht";
	assert.equal(env.record("lamp").name, "Lampe");
	assert.equal(env.record("lamp").short, "Licht");
	assert.equal(env.window.mine.id, undefined, "the plugin's own object is left alone");
});

test("registering more than once adds more pages", t => {
	const env = boot(t);
	env.loadOld(
		"lamp",
		`Framey.register({ name: "One", render() {} }); Framey.register({ name: "Two", render(box) { box.textContent = "second"; } });`,
	);
	const more = env.FY.panelPages();
	assert.deepEqual([...more].map(p => p.name), ["Two"]);
	const box = env.document.createElement("div");
	more[0].render(box);
	assert.equal(box.textContent, "second");
});

test("a page with an id of its own finds itself in the list, and the window shows it once", t => {
	const env = boot(t);
	env.loadOld("folder", `Framey.register({ id: "mine", name: "Mine", render() {} }); window.there = Framey.plugins.some(p => p.id === "mine" && p.name === "Mine");`);
	assert.equal(env.window.there, true);
	assert.deepEqual([...env.FY.plugins].filter(p => !p.dead).map(p => p.id), ["folder"]);
});

test("it can ask Framey what is installed, and change nothing", async t => {
	const env = boot(t);
	env.FY.call("_core", "list");
	assert.equal(env.sent("list").length, 0, "nobody may ask while there is no such plugin");
	env.loadOld("lamp", `Framey.call("_core", "list"); Framey.call("_core", "uninstall", "lamp").then(r => (window.no = r));`);
	await env.settle();
	assert.equal(env.sent("list").length, 1);
	env.FY.call("_core", "toggle");
	assert.equal(env.sent("toggle").length, 1, "it may open and close Framey");
	assert.equal(env.sent("uninstall").length, 0);
	assert.equal(env.window.no.error, "not authorized");
});

test("the list it gets is that of 1.0: the maker's names, and nothing about the person's own", async t => {
	const env = boot(t);
	env.loadOld("lamp", `Framey.call("_core", "list").then(r => (window.rows = r)); Framey.call("_core", "store").then(r => (window.shop = r));`);
	await env.settle();
	const row = { id: "clock", version: "1.0.0", enabled: true };
	env.answer(env.sent("list")[0], [
		{ ...row, name: "Bedroom", own_name: "Bedroom", maker_name: "Night Clock", maker: "example-maker" },
		{ id: "map", name: "Wrist Map", maker: "what its plugin.json says" },
	]);
	env.answer(env.sent("store")[0], { error: "No answer" });
	await env.settle();
	assert.deepEqual(JSON.parse(JSON.stringify(env.window.rows)), [
		{ ...row, name: "Night Clock" },
		{ id: "map", name: "Wrist Map", maker: "what its plugin.json says" },
	]);
	assert.equal(env.window.shop.error, "No answer");
});

test("a page that registers after a wait is taken in too", async t => {
	const env = boot(t);
	env.loadOld("lamp", `Promise.resolve().then(() => 0).then(() => 0).then(() => Framey.register({ id: "lamp", render() {} }));`);
	await env.settle();
	assert.ok(env.record("lamp"));
});

test("functions in its file can be used from its HTML, and constants of two files do not clash", t => {
	const env = boot(t);
	env.loadOld("a", `const size = 1; function pressA() { window.pressed = size; } Framey.register({ render() {} });`);
	env.loadOld("b", `const size = 2; Framey.register({ render() {} });`);
	env.window.eval("pressA()");
	assert.equal(env.window.pressed, 1);
});

test("what it registered before a mistake stays, and the mistake is told", t => {
	const env = boot(t);
	assert.throws(() => env.loadOld("lamp", `Framey.register({ render() {} }); missing.thing();`), /missing is not defined/);
	assert.ok(env.record("lamp"));
	env.loadOld("next", `Framey.register({ render() {} });`);
	assert.ok(env.record("next"));
});

test("a new plugin that is taken for an old one still gets its tools", t => {
	const env = boot(t);
	env.loadOld("new", `const api = Framey.register({ render() {}, dispose() { window.ended = 1; } }); window.api = api;`);
	assert.equal(env.window.api.id, "new");
	assert.equal(typeof env.window.api.call, "function");
	env.FY.dispose("new", TOK);
	assert.equal(env.window.ended, 1);
});

test("our starter example draws its page even if its maker left out the later fields", async t => {
	const env = boot(t);
	const source = readFileSync(join(__dirname, "../../examples/starter/main.js"), "utf8");
	env.loadOld("starter", source, { name: "Starter" });
	const box = env.document.createElement("div");
	env.document.body.append(box);
	env.record("starter").render(box, undefined);
	const words = JSON.parse(readFileSync(join(__dirname, "../../examples/starter/locales/en.json"), "utf8"));
	env.sent("locale").forEach(asked => env.answer(asked, { strings: words }));
	const [ask] = env.sent("get");
	assert.equal(ask.plugin, "starter");
	env.answer(ask, { enabled: true, level: 50, mode: "eco" });
	await env.settle();
	assert.ok(box.querySelector('[role="switch"]'), box.innerHTML.slice(0, 300));
});

test("a plugin for the new guide gets nothing of this", async t => {
	const env = boot(t);
	env.loadOld("lamp", `Framey.register({ render() {} });`);
	await env.settle();
	const handle = env.window.__bindFramey("modern", "tok-modern-0000", { name: "modern", api: 1 });
	const own = {
		render() {},
	};
	handle.register(own);
	assert.equal(handle.plugins, undefined);
	assert.throws(() => handle.register({ render() {} }), /already registered/);
	assert.ok(Object.isFrozen(own));
	env.FY.call("modern", "secret");
	assert.equal(env.sent("secret")[0].t, undefined, "no key of a new plugin is lent");
	assert.throws(() => env.FY._run("modern"), /did not expect/);
	assert.throws(() => env.FY._run("lamp"), /did not expect/, "each file runs once");
});

test("a page called like a part of Framey is its own page, and Framey's stays", t => {
	const env = boot(t);
	const names = ["modules", "settings", "store", "discover", "developer", "dev", "decky-store"];
	for (const name of names) {
		env.loadOld(name, `Framey.register({ render(box) { box.textContent = "Plugin " + Framey._meta.id; } });`);
		env.FY.open("#" + name);
		assert.doesNotMatch(env.document.body.textContent, /Plugin (?!tools)[a-z]/, "#" + name + " is still Framey's");
		assert.equal(draw(env, name), "Plugin " + name);
	}
	assert.throws(() => env.loadOld("core", "Framey.register({ render() {} });"), /reserved/);
	assert.throws(() => env.window.__bindFramey("store", "tok-other-0000", {}), /reserved|already in use/);
	env.FY.dispose("store", TOK);
	assert.ok(env.document.querySelector('[data-fy="core"]'), "what Framey drew itself is still there");
});

test("nobody can register from outside while no old plugin has run", t => {
	const env = boot(t);
	assert.throws(() => env.FY.register({ id: "x", render() {} }), /Only a plugin made for Framey 1\.0/);
});

test("without this part the window and new plugins work as before", async t => {
	const env = makeDom({ loadFiles: ["fy-api.js"], without: ["fy-old-plugins.js"] });
	t.after(() => env.window.close());
	assert.ok(env.plugin("modern"));
	env.window.Framey.call("modern", "x");
	assert.equal(env.sent("x")[0].t, undefined);
});
