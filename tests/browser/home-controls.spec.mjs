/* The card "Every control", tried in Framey's own window as a newcomer would, with the controls coming from the service. */
import { test, expect } from "@playwright/test";
import { close, open, press, shot } from "./home-room.mjs";

test.afterEach(close);

test("every control can be looked at from Make your own", async ({ page }) => {
	await open(page);
	await press(page, "Add-on dev? Check here");
	await press(page, /^Every control/);
	await press(page, "Try it");
	await page.getByRole("button", { name: "Show me every control" }).click();
	const all = page.getByRole("dialog", { name: "Every control" }),
		choice = all.getByRole("button", { name: /^Control, / });
	await expect(choice).toHaveAccessibleName("Control, A button");
	for (const name of ["A switch", "A slider", "A slider with more"]) {
		await all.getByRole("button", { name: "Next", exact: true }).click();
		await expect(choice).toHaveAccessibleName("Control, " + name);
	}
	await expect(all.locator(".fy-mk")).toHaveCount(2);
	await expect(all.getByRole("region", { name: "The lines that make it" })).toContainText("reset: 50");
	await shot(page, "controls-slider", page);
	await all.getByRole("button", { name: "Back", exact: true }).click();
	await expect(all).toHaveCount(0);
	await expect(page.getByRole("button", { name: "Show me every control" })).toBeVisible();
});
