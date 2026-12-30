"use strict";
/* The files of the Decky Store page, in the order in which Decky support puts them together (decky_runtime/runtime.py). */
const fs = require("node:fs");
const path = require("node:path");

const ROOT = path.resolve(__dirname, "../..");
const read = file => fs.readFileSync(path.join(ROOT, file), "utf8");
const FILES = [...read("decky_runtime/runtime.py").matchAll(/"(frontend\/[a-z]+\.js)"/g)].map(found => "decky_runtime/" + found[1]);

module.exports = { FILES, SOURCE: FILES.map(read).join("\n") };
