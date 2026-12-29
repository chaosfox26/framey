"use strict";
/* Framey finds a damaged window file by asking the browser to parse each file alone, without running it. */
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const ROOT = path.join(__dirname, "../..");
const read = name => fs.readFileSync(path.join(ROOT, name), "utf8");
const list = read("fy_frontend.py").match(/^PANEL_JS = \(([\s\S]*?)^\)/m)[1];
const files = [...list.matchAll(/"([^"]+\.js)"/g)].map(match => match[1]);
const parses = source => {
	try {
		new vm.Script("(function(){" + source + "\n})");
		return true;
	} catch {
		return false;
	}
};

assert(files.length > 5);
for (const name of files) {
	const source = read(name);
	assert(parses(source), name);
	for (const mistake of ["(", "}", "`", "/*", "const = 1;", "'"])
		assert(!parses(source + "\n" + mistake), name + " with " + mistake);
	assert(!parses(source.slice(0, source.length - 8)), name + " cut short");
}
console.log(files.length + "/" + files.length + " window files passed");
