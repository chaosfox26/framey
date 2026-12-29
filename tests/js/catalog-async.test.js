"use strict";
// Framey Store: late, lost and repeated replies.
const { assert, DEFER, settle, item, listing, nativeSourceState, boot, t, details, search, select, startInstall, edit, run } = require("./catalog-async-fixture.cjs");

t("a list reply after leaving Store cannot replace the destination page", async () => {
	const c = boot({ catalog_list: DEFER });
	await c.open();
	const pending = c.last("catalog_list");
	assert.ok(pending, "opening Store requests the catalog");
	await c.away();
	const destination = c.text();
	await c.answer(pending, listing(item("alpha", { name: "Obsolete list result" })));
	assert.equal(c.text(), destination);
	assert.ok(!c.body().includes("Obsolete list result"));
});

t("reopening Store ignores the older list reply even when it arrives last", async () => {
	const c = boot({ catalog_list: DEFER });
	await c.open();
	const first = c.last("catalog_list");
	await c.away();
	await c.open();
	const second = c.last("catalog_list");
	assert.notEqual(second.id, first.id);
	await c.answer(second, listing(item("beta", { name: "Current list result" })));
	assert.ok(c.text().includes("Current list result"));
	await c.answer(first, listing(item("alpha", { name: "Obsolete list result" })));
	assert.ok(c.text().includes("Current list result"));
	assert.ok(!c.text().includes("Obsolete list result"));
});

t("rerendering Store rejects a pending reply from the prior render", async () => {
	const c = boot({ catalog_list: DEFER });
	await c.open();
	const first = c.last("catalog_list");
	await c.open();
	const second = c.last("catalog_list");
	assert.notEqual(second.id, first.id);
	await c.answer(first, listing(item("alpha", { name: "Prior render result" })));
	assert.ok(!c.text().includes("Prior render result"));
	await c.answer(second, listing(item("beta", { name: "Latest render result" })));
	assert.ok(c.text().includes("Latest render result"));
});

t("leaving and rerendering Store do not leak subscriptions", async () => {
	const c = boot();
	const baseline = c.FY.diag().subs;
	await c.open();
	const active = c.FY.diag().subs;
	assert.ok(active >= baseline);
	await c.open();
	assert.equal(c.FY.diag().subs, active);
	await c.away();
	assert.equal(c.FY.diag().subs, baseline);
	await c.open();
	assert.equal(c.FY.diag().subs, active);
	c.w.dispatchEvent(new c.w.Event("pagehide"));
	await settle();
	assert.equal(c.FY.diag().subs, baseline);
	c.w.dispatchEvent(new c.w.Event("pagehide"));
	await settle();
	assert.equal(c.FY.diag().subs, baseline);
});

t("out-of-order search replies preserve the latest query and its results", async () => {
	const c = boot();
	await c.open();
	c.replies.catalog_list = DEFER;
	await search(c, "first query");
	const first = c.last("catalog_list");
	await search(c, "second query");
	const second = c.last("catalog_list");
	assert.equal(first.arg.query, "first query");
	assert.equal(second.arg.query, "second query");
	await c.answer(second, listing(item("beta", { name: "Second query result" })));
	await c.answer(first, listing(item("alpha", { name: "First query result" })));
	assert.ok(c.text().includes("Second query result"));
	assert.ok(!c.text().includes("First query result"));
	assert.equal(c.box().querySelector('input[aria-label="Search modules"]').value, "second query");
});

t("list error and Retry retain the current query, category and sort", async () => {
	const c = boot();
	await c.open();
	await search(c, "portable utility");
	await c.click("Filters");
	await select(c, "Category", "Utilities");
	await select(c, "Sort", "updated");
	c.replies.catalog_list = { error: "Example catalog unavailable", code: "network" };
	await c.click("Refresh");
	assert.ok(c.text().includes("Example catalog unavailable"));
	assert.equal(c.box().querySelector('input[aria-label="Search modules"]').value, "portable utility");
	assert.equal(c.box().querySelector('select[aria-label="Category"]').value, "Utilities");
	assert.equal(c.box().querySelector('select[aria-label="Sort"]').value, "updated");
	c.replies.catalog_list = listing(item());
	await c.click("Retry");
	assert.equal(c.last("catalog_list").arg.query, "portable utility");
	assert.equal(c.last("catalog_list").arg.category, "Utilities");
	assert.equal(c.last("catalog_list").arg.sort, "updated");
	assert.equal(c.last("catalog_list").arg.refresh, true);
	assert.ok(c.text().includes("Alpha utility"));
});

t("a rejected list request becomes a retryable error without losing the query", async () => {
	const c = boot();
	await c.open();
	c.rejectNext("catalog_list", new Error("Example transport rejection"));
	await search(c, "retained query");
	assert.ok(c.text().includes("Example transport rejection"));
	assert.equal(c.box().querySelector('input[aria-label="Search modules"]').value, "retained query");
	await c.click("Retry");
	assert.equal(c.last("catalog_list").arg.query, "retained query");
	assert.ok(c.text().includes("Alpha utility"));
});

t("late details cannot replace the current selection or its reviewed install identity", async () => {
	const c = boot({ catalog_details: DEFER, catalog_install: DEFER });
	await c.open();
	await c.click("Details: Alpha utility");
	const first = c.last("catalog_details");
	await c.click("Back");
	await c.click("Details: Beta utility");
	const second = c.last("catalog_details");
	await c.answer(
		second,
		details(item("beta", { description: "Current beta details", identity: "reviewed-beta-snapshot" })),
	);
	await c.answer(
		first,
		details(item("alpha", { description: "Obsolete alpha details", identity: "obsolete-alpha-snapshot" })),
	);
	assert.ok(c.text().includes("Current beta details"));
	assert.ok(!c.text().includes("Obsolete alpha details"));
	await c.click("Install Beta utility");
	assert.ok(c.text().includes("Beta utility"));
	await c.click("Install");
	assert.deepEqual(c.last("catalog_install").arg, {
		id: "beta",
		source: "stable",
		identity: "reviewed-beta-snapshot",
		confirm: true,
	});
});

t("a details reply after navigation or rerender cannot resurrect the old module", async () => {
	const c = boot({ catalog_details: DEFER });
	await c.open();
	await c.click("Details: Alpha utility");
	const first = c.last("catalog_details");
	await c.away();
	const destination = c.text();
	await c.answer(first, details(item("alpha", { description: "Late navigation details" })));
	assert.equal(c.text(), destination);
	await c.open();
	await c.click("Details: Alpha utility");
	const second = c.last("catalog_details");
	await c.open();
	await c.answer(second, details(item("alpha", { description: "Late rerender details" })));
	assert.ok(c.has("Details: Beta utility"));
	assert.ok(!c.text().includes("Late rerender details"));
});

t("failed and rejected detail requests stay on the selected module and retry it", async () => {
	const c = boot({ catalog_details: { error: "Example detail failure", code: "network" } });
	await c.open();
	await c.click("Details: Beta utility");
	assert.ok(c.text().includes("Example detail failure"));
	assert.equal(c.sent("catalog_install").length, 0);
	c.rejectNext("catalog_details", new Error("Example detail rejection"));
	await c.click("Retry");
	assert.ok(c.text().includes("Example detail rejection"));
	c.replies.catalog_details = arg => details(item(arg.id));
	await c.click("Retry");
	assert.equal(c.last("catalog_details").arg.id, "beta");
	assert.ok(c.has("Install Beta utility"));
	assert.ok(!c.has("Install Alpha utility"));
});

t("duplicate confirmation taps and reopening a running install issue one install RPC", async () => {
	const c = boot({ catalog_install: DEFER });
	await c.open();
	await c.click("Details: Alpha utility");
	await c.click("Install Alpha utility");
	const confirm = c.find("Install");
	confirm.click();
	confirm.click();
	await settle();
	confirm.click();
	await settle();
	assert.equal(c.sent("catalog_install").length, 1);
	await c.away();
	await c.open();
	await c.click("Details: Alpha utility");
	assert.ok(c.text().includes("Installing"));
	assert.ok(!c.has("Install Alpha utility"));
	assert.equal(c.sent("catalog_install").length, 1);
});

t("navigation during an install leaves it running and never invents cancellation", async () => {
	const c = boot({ catalog_install: DEFER });
	await c.open();
	await startInstall(c);
	const install = c.last("catalog_install");
	assert.ok(c.text().includes("continues when you leave"));
	await c.away();
	const destination = c.text();
	assert.ok(!c.calls.some(call => /cancel/i.test(call.method)));
	assert.ok(!/cancelled|canceled/i.test(c.body()));
	await c.answer(install, { ok: "alpha", version: "1.0.0" });
	assert.equal(c.text(), destination);
	assert.ok(!/cancelled|canceled/i.test(c.body()));
});

t("an old install completion cannot replace another module's details", async () => {
	const c = boot({ catalog_install: DEFER });
	await c.open();
	await startInstall(c);
	const install = c.last("catalog_install");
	await c.click("Back");
	await c.click("Details: Beta utility");
	await c.answer(install, { ok: "alpha", version: "1.0.0" });
	assert.ok(c.has("Install Beta utility"));
	assert.ok(!c.has("Install Alpha utility"));
	assert.ok(!c.text().includes("Installation complete"));
});

t("failed and rejected installs keep the reviewed module available for retry", async () => {
	const c = boot({ catalog_install: { error: "Example install failure", code: "download" } });
	await c.open();
	await startInstall(c);
	assert.ok(c.text().includes("Example install failure"));
	assert.ok(c.has("Install Alpha utility"));
	c.rejectNext("catalog_install", new Error("Example install rejection"));
	await c.click("Install Alpha utility");
	await c.click("Install");
	assert.ok(c.text().includes("Example install rejection"));
	c.replies.catalog_install = { ok: "alpha", version: "1.0.0" };
	c.replies.catalog_details = arg =>
		details(item(arg.id, { installed: true, eligible: false, reason: "already installed" }));
	await c.click("Install Alpha utility");
	await c.click("Install");
	assert.ok(c.text().includes("Installation complete"));
	assert.ok(c.has("Installed"));
	assert.equal(c.sent("catalog_install").length, 2);
});

t("install completion uses refreshed installed state instead of inventing it", async () => {
	const c = boot();
	await c.open();
	await startInstall(c);
	assert.ok(c.text().includes("Installation complete"));
	assert.ok(c.has("Install Alpha utility"));
	assert.ok(!c.has("Installed"));
	assert.equal(c.sent("catalog_details").length, 2);
});

t("generic progress for another operation or job never appears as catalog install progress", async () => {
	const c = boot({ catalog_install: DEFER });
	await c.open();
	await startInstall(c);
	for (const event of [
		{ id: "beta", job: "other-module-job", stage: "download", label: "Unrelated beta work" },
		{ id: "alpha", job: "unrelated-alpha-job", stage: "download", label: "Unrelated alpha work" },
		{ id: "alpha", stage: "verify", label: "Uncorrelated verification" },
		{ job: "unknown-job", stage: "install", label: "Uncorrelated install" },
	])
		await c.progress(event);
	assert.ok(c.text().includes("Installing"));
	assert.ok(!c.text().includes("Unrelated"));
	assert.ok(!c.text().includes("Uncorrelated"));
});

t("a prior render's install result cannot replace the reopened Store selection", async () => {
	const c = boot({ catalog_install: DEFER });
	await c.open();
	await startInstall(c);
	const install = c.last("catalog_install");
	await c.away();
	await c.open();
	await c.click("Details: Beta utility");
	const current = c.text();
	await c.answer(install, { error: "Prior install failed", code: "network" });
	assert.equal(c.text(), current);
	assert.ok(!c.text().includes("Prior install failed"));
	assert.ok(c.has("Install Beta utility"));
});

t("disposal ignores deferred list and detail replies and removes keyboard handlers", async () => {
	const c = boot({ catalog_list: DEFER });
	await c.open();
	const first = c.last("catalog_list");
	const oldBox = c.box();
	c.FY.pages.store.dispose();
	await c.answer(first, listing(item("alpha", { name: "Disposed list result" })));
	assert.ok(!oldBox.textContent.includes("Disposed list result"));
	assert.equal(oldBox.onkeydown, null);
	c.replies.catalog_list = listing(item());
	c.replies.catalog_details = DEFER;
	await c.open();
	await c.click("Details: Alpha utility");
	const detailCall = c.last("catalog_details");
	const detailBox = c.box();
	c.FY.pages.store.dispose();
	await c.answer(detailCall, details(item("alpha", { description: "Disposed detail result" })));
	assert.ok(!detailBox.textContent.includes("Disposed detail result"));
	assert.equal(detailBox.onkeydown, null);
});

t("editing a custom URL during source save immediately re-enables Apply and dismisses Saving", async () => {
	const c = boot();
	await c.open();
	await c.click("Filters");
	await select(c, "Source", "custom");
	await edit(c, "Custom catalog URL", "https://example.com/catalog-a.json");
	c.replies.catalog_sources = DEFER;
	await c.click("Apply source");
	const firstSave = c.last("catalog_sources");
	assert.equal(firstSave.arg.url, "https://example.com/catalog-a.json");
	assert.equal(c.find("Apply source").getAttribute("aria-disabled"), "true");
	assert.ok(c.text().includes("Saving catalog source"));
	await edit(c, "Custom catalog URL", "https://example.com/catalog-b.json");
	assert.equal(c.find("Apply source").getAttribute("aria-disabled"), "false");
	assert.ok(!c.text().includes("Saving catalog source"));
	const listsBefore = c.sent("catalog_list").length;
	await c.answer(
		firstSave,
		nativeSourceState({ id: "custom", label: "Custom", url: firstSave.arg.url }, firstSave.arg.url),
	);
	assert.equal(c.sent("catalog_list").length, listsBefore);
	assert.equal(c.find("Apply source").getAttribute("aria-disabled"), "false");
	assert.ok(!c.text().includes("Saving catalog source"));
	await c.click("Apply source");
	const secondSave = c.last("catalog_sources");
	assert.notEqual(secondSave.id, firstSave.id);
	assert.equal(secondSave.arg.url, "https://example.com/catalog-b.json");
	await c.answer(
		secondSave,
		nativeSourceState({ id: "custom", label: "Custom", url: secondSave.arg.url }, secondSave.arg.url),
	);
	assert.equal(c.last("catalog_list").arg.url, "https://example.com/catalog-b.json");
	assert.ok(c.has("Details: Alpha utility"));
	assert.ok(!c.text().includes("Saving catalog source"));
});

t("editing a draft search while a list is pending stops claiming that draft is loading", async () => {
	const c = boot();
	await c.open();
	c.replies.catalog_list = DEFER;
	await c.click("Refresh");
	const obsolete = c.last("catalog_list");
	assert.ok(c.text().includes("Loading plugins"));
	await edit(c, "Search modules", "new draft query");
	assert.ok(!c.text().includes("Loading plugins"));
	assert.equal(c.find("Search").getAttribute("aria-disabled"), "false");
	await c.answer(obsolete, listing(item("alpha", { name: "Obsolete pending result" })));
	assert.ok(!c.text().includes("Obsolete pending result"));
	assert.ok(!c.text().includes("Loading plugins"));
	assert.equal(c.box().querySelector('input[aria-label="Search modules"]').value, "new draft query");
	await c.click("Search");
	const current = c.last("catalog_list");
	assert.equal(current.arg.query, "new draft query");
	assert.ok(c.text().includes("Loading plugins"));
	await c.answer(current, listing(item("beta", { name: "Submitted draft result" })));
	assert.ok(c.text().includes("Submitted draft result"));
	assert.ok(!c.text().includes("Loading plugins"));
});

t("an install finishing from a disposed render refreshes the reopened same entry", async () => {
	const c = boot({ catalog_install: DEFER });
	await c.open();
	await startInstall(c);
	const install = c.last("catalog_install");
	await c.away();
	await c.open();
	await c.click("Details: Alpha utility");
	assert.ok(c.text().includes("Installing"));
	const detailsBefore = c.sent("catalog_details").length;
	c.replies.catalog_details = arg =>
		details(
			item(arg.id, {
				installed: true,
				eligible: false,
				reason: "already installed",
				description: "Authoritative installed state",
			}),
		);
	await c.answer(install, { ok: "alpha", version: "1.0.0" });
	assert.equal(c.sent("catalog_details").length, detailsBefore + 1);
	assert.ok(c.has("Installed"));
	assert.ok(c.text().includes("Authoritative installed state"));
	assert.ok(!c.text().includes("Installing"));
	assert.ok(!c.text().includes("continues when you leave"));
});

t("authoritative installed details update the existing browse row when going Back", async () => {
	const c = boot({ catalog_install: DEFER });
	await c.open();
	await startInstall(c);
	const install = c.last("catalog_install");
	const listsBefore = c.sent("catalog_list").length;
	c.replies.catalog_details = arg =>
		details(item(arg.id, { installed: true, eligible: false, reason: "already installed" }));
	await c.answer(install, { ok: "alpha", version: "1.0.0" });
	assert.ok(c.has("Installed"));
	await c.click("Back");
	assert.equal(c.sent("catalog_list").length, listsBefore);
	const row = { textContent: c.text() };
	assert.ok(row.textContent.includes("Installed"));
	assert.ok(!row.textContent.includes("Installing"));
	assert.ok(c.has("Details: Beta utility"));
});

t("custom catalog URLs with the same entry and repository have independent install jobs", async () => {
	const urlA = "https://example.com/catalog-a.json";
	const urlB = "https://example.com/catalog-b.json";
	const c = boot({
		catalog_install: DEFER,
		catalog_sources: arg => nativeSourceState({ id: "custom", label: "Custom", url: arg.url || urlA }, arg.url || urlA),
	});
	await c.open();
	await startInstall(c);
	const installA = c.last("catalog_install");
	assert.equal(installA.arg.url, urlA);
	await c.click("Back");
	await c.click("Filters");
	await edit(c, "Custom catalog URL", urlB);
	await c.click("Apply source");
	assert.equal(c.last("catalog_list").arg.url, urlB);
	await c.click("Details: Alpha utility");
	assert.ok(c.has("Install Alpha utility"));
	assert.ok(!c.text().includes("Installing"));
	await c.click("Install Alpha utility");
	await c.click("Install");
	const installB = c.last("catalog_install");
	assert.equal(c.sent("catalog_install").length, 2);
	assert.equal(installB.arg.url, urlB);
	assert.equal(installA.arg.identity, installB.arg.identity);
	const detailsBefore = c.sent("catalog_details").length;
	await c.answer(installA, { ok: "alpha", version: "1.0.0" });
	assert.equal(c.sent("catalog_details").length, detailsBefore);
	assert.ok(c.text().includes("Installing"));
	c.replies.catalog_details = arg => details(item(arg.id, { installed: true, eligible: false }));
	await c.answer(installB, { ok: "alpha", version: "1.0.0" });
	assert.equal(c.last("catalog_details").arg.url, urlB);
	assert.ok(c.has("Installed"));
	assert.ok(!c.text().includes("Installing"));
});

t("tab leave preserves the catalog pagehide handler and full disposal removes only that handler", async () => {
	const c = boot();
	const baseline = c.pagehide.baseline;
	assert.ok(baseline.size > 0, "the core owns a separate pagehide handler");
	const catalogHandlers = [...c.pagehide.live].filter(listener => !baseline.has(listener));
	assert.equal(catalogHandlers.length, 1);
	const catalogHandler = catalogHandlers[0];
	const removedBefore = c.pagehide.removed.length;
	await c.open();
	await c.away();
	assert.ok(c.pagehide.live.has(catalogHandler));
	assert.equal(c.pagehide.removed.length, removedBefore);
	await c.open();
	assert.ok(c.has("Details: Alpha utility"));
	assert.ok(c.pagehide.live.has(catalogHandler));
	assert.equal(c.pagehide.added.filter(listener => listener === catalogHandler).length, 1);
	const activeBox = c.box();
	c.K.dispose();
	await settle();
	assert.equal(activeBox.onkeydown, null);
	assert.ok(!c.pagehide.live.has(catalogHandler));
	assert.deepEqual([...c.pagehide.live], [...baseline]);
	for (const listener of c.pagehide.removed.slice(removedBefore)) assert.strictEqual(listener, catalogHandler);
	assert.ok(c.pagehide.removed.slice(removedBefore).includes(catalogHandler));
	c.FY.pages.store.dispose();
	c.K.dispose();
	await settle();
	assert.deepEqual([...c.pagehide.live], [...baseline]);
	for (const listener of c.pagehide.removed.slice(removedBefore)) assert.strictEqual(listener, catalogHandler);
});

run();
