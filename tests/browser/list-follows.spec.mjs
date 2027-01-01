/* The list of plugins with the real service behind it: somebody else turns one off, as the search of the card does. */
import { expect, test } from "@playwright/test";
import { backend, calls, open, shot } from "./home-room.mjs";

test.afterEach(async () => {
	await backend.stop();
	expect(calls.filter(x => String(x).startsWith("PAGE ERROR"))).toEqual([]);
});

test("the open list shows within a second that a plugin was turned off, and on again", async ({ page }) => {
	await open(page);
	await backend.call("fixture_window");
	const at = page.getByRole("switch", { name: "Night Clock" });
	await expect(at).toHaveAttribute("aria-checked", "true");
	expect((await backend.call("disable", "clock")).error).toBeUndefined();
	await expect(at).toHaveAttribute("aria-checked", "false", { timeout: 1000 });
	await shot(page, "list-off");
	expect((await backend.call("enable", "clock")).error).toBeUndefined();
	await expect(at).toHaveAttribute("aria-checked", "true", { timeout: 1000 });
	/* Told, not asked for by the clock. */
	const asked = calls.filter(x => x === "list").length;
	await page.waitForTimeout(2500);
	expect(calls.filter(x => x === "list").length).toBe(asked);
});

test("a press that began before the list is drawn anew still counts", async ({ page }) => {
	await open(page);
	await backend.call("fixture_window");
	await page.evaluate(() => {
		const core = window.Framey._k("test-token");
		core.listen("switched", () => (window.told = true));
	});
	const notes = page.getByRole("switch", { name: "Battery Notes" }),
		clock = page.getByRole("switch", { name: "Night Clock" }),
		was = await notes.getAttribute("aria-checked"),
		at = await notes.boundingBox();
	await page.mouse.move(at.x + at.width / 2, at.y + at.height / 2);
	await page.mouse.down();
	await backend.call("disable", "clock");
	await page.waitForFunction(() => window.told);
	/* Whatever the list asked for before this is answered before it. */
	await page.evaluate(() => window.Framey._k("test-token").call("list"));
	await page.mouse.up();
	await expect(notes).toHaveAttribute("aria-checked", String(was !== "true"));
	await expect(clock).toHaveAttribute("aria-checked", "false");
});
