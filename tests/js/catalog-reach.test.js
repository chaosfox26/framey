"use strict";
// What a person can reach from the first Store screen in the Framey window, and how an install says how far it is.
const assert = require("assert");
const { boot, entry, rowsFrom, run, settle, wait } = require("./catalog-window-fixture.cjs");
const tests = [];
const t = (name, check) => tests.push([name, check]);
const progress = (extra = {}) => ({
	job: 7,
	id: "first",
	action: "install",
	stage: "download",
	index: 2,
	total: 5,
	label: "Downloading",
	state: "running",
	measured: { done: 1000000, total: 4000000 },
	error: null,
	can_cancel: true,
	...extra,
});
const tell = async (c, event) => {
	c.w.__S.K.event("_core", "catalog_progress", event);
	await settle();
};
const installing = async (replies = {}) => {
	const done = wait();
	const c = boot(false, { catalog_install: () => done.reply, ...replies });
	await c.open();
	await c.click("Details: Module first");
	await c.click("Install Module first");
	await c.click("Install");
	return { c, done };
};
/* Every row of a menu, whatever page it is on. */
const menuRows = async c => {
	const seen = [];
	for (;;) {
		c.box.querySelectorAll(".fys-row").forEach(e => seen.push(e.getAttribute("aria-label")));
		const next = c.find("Next page");
		if (!next || next.hidden) return seen;
		await c.click("Next page");
	}
};

t("Testing, a custom address, category and sort are two steps from the first screen", async () => {
	const c = boot(false, { catalog_list: arg => ({ ...rowsFrom(arg, 4), categories: ["games", "tools"] }) });
	await c.open();
	await c.click("Filters");
	await c.click("Category");
	await c.click("tools");
	assert.equal(c.last("catalog_list").category, "tools");
	await c.click("Filters");
	await c.click("Sort");
	await c.click("Recently updated");
	assert.equal(c.last("catalog_list").sort, "updated");
	await c.click("Filters");
	await c.click("Source");
	assert.match(c.text(), /Unfinished plugins/, "says what Testing is before it is chosen");
	assert.doesNotMatch(c.text(), /developer mode/);
	await c.click("Testing");
	assert.equal(c.last("catalog_sources").source, "testing");
	assert.equal(c.last("catalog_list").source, "testing");
	await c.click("Filters");
	await c.click("Source");
	await c.click("Custom");
	assert.ok(c.has("Custom catalog URL"));
});

t("an own list takes one screen: its address, without choosing Custom first", async () => {
	const url = "https://example.com/list.json";
	const c = boot();
	await c.open();
	await c.click("Filters");
	await c.click("Custom catalog URL");
	assert.match(c.text(), /Framey does not check what is on it/);
	c.type(url);
	await c.click("Apply source");
	const { source, url: sent } = c.last("catalog_sources");
	assert.deepEqual([source, sent], ["custom", url]);
	assert.deepEqual([c.last("catalog_list").source, c.last("catalog_list").url], ["custom", url]);
	assert.match(c.text(), /Store: Custom/);
});

t("looking at the address screen and going back changes nothing", async () => {
	const c = boot();
	await c.open();
	await c.click("Filters");
	await c.click("Custom catalog URL");
	c.type("https://example.com/list.json");
	await c.click("Back");
	await c.click("Back");
	assert.equal(c.sent("catalog_sources").length, 1);
	assert.doesNotMatch(c.text(), /Store: Custom/);
	assert.ok(c.has("Details: Module first"));
});

t("one press under Filters leads from another list back to Framey's own", async () => {
	const c = boot(false, { catalog_sources: arg => ({ source: { id: arg.source || "testing" } }) });
	await c.open();
	assert.match(c.text(), /Store: Testing/);
	await c.click("Filters");
	await c.click("Back to Framey's own list");
	assert.equal(c.last("catalog_sources").source, "stable");
	assert.equal(c.last("catalog_list").source, "stable");
	assert.doesNotMatch(c.text(), /Store: Testing/);
	await c.click("Filters");
	assert.ok(!c.has("Back to Framey's own list"), "nothing to go back from");
});

t("an own address that gave no list says why, and the way back is there", async () => {
	const c = boot(false, {
		catalog_sources: arg => ({ source: { id: arg.source || "custom" }, custom_url: "https://example.com/list.json" }),
		catalog_list: arg => (arg.source === "custom" ? { error: "Example address silent", code: "no_answer" } : rowsFrom(arg, 4)),
	});
	await c.open();
	assert.match(c.text(), /Store: Custom.*Example address silent/s);
	await c.click("Filters");
	const rows = await menuRows(c);
	assert.ok(rows.includes("Back to Framey's own list"), rows.join(" | "));
	await c.click("Back to Framey's own list");
	assert.ok(c.has("Details: Entry 0"));
});

t("the way back to Framey's own list stands on the page itself, also when the list failed", async () => {
	for (const broken of [false, true]) {
		const c = boot(false, {
			catalog_sources: arg => ({ source: { id: arg.source || "testing" } }),
			catalog_list: arg => (broken && arg.source === "testing" ? { error: "Silent" } : rowsFrom(arg, 9)),
		});
		await c.open();
		await c.click("Back to Framey's own list");
		assert.equal(c.last("catalog_list").source, "stable");
		assert.ok(!c.has("Back to Framey's own list") && c.has("Details: Entry 3"));
	}
});

t("the way back is also there while a list loads, when it is empty and when nothing matches", async () => {
	const late = wait(),
		custom = "https://example.com/list.json";
	let rows = () => late.reply;
	const c = boot(false, {
		catalog_sources: arg => ({ source: { id: arg.source || "custom" }, custom_url: custom }),
		catalog_list: arg => (arg.source === "custom" ? rows() : rowsFrom(arg, 4)),
	});
	await c.open();
	assert.match(c.text(), /Loading/);
	assert.ok(c.has("Back to Framey's own list"), "while it loads");
	late.answer({ rows: [], total: 0, origin: "downloaded", empty: "" });
	await settle();
	assert.match(c.text(), /Nothing is available/);
	assert.ok(c.has("Back to Framey's own list") && c.has("Search"), "an empty list");
	rows = () => ({ rows: [], total: 0, origin: "downloaded", empty: "Example: none is finished." });
	await c.click("Refresh");
	assert.match(c.text(), /Example: none is finished/);
	rows = () => ({ rows: [], total: 0, origin: "downloaded", empty: "" });
	await c.click("Search");
	c.type("nothing like it");
	await c.press("Enter");
	assert.match(c.text(), /Nothing matches/);
	assert.ok(c.has("Reset filters") && c.has("Search"), "another search is still offered");
	await c.click("Back to Framey's own list");
	assert.equal(c.last("catalog_list").source, "stable");
	assert.ok(!c.has("Back to Framey's own list"));
});

t("a plugin from another list says so, and Framey's other pages can open that list on it", async () => {
	const said = "It came from another list and is updated from there. To take it from this one, remove it under Plugins first.";
	const url = "https://example.com/list.json";
	const here = entry("first", { installed: true, eligible: false, reason: said, update_available: false });
	const c = boot(false, {
		catalog_details: arg => ({
			origin: "downloaded",
			entry:
				arg.source === "custom"
					? { ...here, eligible: true, reason: "", update_available: true }
					: here,
		}),
	});
	await c.open();
	await c.click("Details: Module first");
	assert.match(c.text(), /It came from another list and is updated from there/);
	assert.ok(!c.has("Update Module first"));
	c.w.Framey.open = () => {};
	c.w.__S.K.openInStore("first", { source: "custom", url });
	await c.open();
	assert.deepEqual([c.last("catalog_details").source, c.last("catalog_details").url], ["custom", url]);
	await c.click("Update Module first");
	assert.match(c.text(), /This comes from a custom catalog\. Framey does not check what is on it\./);
	await c.click("Install");
	const { source, url: sent } = c.last("catalog_install");
	assert.deepEqual([source, sent], ["custom", url]);
	c.w.__S.K.openInStore("first");
	await c.open();
	assert.equal(c.last("catalog_details").source, "stable");
});

t("the custom catalog screen says plainly what it means", async () => {
	const c = boot();
	await c.open();
	await c.click("Filters");
	await c.click("Source");
	assert.match(c.text(), /Framey does not check it/);
	await c.click("Custom");
	await c.click("Custom catalog URL");
	assert.match(c.text(), /list of plugins/);
	assert.match(c.text(), /anyone can make/i);
	assert.match(c.text(), /anything you can do on this headset/);
	assert.match(c.text(), /trust/);
});

t("installing from a custom catalog says so once more", async () => {
	const c = boot(false, {
		catalog_sources: () => ({ source: { id: "custom", url: "https://example.com/list.json" } }),
	});
	await c.open();
	await c.click("Details: Module first");
	await c.click("Install Module first");
	assert.match(c.text(), /custom catalog/);
});

t("a plugin's permissions, tags, build and folder can be read before installing", async () => {
	const full = entry("first", {
		tags: ["sound", "music"],
		source: { repository: "https://example.com/first", commit: "c".repeat(40), path: "plugins/first" },
	});
	const c = boot(false, { catalog_details: () => ({ entry: full, origin: "downloaded" }) });
	await c.open();
	await c.click("Details: Module first");
	await c.click("All details");
	const rows = await menuRows(c);
	for (const name of ["Tags", "Permissions", "Source"]) assert.ok(rows.includes("Read: " + name), "missing " + name);
	while (!c.has("Read: Source")) await c.click("Previous page");
	await c.click("Read: Source");
	assert.match(c.text(), /Commit: c{40}/);
	assert.match(c.text(), /Path: plugins\/first/);
});

t("the last of 121 plugins is three presses away, not thirty", async () => {
	const c = boot(true, { catalog_list: arg => rowsFrom(arg, 121) });
	await c.open();
	await c.click("Page 1 of 31. Choose a page");
	await c.click("Next page");
	await c.click("Page 31");
	assert.ok(c.has("Details: Entry 120"));
	assert.match(c.text(), /31 of 31/);
});

t("the Store opens straight on one plugin, and Back goes home", async () => {
	const c = boot();
	const opened = [];
	c.w.Framey.open = route => opened.push(route);
	c.w.__S.K.openInStore("first");
	assert.deepEqual(opened, ["#discover"]);
	await c.open();
	assert.ok(c.has("Install Module first"));
	assert.equal(c.last("catalog_details").source, "stable");
	await c.click("All details");
	await c.click("Back");
	await c.click("Back");
	assert.deepEqual(opened, ["#discover", "#home"]);
	await c.open();
	assert.ok(c.has("Details: Module first"), "asked for once, so the next time shows the list");
});

t("an install says how far it is, in place, and offers Cancel", async () => {
	const { c } = await installing();
	await tell(c, progress());
	assert.match(c.text(), /Downloading, 25%/);
	const cancel = c.find("Cancel installation");
	assert.ok(cancel, "Cancel is offered");
	const bar = c.box.querySelector('[role="progressbar"]');
	assert.equal(bar.getAttribute("aria-valuenow"), "25", "one of five steps, and a quarter of the second");
	await tell(c, progress({ measured: { done: 3000000, total: 4000000 } }));
	assert.match(c.text(), /Downloading, 75%/);
	assert.equal(c.find("Cancel installation"), cancel, "a press that has begun is not lost");
	await tell(c, progress({ id: "other", label: "Another plugin" }));
	assert.ok(!/Another plugin/.test(c.text()));
	assert.ok(c.filled() <= 1);
});

t("Cancel stops the install calmly, and it can be started again", async () => {
	const { c, done } = await installing({ catalog_cancel: () => ({ ok: true, job: 7 }) });
	await tell(c, progress());
	await c.click("Cancel installation");
	assert.deepEqual(c.last("catalog_cancel"), { job: 7 });
	assert.match(c.text(), /Cancelling/);
	await done.answer({ error: "Installation cancelled. Nothing was changed.", code: "cancelled" });
	assert.match(c.text(), /Installation cancelled. Nothing was changed./);
	assert.ok(!/failed/i.test(c.text()));
	assert.equal(c.box.querySelectorAll(".fys-bad").length, 0, "not shown as an error");
	assert.equal(c.find("Install Module first").getAttribute("aria-disabled"), "false");
});

t("too late to cancel is said, and Cancel goes away", async () => {
	const { c } = await installing({ catalog_cancel: () => ({ error: "Example: too late.", code: "too_late" }) });
	await tell(c, progress());
	await c.click("Cancel installation");
	assert.ok(!c.has("Cancel installation"));
	assert.match(c.text(), /Example: too late./);
	await tell(c, progress({ stage: "start", index: 5, label: "Starting the plugin", measured: null, can_cancel: false }));
	assert.match(c.text(), /Starting the plugin/);
	assert.ok(!c.has("Cancel installation"));
});

t("a plugin removed during its update stays removed, without an alarm", async () => {
	const { c, done } = await installing();
	const said = "This plugin was removed while its update was on the way, so the update was not installed.";
	await done.answer({ error: said, code: "removed" });
	assert.ok(c.text().includes(said));
	assert.ok(!/failed/i.test(c.text()));
	assert.equal(c.box.querySelectorAll(".fys-bad").length, 0);
	assert.equal(c.find("Install Module first").getAttribute("aria-disabled"), "false", "it can be installed again");
	assert.equal(c.sent("catalog_install").length, 1, "but never by itself");
});

t("Install pressed while an earlier request for it still ends shows that one", async () => {
	const earlier = extra => progress({ job: 3, ...extra });
	const { c, done } = await installing({ catalog_job: () => ({ job: earlier({ state: "cancelling" }) }) });
	await done.answer({ error: "Another plugin is being installed", code: "busy" });
	assert.match(c.text(), /Finishing the last request/);
	assert.ok(!/failed/i.test(c.text()));
	await tell(c, earlier({ state: "cancelled", error: "Installation cancelled. Nothing was changed." }));
	assert.match(c.text(), /Installation cancelled. Nothing was changed./);
	assert.equal(c.find("Install Module first").getAttribute("aria-disabled"), "false");
	assert.equal(c.sent("catalog_install").length, 1);
});

t("Install pressed while another plugin is being installed is an ordinary failure", async () => {
	const { c, done } = await installing({ catalog_job: () => ({ job: progress({ id: "other" }) }) });
	await done.answer({ error: "Another plugin is being installed", code: "busy" });
	assert.match(c.text(), /Another plugin is being installed/);
	assert.equal(c.find("Install Module first").getAttribute("aria-disabled"), "false");
});

t("a long reason is given the room it needs, down to its last sentence", async () => {
	const { c, done } = await installing();
	const reason = "Example reason. ".repeat(16) + "Any other files it changed were not put back.";
	await done.answer({ error: reason, code: "restore_failed" });
	const shown = [...c.box.querySelectorAll('[role="status"]')].find(e => e.textContent.includes("not put back"));
	assert.ok(shown.classList.contains("fys-full"), "not cut to two lines");
	assert.equal(c.box.querySelectorAll(".fys-card").length, 0, "the card makes room for it");
});

t("a service without progress still shows the plain waiting screen", async () => {
	const { c, done } = await installing();
	assert.match(c.text(), /Installing…/);
	assert.ok(!c.has("Cancel installation"));
	await done.answer({ ok: "first" });
	assert.match(c.text(), /Installation complete/);
});

t("a recorded headset test is shown only for exactly this build", async () => {
	const test = { version: "1", result: "works", date: "2026-01-02", works: ["Example thing"], problems: [] };
	const shown = async tests => {
		const c = boot(false, {
			catalog_details: () => ({ entry: entry("first", { frame_tests: tests }), origin: "downloaded" }),
		});
		await c.open();
		await c.click("Details: Module first");
		return c.text();
	};
	const exact = { status: "works", label: "Tested on Steam Frame: works", this_version: true, tests: [test] };
	assert.match(await shown(exact), /Works on Steam Frame/);
	const fails = await shown({ ...exact, status: "fails", tests: [{ ...test, result: "fails", problems: ["No sound"] }] });
	assert.match(fails, /Does not work on Steam Frame/);
	assert.match(fails, /No sound/);
	const other = await shown({ ...exact, status: "untested", this_version: false });
	assert.ok(!/Works on Steam Frame/.test(other));
	assert.match(other, /Only another version was tested/);
});

t("what the service says about lost settings or left-out entries can be read", async () => {
	const c = boot(true, {
		catalog_list: arg => ({
			...rowsFrom(arg, 3),
			warning: "2 entries in the Decky list could not be read, so they are left out.",
			notice: "Example: your saved choice could not be read.",
			skipped: 2,
		}),
	});
	await c.open();
	await c.click("Catalog details");
	const row = c.find("Read: Catalog source");
	assert.ok(row);
	await c.click("Read: Catalog source");
	assert.match(c.text(), /2 entries in the Decky list/);
	assert.match(c.text(), /your saved choice could not be read/);
});

t("a page that cannot listen for progress still installs", async () => {
	const c = boot();
	c.w.__S.K.listen = () => {
		throw new RangeError("too many event subscriptions");
	};
	await c.open();
	await c.click("Details: Module first");
	await c.click("Install Module first");
	await c.click("Install");
	assert.equal(c.sent("catalog_install").length, 1);
	assert.match(c.text(), /Installation complete/);
});

/* fy-shell.js gives every page plainer buttons with !important, weighing seven while pointed at. jsdom lets the last
   such rule win whatever it weighs, so this counts the weight; catalog-window.spec.mjs looks at the real result. */
t("the Store's button rules weigh more than the window's plainer ones", async () => {
	const c = boot();
	const own = [...c.w.document.querySelectorAll("style")].map(e => e.textContent).find(css => css.includes(".fys-row"));
	const weights = [...own.matchAll(/((?:\.fys)+) \.fys-(?:b|act|go|row|field)\b/g)].map(([, first]) => first.split(".").length);
	assert.ok(weights.length > 10);
	assert.ok(Math.min(...weights) > 7, "lightest: " + Math.min(...weights));
});

run(tests);
