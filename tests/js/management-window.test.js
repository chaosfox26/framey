"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { boot: bootWindow, settle, FILES } = require("./window-fixture");
const plain = value => JSON.parse(JSON.stringify(value));
const plugins = count =>
	Array.from({ length: count }, (_, i) => ({
		id: "p" + i,
		name: "Plugin " + i,
		version: "1.0",
		enabled: true,
		compat: { badge: "ok" },
		commit: "a".repeat(40),
	}));
const boot = (over = {}, files) =>
	bootWindow(
		{
			list: plugins(80),
			store: [],
			state_get: { order: [], sort: "custom", hidden: [], frozen: {} },
			status: {},
			maint_prefs: {},
			maint_get: { records: {} },
			...over,
		},
		files,
	);
const openPlugin = async (over, name = "Plugin 1") => {
	const c = boot({ list: plugins(3), ...over });
	await c.open("#modules");
	await c.click(name);
	return c;
};

test("the list shows six plugins a page, each with its state and its own switch", async () => {
	const c = boot({ list: [{ ...plugins(1)[0], enabled: false }, ...plugins(8).slice(1)], disable: { ok: true } });
	await c.open("#modules");
	assert.equal(c.title(), "Plugin tools");
	assert.equal(c.box().querySelectorAll(".fyp-row").length, 5);
	assert.ok(c.control("Search your plugins"));
	assert.match(c.text(), /Turned off/);
	assert.match(c.text(), /1 of 2/);
	await c.click("Plugin 6 on or off");
	assert.equal(c.sent("disable")[0].arg, "p6");
	assert.match(c.text(), /2 of 2/);
	c.close();
});
test("what a search finds comes right under the field, before any warning", async () => {
	const c = boot({ state_get: { order: [], sort: "custom", hidden: [], frozen: {}, safe: true } });
	await c.open("#modules");
	const parts = () => [...c.box().querySelector(".fyp-body").children].map(e => e.className);
	assert.match(parts()[1], /fyp-warn/, "without a search the warning comes first");
	await c.type("Search your plugins", "p79");
	assert.match(parts()[0], /fyp-field/);
	assert.match(parts()[1], /fyp-line/);
	assert.match(parts()[2], /fyp-warn/, "the warning is still there");
	await c.type("Search your plugins", "zebra");
	assert.match(c.box().querySelector(".fyp-body").children[1].textContent, /No plugin matches/);
	c.close();
});
test("the empty space around the search field counts, so no plugin ends up under the buttons", async () => {
	const c = boot();
	const page = c.d.defaultView.HTMLElement.prototype;
	Object.defineProperty(page, "clientHeight", { configurable: true, get: () => 240 });
	Object.defineProperty(page, "offsetHeight", {
		configurable: true,
		get() {
			return this.matches(".fyp-field") ? 64 : this.matches(".fyp-line") ? 84 : 0;
		},
	});
	await c.open("#modules");
	assert.equal(c.d.defaultView.getComputedStyle(c.control("Search your plugins")).marginTop, "10px");
	/* 10 + 64 + 10 for the field leaves 156 of 240, which is room for one plugin of 84 and not for two. */
	assert.equal(c.box().querySelectorAll(".fyp-line").length, 1);
	c.close();
});
test("search finds any plugin, and says so when nothing matches", async () => {
	const c = boot();
	await c.open("#modules");
	await c.type("Search your plugins", "p79");
	assert.ok(c.control("Plugin 79"));
	assert.equal(c.d.activeElement, c.control("Search your plugins"));
	await c.type("Search your plugins", "zebra");
	assert.match(c.text(), /No plugin matches "zebra"\./);
	assert.doesNotMatch(c.text(), /No plugins yet|installed/);
	c.close();
	const empty = boot({ list: [] });
	await empty.open("#modules");
	assert.match(empty.text(), /No plugins yet/);
	assert.equal(empty.control("Search your plugins"), undefined);
	empty.close();
});
test("every action has its own name, and only one button on a screen is filled", async () => {
	const c = await openPlugin({ list: [{ ...plugins(2)[1], fail: { what: "backend", msg: "It crashed" } }] });
	assert.match(c.text(), /It crashed/);
	for (const name of ["Versions", "Reload", "Remove", "More options"]) assert.ok(await c.find(name), name);
	assert.equal(c.filled().length, 1);
	assert.equal(c.control("Run action"), undefined);
	await c.click("Remove");
	assert.deepEqual(
		c.filled().map(e => [e.textContent, e.classList.contains("fyp-stop")]),
		[["Remove", true]],
	);
	assert.ok(!c.control("Cancel").classList.contains("fyp-stop"));
	assert.equal(c.d.activeElement, c.control("Cancel"));
	c.close();
});
test("deleting data asks twice and sends the exact choice", async () => {
	const c = await openPlugin({ uninstall: { ok: true } });
	await c.click("Remove");
	await c.click("Remove and delete data");
	assert.equal(c.sent("uninstall").length, 0);
	await c.click("Delete everything");
	assert.deepEqual(plain(c.sent("uninstall")[0].arg), { id: "p1", purge: true });
	c.close();
	const keep = await openPlugin({ uninstall: { ok: true } });
	await keep.click("Remove");
	await keep.click("Remove");
	assert.deepEqual(plain(keep.sent("uninstall")[0].arg), { id: "p1", purge: false });
	keep.close();
});
test("checking says so in words, then offers the update it found with its real version", async () => {
	let release;
	const c = await openPlugin({
		check: () =>
			new Promise(r => {
				release = r;
			}),
		update: { ok: "p1", version: "2.0" },
	});
	assert.equal(c.control("Update"), undefined);
	await c.click("Check for updates");
	assert.match(c.text(), /Checking\.\.\./);
	assert.notEqual(c.box().firstChild.style.opacity, "0.5");
	release({ checked: { p1: { state: "update", latest: "2.0", notes: "Faster" } } });
	await settle();
	await c.click("Update");
	assert.match(c.text(), /1\.0 to v?2\.0/);
	assert.doesNotMatch(c.text(), /unknown/);
	await c.click("Install");
	assert.match(c.text(), /Updated Plugin 1/);
	c.close();
});
test("technical details keep every character of long values", async () => {
	const long = "start " + "detail ".repeat(400) + "FINAL EVIDENCE";
	const c = await openPlugin({ maint_get: { records: { p1: { label: "recent", reason: long } } } });
	await c.click("More options");
	await c.click("Technical details");
	assert.ok((await c.all()).includes(long));
	c.close();
});
test("all companions and all maintenance batches are reachable", async () => {
	const c = await openPlugin({
		list: [{ ...plugins(2)[1], companions: Array.from({ length: 8 }, (_, i) => ({ name: "Helper " + i })) }],
	});
	await c.click("More options");
	assert.ok(await c.find("Download Helper 7"));
	c.close();
	const many = boot();
	await many.open("#modules");
	assert.deepEqual(
		many.sent("maint_get").map(x => x.arg.ids.length),
		[64, 16],
	);
	many.close();
});
test("looking at progress and going back keeps an update running to its result", async () => {
	let release;
	const c = await openPlugin({
		check: { checked: { p1: { state: "update", latest: "2.0" } } },
		update: () =>
			new Promise(r => {
				release = r;
			}),
	});
	await c.click("Check for updates");
	await c.click("Update");
	await c.click("Install");
	assert.match(c.text(), /You can go back/);
	c.env.event("_core", "progress", {
		job: "one",
		stage: "download",
		label: "Full download stage evidence",
		state: "running",
		index: 1,
		total: 2,
	});
	assert.match(c.text(), /Full download/);
	await c.click("Progress details");
	await c.click("Back");
	release({ ok: "p1", version: "2.0" });
	await settle();
	assert.match(c.text(), /Updated Plugin 1/);
	assert.ok(c.control("Back"));
	c.close();
});
test("leaving a plugin ignores a late reply, keeps the search and still reports a failure", async () => {
	let release;
	const c = boot({
		reload_one: () =>
			new Promise(r => {
				release = r;
			}),
	});
	await c.open("#modules");
	await c.type("Search your plugins", "p79");
	await c.click("Plugin 79");
	await c.click("Reload");
	await c.click("Back");
	assert.equal(c.control("Search your plugins").value, "p79");
	const before = c.text();
	release({ error: "It did not start" });
	await settle();
	assert.equal(c.text(), before);
	assert.match(c.toasts(), /It did not start/);
	c.close();
});
test("results of a large update stay complete when the page opens again", async () => {
	const c = boot({
		batch_plan: {
			items: plugins(70).map(p => ({ id: p.id, name: p.name, eligible: true, from: "1", to: "2" })),
		},
		batch_apply: { results: plugins(70).map(p => ({ id: p.id, name: p.name, state: "ok", to: "2" })) },
	});
	await c.open("#modules");
	await c.click("More");
	await c.click("Update all");
	await c.click("Update 70");
	assert.match(await c.all(), /Plugin 69/);
	await c.open("#settings:support");
	await c.open("#modules");
	assert.match(await c.all(), /Plugin 69/);
	assert.ok(JSON.parse(c.env.window.sessionStorage.fyRes).rows.length <= 32);
	c.close();
});
test("a failed action keeps its whole error on the plugin's page and in the details", async () => {
	const error = "Lifecycle error " + "evidence ".repeat(100) + "FINAL FAILURE";
	const c = await openPlugin({ reload_one: { error, stage: "verify-package" } });
	await c.click("Reload");
	assert.ok((await c.all()).includes("FINAL FAILURE"));
	await c.click("More options");
	await c.click("Technical details");
	assert.match(await c.all(), /verify-package/);
	c.close();
});
test("content that arrives late takes focus from Close, but not from a control in use", async () => {
	const c = boot({ list: plugins(3) });
	c.FY.open("#modules");
	assert.equal(c.d.activeElement, c.control("Close"));
	await settle();
	assert.equal(c.d.activeElement, c.control("Plugin 0"));
	c.close();
});
test("Back leaves the plugin first, and the page still works without the window look", async () => {
	const c = await openPlugin();
	await c.click("Back");
	assert.equal(c.title(), "Plugin tools");
	assert.ok(c.control("Plugin 0"));
	c.close();
	const bare = boot({}, FILES);
	bare.K.singleWindow = () => false;
	await bare.open("#modules");
	assert.match(bare.text(), /Plugin 0/);
	bare.close();
});
test("a plugin that stopped can be checked for a newer version, and is offered the one it finds", async () => {
	const broken = { ...plugins(2)[1], fail: { what: "backend", msg: "It crashed" } };
	const c = boot({
		list: [plugins(1)[0], broken],
		check: { checked: { p1: { state: "update", latest: "2.0.0" } } },
	});
	await c.open("#modules");
	await c.click("Plugin 1");
	assert.equal(c.filled()[0].textContent, "Repair");
	await c.click("Check for updates");
	assert.equal(c.filled()[0].textContent, "Update");
	assert.match(await c.all(), /2\.0\.0/);
	assert.ok(await c.find("Repair"), "the same version can still be installed again");
	await c.click("Back");
	assert.match(c.control("Plugin 1").getAttribute("aria-label"), /[Ss]topped.*2\.0\.0/);
	await c.click("Plugin 1");
	await c.click("Update");
	assert.match(c.text(), /1\.0 to v?2\.0\.0/);
	c.close();
});
/* Gives rows and texts a height, which the stand-in window does not have, so that a page can fill up. */
const measured = c =>
	Object.defineProperty(c.d.defaultView.HTMLElement.prototype, "offsetHeight", {
		configurable: true,
		get() {
			return this.matches(".fyp-text") ? 120 : this.matches(".fyp-row,.fyp-line") ? 84 : 0;
		},
	});
test("Back returns to the page and the row of the list you left; a plugin opened anew starts on page one", async () => {
	const c = boot({ list: plugins(40).map(p => ({ ...p, pending: true })) });
	let given;
	const real = c.K.setPageNavigation;
	c.K.setPageNavigation = value => ((given = value), real(value));
	await c.open("#modules");
	c.control("Plugin 0").focus();
	(await c.find("Plugin 17")).focus();
	await c.click("Plugin 17");
	await c.click("Next page");
	/* What Escape does in the window: Back, while the focus is still on the page. */
	given.onBack();
	await settle();
	assert.equal(c.title(), "Plugin tools");
	assert.match(c.text(), /4 of 7/);
	assert.equal(c.d.activeElement, c.control("Plugin 17"));
	await c.click("Plugin 17");
	assert.match(c.text(), /1 of 2/);
	await c.click("Back");
	assert.match(c.text(), /4 of 7/);
	c.close();
});
test("More options starts on its first page, and Back from it returns to where it was opened", async () => {
	const c = boot({ list: [plugins(1)[0], { ...plugins(2)[1], fail: { what: "backend", msg: "It crashed" } }] });
	measured(c);
	await c.open("#modules");
	await c.click("Plugin 1");
	await c.find("More options");
	assert.match(c.text(), /2 of 2/);
	await c.click("More options");
	assert.match(c.text(), /1 of 2/);
	await c.click("Back");
	assert.match(c.text(), /2 of 2/);
	assert.ok(c.control("More options"));
	c.close();
});
test("Move up stays under your finger until the plugin is first, and says where the plugin is", async () => {
	const order = [0, 1, 2, 3].map(i => "p" + i);
	const c = boot({
		list: plugins(4),
		state_get: () => ({ order, sort: "custom", hidden: [], frozen: {} }),
		mod_order: ({ id, delta }) => {
			const at = order.indexOf(id);
			order.splice(at, 1);
			order.splice(at + delta, 0, id);
			return { order, sort: "custom", hidden: [], frozen: {} };
		},
	});
	await c.open("#modules");
	await c.click("Plugin 3");
	await c.click("More options");
	assert.match(c.text(), /4 of 4/);
	c.control("Move up").focus();
	for (const place of ["3 of 4", "2 of 4", "1 of 4"]) {
		await c.click("Move up");
		assert.ok(c.text().includes(place), place);
		assert.equal(c.d.activeElement, c.control("Move up"));
	}
	/* One press too many does nothing: the focus must not have slipped to Move down. */
	c.d.activeElement.click();
	await settle();
	assert.equal(c.sent("mod_order").length, 3);
	await c.click("Back");
	assert.ok(c.control("Reload"));
	c.close();
});
test("a failed move says why on the page it was pressed on", async () => {
	const c = await openPlugin({ mod_order: { error: "The disk is full" } });
	await c.click("More options");
	await c.click("Move up");
	assert.ok(c.control("Move up"));
	assert.match(c.text(), /The disk is full/);
	c.close();
});
test("the focus stays on the page arrows when the window is measured again", async () => {
	const c = boot({ list: plugins(40) });
	await c.open("#modules");
	let given;
	const real = c.K.setPageNavigation;
	c.K.setPageNavigation = value => ((given = value), real(value));
	await c.type("Search your plugins", "plugin");
	await c.click("Next page");
	c.control("Next page").focus();
	given.onLayout();
	assert.equal(c.d.activeElement, c.control("Next page"));
	assert.match(c.text(), /2 of 7/);
	c.close();
});
test("keeping an older version of a plugin asks before it deletes the newer copy", async () => {
	const c = await openPlugin({
		list: [plugins(1)[0], { ...plugins(2)[1], held: true }],
		finish: { ok: true },
	});
	await c.click("Keep this version");
	assert.match(c.text(), /delete the kept copy/i);
	assert.equal(c.d.activeElement, c.control("Cancel"));
	await c.click("Cancel");
	assert.equal(c.sent("finish").length, 0);
	await c.click("Keep this version");
	await c.click("Keep this version");
	assert.equal(c.sent("finish").length, 1);
	c.close();
});
test("a plugin without a source names the way to install another one that this window really has", async () => {
	const c = await openPlugin({ list: [plugins(1)[0], { ...plugins(2)[1], nosource: "Installed from a file" }] });
	assert.doesNotMatch(await c.all(), /field below/);
	assert.match(c.text(), /More, then Install from a link/);
	await c.click("Back");
	await c.click("More");
	assert.ok(await c.find("Install from a link"));
	c.close();
});
