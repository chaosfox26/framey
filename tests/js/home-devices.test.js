"use strict";
/* A plugin asks for a device at home: from its button to Allow, and every way that must end without a yes. */
const test = require("node:test");
const assert = require("node:assert/strict");
const { open, plugin, settle, later } = require("./home-fixture");

const LAMP = { name: "Living room lamp", host: "lamp.local", address: "192.168.1.40" };
const ASKED = {
	plugin: "Lamp Switch",
	label: "your lamp",
	why: "Turns it on and off",
	state: "not_allowed",
	name: "",
	begins: "192.168.1.",
};
const SEEN = {
	ticket: "t1",
	name: LAMP.name,
	address: LAMP.address,
	port: 80,
	encrypted: false,
	own_certificate: false,
	router: false,
	sure: true,
};
const asked = (env, method) => env.calls.filter(c => c.method === method).map(c => c.arg);

/* The plugin's page is on the screen, and a person has just pressed something on it. */
const begin = async (t, answers = {}, options = {}) => {
	const env = await open(
		t,
		{
			list: [plugin("switch", "Lamp Switch", { home: { lamp: { label: "your lamp" } } })],
			home_ask: ASKED,
			home_search: { devices: [LAMP], searched: true },
			home_look: SEEN,
			home_answer: { ok: true, name: LAMP.name },
			home_list: { devices: [] },
			...answers,
		},
		{ person: true, ...options },
	);
	const { document } = env.window;
	let asks = () => {};
	env.window.__S.K.bind("switch", "switch-token", { name: "Lamp Switch" }).register({
		render: (box, api) => {
			env.api = api;
			const button = document.createElement("button");
			button.id = "ask";
			button.onclick = () => asks();
			box.append("The switch", button);
		},
	});
	env.window.Framey.open("switch");
	await settle();
	/* The page asks by itself, as a script can at any time. */
	env.ask = async (key = "lamp") => {
		const result = {};
		env.api.home.choose(key).then(
			value => (result.value = value),
			error => (result.error = error),
		);
		await settle();
		return result;
	};
	/* A person presses the plugin's own button, and the page asks. */
	env.choose = async key => {
		let result;
		asks = () => (result = env.ask(key));
		env.real = true;
		document.getElementById("ask").click();
		env.real = false;
		asks = () => {};
		return result;
	};
	const { performance } = env.window,
		started = performance.now.bind(performance);
	let passed = 0;
	env.pass = ms => (passed += ms);
	performance.now = () => started() + passed;
	/* A person presses after a moment, and the button they press has the focus. */
	env.hand = async (name, role) => {
		later(env, 600);
		passed += 600;
		env.real = true;
		const control = env.find(name, role);
		if (control) control.focus();
		await env.press(name, role);
		env.real = false;
	};
	return env;
};

/* The button "More" on the plugin's own page. */
const more = async env => {
	env.window.__S.K.homePlugin = "switch";
	env.window.Framey.open("#home");
	await settle();
};

test("three presses lead from the plugin's button to its device", async t => {
	const env = await begin(t);
	const result = await env.choose();
	assert.ifError(result.error);
	assert.match(env.said(), /Lamp Switch/);
	await env.hand(/^Living room lamp/);
	assert.deepEqual(asked(env, "home_look"), [
		{ id: "switch", key: "lamp", at: "lamp.local", address: "192.168.1.40", name: "Living room lamp" },
	]);
	assert.match(env.said(), /Let Lamp Switch use “Living room lamp”\?/);
	assert.match(env.said(), /192\.168\.1\.40, port 80/);
	assert.match(env.said(), /whatever the device allows/);
	assert.match(env.said(), /Turns it on and off/);
	assert.match(env.said(), /Not encrypted/);
	assert.match(env.said(), /Take it back/);
	await env.hand("Allow");
	assert.deepEqual(asked(env, "home_answer"), [{ id: "switch", key: "lamp", ticket: "t1", strict: false }]);
	assert.equal(result.value.name, "Living room lamp");
	assert.equal(env.window.__S.K.tab(), "switch", "back on the plugin's page");
});

test("not now is an answer, not a mistake, and nothing is allowed", async t => {
	const env = await begin(t);
	const result = await env.choose();
	await env.hand(/^Living room lamp/);
	assert.equal(env.document.activeElement.getAttribute("aria-label"), "Not now");
	await env.hand("Not now");
	assert.equal(result.value, null);
	assert.deepEqual(asked(env, "home_answer"), []);
	assert.equal(env.window.__S.K.tab(), "switch");
});

test("the second half of a double press answers nothing", async t => {
	const env = await begin(t);
	const result = await env.choose();
	await env.hand(/^Living room lamp/);
	env.real = true;
	await env.press("Allow");
	await env.press("Not now");
	env.real = false;
	assert.deepEqual(asked(env, "home_answer"), []);
	assert.deepEqual(result, {});
	await env.hand("Allow");
	assert.equal(asked(env, "home_answer").length, 1);
});

test("a script cannot press Allow", async t => {
	const env = await begin(t);
	await env.choose();
	await env.hand(/^Living room lamp/);
	later(env, 600);
	await env.press("Allow");
	assert.deepEqual(asked(env, "home_answer"), []);
});

test("without a press no question appears, and a hundred calls make one", async t => {
	const env = await begin(t, {}, { trusted: "require" });
	assert.equal((await env.ask()).error.code, "needs_press");
	assert.equal(env.window.__S.K.tab(), "switch");
	await env.choose();
	for (let i = 0; i < 99; i++) assert.equal((await env.ask()).error.code, "busy");
	assert.equal(asked(env, "home_ask").length, 1);
});

test("one press is good for one question, and Not now is no press on the plugin's page", async t => {
	const env = await begin(t);
	await env.choose();
	await env.hand(/^Living room lamp/);
	await env.hand("Not now");
	assert.equal((await env.ask()).error.code, "needs_press");
	assert.equal((await env.choose()).error, undefined);
	assert.equal(asked(env, "home_ask").length, 2);
});

test("a press is over after a few seconds, or when something else was pressed", async t => {
	const env = await begin(t, {}, { trusted: "require" });
	const press = e => {
		env.real = true;
		e.click();
		env.real = false;
	};
	press(env.document.getElementById("ask"));
	env.pass(6000);
	assert.equal((await env.ask()).error.code, "needs_press");
	press(env.document.getElementById("ask"));
	press(env.document.body);
	assert.equal((await env.ask()).error.code, "needs_press");
	press(env.document.getElementById("ask"));
	assert.equal((await env.ask()).error, undefined);
});

test("a key that is held down is one press, and so is the click the browser makes from it", async t => {
	const env = await begin(t, {}, { trusted: "require" });
	const enter = repeat => {
		/* The page is drawn anew after a question, and its button with it. */
		const button = env.document.getElementById("ask");
		env.real = true;
		button.dispatchEvent(new env.window.KeyboardEvent("keydown", { key: "Enter", bubbles: true, repeat }));
		button.dispatchEvent(new env.window.MouseEvent("click", { bubbles: true, detail: 0 }));
		env.real = false;
	};
	enter(false);
	assert.equal((await env.ask()).error, undefined);
	await env.hand("Back");
	enter(true);
	assert.equal((await env.ask()).error.code, "needs_press");
	enter(false);
	assert.equal((await env.ask()).error, undefined);
});

test("a plugin whose page is not on the screen cannot ask", async t => {
	const env = await begin(t);
	env.window.Framey.open("#settings");
	await settle();
	assert.equal((await env.ask()).error.code, "not_shown");
	assert.deepEqual(asked(env, "home_ask"), []);
});

test("closing Framey or leaving for another tab is no", async t => {
	for (const way of ["Close", "Back"]) {
		const env = await begin(t);
		const result = await env.choose();
		await env.hand(/^Living room lamp/);
		await env.hand(way);
		if (way === "Back") await env.hand("Back");
		later(env, 10);
		await settle();
		assert.equal(result.value, null, way);
		assert.deepEqual(asked(env, "home_answer"), []);
		env.window.Framey.open("switch");
		await settle();
		assert.equal((await env.choose()).error, undefined, "it can ask again");
	}
});

test("a plugin that asks for no such device gets the reason", async t => {
	const env = await begin(t, {
		home_ask: { error: "This plugin does not ask for such a device", code: "home_not_asked" },
	});
	const result = await env.choose("other");
	assert.equal(result.error.code, "home_not_asked");
	assert.equal(env.window.__S.K.tab(), "switch");
});

test("an address is typed on the number pad", async t => {
	const env = await begin(t, { home_search: { devices: [], searched: true } });
	await env.choose();
	assert.match(env.said(), /No device announced itself/);
	await env.hand("Type its address");
	const field = env.box().querySelector(".fyh-field");
	assert.equal(field.value, "192.168.1.");
	for (const key of ["4", "1", "Delete", "0", "Colon", "8", "1"]) await env.hand(key);
	assert.equal(field.value, "192.168.1.40:81");
	await env.hand("Next");
	assert.deepEqual(asked(env, "home_look"), [{ id: "switch", key: "lamp", at: "192.168.1.40:81" }]);
	assert.match(env.said(), /Let Lamp Switch use/);
});

test("back from the question is the screen before, without another search", async t => {
	const env = await begin(t);
	await env.choose();
	await env.hand(/^Living room lamp/);
	await env.hand("Back");
	assert.ok(env.find(/^Living room lamp/));
	await env.hand("Type its address");
	await env.hand("7");
	await env.hand("Next");
	await env.hand("Back");
	assert.equal(env.box().querySelector(".fyh-field").value, "192.168.1.7");
	await env.hand("Back");
	assert.ok(env.find(/^Living room lamp/));
	assert.equal(asked(env, "home_search").length, 1);
});

test("leaving while Framey still looks ends the search, a finished one is left alone", async t => {
	const stops = env => asked(env, "home_search").filter(arg => arg.stop);
	for (const way of ["Not now", "Type its address", "Close"]) {
		const env = await begin(t, { home_search: () => new Promise(() => {}) });
		await env.choose();
		assert.deepEqual(stops(env), []);
		await env.hand(way);
		assert.deepEqual(stops(env), [{ id: "switch", key: "lamp", stop: true }], way);
	}
	const env = await begin(t);
	await env.choose();
	await env.hand("Type its address");
	assert.deepEqual(stops(env), []);
});

test("an address that is refused can be mended", async t => {
	const env = await begin(t, { home_look: { error: "The device was not found", code: "home_unreachable" } });
	await env.choose();
	await env.hand("Type its address");
	await env.hand("9");
	await env.hand("Next");
	assert.match(env.said(), /The device was not found/);
	assert.equal(env.box().querySelector(".fyh-field").value, "192.168.1.9");
});

test("no search on this headset says so and still lets one type", async t => {
	const env = await begin(t, { home_search: { devices: [], searched: false } });
	await env.choose();
	assert.match(env.said(), /cannot search/);
	assert.ok(env.find("Type its address"));
});

test("many devices are turned in pages", async t => {
	const devices = Array.from({ length: 7 }, (_, i) => ({
		name: "Lamp " + i,
		host: "l" + i + ".local",
		address: "192.168.1." + (50 + i),
	}));
	const env = await begin(t, { home_search: { devices, searched: true } });
	await env.choose();
	assert.ok(env.find(/^Lamp 0/) && env.find(/^Lamp 2/) && !env.find(/^Lamp 3/));
	await env.hand("Next page");
	assert.ok(env.find(/^Lamp 3/) && !env.find(/^Lamp 0/));
});

test("the router gets a stricter question", async t => {
	const env = await begin(t, { home_look: { ...SEEN, name: "192.168.1.1", address: "192.168.1.1", router: true } });
	await env.choose();
	await env.hand(/^Living room lamp/);
	assert.match(env.said(), /This is your router/);
	assert.equal(env.find("Allow"), undefined);
	await env.hand("Allow anyway");
	assert.equal(asked(env, "home_answer")[0].strict, true);
});

test("a device that cannot be recognised for certain says so", async t => {
	const env = await begin(t, { home_look: { ...SEEN, sure: false } });
	await env.choose();
	await env.hand(/^Living room lamp/);
	assert.match(env.said(), /cannot tell for certain/);
	assert.match(env.said(), /could be your router/);
	await env.hand("Allow anyway");
	assert.equal(asked(env, "home_answer")[0].strict, true);
});

test("a yes that could not be saved is not told as a yes", async t => {
	const env = await begin(t, { home_answer: { error: "This could not be saved", code: "home_not_saved" } });
	const result = await env.choose();
	await env.hand(/^Living room lamp/);
	await env.hand("Allow");
	assert.match(env.said(), /This could not be saved/);
	assert.deepEqual(result, {});
	await env.hand("Back");
	await env.hand("Search again");
	assert.equal(asked(env, "home_search").length, 2);
	await env.hand("Back");
	assert.equal(result.value, null);
});

test("an answer that is on its way when Framey is closed is told as it ended", async t => {
	for (const [reply, told] of [
		[{ ok: true, name: LAMP.name }, LAMP.name],
		[{ error: "This could not be saved", code: "home_not_saved" }, undefined],
	]) {
		let arrive;
		const env = await begin(t, { home_answer: () => new Promise(resolve => (arrive = resolve)) });
		const result = await env.choose();
		await env.hand(/^Living room lamp/);
		await env.hand("Allow");
		await env.hand("Close");
		later(env, 10);
		await settle();
		assert.deepEqual(result, {}, "not told before it is known");
		arrive(reply);
		await settle();
		assert.ok("value" in result);
		assert.equal(result.value?.name, told);
	}
});

test("what a plugin may use is found under More, and taken back there", async t => {
	const env = await begin(t, {
		home_list: { devices: [{ key: "lamp", name: LAMP.name, address: LAMP.address, label: "your lamp" }] },
	});
	await more(env);
	assert.ok(env.find("Devices at home"), "in the list behind the dots");
	await env.press("Back");
	assert.ok(env.find("Devices at home"), "also on the plugin's card");
	await env.press(/^More for/);
	await env.press("Devices at home");
	assert.match(env.said(), /Living room lamp/);
	env.replies.home_list = { devices: [] };
	env.replies.home_forget = { ok: true };
	await env.hand(/^Remove Living room lamp/);
	assert.deepEqual(asked(env, "home_forget"), [{ id: "switch", key: "lamp" }]);
	assert.match(env.said(), /may use no device/);
	await env.hand("Back");
	assert.ok(env.find(/^Restart/));
});

test("a plugin with a Python program of its own: the page says what this question does not cover", async t => {
	for (const has_backend of [true, false]) {
		const env = await begin(t, {
			list: [plugin("switch", "Lamp Switch", { has_backend, home: { lamp: { label: "your lamp" } } })],
		});
		await more(env);
		await env.press("Devices at home");
		assert.equal(/Python program can reach devices at home without asking/.test(env.said()), has_backend);
	}
});

/* What a person picked, as files_kept of fy_picked.py says it. */
const PICKED = [
	{ root: "picked-1", name: "Pictures", where: "~/Pictures", write: true, here: true },
	{ root: "picked-2", name: "CARD", where: "/made/up/CARD", write: false, here: false },
	{ root: "picked-3", name: "Music", where: "~/Music", write: false, here: true, files: ["a\u202egnp.exe"] },
	{ root: "picked-4", name: "Films", where: "~/Films", write: false, here: true, files: ["a.mkv", "b.mkv"] },
];
test("files and folders a person picked stand in the same place, and are taken back the same way", async t => {
	const env = await begin(t, {
		list: [plugin("switch", "Lamp Switch", { picked: true, has_backend: true })],
		files_kept: { picked: PICKED },
		files_drop: { ok: true },
	});
	await more(env);
	await env.press("Files and folders");
	assert.equal(asked(env, "home_list").length, 0, "it never asked for a device");
	assert.match(env.said(), /To read and change · ~\/Pictures/);
	assert.match(env.said(), /Only to read · Not there now/);
	assert.match(env.said(), /a\ufffdgnp\.exe/, "a sign that turns the reading direction is not followed");
	assert.match(env.said(), /Python program can open files without asking/);
	await env.press("Next page");
	assert.match(env.said(), /2 files in Films/);
	env.replies.files_kept = { picked: PICKED.slice(0, 3) };
	await env.hand("Remove 2 files in Films");
	assert.deepEqual(asked(env, "files_drop"), [{ id: "switch", root: "picked-4" }]);
	assert.match(env.said(), /Pictures/, "that page is empty now, so the one before it is shown");
	assert.match(env.said(), /Removed/);
});

test("devices and folders of one plugin stand on one page", async t => {
	const env = await begin(t, {
		list: [plugin("switch", "Lamp Switch", { picked: true, home: { lamp: { label: "your lamp" } } })],
		home_list: { devices: [{ key: "lamp", name: LAMP.name, address: LAMP.address, label: "your lamp" }] },
		files_kept: { picked: PICKED.slice(0, 1) },
	});
	await more(env);
	await env.press("What it may use");
	assert.match(env.said(), /Living room lamp.*Pictures/);
});

test("a plugin that names no device has no such line", async t => {
	const env = await begin(t, { list: [plugin("switch", "Lamp Switch")] });
	await more(env);
	assert.equal(env.find("Devices at home"), undefined);
	await env.press("Back");
	assert.equal(env.find("Devices at home"), undefined);
});

test("the plugin can ask for the state only", async t => {
	const env = await begin(t, { home_state: { state: "away" } });
	assert.equal(await env.api.home.state("lamp"), "away");
	assert.deepEqual(asked(env, "home_state"), [{ key: "lamp", pid: "switch" }]);
});

test("without its file Framey still opens, and asking says what is missing", async t => {
	const env = await begin(t, {}, { without: ["fy-home-devices.js"] });
	assert.equal((await env.choose()).error.code, "home_missing");
	env.window.Framey.open("#home");
	await settle();
	assert.ok(env.find(/^Lamp Switch/));
});
