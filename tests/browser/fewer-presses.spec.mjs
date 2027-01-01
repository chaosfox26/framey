/* "No friction": what a press fewer looks like in the real window, and that all of it fits there. */
import { expect, test } from "@playwright/test";
import { backend, calls, fits, instead, open, press, shot } from "./home-room.mjs";

test.afterEach(async () => {
	await backend.stop();
	expect(calls.filter(x => String(x).startsWith("PAGE ERROR"))).toEqual([]);
});

test("the dots on a plugin's page open its list", async ({ page }) => {
	await open(page);
	await page.getByRole("button", { name: /^Night Clock/ }).click();
	await expect(page.getByText("The clock's own page")).toBeVisible();
	await page.getByRole("button", { name: "More for Night Clock" }).click();
	await shot(page, "1-dots");
	await expect(page.getByRole("button", { name: /^Remove/ })).toBeVisible();
	await fits(page);
	/* The line for makers stays at the bottom, as on every other page. */
	const [line, box] = await Promise.all([".fyh-line-dev", ".fy-panel"].map(name => page.locator(name).boundingBox()));
	expect(box.y + box.height - line.y - line.height).toBeLessThan(24);
});

test("a plugin's card says what one press on Install means", async ({ page }) => {
	await open(page);
	await press(page, "Store");
	/* The last row of the first page leads to Decky's list, so Hello stands on the next one (design/easy-decky.md). */
	await press(page, "Next page");
	await press(page, /^Hello/);
	await shot(page, "2-install");
	await expect(page.getByText("It can do anything you can do on this headset.")).toBeVisible();
	const sent = [];
	instead.catalog_install = async arg => {
		sent.push(arg.id);
		return { ok: arg.id };
	};
	await press(page, "Install");
	expect(sent).toHaveLength(1);
});

test("a new Framey is one press, and the window says that it comes back", async ({ page }) => {
	await open(page);
	const candidate = { tag: "v9.0.0", commit: "abc" };
	instead.loader = async () => ({ kept: true });
	instead.loader_check = async () => ({ loader: { state: "update", latest: "v9.0.0", candidate } });
	instead.loader_update = async () => ({ ok: "framey", tag: "v9.0.0", restart: true });
	await press(page, "Settings");
	await press(page, "Check for updates");
	await expect(page.getByText("Framey v9.0.0 is ready. The old one is kept")).toBeVisible();
	await shot(page, "3-update");
	await press(page, /^Updates/);
	await expect(page.getByText("Framey v9.0.0 is ready. The old one is kept")).toBeVisible();
	await shot(page, "3-update-page");
	await press(page, /^Update( Framey)?$/); // Wide letters leave room for the short word only.
	await expect(page.getByText("Installed. Framey opens again soon")).toBeVisible();
	await shot(page, "3-update-pressed");
});

test("test versions of plugins have a switch, and no file is named", async ({ page }) => {
	await open(page);
	await press(page, "Settings");
	await press(page, /^Updates/);
	await press(page, "Next page");
	await shot(page, "4-test-versions");
	await press(page, "Plugin test versions", "switch");
	await expect(page.getByText("Look for updates under Plugins")).toBeVisible();
	expect((await backend.call("state_get")).prefs.test_plugins).toBe(true);
	await shot(page, "4-test-versions-on");
	await fits(page);
});
