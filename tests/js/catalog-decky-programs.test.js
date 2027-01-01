"use strict";
// What the Decky Store says about the programs of a plugin that was looked at: refused, let in, or fetched from elsewhere.
const assert = require("assert");
const { boot, entry, run } = require("./catalog-window-fixture.cjs");
const tests = [];
const t = (name, check) => tests.push([name, check]);
const HASH = "123456789abc".padEnd(64, "0");
const PC = "Uses a program made for PC processors. There is no version for this headset yet";
const BRINGS = "Brings a program: tool 1.0. Framey fetches it from tools.example.com (20 MB) and checks it.";

const looked = async (programs, look = true, reply = { ok: "first" }, more = {}, older = false, bytes = 30e6) => {
	const item = entry("first", {
		name: "Example",
		format: "decky",
		read_only: true,
		hash: HASH,
		versions: [{ name: "1", identity: "version-one", hash: HASH }],
	});
	const assessment = {
		not_executed: true,
		verified_sha256: true,
		native_binaries: [{ path: "bin/tool", format: "ELF", architecture: "aarch64" }],
		has_frontend: true,
		own_scripts: 0,
		programs,
		...more,
	};
	const c = boot(true, {
		catalog_list: () => ({ rows: [item], total: 1, origin: "downloaded" }),
		catalog_details: arg => ({
			entry: item,
			origin: "downloaded",
			...(arg.measure && { download: { bytes, free: 50e9 } }),
		}),
		catalog_assess: () => ({ id: "first", format: "decky", read_only: true, version: "1", hash: HASH, assessment }),
		catalog_import: () => reply,
	});
	c.w.FRAMEY_DECKY_HELD = {};
	c.w.FY_RUNTIME.decky_compat = { profile: 1, import: true };
	if (older) {
		/* Decky support and Framey are updated separately. */
		const { optionalRuntime } = c.w.__S.K,
			{ store } = optionalRuntime;
		optionalRuntime.store = context =>
			store({ ...context, storeView: { ...context.storeView, namesFetches: undefined } });
	}
	await c.open();
	await c.click("Details: Example");
	if (look) await c.look();
	return c;
};

t("a program that cannot run here keeps the plugin out, with its reason", async () => {
	const c = await looked({ why: PC, needs: [], words: [] });
	assert.ok(c.text().includes(PC));
	assert.ok(!c.has("Install"));
});

t("a program for this headset does not keep it out, and nothing extra is asked for", async () => {
	const c = await looked({ why: "", needs: [], words: [] });
	assert.ok(!c.text().includes("Brings a program"));
	await c.click("Install");
	assert.equal(c.sent("catalog_import")[0].arg.programs, undefined);
});

const NEED = { name: "tool 1.0", host: "tools.example.com", bytes: 20e6, sha256: "a".repeat(64) };

t("many files for PC games from one place are one line, with every fingerprint in the yes", async () => {
	const needs = Array.from({ length: 14 }, (_, n) => ({
		...NEED,
		name: "part-" + n,
		games: true,
		bytes: null,
		sha256: String(n).padStart(64, "0"),
	}));
	const c = await looked({ why: "", needs, words: ["Made-up files."] });
	assert.ok(c.text().includes("Framey fetches its files for PC games"), c.text());
	await c.click("Install");
	assert.ok(!c.text().includes("part-1"));
	await c.click("Install");
	assert.deepEqual(
		[...c.sent("catalog_import")[0].arg.programs],
		needs.map(need => need.sha256),
	);
	const older = await looked({ why: "", needs, words: ["Made-up files."] }, true, undefined, {}, true);
	await older.click("Install");
	assert.ok(older.text().includes("Framey also fetches 14 files for PC games from tools.example.com."), older.text());
});

t("a program from elsewhere is said before the yes, counted in the size, and the yes names it", async () => {
	const c = await looked({ why: "", needs: [NEED], words: [BRINGS] });
	await c.click("Install");
	assert.ok(c.text().includes(BRINGS), c.text());
	assert.match(c.text(), /50 MB/);
	assert.equal(c.sent("catalog_import").length, 0);
	await c.click("Install");
	assert.deepEqual([...c.sent("catalog_import")[0].arg.programs], [NEED.sha256]);
});

t("an older Framey, whose window cannot draw them by themselves, still names each before the yes", async () => {
	const second = { ...NEED, name: "helper 2", bytes: null };
	const c = await looked({ why: "", needs: [NEED, second], words: [BRINGS] }, true, undefined, {}, true);
	await c.click("Install");
	assert.match(
		c.text(),
		/fetches tool 1\.0 from tools\.example\.com \(20 MB\) and helper 2 from tools\.example\.com \(up to 100 MB\)\./,
	);
});

t("an older Framey that does not pass the list on says where to see it", async () => {
	const c = await looked({}, false, { error: "x", code: "programs_first" }, {}, true);
	await c.click("Install");
	assert.equal(c.sent("catalog_import")[0].arg.programs, undefined);
	assert.match(c.text(), /Press "See what it needs" first/);
});

t("a size nobody knows is said, and never left out of the sum", async () => {
	const c = await looked({ why: "", needs: [NEED, { ...NEED, bytes: null }], words: [BRINGS] });
	await c.click("Install");
	assert.match(c.text(), /Over 50 MB/);
	const small = await looked(
		{ why: "", needs: [{ ...NEED, bytes: null }], words: [BRINGS] },
		true,
		undefined,
		{},
		false,
		9e5,
	);
	await small.click("Install");
	assert.match(small.text(), /Size not known · 50 GB free/);
	assert.ok(!/Over|Less than/.test(small.text()), small.text());
});

t("without a look first, the service names them all, and only then a yes can cover them", async () => {
	const words = Array.from(
		{ length: 3 },
		(_, n) => "Program " + n + ". " + "It says a lot. ".repeat(20) + "End " + n + ".",
	);
	const needs = words.map((_, n) => ({ ...NEED, name: "tool " + n, sha256: String(n).repeat(64) }));
	const c = await looked({}, false, {
		error: "Nothing was changed yet. This plugin also needs programs from elsewhere.",
		code: "programs_first",
		programs: { why: "", needs, left: [], words },
	});
	assert.ok(!c.text().includes("Program 0"));
	await c.click("Install");
	assert.equal(c.sent("catalog_import").length, 1);
	assert.equal(c.sent("catalog_import")[0].arg.programs, undefined);
	assert.match(c.text(), /Install this plugin\?/, "the question comes by itself");
	await c.click("Cancel");
	assert.match(c.text(), /Nothing was changed yet/);
	assert.ok(!/Installation failed/.test(c.text()), "nothing went wrong");
	await c.click("Install");
	assert.equal(c.sent("catalog_import").length, 1);
	for (const each of words) assert.ok(c.text().includes(each), each.slice(-10));
	await c.click("Install");
	assert.deepEqual(
		[...c.sent("catalog_import")[1].arg.programs],
		needs.map(need => need.sha256),
	);
});

t("the card does not blame a PC program that is replaced or stays off", async () => {
	const x86 = { architecture: "x86_64", architecture_status: "incompatible" };
	for (const [needs, said] of [
		[[NEED], /Framey fetches its program for this headset/],
		[[], /Its parts for PCs stay off here/],
	]) {
		const c = await looked({ why: "", needs, words: [BRINGS] }, true, undefined, x86);
		assert.doesNotMatch(c.text(), /Unlikely to work|made for PC chips|Needs an ARM64 build/);
		assert.match(c.text(), said);
	}
	const c = await looked({ why: PC, needs: [], words: [] }, true, undefined, x86);
	assert.ok(c.text().includes(PC));
});

run(tests);
