import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const root = resolve(import.meta.dirname, "../..");
const files = [
	"inject.js",
	"fy-registry.js",
	"fy-shell.js",
	"fy-launcher.js",
	"fy-api.js",
	"fy-move.js",
	"fy-notes.js",
	"fy-ui.js",
	"fy-pages.js",
	"fy-strings-en.js",
	"fy-page-kit.js",
	"fy-window-kit.js",
	"fy-page-results.js",
	"fy-versions.js",
	"fy-upstream.js",
	"fy-plugin-actions.js",
	"fy-plugins-window.js",
	"fy-modules.js",
	"fy-store-data.js",
	"fy-store-job.js",
	"fy-store-view.js",
	"fy-store-panel.js",
	"fy-store-window.js",
	"fy-catalog.js",
	"fy-decky-store.js",
	"fy-settings-updates.js",
	"fy-settings-decky.js",
	"fy-settings-panel.js",
	"fy-settings-window.js",
	"fy-settings.js",
];
const script =
	"(function(__fyt){" +
	files.map(file => readFileSync(resolve(root, file), "utf8")).join("\n") +
	"\nwindow.settingsCore=__FY._k(__fyt);})('settings-window-fixture');";

async function openSettings(page, category = "preferences", width = 746, height = 608) {
	await page.setViewportSize({ width: width + 54, height: height + 112 });
	await page.route("**/*", route =>
		route.request().url() === "https://framey.test/"
			? route.fulfill({
					contentType: "text/html",
					body: "<!doctype html><html><body style='margin:0;background:#080d12'></body></html>",
				})
			: route.abort(),
	);
	await page.goto("https://framey.test/");
	await page.evaluate(() => {
		window.FY_RUNTIME = {
			version: "1.1.0",
			api: 1,
			platform: "linux-aarch64",
			lang: "en",
			trusted_input: "off",
			panel_navigation: "launcher",
			panel_layout: "window",
		};
		window.requests = [];
		window.checkReply = {
			loader: { state: "update", notes: "A verified fixture update." },
			candidate: { tag: "v1.2.0", commit: "a".repeat(40), published: "2026-10-01", prerelease: false },
			installed: { version: "1.1.0" },
		};
		window.replies = {
			loader: { commit: "1234567", kept: true },
			state_get: {
				prefs: {
					channel: "stable",
					autocheck: false,
					notify_loader: true,
					notify_plugins: false,
					workers_max: 2,
					dev: { enabled: false },
				},
				safe: false,
			},
			autocheck_status: { enabled: false, last: 0 },
			maint_prefs: { "maint.enabled_background": true, "maint.window_days": 365 },
			status: {},
			decky_runtime_status: {
				installed: false,
				enabled: false,
				requested_enabled: false,
				version: null,
				previous_version: null,
				generation: 0,
				phase: "absent",
				error: null,
			},
			decky_runtime_enable: {
				installed: false,
				enabled: false,
				requested_enabled: false,
				version: null,
				previous_version: null,
				generation: 0,
				phase: "error",
				error: { code: "release_unavailable", message: "No runtime release has been published" },
			},
			loader_update: { ok: true },
			panel_status: { mode: "window", layout: "window", available: true, active: true },
			notes: { notes: "Fixture release notes\n".repeat(80) + "LAST NOTE MARKER" },
			ver_list: {
				versions: Array.from({ length: 30 }, (_, index) => ({
					version: "Build " + index,
					tag: "v" + index,
					eligible: true,
					published: "2026-10-01",
					compat: { badge: "ok", msg: "Compatible fixture" },
				})),
				more: false,
			},
		};
		window.fyCall = function (payload) {
			const request = JSON.parse(payload);
			window.requests.push(request);
			if (!request.id) return;
			queueMicrotask(() =>
				window.Framey._reply(
					request.gen,
					request.id,
					request.method === "loader_check" ? window.checkReply : (window.replies[request.method] ?? {}),
				),
			);
		}.bind(null);
	});
	await page.addScriptTag({ content: script });
	await page.evaluate(route => window.Framey.open(route), "#settings:" + category);
	await expect(page.getByRole("tabpanel")).not.toContainText("Loading");
}
async function fits(page) {
	const issues = await page.getByRole("tabpanel").evaluate(box => {
		const bounds = box.getBoundingClientRect();
		return [...box.querySelectorAll("[role=button],[role=switch],[role=slider],input")]
			.filter(node => {
				const rect = node.getBoundingClientRect();
				return (
					rect.left < bounds.left - 1 ||
					rect.right > bounds.right + 1 ||
					rect.top < bounds.top - 1 ||
					rect.bottom > bounds.bottom + 1
				);
			})
			.map(node => node.getAttribute("aria-label"));
	});
	expect(issues).toEqual([]);
	const overflow = await page.getByRole("tabpanel").evaluate(box => ({
		vertical: box.scrollHeight > box.clientHeight + 1,
		horizontal: box.scrollWidth > box.clientWidth + 1,
	}));
	expect(overflow).toEqual({ vertical: false, horizontal: false });
	await expect(
		page
			.getByRole("tabpanel")
			.getByRole("button", { name: /^(Previous|Next|Updates|Preferences|Maintenance|Worker|Support)$/ }),
	).toHaveCount(0);
}
/* Sizes, targets and paging of these screens are checked in management-window.spec.mjs. */
for (const [category, title, control] of [
	["preferences", "More settings", "Check automatically"],
	["updates", "Versions and notes", "Check for updates"],
	["maintenance", "Upkeep checks", "Check if plugins are still maintained"],
	["worker", "Memory", "One plugin at a time"],
	["decky", "Decky support package", "Use Decky plugins"],
	["support", "Status", /^Panel status/],
]) {
	test(category + " opens under its own title and fits two window sizes", async ({ page }) => {
		await openSettings(page, category);
		await expect(page.locator(".fy-panel-header")).toContainText(title);
		await expect(page.getByRole("tabpanel").getByLabel(control, { exact: true })).toBeVisible();
		await fits(page);
		await page.setViewportSize({ width: 520, height: 560 });
		await page.evaluate(route => window.Framey.open(route), "#settings:" + category);
		await expect(page.locator(".fyp-foot")).toBeVisible();
		await fits(page);
	});
}
test("Update confirmation, result and exact candidate stay inside one window", async ({ page }) => {
	await openSettings(page, "updates");
	const box = page.getByRole("tabpanel");
	await box.getByRole("button", { name: "Check for updates", exact: true }).click();
	await box.getByRole("button", { name: "Update", exact: true }).click();
	await expect(box).toContainText("Available: v1.2.0");
	await fits(page);
	expect(await page.evaluate(() => window.requests.filter(request => request.method === "loader_update").length)).toBe(
		0,
	);
	/* A question takes no press by pointer in its first half second. */
	await page.waitForTimeout(600);
	await box.getByRole("button", { name: "Update now", exact: true }).click();
	await expect(box).toContainText("Updated, Framey is restarting");
	await fits(page);
	await box.getByRole("button", { name: "Back", exact: true }).click();
	await expect(box.getByRole("button", { name: "Check for updates", exact: true })).toBeVisible();
});
for (const [width, height] of [
	[746, 608],
	[488, 493],
])
	test("going back to Framey 1.0.1 and its question fit " + width + "x" + height, async ({ page }, testInfo) => {
		await openSettings(page, "updates", width, height);
		const box = page.getByRole("tabpanel");
		await page.evaluate(() => {
			window.replies.loader = { commit: "1234567", kept: true, first: "1.0.1" };
			window.replies.loader_roll = { ok: true };
			window.Framey.open("#home");
			window.Framey.open("#settings:updates");
		});
		const row = box.getByRole("button", { name: /^Use Framey 1\.0\.1/ });
		await expect(box.getByRole("button", { name: "Check for updates", exact: true })).toBeVisible();
		for (let turn = 0; turn < 5 && !(await row.isVisible()); turn++)
			await box.getByRole("button", { name: "Next page", exact: true }).click();
		await expect(row).toBeVisible();
		await expect(box.getByRole("button", { name: /^Go back a version/ })).toHaveCount(0);
		await fits(page);
		await page.screenshot({ path: testInfo.outputPath("first-row.png") });
		await row.click();
		await expect(page.locator(".fy-panel-header")).toContainText("Go back to Framey 1.0.1?");
		await expect(box).toContainText("Only the Framey App brings the new Framey back.");
		await expect(box).toContainText("has no safe mode");
		await fits(page);
		await page.screenshot({ path: testInfo.outputPath("first-question.png") });
		/* A question takes no press by pointer in its first half second. */
		await page.waitForTimeout(600);
		await box.getByRole("button", { name: "Go back", exact: true }).click();
		await expect(box).toContainText("Framey is restarting");
	});
test("the repair card and its question about Framey 1.0.1 stay inside the card", async ({ page }, testInfo) => {
	await openSettings(page, "updates");
	const source = readFileSync(resolve(root, "fy-rescue.js"), "utf8").trim().replace(/;$/, "");
	const problem = "Its window cannot open because this part of it is damaged: fy_session.";
	await page.addScriptTag({ content: source + "(" + JSON.stringify({ problem, token: "t", first: "1.0.1" }) + ");" });
	const card = page.locator("#framey-rescue");
	// The buttons of the question wait in the card, hidden, and would measure 0.
	const inside = () =>
		card.evaluate(node => {
			const around = node.getBoundingClientRect(),
				rows = [...node.querySelectorAll("button")].filter(b => b.offsetParent).map(b => b.getBoundingClientRect());
			return (
				around.top >= 0 &&
				rows.every(r => r.right <= around.right && r.bottom <= around.bottom) &&
				/* Wide letters need a second row, and nothing may lie over another. */
				rows.every((r, i) => !i || r.left >= rows[i - 1].right || r.top >= rows[i - 1].bottom)
			);
		});
	expect(await inside()).toBe(true);
	await page.screenshot({ path: testInfo.outputPath("card.png") });
	await card.getByRole("button", { name: "Use Framey 1.0.1" }).click();
	await expect(card.getByRole("button", { name: "Go back" })).toBeVisible();
	expect(await inside()).toBe(true);
	await page.screenshot({ path: testInfo.outputPath("card-question.png") });
});
test("the version list reaches the last version, and its notes can be read to the end", async ({ page }) => {
	await openSettings(page, "updates");
	const box = page.getByRole("tabpanel");
	const next = box.getByRole("button", { name: "Next page", exact: true });
	const history = box.getByRole("button", { name: /^History/ });
	while (!(await history.count()) && (await next.isEnabled())) await next.click();
	await history.click();
	await expect(box.getByRole("button", { name: /^Build 0,/ })).toBeVisible();
	while ((await next.count()) && (await next.isEnabled())) await next.click();
	await box.getByRole("button", { name: /^Build 29,/ }).click();
	await expect(box).toContainText("Compatible fixture");
	await fits(page);
	await box.getByRole("button", { name: "Release notes", exact: true }).click();
	await expect(box).toContainText("Fixture release notes");
	while ((await next.count()) && (await next.isEnabled())) {
		await fits(page);
		await next.click();
	}
	await expect(box).toContainText("LAST NOTE MARKER");
	await fits(page);
});

test("launcher-owned Options routes render directly in the real shared window", async ({ page }) => {
	await openSettings(page, "preferences");
	await page.evaluate(() => {
		window.Framey.open("#settings:updates");
	});
	const content = page.getByRole("tabpanel");
	await expect(content.getByRole("button", { name: "Check for updates", exact: true })).toBeVisible();
	await expect(content.getByRole("button", { name: "Updates", exact: true })).toHaveCount(0);
	await expect(page.getByRole("button", { name: "Next", exact: true })).toHaveCount(0);
	expect(await page.evaluate(() => window.settingsCore.tab())).toBe("#settings:updates");
	await page.screenshot({ path: "/tmp/framey-options-integrated-updates.png" });
	await page.evaluate(() => window.Framey.open("#settings:preferences"));
	await expect(content.getByRole("switch", { name: "Check automatically", exact: true })).toBeVisible();
	await page.evaluate(() => window.Framey.open("#settings"));
	await expect(content.getByRole("switch", { name: "Check automatically", exact: true })).toBeVisible();
});

test("Decky download failure stays off, and the Store says why, with another try and the way to Settings", async ({
	page,
}, testInfo) => {
	await openSettings(page, "decky", 488, 493);
	const box = page.getByRole("tabpanel");
	await box.getByRole("switch", { name: "Use Decky plugins" }).click();
	await expect(box).toContainText("No runtime release has been published");
	await expect(box.getByRole("switch", { name: "Use Decky plugins" })).toHaveAttribute("aria-checked", "false");
	await fits(page);
	await page.screenshot({
		path: testInfo.outputPath("decky-download-unavailable.png"),
	});
	await page.evaluate(() => window.Framey.open("#decky-store"));
	/* The Store gets the support by itself and says why it could not (design/easy-decky.md, section 1). */
	await expect(box).toContainText("Decky Store is unavailable");
	await expect(box).toContainText("No runtime release has been published");
	await expect(box.getByRole("button", { name: "Try again" })).toBeVisible();
	await expect(box.getByRole("button", { name: "Decky settings" })).toBeVisible();
	await fits(page);
	await expect
		.poll(() => page.evaluate(() => window.requests.filter(request => request.method === "catalog_list").length))
		.toBe(0);
});
