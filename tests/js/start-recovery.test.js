"use strict";
/* Framey still starts, and says what is wrong, when one of its own window files is broken or missing. */
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const { makeDom, ROOT, START, TOK, readLoaderConstants } = require("./harness");

const { PANEL_JS } = readLoaderConstants(["PANEL_JS"]);
const read = file => fs.readFileSync(path.join(ROOT, file), "utf8");
const settle = async () => {
	for (let i = 0; i < 6; i++) await new Promise(resolve => setImmediate(resolve));
};

/* Builds the page the way framey.py panel_js does, with some files replaced. */
const start = (t, changed = {}, runtime = {}) => {
	const env = makeDom();
	t.after(() => env.window.close());
	const { window } = env;
	window.eval("delete window.Framey;document.querySelectorAll('[data-fy]').forEach(e => e.remove())");
	window.FY_RUNTIME = { panel_navigation: "launcher", panel_layout: "window", trusted_input: "off", ...runtime };
	window.console.error = () => {};
	const [first, ...rest] = PANEL_JS.map(file => [file, file in changed ? changed[file] : read(file)]);
	const source = rest
		.map(([file, text]) => "try{" + (text || "throw 0") + "\n}catch(e){__FY._k(__fyt).lost(" + JSON.stringify(file) + ")}")
		.join("\n");
	env.calls.length = 0;
	env.core = window.eval("(function(__fyt){" + first[1] + "\n" + source + "\nreturn __FY&&__FY._k(__fyt);})('" + TOK + "')");
	env.FY = window.Framey;
	env.said = () => env.document.body.textContent;
	env.button = name =>
		[...env.document.querySelectorAll('[role="button"]')].find(e => (e.getAttribute("aria-label") || e.textContent) === name);
	return env;
};
const panelSaid = env => env.sent("panel").map(call => call.arg);

test("the four start files come first, in order", () => {
	assert.deepEqual(PANEL_JS.slice(0, START.length), START);
});

for (const [kind, text] of [
	["missing", ""],
	["broken", "throw new Error('made-up fault')"],
])
	test("with fy-shell.js " + kind + " Framey says so and offers a way back", async t => {
		const env = start(t, { "fy-shell.js": text });
		env.FY.restore();
		assert.deepEqual(panelSaid(env), [false]);
		env.FY.open("#launcher");
		assert.match(env.said(), /Framey's window did not load/);
		assert.doesNotMatch(env.said(), /made-up fault/);
		assert.deepEqual(panelSaid(env), [false, true]);
		env.button("Reload").click();
		assert.match(env.said(), /Reloading/);
		assert.equal(env.sent("reload").length, 1);
		env.answer(env.sent("reload")[0], { error: "Busy: another check or update is running" });
		await settle();
		assert.match(env.said(), /Busy: another check or update is running/);
		env.button("Close").click();
		assert.doesNotMatch(env.said(), /did not load/);
		assert.deepEqual(panelSaid(env), [false, true, false]);
		env.FY.toggle();
		assert.match(env.said(), /did not load/);
		env.core.dispose();
	});

test("the older Framey is offered only when the service kept one", async t => {
	const env = start(t, { "fy-shell.js": "" });
	env.FY.open("#home");
	assert.equal(env.button("Undo update"), undefined);
	env.answer(env.sent("loader")[0], { kept: true });
	await settle();
	env.button("Undo update").click();
	assert.equal(env.sent("loader_roll").length, 1);
});

test("Framey 1.0.1 is offered with what it means, and only a second press goes back", async t => {
	const env = start(t, { "fy-shell.js": "" });
	env.FY.open("#home");
	env.answer(env.sent("loader")[0], { kept: true, first: "1.0.1" });
	await settle();
	assert.equal(env.button("Undo update"), undefined);
	env.button("Use 1.0.1").click();
	assert.match(env.said(), /no safe mode.*plugins for the new Framey do not work.*Only the Framey App brings the new Framey back/);
	assert.equal(env.sent("loader_roll").length, 0);
	env.button("Go back").click();
	assert.equal(env.sent("loader_roll")[0].arg, "first");
});

test("with fy-launcher.js broken the bar icon goes straight to the window, which names it", async t => {
	const compact = start(t, { "fy-launcher.js": "throw 1" }, { panel_layout: "compact" });
	compact.FY.open("#launcher");
	assert.deepEqual(JSON.parse(JSON.stringify(compact.sent("panel_launch").map(call => call.arg))), [{ route: "#home" }]);
	const env = start(t, { "fy-launcher.js": "throw 1" });
	env.FY.open("#home");
	await answerAll(env);
	assert.match(env.said(), /Part of Framey did not load: fy-launcher\.js\. Reload or update Framey\./);
});

test("with fy-registry.js broken the window opens and names it", async t => {
	const env = start(t, { "fy-registry.js": "throw 1" });
	assert.throws(() => env.core.bind("clock", "tok-clock-0000", {}), /plugin loader did not start/);
	env.FY.open("#home");
	await answerAll(env);
	assert.match(env.said(), /did not load: fy-registry\.js/);
	assert.ok(env.button("Settings"));
});

/* What the service answers when nothing else is wrong. */
const HEALTHY = {
	list: [{ id: "clock", name: "Night Clock", version: "1.0.0", enabled: true, compat: { state: "ok" } }],
	state_get: { order: [], hidden: [], prefs: {} },
	status: { settings_state: "ok" },
	catalog_list: { rows: [], origin: "network" },
};
const answerAll = async (env, more = {}) => {
	const done = new Set();
	for (let round = 0; round < 4; round++) {
		env.calls
			.filter(call => call.id && !done.has(call.id))
			.forEach(call => {
				done.add(call.id);
				env.answer(call, { ...HEALTHY, ...more }[call.method] ?? {});
			});
		await settle();
	}
};
/* A button only helps if it can be seen. */
const seen = (env, name) => {
	const found = [...env.document.querySelectorAll('[role="button"]')].filter(
		e => (e.getAttribute("aria-label") || e.textContent) === name,
	);
	return found.find(e => {
		for (let at = e; at && at !== env.document.body; at = at.parentElement)
			if (env.window.getComputedStyle(at).display === "none") return false;
		return true;
	});
};
/* A left-out file is what the service sends when a file is too damaged to read as code. */
for (const [kind, text] of [
	["broken", "throw new Error('made-up fault')"],
	["left out", ""],
])
	for (const file of PANEL_JS.slice(1))
		test("with " + file + " " + kind + " Framey opens, names it and can be closed", async t => {
			const env = start(t, { [file]: text });
			env.FY.restore();
			env.FY.open("#home");
			await answerAll(env);
			if (file === "fy-shell.js") assert.match(env.said(), /Framey's window did not load/);
			else {
				/* The file at fault comes first. A later one is only named too when it really failed for want of that one. */
				const [first, ...others] = env.said().match(/Part of Framey did not load: (.*?\.js)\. Reload/)[1].split(", ");
				assert.equal(first, file);
				assert.deepEqual(others, [...env.core.lostFiles().slice(1)]);
				if (file !== "fy-api.js") assert.deepEqual(others, []);
			}
			assert.equal(panelSaid(env).at(-1), true);
			const close = seen(env, "Close");
			assert.ok(close, "there is a Close button in: " + env.said());
			close.click();
			assert.equal(panelSaid(env).at(-1), false);
			env.core.dispose();
		});

/* The pages for makers stand behind a line at the bottom. Without one of their files that line works as far as it can, or
   is not there; and a window that was left on one of them opens on the first screen. */
const MAKERS = {
	try_cards: {
		cards: [{ id: "one", title: "A lamp", make: "My lamp", says: "Turns on.", icon: "plugin", code: { "main.js": "x" } }],
	},
	own_list: { plugins: [{ id: "my-lamp", name: "My lamp", path: "~/framey/plugins/TEST/my-lamp" }] },
};
for (const [file, line, own] of [
	["fy-guest.js", false, false],
	["fy-home-own.js", true, false],
	["fy-home-dev.js", false, false],
	["nothing", true, true],
])
	for (const text of ["throw new Error('made-up fault')", ""])
		test("with " + file + (text ? " broken" : " left out") + " the pages for makers never lead nowhere", async t => {
			const env = start(t, { [file]: text });
			const press = async name => {
				seen(env, name).click();
				await answerAll(env, MAKERS);
			};
			env.window.localStorage.setItem("fyHome", JSON.stringify({ tab: "dev", own: "my-lamp", at: Date.now() }));
			env.FY.restore();
			env.FY.open("#home");
			await answerAll(env, MAKERS);
			if (own) {
				assert.ok(seen(env, "Try it"), env.said());
				await press("Back");
			}
			if (line) {
				assert.match(env.said(), /A lamp/);
				assert.equal(/My lamp/.test(env.said()), own);
				await press("Back");
			}
			assert.match(env.said(), /Night Clock/);
			assert.equal(!!seen(env, "Add-on dev? Check here"), line);
			assert.deepEqual([...env.core.lostFiles()], file === "nothing" ? [] : [file]);
			assert.equal(env.sent("own_start").length, 0);
		});

/* What the real service sends, with a made-up file added to its list. Nobody has to tell the window about a new file. */
const served = (text, name = "fy-made-up.js") =>
	execFileSync(
		process.env.FRAMEY_PYTHON || "python3",
		[
			"-B",
			"-c",
			[
				"import asyncio,sys",
				"sys.path.insert(0,sys.argv[1])",
				"import jharness as H",
				"loader=H.Loader()",
				"try:",
				"    fy=loader.fy",
				"    fy.PANEL_JS=fy.PANEL_JS+(sys.argv[3],)",
				"    if sys.argv[2]!='gone': (loader.root/sys.argv[3]).write_text(sys.argv[2])",
				"    print(fy.main_code()[0][0])",
				"finally:",
				"    asyncio.run(loader.close())",
			].join("\n"),
			path.join(ROOT, "tests", "fixtures", "j"),
			text,
			name,
		],
		{ encoding: "utf8", maxBuffer: 1 << 26 },
	);
const ODD = "fy-odd\"');window.ranFromName=1;('\\.js";
for (const [what, text, named, file = "fy-made-up.js"] of [
	["works", "window.madeUp=1", false],
	["breaks", "throw new Error('made-up fault')", true],
	["is empty", "", true],
	["is gone", "gone", true],
	["has a name with quotes and code in it", "throw 1", true, ODD],
])
	test("a new file in the service's list that " + what + (named ? " is named" : " is not mentioned"), async t => {
		const env = makeDom();
		t.after(() => env.window.close());
		env.window.eval("delete window.Framey;document.querySelectorAll('[data-fy]').forEach(e => e.remove())");
		env.window.console.error = () => {};
		env.window.eval(served(text, file));
		env.window.Framey.open("#settings");
		await settle();
		const said = env.document.body.textContent;
		if (named) assert.ok(said.includes("Part of Framey did not load: " + file + ". Reload"), said);
		else assert.doesNotMatch(said, /did not load/);
		assert.doesNotMatch(said, /made-up fault/);
		assert.equal(env.window.ranFromName, undefined, "a name is only ever text");
	});

test("many lost files are all named, and the strip of tiles stays free of the message", async t => {
	const env = start(t, { "fy-picker.js": "", "fy-fit.js": "" });
	env.FY.open("#launcher");
	await answerAll(env);
	assert.doesNotMatch(env.said(), /did not load/);
	env.FY.open("#home");
	await answerAll(env);
	assert.match(env.said(), /did not load: fy-fit\.js, fy-picker\.js\./);
});

test("safe mode leaves out the plugin pages on purpose, so nothing is called broken", async t => {
	const env = start(t, { "fy-pages.js": "/* The service leaves this file out of the list. */" });
	env.FY.open("#home");
	await answerAll(env, { state_get: { order: [], hidden: [], prefs: {}, safe: true } });
	assert.doesNotMatch(env.said(), /did not load/);
});

test("a page that cannot be drawn says so and offers Reload and Close", async t => {
	const env = start(t);
	env.FY.open("#home");
	await answerAll(env);
	assert.equal(seen(env, "Reload"), undefined);
	const plugin = env.core.bind("clock", "clock-token", { name: "Night Clock" });
	plugin.register({
		render() {
			throw new Error("made-up fault");
		},
	});
	env.FY.open("clock");
	assert.match(env.said(), /This page did not load\./);
	assert.doesNotMatch(env.said(), /render failed|made-up fault/);
	seen(env, "Reload").click();
	assert.equal(env.sent("reload_one")[0].arg, "clock");
	seen(env, "Close").click();
	assert.equal(panelSaid(env).at(-1), false);
});

/* Framey's own first page hides the header, so this is the case that could leave no way out at all. */
test("when Framey's own first page fails, Reload and Close stay, also when the layout is set again", async t => {
	const env = start(t, { "fy-home.js": "__FY.pages.home={render:()=>Promise.reject(new Error('made-up fault'))};" });
	await answerAll(env);
	env.FY.open("#home");
	await settle();
	const usable = () => {
		assert.match(env.said(), /This page did not load\./);
		assert.ok(seen(env, "Reload"), "Reload is there");
		assert.ok(seen(env, "Close"), "Close is there");
	};
	usable();
	env.core.setPanelLayout("window");
	usable();
	seen(env, "Close").click();
	assert.equal(panelSaid(env).at(-1), false);
});

test("a healthy Framey says nothing about missing parts", async t => {
	const env = start(t);
	env.FY.open("#home");
	await answerAll(env);
	assert.doesNotMatch(env.said(), /did not load/);
});
