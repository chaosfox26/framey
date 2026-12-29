"use strict";
// Makes a passing JavaScript test file mean that its tests ran and passed.
//
// A test that waits for something that never comes does not fail in Node: the
// process runs out of work and exits 0. So a file that ends successfully must
// also have said that it finished, either through node:test or with a whole line
// such as "12 passed, 0 failed", "12/12 passed" or "12/12 loader checks". A test
// that node:test calls "todo" may fail without a word, so no file may have one.
//
// It also refuses network connections, except to this computer, and never to
// Steam's debugger. harness.js loads this file, and tools/check.py loads it into
// every test and every Node program a test starts.
const net = require("node:net");
const path = require("node:path");

const INSTALLED = Symbol.for("framey.testGuard");
const STEAM_PORT = 8080;
const LOCAL = /^(?:localhost|127(?:\.\d+){3}|::1|::ffff:127(?:\.\d+){3})$/;

const FINISHED = [
	/^\s*(\d+)\/\1 (?:[\w ]+ )?(?:passed|checks)$/,
	/^\s*(\d+) passed, 0 failed(?:, \1 total)?$/,
	/^(?:#|ℹ) pass (\d+)$/,
];
const STILL_TO_DO = /^(?:#|ℹ) todo [1-9]/;

const finishedCount = line => {
	const [, count] = FINISHED.map(form => form.exec(line)).find(Boolean) || [];
	return Number(count || 0);
};

const requireFinish = () => {
	let finished = 0;
	let toDo = false;
	let partial = "";
	const write = process.stdout.write;
	process.stdout.write = function (chunk, ...rest) {
		const lines = (partial + (typeof chunk === "string" ? chunk : Buffer.from(chunk).toString())).split("\n");
		partial = lines.pop();
		for (const line of lines) finished = Math.max(finished, finishedCount(line));
		toDo ||= lines.some(line => STILL_TO_DO.test(line));
		return write.call(this, chunk, ...rest);
	};
	process.on("exit", code => {
		if (code || (!toDo && (finished || finishedCount(partial)))) return;
		process.exitCode = 1;
		if (toDo) return console.error("FAIL this file has a test marked as still to do");
		console.error(
			"FAIL this file stopped without saying that its tests passed. Either a test waits for something that never happens, or the file does not end with a line such as '1 passed, 0 failed'.",
		);
	});
};

const refuseNetwork = () => {
	const refused = [];
	const connect = net.Socket.prototype.connect;
	net.Socket.prototype.connect = function (...args) {
		const [options] = net._normalizeArgs(Array.isArray(args[0]) ? args[0] : args);
		const host = options.host || "localhost";
		if (!options.path && (!LOCAL.test(host) || Number(options.port) === STEAM_PORT)) {
			refused.push(host + ":" + options.port);
			throw new Error("The test guard refused to contact " + refused.at(-1));
		}
		return connect.apply(this, args);
	};
	process.on("exit", () => {
		if (!refused.length) return;
		process.exitCode = 1;
		console.error("FAIL this file tried to contact " + [...new Set(refused)].join(", "));
	});
};

if (!process[INSTALLED]) {
	process[INSTALLED] = true;
	refuseNetwork();
	// Only the test file itself has to finish, not the tools it starts.
	if (/\.test\.js$/.test(path.basename(process.argv[1] || ""))) requireFinish();
}
