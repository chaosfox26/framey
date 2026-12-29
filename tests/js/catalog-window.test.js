"use strict";
const assert = require("assert");
const { boot, description, entry, rowsFrom, run, wait } = require("./catalog-window-fixture.cjs");
const tests = [];
const t = (name, run) => tests.push([name, run]);

t("four plugins a page, each saying what is known about it, with no scrolling or panel pager", async () => {
	const c = boot(false, { catalog_list: arg => rowsFrom(arg, 512) });
	await c.open();
	assert.equal(c.box.querySelectorAll("[data-catalog-result]").length, 4);
	assert.match(c.text(), /1 of 128/);
	assert.match(c.text(), /Should work/);
	assert.equal(c.box.querySelectorAll("select,input").length, 0, "no small native controls on the list");
	assert.equal(c.navCalls, 0, "the window has its own pager");
	assert.equal(c.last("catalog_list").limit, 50, "the look does not change what is asked for");
	assert.equal(c.filled(), 0);
});

t("every plugin can be reached, also past the first fifty", async () => {
	const c = boot(true, { catalog_list: arg => rowsFrom(arg, 58) });
	await c.open();
	const seen = new Set();
	for (;;) {
		c.box.querySelectorAll("[data-catalog-result]").forEach(e => seen.add(e.getAttribute("aria-label")));
		const next = c.find("Next page");
		if (!next || next.hidden) break;
		await c.click("Next page");
	}
	assert.equal(seen.size, 58);
	for (let n = 0; n < 14; n++) await c.click("Previous page");
	assert.ok(c.has("Details: Entry 0"));
});

t("search has its own screen and sends nothing until Search is pressed", async () => {
	const c = boot();
	await c.open();
	const before = c.sent("catalog_list").length;
	await c.click("Search");
	assert.equal(c.w.document.activeElement, c.box.querySelector("input"));
	c.type("last-module");
	assert.equal(c.sent("catalog_list").length, before);
	assert.equal(c.filled(), 1);
	await c.click("Search");
	assert.equal(c.last("catalog_list").query, "last-module");
	assert.ok(c.has("Details: Module first"));
});

t("a list that arrives while someone types does not take the words away", async () => {
	const first = wait();
	const c = boot(false, { catalog_list: arg => (arg.query ? { rows: [], total: 0 } : first.reply) });
	await c.open();
	await c.click("Search");
	c.type("half a wo");
	const field = c.box.querySelector("input");
	await first.answer({ rows: [entry("first")], total: 1, origin: "downloaded" });
	assert.equal(c.box.querySelector("input"), field);
	assert.equal(field.value, "half a wo");
	await c.click("Back");
	assert.ok(c.has("Details: Module first"), "the list that arrived is there afterwards");
});

t("details to install: a review comes first, Cancel is chosen, and one button is filled", async () => {
	const c = boot();
	await c.open();
	await c.click("Details: Module first");
	assert.match(c.text(), /Should work on this headset/);
	assert.match(c.text(), /Nobody has recorded a test in VR/);
	assert.ok(!/tested in vr|working on this headset/i.test(c.text().replace(/Nobody has recorded a test in VR/, "")));
	assert.equal(c.filled(), 1);
	c.find("Install Module first").focus();
	await c.click("Install Module first");
	assert.equal(c.sent("catalog_install").length, 0);
	assert.match(c.text(), /Install it only if you trust where it comes from/);
	assert.equal(c.w.document.activeElement, c.find("Cancel"));
	assert.equal(c.filled(), 1);
	await c.click("Install");
	assert.deepEqual(c.last("catalog_install"), { id: "first", identity: "first", source: "stable", confirm: true });
	assert.equal(c.navCalls, 0);
});

t("long words are complete in the reader, and Escape leads back one screen at a time", async () => {
	const c = boot();
	await c.open();
	await c.click("Details: Module first");
	await c.click("Read details");
	assert.ok(c.has("Read: Name"));
	while (!c.has("Read: Description")) await c.click("Next page");
	c.find("Read: Description").focus();
	await c.click("Read: Description");
	assert.equal(c.box.querySelector("[data-catalog-reader]").textContent, description);
	c.find("Back").focus();
	await c.press("Escape");
	assert.ok(c.has("Read: Description"));
	assert.equal(c.w.document.activeElement, c.find("Read: Description"), "back on the row that was opened");
	await c.press("Escape");
	assert.ok(c.has("Install Module first"));
	await c.press("Escape");
	assert.ok(c.has("Details: Module first"));
});

t("a report names the plugin on screen, and a preview that fails is said", async () => {
	const c = boot(false, { report: () => Promise.reject(new Error("preview failed")) });
	await c.open();
	await c.click("Details: Module first");
	await c.click("Read details");
	while (!c.has("Report to Framey")) await c.click("Next page");
	await c.click("Report to Framey");
	assert.equal(c.reports[0].plugin.name, "Module first");
	assert.match(c.text(), /report preview could not be opened/);
});

t("a plugin that does not fit says why and cannot be installed", async () => {
	const c = boot(false, {
		catalog_details: () => ({
			entry: entry("first", {
				eligible: false,
				compatibility: { status: "incompatible", reason: "Unsupported architecture" },
			}),
			origin: "downloaded",
		}),
	});
	await c.open();
	await c.click("Details: Module first");
	assert.match(c.text(), /Won't work on this headset/);
	assert.match(c.text(), /Unsupported architecture/);
	assert.ok(!c.has("Install Module first"), "no button that does nothing");
	assert.equal(c.filled(), 0);
	assert.equal(c.sent("catalog_install").length, 0);
});

t("an old search reply cannot replace a newer one", async () => {
	const older = wait(),
		newer = wait();
	const c = boot(false, {
		catalog_list: arg =>
			({ older: older.reply, newer: newer.reply })[arg.query] || { rows: [entry("first")], total: 1 },
	});
	await c.open();
	await c.search("older");
	await c.search("newer");
	await newer.answer({ rows: [entry("newer")], total: 1, origin: "downloaded" });
	await older.answer({ rows: [entry("older")], total: 1, origin: "downloaded" });
	assert.ok(c.has("Details: Module newer"));
	assert.ok(!c.has("Details: Module older"));
});

t("details that arrive late cannot replace another plugin's page", async () => {
	const first = wait();
	const c = boot(false, {
		catalog_list: () => ({ rows: [entry("first"), entry("second")], total: 2, origin: "downloaded" }),
		catalog_details: arg => (arg.id === "first" ? first.reply : { entry: entry(arg.id), origin: "downloaded" }),
	});
	await c.open();
	await c.click("Details: Module first");
	await c.click("Back");
	await c.click("Details: Module second");
	await first.answer({ entry: entry("first"), origin: "downloaded" });
	assert.ok(c.has("Install Module second"));
	assert.ok(!c.has("Install Module first"));
});

t("a custom catalog is saved before it is shown, and a problem saving it is said", async () => {
	const saved = wait();
	const c = boot(false, {
		catalog_sources: arg => (arg.source === "custom" ? saved.reply : { source: { id: "stable" } }),
	});
	await c.open();
	const lists = c.sent("catalog_list").length;
	await c.click("Filters");
	await c.click("Source");
	await c.click("Custom");
	assert.match(c.text(), /Enter a custom catalog URL/);
	await c.click("Custom catalog URL");
	c.type("https://example.com/list.json");
	await c.click("Apply source");
	assert.match(c.text(), /Saving catalog source/);
	assert.equal(c.sent("catalog_list").length, lists);
	await saved.answer({ error: "Example address refused" });
	assert.match(c.text(), /Example address refused/);
	assert.equal(c.sent("catalog_list").length, lists, "a catalog that was not saved is not loaded");
});

t("a list that fails can be tried again, and an old list says so", async () => {
	let broken = true;
	const c = boot(false, {
		catalog_list: () =>
			broken
				? { error: "Example outage", code: "offline" }
				: { rows: [entry("first")], total: 1, origin: "cache", stale: true },
	});
	await c.open();
	assert.match(c.text(), /could not be loaded/);
	assert.match(c.text(), /Example outage/);
	assert.equal(c.filled(), 1);
	broken = false;
	await c.click("Retry");
	assert.match(c.text(), /Saved list/);
	await c.click("Refresh");
	assert.equal(c.last("catalog_list").refresh, true);
});

t("why nothing can be installed from a list is said once on a plugin's page", async () => {
	const held = { origin: "cache", stale: true, hold: { reason: "old", message: "Made-up reason to wait." } };
	const c = boot(false, {
		catalog_list: () => ({ rows: [entry("first")], total: 1, ...held }),
		catalog_details: () => ({ entry: entry("first"), ...held }),
	});
	await c.open();
	await c.click("Details: Module first");
	assert.equal(c.text().split("Made-up reason to wait.").length - 1, 1);
	assert.match(c.text(), /This list may be out of date/, "the card says why it cannot say more");
	assert.equal(c.find("Install Module first").getAttribute("aria-disabled"), "true");
});

t("the Decky Store says what is known, and checking a package never installs it", async () => {
	const c = boot(true, {
		catalog_assess: () => new Promise(() => {}),
	});
	await c.open();
	assert.match(c.text(), /Decky Store/);
	assert.match(c.text(), /Not checked|Won't work/);
	await c.click("Details: Module first");
	assert.match(c.text(), /Nobody has recorded a test in VR/);
	assert.ok(c.filled() <= 1);
	await c.click("Inspect compatibility");
	assert.match(c.text(), /Checking the package/);
	assert.equal(c.last("catalog_assess").id, "first");
	assert.equal(c.sent("catalog_install").length + c.sent("catalog_import").length, 0);
});

t("a checked Decky package made for PC chips is never called fine", async () => {
	const c = boot(true);
	await c.open();
	await c.click("Details: Module first");
	await c.click("Inspect compatibility");
	assert.match(c.text(), /made for PC chips/);
	assert.match(c.text(), /Unlikely to work|Won't work/);
	assert.ok(!/Should work|Tested/.test(c.text()));
	await c.click("Read details");
	while (!c.has("Read: Archive inspection")) await c.click("Next page");
	await c.click("Read: Archive inspection");
	assert.match(c.text(), /No code was executed/);
	assert.equal(c.navCalls, 0);
});

t("with the keys, a plugin's page starts on its main button once the details are there", async () => {
	const c = boot();
	await c.open();
	c.find("Details: Module first").focus();
	await c.click("Details: Module first");
	assert.equal(c.w.document.activeElement.getAttribute("aria-label"), "Install Module first");
	await c.press("ArrowRight");
	assert.equal(c.box.dataset.by, "keys", "the ring follows the keys");
	c.box.dispatchEvent(new c.w.Event("pointermove", { bubbles: true }));
	assert.equal(c.box.dataset.by, "pointer", "and then what is pointed at");
	c.w.Framey.pages.store.leave();
	assert.ok(!("by" in c.box.dataset));
});

run(tests);
