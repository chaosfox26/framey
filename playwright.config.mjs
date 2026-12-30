import { defineConfig } from "@playwright/test";

export default defineConfig({
	testDir: ".",
	respectGitIgnore: true, // Not in test-results, where folders come and go.
	testMatch: "**/*.spec.mjs",
	forbidOnly: true,
	timeout: 20000,
	workers: process.env.CI ? 3 : 1, // GitHub's computers have four cores and stop the job after ten minutes.
	retries: 0,
	reporter: "list",
	outputDir: "test-results/browser",
	use: {
		browserName: "chromium",
		headless: true,
		// Only this computer can be reached. Pages answered by page.route still work.
		launchOptions: { args: ["--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1 , EXCLUDE localhost"] },
		trace: "off",
		screenshot: "only-on-failure",
	},
});
