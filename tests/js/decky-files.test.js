"use strict";
// openFilePicker: Decky's way to ask for a file, answered by the page on which Framey lets a person choose one.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { compatSource } = require("./decky-compat-source.cjs");
const create = new Function(compatSource() + "\nreturn createFrameyDeckyFiles;")();

/* The person takes these, one after the other; null is leaving without one. */
function given(...takes) {
	const asked = [];
	const choose = async what => {
		asked.push(what);
		const path = takes.shift();
		return path ? [{ path, realpath: "/real" + path, size: 7, modified: 1700000000, created: 1600000000 }] : null;
	};
	return { ...create({ api: { files: { choose } } }), asked };
}

test("a file is asked for with all that Decky lets a plugin say, and comes back with both its paths", async () => {
	const g = given("/x/Music/a.png");
	assert.deepEqual(await g.openFilePicker(0, "/x/Music", true, true, undefined, ["png"], true, false), {
		path: "/x/Music/a.png",
		realpath: "/real/x/Music/a.png",
	});
	assert.deepEqual(g.asked, [
		{ folder: false, start: "/x/Music", types: ["png"], hidden: true, only: true, pattern: undefined, again: false },
	]);
});

test("a folder is chosen with 1, or when files are not wanted", async () => {
	for (const args of [[1, "/x"], [0, "/x", false]]) {
		const g = given("/x/in");
		assert.equal((await g.openFilePicker(...args)).path, "/x/in");
		assert.equal(g.asked[0].folder, true);
	}
});

test("a plugin's own pattern goes to the page, so that only what fits is listed", async () => {
	const g = given("/x/yes.png");
	await g.openFilePicker(0, "/x", true, true, /\.png$/gi);
	assert.deepEqual(g.asked[0].pattern, ["\\.png$", "gi"]);
	assert.equal(g.asked[0].only, false, "Decky offers all files unless the plugin says no");
});

test("a plugin's own function is asked about what was taken, and the person is asked again where they were", async () => {
	const g = given("/x/deep/no.txt", "/x/deep/yes.png");
	const seen = [];
	const got = await g.openFilePicker(0, "/x", true, true, one => (seen.push(one), one.name === "yes.png"));
	assert.equal(got.path, "/x/deep/yes.png");
	assert.deepEqual(seen[0], {
		name: "no.txt",
		isdir: false,
		ishidden: false,
		realpath: "/real/x/deep/no.txt",
		size: 7,
		modified: 1700000000,
		created: 1600000000,
	});
	assert.equal(g.asked[1].start, "/x/deep");
	assert.equal(g.asked[1].again, true);
	const broken = given("/x/a.txt");
	const fault = () => {
		throw new Error("made up");
	};
	assert.equal((await broken.openFilePicker(0, "/x", true, true, fault)).path, "/x/a.txt", "A broken filter hides nothing");
});

test("the type all_files means every file, as on Decky", async () => {
	const g = given("/x/a.txt");
	await g.openFilePicker(0, "/x", true, true, undefined, ["png", "all_files"]);
	assert.deepEqual(g.asked[0].types, []);
});

test("Decky's older form works: a path first, then what to show", async () => {
	const g = given("/x/a.png", "/x/in");
	assert.equal((await g.legacyFilePicker("/x", true, undefined, { validFileExtensions: ["png"] })).path, "/x/a.png");
	assert.deepEqual(g.asked[0].types, ["png"]);
	await g.legacyFilePicker("/x", false);
	assert.equal(g.asked[1].folder, true);
});

test("leaving is a refusal, as on Decky, and what Framey refuses keeps its words", async () => {
	await assert.rejects(given(null).openFilePicker(0, "/x"), /^Error: User canceled$/);
	const choose = async () => {
		throw new Error("Made up");
	};
	await assert.rejects(create({ api: { files: { choose } } }).openFilePicker(0, "/x"), /Made up/);
	await assert.rejects(create({ api: {} }).openFilePicker(0, "/x"), /newer Framey/);
});

test("odd things a plugin says do no harm", async () => {
	const g = given("/x/a");
	await g.openFilePicker(0, undefined, true, true, null, [3, "", "png"], "yes");
	assert.deepEqual(g.asked[0], {
		folder: false, start: "", types: ["png"], hidden: false, only: false, pattern: undefined, again: false,
	});
});
