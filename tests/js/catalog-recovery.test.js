"use strict";
// The Store after something went wrong: a lost reply, a late one, or a plugin that was removed again.
const { assert, DEFER, item, listing, boot, t, details, edit, run } = require("./catalog-async-fixture.cjs");

const many = arg => ({
	...listing(...Array.from({ length: 50 }, (_, n) => item("entry-" + (arg.offset + n), { name: "Entry " + (arg.offset + n) }))),
	total: 120,
	offset: arg.offset,
});

t("the saved catalog is used even when the person types before Framey has answered", async () => {
	const c = boot({ catalog_sources: DEFER });
	await c.open();
	await edit(c, "Search modules", "fan");
	await c.answer(c.last("catalog_sources"), { source: { id: "testing" }, sources: [] });
	await c.click("Search");
	assert.equal(c.last("catalog_list").arg.source, "testing");
	assert.equal(c.last("catalog_list").arg.query, "fan");
});

t("a saved catalog that cannot be read is said, never swapped for Stable", async () => {
	const c = boot({ catalog_sources: { error: "Example settings are locked" } });
	await c.open();
	assert.equal(c.sent("catalog_list").length, 0, "no other catalog is shown in its place");
	assert.ok(c.text().includes("Example settings are locked"));
	c.replies.catalog_sources = { source: { id: "testing" }, sources: [] };
	await c.click("Retry");
	assert.equal(c.last("catalog_list").arg.source, "testing");
	assert.ok(c.has("Details: Alpha utility"));
});

t("a page that failed to load does not change which results are shown, and Retry asks for that page", async () => {
	const c = boot({ catalog_list: many });
	await c.open();
	c.replies.catalog_list = { error: "Example page failure" };
	await c.click("Next results");
	assert.equal(c.last("catalog_list").arg.offset, 50);
	c.replies.catalog_list = many;
	await c.click("Retry");
	assert.equal(c.last("catalog_list").arg.offset, 50, "Retry repeats the page that failed");
	assert.ok(c.text().includes("51–100 of 120"));
	await c.click("Previous results");
	assert.equal(c.last("catalog_list").arg.offset, 0);
	assert.ok(c.text().includes("1–50 of 120"));
});

t("an install that ends while browsing keeps the page and the words being typed", async () => {
	const c = boot({ catalog_install: DEFER, catalog_list: many });
	c.replies.catalog_details = arg => details(item(arg.id, { name: "Entry " + arg.id.slice(6) }));
	await c.open();
	await c.click("Next results");
	await c.click("Details: Entry 50");
	await c.click("Install Entry 50");
	await c.click("Install");
	const install = c.last("catalog_install");
	await c.click("Back");
	await edit(c, "Search modules", "half a wo");
	await c.answer(install, { ok: "entry-50", version: "1.0.0" });
	assert.equal(c.last("catalog_list").arg.offset, 50, "the same page is read again");
	assert.equal(c.last("catalog_list").arg.query, "", "a half typed search is not sent");
	assert.ok(c.text().includes("51–100 of 120"));
	assert.equal(c.find("Search modules").value, "half a wo");
});

t("Installation complete goes away once the plugin has been removed", async () => {
	const c = boot();
	await c.open();
	c.replies.catalog_details = arg => details(item(arg.id));
	await c.click("Details: Alpha utility");
	c.replies.catalog_details = arg => details(item(arg.id, { installed: true, eligible: false }));
	await c.click("Install Alpha utility");
	await c.click("Install");
	assert.ok(c.text().includes("Installation complete"));
	await c.click("Back");
	c.replies.catalog_details = arg => details(item(arg.id));
	await c.click("Details: Alpha utility");
	assert.ok(!c.text().includes("Installation complete"));
	assert.ok(c.has("Install Alpha utility"));
});

t("a fresh details reply ends the out of date warning", async () => {
	const c = boot({ catalog_list: { ...listing(item()), stale: true, origin: "cache" } });
	await c.open();
	assert.ok(c.text().includes("out of date"));
	c.replies.catalog_details = arg => details(item(arg.id), { stale: false, origin: "downloaded" });
	await c.click("Details: Alpha utility");
	assert.ok(!c.text().includes("out of date"));
	assert.equal(c.find("Install Alpha utility").getAttribute("aria-disabled"), "false");
});

run();
