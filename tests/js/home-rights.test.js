"use strict";
/* The switch "Administrator rights" in the window, with made-up answers: nothing here can give or take any. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { open, plugin, settle, watchPresses } = require("./home-fixture");

const ID = "night-clock";
const DOES = { en: "This one sets the headset's clock.", de: "Dieses stellt die Uhr." };
const off = { right: "service", does: DOES, on: false, has: false, waits: "", wrong: "", own: false };
const on = { ...off, on: true, has: true };
const asked = (env, method) => env.calls.filter(c => c.method === method).map(c => c.arg);
const look = async (t, answers) => {
	const env = await open(t, answers);
	watchPresses(env);
	env.real = true;
	return env;
};
const card = async (t, administrator, more = {}, answers = {}) => {
	const list = [plugin(ID, "Night Shift Clock", { has_page: false, administrator, ...more })];
	const env = await look(t, { list, ...answers });
	await env.press("Plugins");
	await env.press(/^Night Shift Clock/);
	return env;
};
const orange = env => env.document.querySelector(".fyh-rights .fyh-warn").textContent;
const toggle = env => env.find("Administrator rights", "switch");

test("the switch is off at first, and the warning beside it says what it does", async t => {
	const env = await card(t, off);
	assert.equal(toggle(env).getAttribute("aria-checked"), "false");
	assert.match(orange(env), /can change the system.*sets the headset's clock.*off now/);
	env.replies.admin_on = () => {
		env.replies.list = [plugin(ID, "Night Shift Clock", { has_page: false, administrator: on })];
		return { ok: ID };
	};
	env.real = false;
	await env.press("Administrator rights", "switch");
	assert.equal(asked(env, "admin_on").length, 0, "a script pressed it");
	env.real = true;
	await env.press("Administrator rights", "switch");
	assert.deepEqual(asked(env, "admin_on"), [ID], "one press, and no question after it");
	assert.equal(toggle(env).getAttribute("aria-checked"), "true");
	assert.match(orange(env), /can change the system.*Turning this off stops it at once/);
	await env.press("Administrator rights", "switch");
	assert.deepEqual(asked(env, "admin_off"), [ID]);
});

const everything = { right: "backend", does: {}, on: false, has: false, waits: "", wrong: "", own: false };

test("a plugin that runs as administrator says that it can then do everything", async t => {
	const env = await card(t, everything);
	assert.match(orange(env), /With this on, the plugin can do everything on this headset.*off now/);
	const now = await card(t, { ...everything, on: true, has: true });
	assert.match(orange(now), /can do everything on this headset.*Turning this off stops that at once/);
	const wrong = await card(t, { ...everything, wrong: "Its part with administrator rights did not start." });
	assert.match(orange(wrong), /can do everything on this headset/);
	assert.match(wrong.said(), /did not start/);
});

test("a plugin that stopped because it lacks them has the switch on its card, which says so", async t => {
	const env = await card(t, everything, { fail: { msg: "Permission denied, made up" } });
	assert.equal(toggle(env).getAttribute("aria-checked"), "false");
	assert.match(orange(env), /The plugin stopped\. It may not work without these rights.*can do everything on this headset/);
	assert.ok(env.find("Report"), "the reason is still in the report");
	env.replies.admin_on = { ok: ID };
	await env.press("Administrator rights", "switch");
	assert.deepEqual(asked(env, "admin_on"), [ID]);
});

test("without the App's part the same place says what to do, and goes on by itself", async t => {
	const env = await card(t, { ...off, on: true, waits: "app" });
	assert.match(orange(env), /password once.*Framey App.*by itself/);
	assert.equal(toggle(env).getAttribute("aria-checked"), "true");
	env.replies.admin_state = on;
	env.replies.list = [plugin(ID, "Night Shift Clock", { has_page: false, administrator: on })];
	env.clock.tick(4100);
	await settle();
	await settle();
	assert.match(orange(env), /Turning this off/);
	const list = await look(t, {
		list: [plugin(ID, "Night Shift Clock", { has_page: false, administrator: { ...off, on: true, waits: "app" } })],
	});
	await list.press("Plugins");
	assert.match(list.said(), /Waits for the Framey App/);
});

test("with Framey setup on the headset it says where that is, and names no computer", async t => {
	const waits = { ...off, on: true, waits: "setup" };
	const env = await card(t, waits);
	assert.match(orange(env), /password once.*\+ on Steam's bar, then Framey setup.*Update or repair.*by itself/);
	assert.doesNotMatch(orange(env), /computer|Framey App/);
	const list = await look(t, { list: [plugin(ID, "Night Shift Clock", { has_page: false, administrator: waits })] });
	await list.press("Plugins");
	assert.match(list.said(), /Waits for Framey setup/);
});

test("what went wrong stands under the warning, and what its own installer set up is said", async t => {
	const wrong = await card(t, { ...off, wrong: "Its part with administrator rights did not start." });
	assert.match(orange(wrong), /can change the system/);
	assert.match(wrong.said(), /did not start/);
	const own = await card(t, { ...off, own: true });
	assert.match(orange(own), /own installer.*Framey looks after/);
});

test("a plugin that Framey can give none shows the reason and no switch, also when it stopped", async t => {
	const refused =
		"It asks for administrator rights. Framey can give those only to plugins from Decky's ordinary list.";
	for (const more of [{}, { fail: { msg: "Permission denied, made up" } }]) {
		const env = await card(t, { right: "backend", does: {}, on: false, has: false, refused }, more);
		assert.equal(toggle(env), undefined);
		assert.ok(env.said().includes(refused));
		assert.equal(env.document.querySelector(".fyh-rights"), null, "it is no warning");
	}
});

test("a plugin that is off, broken or needs no rights shows no switch", async t => {
	for (const [administrator, more] of [
		[off, { enabled: false }],
		[off, { fail: { msg: "Made up" } }],
		[null, {}],
	]) {
		const env = await card(t, administrator, more);
		assert.equal(toggle(env), undefined);
	}
});

test("the Store shows the orange mark before the install, which is an ordinary one", async t => {
	const item = more => ({
		id: ID,
		name: "Night Shift Clock",
		version: "2.0.0",
		identity: "f".repeat(64),
		eligible: true,
		supported: true,
		administrator: { service: "root/clock.service", does: DOES },
		kind: "plugin",
		compat: { state: "ok" },
		...more,
	});
	const env = await look(t, { catalog_list: { rows: [item()], total: 1 }, catalog_install: { ok: ID } });
	await env.press("Store");
	await env.press(/^Night Shift Clock/);
	assert.match(env.said(), /Supported by Framey/);
	assert.match(orange(env), /off at first.*can change the system.*sets the headset's clock/);
	await env.press("Install");
	const [sent] = asked(env, "catalog_install");
	assert.ok(!("administrator" in sent), "installing gives no rights");
});

const strip = async (t, answers) => {
	const env = await look(t, answers);
	const box = env.window.document.body.appendChild(env.window.document.createElement("div"));
	const made = env.window.__S.K.rightsStrip(ID);
	box.append(made.box);
	await settle();
	return { env, made };
};
test("the switch stands above the plugin's own page too", async t => {
	const { made } = await strip(t, { admin_state: off, admin_on: { ok: ID } });
	assert.match(made.box.textContent, /Administrator rights.*can change the system/);
});

const REASON = "The part for administrator rights does not answer.";
test("an off that did not work shows the switch on, with the reason, and looks again by itself", async t => {
	const env = await card(t, { ...on, still: true, wrong: REASON });
	assert.equal(toggle(env).getAttribute("aria-checked"), "true");
	assert.match(orange(env), /not off yet.*still change the system.*tries again/);
	assert.match(env.said(), /does not answer/);
	env.replies.admin_state = off;
	env.replies.list = [plugin(ID, "Night Shift Clock", { has_page: false, administrator: off })];
	env.clock.tick(4100);
	await settle();
	await settle();
	assert.equal(toggle(env).getAttribute("aria-checked"), "false");
});

test("on, but its part did not start: the reason stands there too", async t => {
	const env = await card(t, { ...on, wrong: "Its part with administrator rights did not start." });
	assert.match(env.said(), /did not start/);
});

test("a no that the card does not hold is said: on the card and above the page", async t => {
	const busy = { busy: true, error: "Busy: another check or update is running" };
	const env = await card(t, off, {}, { admin_on: busy, admin_state: off });
	await env.press("Administrator rights", "switch");
	assert.equal(toggle(env).getAttribute("aria-checked"), "false");
	assert.match(env.said(), /another check or update is running/);
	const wrong = { ...off, wrong: REASON };
	const kept = await card(t, off, {}, { admin_on: { error: REASON }, admin_state: wrong });
	kept.replies.list = [plugin(ID, "Night Shift Clock", { has_page: false, administrator: wrong })];
	await kept.press("Administrator rights", "switch");
	assert.equal(kept.said().split("does not answer").length, 2, "once, not twice");
	const page = await strip(t, { admin_state: off, admin_on: busy });
	page.made.box.querySelector("[role=switch]").click();
	await settle();
	assert.match(page.env.document.body.textContent, /another check or update is running/);
});

test("above its page, and only for a plugin with a service, it says that no command is needed", async t => {
	const { made } = await strip(t, { admin_state: off });
	assert.match(made.box.textContent, /No command needed, just this switch/);
	const whole = await strip(t, { admin_state: everything });
	assert.match(whole.made.box.textContent, /can do everything on this headset.*off now/, "it does not say that it stopped");
	assert.doesNotMatch(whole.made.box.textContent, /command/);
	assert.doesNotMatch(orange(await card(t, off)), /command/);
});

test("when only a newer version can have them, the card offers the update that is there", async t => {
	const older = { ...off, wrong: "Update it first.", update: true };
	const env = await card(t, older);
	assert.equal(env.find("Update"), undefined);
	const ready = await card(t, older, {}, { update_news: { n: 1, plugins: [ID], store: [ID] } });
	assert.ok(ready.find("Update"), ready.said());
});
