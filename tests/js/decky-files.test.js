"use strict";
// openFilePicker: Decky's way to ask for a file, answered by Framey's own picker.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { compatSource } = require("./decky-compat-source.cjs");
const create = new Function(compatSource() + "\nreturn createFrameyDeckyFiles;")();

/* A picker in which the person looks into the start folder and takes the first thing there. */
function given({ cancel = false, entries = [], answer } = {}) {
	const asked = [],
		opened = [];
	const show = folder => async options => {
		opened.push({ folder, ...options, list: undefined });
		const seen = await options.list({ root: options.root, path: options.path, dirs_only: folder });
		opened.at(-1).seen = seen.entries?.map(entry => entry.name);
		return cancel ? null : { root: options.root, path: options.path + "/" + seen.entries[0].name };
	};
	const files = create({
		api: { pickFile: show(false), pickFolder: show(true) },
		ask: async question => {
			asked.push(question);
			if (answer) return answer(question);
			if ("start" in question) return { root: "Home", path: "Music" };
			if (question.list) return { root: "Home", path: "Music", entries };
			return { path: "/a/" + question.chosen.path, realpath: "/b/" + question.chosen.path };
		},
	});
	return { ...files, asked, opened };
}
const file = name => ({ name, type: "file" }),
	folder = name => ({ name, type: "dir" });

test("a file is chosen from the start folder, and comes back with both its paths", async () => {
	const g = given({ entries: [file("a.png")] });
	assert.deepEqual(await g.openFilePicker(0, "/x/Music", true, true, undefined, ["png"], true), {
		path: "/a/Music/a.png",
		realpath: "/b/Music/a.png",
	});
	assert.equal(g.opened[0].folder, false);
	assert.deepEqual(g.asked[0], { start: "/x/Music" });
	assert.deepEqual(g.asked[1], { list: { root: "Home", path: "Music", dirs_only: false, hidden: true, exts: ["png"] } });
	assert.deepEqual(g.asked[2], { chosen: { root: "Home", path: "Music/a.png" } });
});

test("a folder is chosen with 1, or when files are not wanted", async () => {
	for (const args of [[1, "/x"], [1, "/x", false]]) {
		const g = given({ entries: [folder("in")] });
		assert.equal((await g.openFilePicker(...args)).path, "/a/Music/in");
		assert.equal(g.opened[0].folder, true);
	}
});

test("the plugin's own filter is kept: a pattern or a function, and never for folders", async () => {
	const entries = [folder("in"), file("no.txt"), file("yes.png")];
	for (const filter of [/\.png$/g, one => one.isdir || one.name === "yes.png"]) {
		const g = given({ entries });
		await g.openFilePicker(0, "/x", true, true, filter);
		assert.deepEqual(g.opened[0].seen, ["in", "yes.png"]);
	}
	const broken = given({ entries });
	await broken.openFilePicker(0, "/x", true, true, () => {
		throw new Error("made up");
	});
	assert.deepEqual(broken.opened[0].seen, ["in", "no.txt", "yes.png"], "A broken filter hides nothing");
});

test("many or odd file types are sorted out here, because the helper takes sixteen", async () => {
	const g = given({ entries: [file("a.x17"), file("b.txt")] });
	await g.openFilePicker(0, "/x", true, true, undefined, [...Array(20).keys()].map(n => ".X" + n));
	assert.equal(g.asked[1].list.exts, undefined);
	assert.deepEqual(g.opened[0].seen, ["a.x17"]);
});

test("Decky's older form works: a path first, then what to show", async () => {
	const g = given({ entries: [file("a.png")] });
	assert.equal((await g.legacyFilePicker("/x", true, undefined, { validFileExtensions: ["png"] })).path, "/a/Music/a.png");
	assert.deepEqual(g.asked[1].list.exts, ["png"]);
	const whole = given({ entries: [folder("in")] });
	await whole.legacyFilePicker("/x", false);
	assert.equal(whole.opened[0].folder, true);
});

test("leaving the picker and faults are refusals, as on Decky", async () => {
	await assert.rejects(given({ cancel: true, entries: [] }).openFilePicker(0, "/x"), /canceled/i);
	const broken = given({ answer: question => ("start" in question ? { root: "Home", path: "" } : { error: "Made up", code: "denied" }) });
	await assert.rejects(broken.openFilePicker(1, "/x"));
	const none = create({ api: {}, ask: async () => ({}) });
	await assert.rejects(none.openFilePicker(0, "/x"), /newer Framey|cannot open/i);
});

test("the picker says which plugin asks", async () => {
	const titles = [];
	const show = async options => {
		titles.push(options.title);
		await options.list({});
		return null;
	};
	const ask = async question => ("start" in question ? { root: "Home", path: "" } : { entries: [] });
	const files = create({ name: "Example", api: { pickFile: show, pickFolder: show }, ask });
	await assert.rejects(files.openFilePicker(0, "/x"), /canceled/i);
	await assert.rejects(files.openFilePicker(1, "/x"), /canceled/i);
	assert.deepEqual(titles, ["Example: choose a file", "Example: choose a folder"]);
});

test("a picker that did not open, because another one is open, is not blamed on Framey's age", async () => {
	const files = create({ api: { pickFile: async () => null }, ask: async () => ({ root: "Home", path: "" }) });
	await assert.rejects(files.openFilePicker(0, "/x"), error => /already open/.test(error.message) && !/newer/.test(error.message));
});

test("a Framey whose picker does not take lists is told apart, not believed", async () => {
	const files = create({
		api: { pickFile: async () => ({ root: "data", path: "x" }) },
		ask: async () => ({ root: "Home", path: "" }),
	});
	await assert.rejects(files.openFilePicker(0, "/x"), /newer Framey/);
});
