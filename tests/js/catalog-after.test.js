"use strict";
// What a person learns after pressing Install or Import: when the window is loaded again, when they have moved on, and
// when news gets lost. And what a page says before that: what is installed, what cannot be added, and what it asks for.
const assert = require("assert");
const { boot, entry, rowsFrom, run, settle, wait } = require("./catalog-window-fixture.cjs");
const tests = [];
const t = (name, check) => tests.push([name, check]);
const event = (id, extra = {}) => ({
	job: 7,
	id,
	action: "install",
	stage: "download",
	index: 2,
	total: 5,
	label: "Downloading",
	state: "running",
	measured: { done: 1, total: 4 },
	error: null,
	can_cancel: true,
	...extra,
});
const tell = async (c, value) => {
	c.w.__S.K.event("_core", "catalog_progress", value);
	await settle();
};
const CUSTOM = { source: { id: "custom", url: "https://example.com/list.json" }, custom_url: "https://example.com/list.json" };
const REASON = "Example: the download stopped halfway.";
/* 121 plugins; "added" are the ones that are there now. */
const many = (added, more = {}) => ({
	catalog_list: arg => {
		const reply = rowsFrom(arg, 121);
		reply.rows.forEach(row => (row.installed = added.has(row.id)));
		return reply;
	},
	catalog_details: arg => ({
		entry: entry(arg.id, { name: "Entry " + arg.id, installed: added.has(arg.id) }),
		origin: "downloaded",
	}),
	...more,
});
const toPage8 = async c => {
	await c.open();
	for (let n = 0; n < 7; n++) await c.click("Next page");
	assert.match(c.text(), /8 of 31/);
};
const install = async (c, id) => {
	await c.click("Details: Entry " + id);
	await c.click("Install Entry " + id);
	await c.click("Install");
};

t("1: an install that worked is still told after the service loads the window again, and Back leads to the same page", async () => {
	const added = new Set(),
		done = wait();
	const c = boot(false, many(added, { catalog_install: () => done.reply }));
	await toPage8(c);
	await install(c, "29");
	added.add("29");
	await done.answer({ ok: "29" });
	await c.rebuild();
	assert.match(c.text(), /Entry 29/);
	assert.match(c.text(), /Installation complete/);
	await c.click("Back");
	assert.match(c.text(), /8 of 31/);
	assert.ok(c.has("Details: Entry 29"));
	c.clock.tick(60000);
	await settle();
	await c.rebuild();
	assert.match(c.text(), /1 of 31/, "told once; the next time starts as usual");
});

t("1: someone who went back to the list stays on that page and is told", async () => {
	const added = new Set(),
		done = wait();
	const c = boot(false, many(added, { catalog_install: () => done.reply }));
	await toPage8(c);
	await install(c, "29");
	await c.click("Back");
	added.add("29");
	await done.answer({ ok: "29" });
	await c.rebuild();
	assert.match(c.text(), /8 of 31/);
	assert.match(c.all(), /Entry 29 is installed/);
});

t("1: an address is never taken from what was kept: a custom catalog leads back to its list, not to a plugin's page", async () => {
	const c = boot(false, many(new Set(), { catalog_sources: () => CUSTOM }));
	await c.open();
	await install(c, "2");
	await c.rebuild();
	assert.ok(c.has("Details: Entry 2"));
	assert.match(c.all(), /Entry 2 is installed/);
	const kept = JSON.stringify({
		key: "made-up",
		id: "2",
		name: "Entry 2",
		at: Date.now(),
		done: { added: true },
		place: {
			store: "framey",
			at: "details",
			item: { id: "2", name: "Entry 2", _catalogSource: "custom", _catalogURL: "https://example.net/other.json" },
		},
	});
	const other = boot(false, {}, { fyStoreJob: kept });
	await other.open();
	assert.ok(!JSON.stringify(other.calls).includes("example.net"));
	assert.ok(other.has("Details: Module first"));
});

t("1: a window opened during an install shows how far it is, then how it ended", async () => {
	const first = boot(false, many(new Set(), { catalog_install: () => wait().reply }));
	await toPage8(first);
	await install(first, "29");
	const c = boot(false, many(new Set(), { catalog_job: () => ({ job: event("29") }) }), first.saved());
	await c.open();
	assert.match(c.text(), /Entry 29/);
	assert.match(c.text(), /Downloading, 25%/);
	assert.ok(c.has("Cancel installation"));
	await tell(c, event("29", { state: "failed", error: REASON }));
	assert.ok(c.text().includes(REASON));
	assert.equal(c.sent("catalog_install").length, 0, "never started a second time");
});

t("1: a window that is opened later says how the install ended, also outside the Store", async () => {
	const first = boot(false, many(new Set(), { catalog_install: () => wait().reply }));
	await toPage8(first);
	await install(first, "29");
	const job = { job: event("29", { state: "failed", error: REASON }) };
	const c = boot(false, many(new Set(), { catalog_job: () => job }), first.saved());
	c.w.Framey._panel(true);
	c.clock.tick(5000);
	await settle();
	assert.match(c.all(), /Entry 29 was not installed/);
	assert.ok(c.all().includes(REASON));
	c.clock.tick(120000);
	await settle();
	assert.equal(c.sent("catalog_job").length, 1, "asked once, and nothing keeps asking");
});

t("1: a window that is closing does not call its own open request a failure", async () => {
	const c = boot(false, many(new Set(), { catalog_install: () => wait().reply }));
	await toPage8(c);
	await install(c, "29");
	c.w.__S.K.dispose();
	await settle();
	const later = boot(false, many(new Set(), { catalog_job: () => ({ job: event("29") }) }), c.saved());
	await later.open();
	assert.match(later.text(), /Downloading, 25%/);
});

t("2: a failure is told on the list, and the row says so", async () => {
	const done = wait();
	const c = boot(false, many(new Set(), { catalog_install: () => done.reply }));
	await toPage8(c);
	await install(c, "29");
	await c.click("Back");
	assert.match(c.find("Details: Entry 29").textContent, /Installing/);
	await done.answer({ error: REASON, code: "download_failed" });
	assert.match(c.find("Details: Entry 29").textContent, /Not installed/);
	assert.match(c.all(), /Entry 29 was not installed/);
	assert.ok(c.all().includes(REASON));
	await c.click("Details: Entry 29");
	assert.ok(c.text().includes(REASON), "the whole reason is on its page");
});

t("2: a failure is told after leaving the Store", async () => {
	const done = wait();
	const c = boot(false, many(new Set(), { catalog_install: () => done.reply }));
	await toPage8(c);
	await install(c, "29");
	c.w.Framey.pages.store.leave();
	await done.answer({ error: REASON, code: "download_failed" });
	assert.match(c.all(), /Entry 29 was not installed/);
	assert.ok(c.all().includes(REASON));
});

const VERSIONS = [
	{ name: "2", identity: "version-two", hash: "b".repeat(64), inspectable: true },
	{ name: "1", identity: "version-one", hash: "c".repeat(64), inspectable: true },
];
const decky = async (extra = {}, replies = {}, saved) => {
	const item = entry("first", { name: "Palette helper", format: "decky", read_only: true, versions: VERSIONS, ...extra });
	item.version = "2";
	const c = boot(
		true,
		{
			catalog_list: () => ({ rows: [item], total: 1, origin: "downloaded" }),
			catalog_details: () => ({ entry: item, origin: "downloaded" }),
			...replies,
		},
		saved,
	);
	c.w.FY_RUNTIME.decky_compat = { profile: 1, import: true };
	await c.open();
	return c;
};

t("3: an installed Decky plugin says so in the list and on its page, and why it cannot be imported", async () => {
	const c = await decky({ installed: true, installed_version: "1" });
	assert.match(c.find("Details: Palette helper").textContent, /Installed/);
	await c.click("Details: Palette helper");
	assert.match(c.text(), /Installed/);
	assert.match(c.text(), /Version 1 is on this headset/);
	assert.match(c.text(), /remove it/i, "says what to do for another version");
});

t("4: a plugin that cannot be added gives the reason and is never shown as fitting", async () => {
	const reason = "Example: this one needs a signed setup first.";
	const item = entry("first", { eligible: false, reason });
	const c = boot(false, {
		catalog_list: () => ({ rows: [item], total: 1, origin: "downloaded" }),
		catalog_details: () => ({ entry: item, origin: "downloaded" }),
	});
	await c.open();
	assert.ok(!/Should work/.test(c.text()));
	assert.match(c.text(), /Can't add here/);
	await c.click("Details: Module first");
	assert.ok(c.text().includes(reason));
	assert.ok(!/Should work/.test(c.text()));
	assert.equal(c.box.querySelectorAll(".fys-card .fys-good").length, 0);
});

t("4: Fan Control's own entry says why it is not added here, and what to do instead", async () => {
	const item = entry("fan", {
		name: "Fan Control",
		eligible: false,
		reason: "Requires Framey App signed privileged setup",
	});
	const shown = async extra => {
		const one = { ...item, ...extra };
		const c = boot(false, {
			catalog_list: () => ({ rows: [one], total: 1, origin: "downloaded" }),
			catalog_details: () => ({ entry: one, origin: "downloaded" }),
		});
		await c.open();
		await c.click("Details: Fan Control");
		return c;
	};
	const c = await shown();
	assert.match(c.text(), /Can't be added here/);
	assert.match(c.text(), /The Framey app on your computer/);
	assert.match(c.text(), /tick “Also install or update Fan Control”, then click Install \/ Update/);
	assert.ok(!/signed privileged/.test(c.text()));
	assert.ok(!c.has("Install Fan Control"), "no button that does nothing");
	const silent = await shown({ id: "other", reason: "" });
	assert.match(silent.text(), /Framey cannot add this one/);
	assert.ok(!/Declared requirements match/.test(silent.text()));
	const frozen = await shown({
		installed: true,
		update_available: true,
		reason: "Unfreeze this module from Modules before updating",
	});
	assert.match(frozen.text(), /Unfreeze it under Plugins/);
	assert.ok(frozen.has("Manage Fan Control"));
});

t("the window says plugin, never module, and asks in words anyone knows", async () => {
	const c = boot(false, {
		catalog_list: () => ({ rows: [entry("first", { name: "Example" })], total: 1, origin: "downloaded" }),
		catalog_details: () => ({ entry: entry("first", { name: "Example" }), origin: "downloaded" }),
	});
	const names = () => [...c.box.querySelectorAll("[aria-label]")].map(e => e.getAttribute("aria-label")).join(" ");
	const plain = where => assert.ok(!/module/i.test(c.text() + names()), where + ": " + c.text());
	await c.open();
	plain("list");
	await c.click("Search");
	plain("search");
	await c.click("Back");
	await c.click("Details: Example");
	plain("page");
	await c.click("Read details");
	for (;;) {
		plain("details");
		if (c.find("Next page").hidden) break;
		await c.click("Next page");
	}
	await c.click("Back");
	await c.click("Install Example");
	plain("question");
	assert.match(c.text(), /This plugin can do anything you can do on this headset/);
	const own = await decky();
	await own.click("Details: Palette helper");
	assert.match(own.text(), /See what it needs/);
	await own.click("Review experimental import");
	assert.match(own.text(), /Palette helper · version 2/);
});

t("the check is left out while an import is running", async () => {
	const { c, done } = await importing();
	assert.ok(!c.has("Inspect compatibility"));
	await done.answer({ error: REASON });
	assert.ok(c.has("Inspect compatibility"));
});

t("5: administrator rights are said before any question, whether a tag or the check tells", async () => {
	const c = await decky({ tags: ["tool", "root"] });
	assert.ok(!c.has("Show 1 hidden plugin"), "it waits for a part of Framey, so it is not hidden");
	assert.match(c.find("Details: Palette helper").textContent, /Not yet/);
	await c.click("Details: Palette helper");
	assert.match(c.text(), /administrator rights/);
	assert.ok(!c.has("Review experimental import"), "it would certainly be refused");
	const checked = await decky(
		{},
		{
			catalog_assess: () => ({
				id: "first",
				format: "decky",
				read_only: true,
				version: "2",
				hash: "b".repeat(64),
				assessment: { not_executed: true, verified_sha256: true, root_required: true, flags: ["root"] },
			}),
		},
	);
	await checked.click("Details: Palette helper");
	assert.ok(!/administrator rights/.test(checked.text()));
	await checked.click("Inspect compatibility");
	assert.match(checked.text(), /administrator rights/);
	assert.ok(!checked.has("Review experimental import"));
});

t("6: each question names the plugin and where it comes from", async () => {
	const c = await decky();
	await c.click("Details: Palette helper");
	await c.click("Review experimental import");
	assert.match(c.text(), /Palette helper/);
	assert.match(c.text(), /Decky Store/);
	const own = boot();
	await own.open();
	await own.click("Details: Module first");
	await own.click("Install Module first");
	assert.match(own.text(), /Module first/);
	assert.match(own.text(), /example\.com\/first/);
});

const pickVersion1 = async c => {
	await c.click("Read details");
	while (!c.has("Version")) await c.click("Next page");
	await c.click("Version");
	await c.click("1");
};
const importing = async (extra = {}) => {
	const done = wait();
	const c = await decky({}, { catalog_import: () => done.reply, ...extra });
	await c.click("Details: Palette helper");
	await pickVersion1(c);
	await c.click("Review experimental import");
	await c.click("Import experimental profile");
	assert.equal(c.last("catalog_import").version_identity, "version-one");
	return { c, done };
};

t("7: opening the plugin again shows the version that is being imported", async () => {
	const { c, done } = await importing();
	await tell(c, event("first", { action: "import" }));
	await c.click("Back");
	await c.click("Details: Palette helper");
	assert.match(c.text(), /Downloading, 25%/);
	assert.ok(!c.has("Review experimental import"));
	await done.answer({ ok: "first" });
	assert.match(c.text(), /Import complete/);
	await c.rebuild();
	assert.match(c.text(), /Import complete/, "also after the window is loaded again");
});

t("7: following an earlier request never calls the chosen version complete", async () => {
	const c = await decky(
		{},
		{
			catalog_import: () => ({ error: "Another plugin is being installed", code: "busy" }),
			catalog_job: () => ({ job: event("first", { action: "import" }) }),
		},
	);
	await c.click("Details: Palette helper");
	await c.click("Review experimental import");
	await c.click("Import experimental profile");
	assert.match(c.text(), /Finishing the last request/);
	await tell(c, event("first", { action: "import", state: "ok" }));
	assert.ok(!/Import complete/.test(c.text()));
	assert.match(c.text(), /The last request has finished/);
});

t("8: when the last news of an earlier request is lost, Framey asks again until it has ended", async () => {
	let state = "cancelling";
	const c = boot(false, {
		catalog_install: () => ({ error: "Another plugin is being installed", code: "busy" }),
		catalog_job: () => ({ job: event("first", { state, error: state === "failed" ? REASON : null }) }),
	});
	await c.open();
	await c.click("Details: Module first");
	await c.click("Install Module first");
	await c.click("Install");
	assert.match(c.text(), /Finishing the last request/);
	state = "failed";
	c.clock.tick(5000);
	await settle();
	assert.ok(c.text().includes(REASON));
	assert.equal(c.find("Install Module first").getAttribute("aria-disabled"), "false");
	const asked = c.sent("catalog_job").length;
	c.clock.tick(120000);
	await settle();
	assert.equal(c.sent("catalog_job").length, asked, "and then stops asking");
});

t("8: a service that no longer answers ends the waiting with plain words", async () => {
	let calls = 0;
	const c = boot(false, {
		catalog_install: () => ({ error: "Another plugin is being installed", code: "busy" }),
		catalog_job: () => (calls++ ? { error: "Example: no answer" } : { job: event("first") }),
	});
	await c.open();
	await c.click("Details: Module first");
	await c.click("Install Module first");
	await c.click("Install");
	for (let n = 0; n < 10; n++) {
		c.clock.tick(5000);
		await settle();
	}
	assert.ok(!/Finishing the last request/.test(c.text()));
	assert.match(c.text(), /could not be confirmed/);
	assert.ok(c.sent("catalog_job").length < 6);
});

/* A window opened after the service itself restarted: nobody can say any more how the install went. */
const restarted = async (added, replies = {}) => {
	const first = boot(false, many(new Set(), { catalog_install: () => wait().reply }));
	await toPage8(first);
	await install(first, "29");
	return boot(false, many(added, { catalog_job: () => ({ job: null }), ...replies }), first.saved());
};

t("A: an unknown result is not called a failure, and a plugin that is there is simply installed", async () => {
	const c = await restarted(new Set(["29"]));
	await c.open();
	assert.match(c.text(), /It is on this headset/);
	assert.ok(c.has("Manage Entry 29"));
	assert.ok(!/failed|not installed|could not be confirmed/i.test(c.all()));
	await c.click("Back");
	assert.match(c.find("Details: Entry 29").textContent, /Installed/);
});

t("A: when it is not there either, the page says that Framey does not know, and Install is on offer", async () => {
	const c = await restarted(new Set());
	await c.open();
	assert.match(c.text(), /could not be confirmed/);
	assert.ok(!/failed|not installed/i.test(c.all()));
	assert.equal(c.find("Install Entry 29").getAttribute("aria-disabled"), "false");
	await c.click("Back");
	assert.match(c.find("Details: Entry 29").textContent, /Not confirmed/);
	const away = await restarted(new Set());
	away.w.Framey._panel(true);
	away.clock.tick(5000);
	await settle();
	assert.match(away.all(), /could not confirm that Entry 29 was installed/);
	assert.ok(!/was not installed/.test(away.all()));
});

t("A: the same for an import whose answer cannot be trusted", async () => {
	const c = await decky({}, { catalog_import: () => ({ ok: "something-else" }) });
	await c.click("Details: Palette helper");
	await c.click("Review experimental import");
	await c.click("Import experimental profile");
	assert.match(c.text(), /could not be confirmed/);
	assert.ok(!/failed/i.test(c.text()));
	await c.click("Back");
	assert.match(c.find("Details: Palette helper").textContent, /Not confirmed/);
});

t("A: an install that takes longer than Framey waits for an answer has not failed", async () => {
	let state = "running";
	const c = boot(false, {
		catalog_install: () => ({ error: "Framey core did not reply in 15 s" }),
		catalog_job: () => ({ job: event("first", { state }) }),
	});
	await c.open();
	await c.click("Details: Module first");
	await c.click("Install Module first");
	await c.click("Install");
	assert.match(c.text(), /Downloading, 25%/);
	assert.ok(!/failed|did not reply/i.test(c.text()));
	await tell(c, event("first", { state: "ok" }));
	assert.match(c.text(), /Installation complete/);
});

t("B: a kept record that cannot be read does no harm and shows no nonsense", async () => {
	const good = { key: "k", id: "first", store: "framey", name: "Module first", at: Date.now() };
	const wrong = { toString: 1 };
	for (const change of [{ name: wrong }, { id: wrong }, { key: wrong }, { store: wrong }, { at: "now" }]) {
		const c = boot(false, {}, { fyStoreJob: JSON.stringify({ ...good, done: { added: true }, ...change }) });
		await c.open();
		assert.ok(c.has("Details: Module first"), JSON.stringify(change));
		assert.ok(!/is installed/.test(c.all()));
	}
	for (const done of [{ error: wrong }, { error: [1], note: wrong, message: wrong }, { note: "x".repeat(5000) }]) {
		const place = { store: "framey", at: "browse", list: wrong, start: wrong, item: wrong };
		const c = boot(false, {}, { fyStoreJob: JSON.stringify({ ...good, version: wrong, busy: wrong, done, place }) });
		await c.open();
		assert.ok(c.has("Details: Module first"));
		assert.ok(!/object Object/.test(c.all()));
		assert.ok(!c.all().includes("x".repeat(601)));
	}
	const list = boot(false, {}, { fyStoreJob: "[1," });
	await list.open();
	assert.ok(list.has("Details: Module first"));
});

const waiting = async state => {
	const c = boot(false, {
		catalog_install: () => ({ error: "Another plugin is being installed", code: "busy" }),
		catalog_job: () => ({ job: event("first", { state: state.now, error: state.now === "failed" ? REASON : null }) }),
	});
	await c.open();
	await c.click("Details: Module first");
	await c.click("Install Module first");
	await c.click("Install");
	return c;
};
const pass = async (c, seconds) => {
	for (let n = 0; n < seconds; n += 5) {
		c.clock.tick(5000);
		await settle();
	}
};

t("8: asking stops while the Store is not on screen, and an opened Store asks at once", async () => {
	const state = { now: "running" };
	const c = await waiting(state);
	await pass(c, 10);
	const asked = c.sent("catalog_job").length;
	assert.equal(asked, 3, "once at the start and then every 5 seconds");
	c.w.Framey.pages.store.leave();
	await pass(c, 60);
	assert.ok(c.sent("catalog_job").length <= asked, "nobody is looking");
	await c.open();
	assert.equal(c.sent("catalog_job").length, asked + 1);
	c.w.Framey._panel(false);
	await pass(c, 60);
	assert.equal(c.sent("catalog_job").length, asked + 1, "nor while Framey is closed");
	c.w.Framey._panel(true);
	await settle();
	assert.equal(c.sent("catalog_job").length, asked + 2);
	state.now = "failed";
	await pass(c, 5);
	const last = c.sent("catalog_job").length;
	await pass(c, 60);
	assert.equal(c.sent("catalog_job").length, last, "it has ended");
	assert.equal(c.clock.pending(), 0, "and no timer is left");
});

t("9: when the request to cancel gets no answer, Cancel stays on offer", async () => {
	const c = boot(false, {
		catalog_install: () => wait().reply,
		catalog_cancel: () => ({ error: "Framey core did not reply in 15 s" }),
	});
	await c.open();
	await c.click("Details: Module first");
	await c.click("Install Module first");
	await c.click("Install");
	await tell(c, event("first"));
	await c.click("Cancel installation");
	assert.match(c.text(), /did not reply/);
	assert.ok(c.has("Cancel installation"));
	await c.click("Cancel installation");
	assert.equal(c.sent("catalog_cancel").length, 2);
});

t("10: the first screen says which list it shows when it is not the usual one, and what the service says about it", async () => {
	const usual = boot();
	await usual.open();
	assert.equal(usual.box.querySelector(".fys-title").textContent, "Store");
	const custom = boot(false, {
		catalog_sources: () => ({ source: { id: "custom", url: "https://example.com/list.json" } }),
	});
	await custom.open();
	assert.match(custom.box.querySelector(".fys-title").textContent, /Store.*Custom/);
	const notice = "Example: your saved Store source could not be read, so Stable is shown.";
	const told = boot(false, { catalog_list: arg => ({ ...rowsFrom(arg, 9), notice }) });
	await told.open();
	assert.ok(told.text().includes(notice));
	assert.equal(told.box.querySelectorAll(".fys-row").length, 4, "still four rows");
	await told.click("Next page");
	assert.ok(told.has("Details: Entry 3"), "and no plugin is skipped");
});

t("12: an installed plugin offers Manage instead of a button that does nothing", async () => {
	const item = entry("first", { installed: true });
	const c = boot(false, { catalog_details: () => ({ entry: item, origin: "downloaded" }) });
	const opened = [];
	c.w.Framey.open = route => opened.push(route);
	await c.open();
	await c.click("Details: Module first");
	await c.click("Manage Module first");
	assert.deepEqual(opened, ["#home"]);
	const places = [];
	c.w.__S.K.openHome = place => places.push(place);
	await c.open();
	await c.click("Details: Module first");
	await c.click("Manage Module first");
	assert.deepEqual(JSON.parse(JSON.stringify(places)), [{ tab: "plugins", plugin: "first" }]);
	const other = await decky({ installed: true });
	await other.click("Details: Palette helper");
	assert.ok(other.has("Manage Palette helper"));
	assert.ok(!other.has("Review experimental import"));
});

t("13: signs that turn the writing direction around never reach the page", async () => {
	const name = "Mod\u202egnp.exe\u2066 first";
	const item = entry("first", { name, description: "A \u202e text" });
	const c = boot(false, {
		catalog_list: () => ({ rows: [item], total: 1, origin: "downloaded" }),
		catalog_details: () => ({ entry: item, origin: "downloaded" }),
	});
	await c.open();
	assert.ok(!/[\u202a-\u202e\u2066-\u2069]/.test(c.box.innerHTML));
	await c.click("Details: Modgnp.exe first");
	assert.ok(!/[\u202a-\u202e\u2066-\u2069]/.test(c.box.innerHTML));
});

run(tests);
