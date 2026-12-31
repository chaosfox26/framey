"use strict";
/* "How did it go?": one answer, the finished text to read, and nothing sent by itself. */
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const { open, plugin, settle } = require("./home-fixture");

const core = env => env.window.__S.K;
/* As the service brings the file, only when it is asked for: see FAMILY in fy_frontend.py. */
const read = file => readFileSync(join(__dirname, "../..", file), "utf8");
const FAMILY = JSON.parse(read("fy_frontend.py").match(/\nFAMILY = (".*")\n/)[1]);
const bring = env =>
	env.window.eval("(" + FAMILY.replace("%s", () => read("fy-home-verdict.js")) + ")").call(core(env));

const LIST = { kind: "list", where: "github.com/example/list" };
const TEXT = "**Plugin and version:** Night Clock 1.0.0\n- **Last errors:** \n`2027-02-02 OSError: made up`";
const TITLE = "Test report: Night Clock 1.0.0 works";
const REPORT = "How did it go?";
const start = async (t, { facts = {}, made = {}, clock = {}, more = {}, without } = {}) => {
	const env = await open(t, {
		list: [plugin("clock", "Night Clock", clock)],
		report_draft: arg => {
			if (arg.went) return { made: 7, title: TITLE, text: TEXT, to: LIST, opens: true, ...made };
			if (!without) bring(env);
			return { to: LIST, others: 3, named: 2, mistakes: 1, ...facts };
		},
		report_open: { requested: true, in_steam: true },
		...more,
	});
	env.copied = [];
	Object.defineProperty(env.window.navigator, "clipboard", {
		configurable: true,
		value: { writeText: async words => env.copied.push(words) },
	});
	await env.press(/^Night Clock/);
	await env.press("More for Night Clock");
	return env;
};
const asked = env => env.sent("report_draft").filter(call => call.arg.went);
const write = (env, words) => {
	const field = env.box().querySelector(".fyh-field");
	field.value = words;
	field.dispatchEvent(new env.window.Event("input"));
};

test("two presses lead to the finished text, and it says before where it goes", async t => {
	const env = await start(t);
	assert.equal(core(env).homeVerdict, undefined, "its page is not in the window before");
	await env.press(REPORT);
	assert.match(env.said(), /How did it go\?/);
	assert.match(env.said(), /You read the report first.*github\.com\/example\/list/);
	await env.press("It works");
	assert.deepEqual(asked(env)[0].arg, { tried: "clock", went: "works", line: "", names: false, mistakes: true });
	assert.match(env.said(), /Plugin and version: Night Clock 1\.0\.0/);
	assert.doesNotMatch(env.said(), /\*\*|`/);
	assert.match(env.said(), /in English/);
	assert.ok(env.said().includes(TITLE), "what will stand above it on GitHub can be read too");
	assert.equal(env.sent("report_open").length, 0, "nothing opens by itself");
});

test("each answer is its own, and what was typed and chosen goes with it and is still there afterwards", async t => {
	const env = await start(t);
	await env.press(REPORT);
	write(env, "After sleep it stays dark.");
	await env.press("Name the other plugins", "switch");
	await env.press("Its last errors", "switch");
	assert.equal(env.find("Its last errors", "switch").getAttribute("aria-checked"), "false");
	await env.press("Partly");
	const said = { tried: "clock", line: "After sleep it stays dark.", names: true, mistakes: false };
	assert.deepEqual(asked(env)[0].arg, { ...said, went: "partly" });
	await env.press("Back");
	assert.equal(env.box().querySelector(".fyh-field").value, said.line);
	assert.equal(env.find("Name the other plugins", "switch").getAttribute("aria-checked"), "true");
	await env.press("It doesn't");
	assert.deepEqual(asked(env)[1].arg, { ...said, went: "fails" });
});

test("switches with nothing behind them are not there", async t => {
	const env = await start(t, { facts: { named: 0, mistakes: 0 } });
	await env.press(REPORT);
	assert.equal(env.box().querySelectorAll('[role="switch"]').length, 0);
});

test("Copy takes exactly the text of the service and says so", async t => {
	const env = await start(t);
	await env.press(REPORT);
	await env.press("It works");
	await env.press("Copy");
	assert.deepEqual(env.copied, [TEXT]);
	assert.ok(env.find("Copied"));
});

const field = env => env.box().querySelector("textarea");
test("after a failed Copy the whole text stands in a field, selected, and Back leads to the report", async t => {
	for (const clipboard of [undefined, { writeText: () => Promise.reject(new Error("made up")) }]) {
		const env = await start(t);
		Object.defineProperty(env.window.navigator, "clipboard", { configurable: true, value: clipboard });
		await env.press(REPORT);
		await env.press("It works");
		await env.press("Copy");
		assert.match(env.said(), /Copy did not work here/);
		assert.equal(field(env).value, TEXT);
		assert.equal(field(env).readOnly, true);
		assert.equal(env.window.document.activeElement, field(env));
		assert.deepEqual([field(env).selectionStart, field(env).selectionEnd], [0, TEXT.length]);
		await env.press("Back");
		assert.ok(env.find("Open on GitHub"));
	}
});

test("a Copy that fails late does not take the person back", async t => {
	const env = await start(t);
	let fail;
	env.window.navigator.clipboard.writeText = () => new Promise((_, no) => (fail = no));
	await env.press(REPORT);
	await env.press("It works");
	await env.press("Copy");
	await env.press("Back");
	fail(new Error("made up"));
	await settle();
	assert.equal(field(env), null);
	assert.match(env.said(), /How did it go\?/);
});

test("the page opens with one press, and Framey does not say that anything was sent", async t => {
	const env = await start(t);
	await env.press(REPORT);
	await env.press("It works");
	await env.press("Open on GitHub");
	assert.deepEqual(env.sent("report_open")[0].arg, { tried: "clock", made: 7 });
	assert.match(env.said(), /open in Steam.*Nothing is sent until you send it there yourself/);
	await env.press("Done");
	assert.ok(env.find(/^Restart/), "back where it began");
});

test("without a page to open there is only Copy", async t => {
	const none = { kind: "none", where: "" };
	const env = await start(t, { facts: { to: none }, made: { to: none, opens: false } });
	await env.press(REPORT);
	assert.match(env.said(), /copy it and pass it on/);
	await env.press("It works");
	assert.ok(env.find("Copy"));
	assert.equal(env.find("Open on GitHub"), undefined);
});

test("a report too long for a link says so, because the button that opens it is missing", async t => {
	const env = await start(t, { made: { opens: false } });
	await env.press(REPORT);
	await env.press("It works");
	assert.equal(env.find("Open on GitHub"), undefined);
	assert.match(env.window.document.body.textContent, /too long to open by itself/);
});

test("a page that did not open leads back to the text, where Copy is", async t => {
	const error = "The page could not be opened. Copy the report instead.";
	const env = await start(t, { more: { report_open: { error, code: "no_browser" } } });
	await env.press(REPORT);
	await env.press("It works");
	await env.press("Open on GitHub");
	assert.match(env.said(), /Copy the report instead/);
	await env.press("Back");
	assert.ok(env.find("Copy"));
});

test("a report that cannot be made is said on the plugin's page", async t => {
	const error = "This report cannot be made right now.";
	const env = await start(t, { more: { report_draft: { error, code: "unavailable" } } });
	await env.press(REPORT);
	assert.match(env.said(), /cannot be made right now/);
	const damaged = await start(t, { without: true });
	await damaged.press(REPORT);
	assert.match(damaged.said(), /did not work/);
});

test("it is also there beside the switch for messages", async t => {
	const env = await start(t, { clock: { messages: true } });
	assert.ok(env.find("Messages in Steam", "switch"));
	await env.press(REPORT);
	assert.match(env.said(), /How did it go\?/);
	await settle();
});
