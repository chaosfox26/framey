"use strict";
/* The search that forgives: the table it shares with the service, and its speed. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");

const ROOT = path.join(__dirname, "../..");
const TABLE = JSON.parse(fs.readFileSync(path.join(ROOT, "tests/fixtures/search-examples.json"), "utf8"));
const seek = () => {
	const core = {};
	new Function("__FY", "__fyt", fs.readFileSync(path.join(ROOT, "fy-search.js"), "utf8"))({ _k: () => core }, "");
	return core.seek;
};
const texts = x => [[x.name, x.id, ...x.tags], x.story];

test("every example of the table, as the service has it", () => {
	const over = seek();
	for (const one of TABLE.examples) {
		const plugins = [...TABLE.plugins, ...(one.more || [])].filter(x => !one.among || one.among.includes(x.id));
		const found = over(plugins, texts)(one.typed),
			about = one.why + ": " + one.typed;
		assert.deepEqual(
			found.rows.map(x => x.id),
			one.finds,
			about,
		);
		assert.equal(found.close, one.close || false, about);
	}
});

/* Made-up plugins with long descriptions, the same each time. */
const many = count => {
	let seed = 7;
	const dice = most => (seed = (seed * 48271) % 2147483647) % most,
		some = (from, much) => Array.from({ length: much }, () => from[dice(from.length)]),
		parts = "ba co di fu ga hi jo ku la me ni po ra si to vu".split(" "),
		words = Array.from({ length: 4000 }, () => some(parts, 1 + dice(4)).join(""));
	return Array.from({ length: count }, (_, n) => ({
		id: "made-" + n,
		name: some(words, 2).join(" "),
		story: some(words, 100).join(" "),
		tags: some(words, 3),
	}));
};

test("what was found before still stands in front, in its order", () => {
	const plugins = [...TABLE.plugins, ...many(200)],
		find = seek()(plugins, texts);
	for (const typed of [...TABLE.examples.map(x => x.typed), "a", "co", "wi fi", "mo re", "x-1", "e s"]) {
		const words = typed.trim().toLowerCase().split(/\s+/).filter(Boolean),
			before = plugins.filter(x => {
				const all = [x.name, x.story, x.id, ...x.tags].join(" ").toLowerCase();
				return words.every(w => all.includes(w));
			});
		assert.deepEqual(find(typed).rows.slice(0, before.length), before, typed);
	}
});

test("500 plugins with long descriptions: each letter is found faster than anybody sees", () => {
	const plugins = many(500),
		over = seek();
	const start = performance.now(),
		find = over(plugins, texts);
	console.log("reading the list once: " + (performance.now() - start).toFixed(1) + " ms");
	const spent = [];
	for (const typed of ["batery cofudi", "saomething wrnog", "fugahijokk"])
		for (let end = 1; end <= typed.length; end++) {
			const at = performance.now();
			find(typed.slice(0, end));
			spent.push([performance.now() - at, typed.slice(0, end)]);
		}
	spent.sort((a, b) => b[0] - a[0]);
	console.log("slowest letters: " + spent.slice(0, 4).map(([ms, typed]) => typed + " " + ms.toFixed(1) + " ms").join(", "));
	console.log("middle: " + spent[spent.length >> 1][0].toFixed(1) + " ms");
	/* Wide, because other tests may run beside it. The goal, 10 ms, is measured by itself. */
	assert.ok(spent[0][0] < 100, JSON.stringify(spent[0]));
});
