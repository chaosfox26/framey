"use strict";
// Own UI integration fixture: the production optional factory is real; only the
// already-verified runtime delivery boundary is replaced. No vendor code loads.
const fs = require("node:fs");
const path = require("node:path");
const { ROOT } = require("./harness");
const status = Object.freeze({
	installed: true,
	enabled: true,
	requested_enabled: true,
	version: "1.0.0",
	previous_version: null,
	generation: 1,
	phase: "enabled",
	error: null,
});
function install(env, options = {}) {
	const w = env.window,
		K = w.__S.K;
	/* No test that uses this fixture looks at styling, and jsdom works out every rule again on each focus. */
	if (!options.styles) env.document.querySelectorAll("style").forEach(sheet => sheet.remove());
	/* The bundle always brings the importer's list of plugins it holds back; here nobody is on it unless a test says so. */
	if (!("FRAMEY_DECKY_HELD" in w)) w.FRAMEY_DECKY_HELD = {};
	const source = ["known.js", "store.js"]
		.map(name => fs.readFileSync(path.join(ROOT, "decky_runtime/frontend", name), "utf8"))
		.join("\n");
	const factory = w.Function(source + "\nreturn createFrameyDeckyStore;")();
	K.optionalRuntime = {
		invalidate() {},
		store(context) {
			const cap = w.FY_RUNTIME.decky_compat;
			return Promise.resolve(
				factory({
					...context,
					generation: 1,
					current: () => true,
					alive: context.alive,
					importEnabled: options.importEnabled ?? !!(cap && cap.profile === 1 && cap.import === true),
				}),
			);
		},
	};
}
module.exports = { install, status };
