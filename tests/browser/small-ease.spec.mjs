/* Small faults that were met on the real headset, in the real window: what it says fits, and nothing asks too loudly. */
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, calls, fits, instead, open, press, shot } from "./home-room.mjs";

const root = resolve(import.meta.dirname, "../..");
test.describe("in the window", () => {
	test.afterEach(async () => {
		await backend.stop();
		expect(calls.filter(x => String(x).startsWith("PAGE ERROR"))).toEqual([]);
	});

	test("a finished version that is older than this one is offered quietly, and not as an update", async ({ page }) => {
		await open(page);
		const candidate = { tag: "v1.0.1", commit: "abc" };
		instead.loader_check = async () => ({ loader: { state: "update", latest: "v1.0.1", downgrade: true, candidate } });
		await press(page, "Settings");
		await press(page, "Check for updates");
		await shot(page, "1-older-version");
		const back = page.getByRole("button", { name: "Use the older one", exact: true });
		await expect(back).not.toHaveClass(/fyh-go/);
		await expect(page.getByText("Framey v1.0.1 is older than yours")).toBeVisible();
		await press(page, /^Updates/);
		await shot(page, "1-older-version-updates");
		await expect(page.getByText("Update Framey")).toHaveCount(0);
	});

	test("starting without plugins says that the window closes, before and meanwhile", async ({ page }) => {
		await open(page);
		instead.start_plain = async () => ({ ok: true, on: true, restart: true });
		await press(page, "Settings");
		await press(page, /^Advanced/);
		await press(page, /^Start without plugins,/);
		await shot(page, "2-start-without-plugins");
		const how = page.getByText("This window closes. Framey's button opens it again");
		await expect(how).toBeVisible();
		await press(page, "Turn on");
		await shot(page, "2-start-without-plugins-pressed");
		await expect(how).toBeVisible();
		await expect(page.getByText("Framey is starting again…")).toBeVisible();
		await fits(page);
	});
});

test("Framey's button says what happened once Framey is back", async ({ page }) => {
	const words = readFileSync(resolve(root, "fy_switches.py"), "utf8").match(/True: "(No plugin runs now[^"]+)"/);
	await page.setViewportSize({ width: 1000, height: 80 });
	await page.route("**/*", route =>
		route.fulfill({
			contentType: "text/html",
			body: `<!doctype html><body style="margin:0;background:#171d25"><div style="display:flex;align-items:center;width:1000px;height:80px"><img class="avatar" alt="" style="width:48px;height:48px;margin-left:12px;background:#3d4450;border-radius:4px"><b style="width:120px"></b></div></body>`,
		}),
	);
	await page.goto("https://framey.test/");
	await page.evaluate(
		([icon, after]) => {
			window.FY_ICON_URL = icon;
			window.fyCall = function () {}.bind(null);
			if (after) sessionStorage.fyAfter = after;
		},
		["data:image/svg+xml," + encodeURIComponent(readFileSync(resolve(root, "icon.svg"), "utf8")), words && words[1]],
	);
	await page.addScriptTag({ content: readFileSync(resolve(root, "bar.js"), "utf8") });
	await page.waitForTimeout(1300);
	await shot(page, "2-button-after-the-restart", page);
	const note = page.locator(".fy-bb>span");
	await expect(note).toHaveText("No plugin runs now. Press here to open Framey.");
	await expect(note).toHaveCSS("opacity", "1");
	const at = await note.boundingBox();
	expect(at.x >= 0 && at.x + at.width <= 1000 && at.y >= 0 && at.y + at.height <= 80).toBe(true);
	expect(await page.evaluate(() => sessionStorage.fyAfter)).toBeUndefined();
});
