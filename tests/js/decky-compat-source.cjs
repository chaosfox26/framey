"use strict";
// The Decky compatibility files, joined in the order the runtime itself joins them.
// Tests use this instead of naming files, so moving code between them needs no test change.
const fs = require("node:fs"),
	path = require("node:path");
const runtime = path.resolve(__dirname, "../../decky_runtime");
const compatFiles = [
	...fs.readFileSync(path.join(runtime, "runtime.py"), "utf8").matchAll(/"(compat\/[a-z-]+\.js)"/g),
].map(match => match[1]);
if (!compatFiles.includes("compat/decky-host.js")) throw new Error("The runtime no longer lists the Decky host");
const compatSource = () => compatFiles.map(name => fs.readFileSync(path.join(runtime, name), "utf8")).join("\n");
// Runs in the caller's own realm, so errors stay comparable with instanceof.
const loadHost = () => new Function(compatSource() + "\nreturn createFrameyDeckyHost;")();
// Framey's own renderer, which stands in more than one of these files.
const loadView = () => new Function(compatSource() + "\nreturn createFrameyViewRuntime;")();
module.exports = { compatFiles, compatSource, loadHost, loadView };
