/* Small faults that were met on the real headset, in the real window: what it says fits, and nothing asks too loudly. */
import { expect, test } from "@playwright/test";
import { backend, calls, fits, instead, open, press, shot } from "./home-room.mjs";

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
		const back = page.getByRole("button", { name: /^Use (the older one|older)$/ }); // The short words, where letters are wide.
		await expect(back).not.toHaveClass(/fyh-go/);
		await expect(page.getByText("Framey v1.0.1 is older than yours")).toBeVisible();
		await press(page, /^Updates/);
		await shot(page, "1-older-version-updates");
		await expect(page.getByText("Update Framey")).toHaveCount(0);
	});

	test("starting without plugins says that the window closes and opens again, before and meanwhile", async ({
		page,
	}) => {
		await open(page);
		instead.start_plain = async () => ({ ok: true, on: true, restart: true });
		await press(page, "Settings");
		await press(page, /^Advanced/);
		await press(page, /^Start without plugins,/);
		await shot(page, "2-start-without-plugins");
		const how = page.getByText("This window closes and opens again");
		await expect(how).toBeVisible();
		await press(page, "Turn on");
		await shot(page, "2-start-without-plugins-pressed");
		await expect(how).toBeVisible();
		await expect(page.getByText("Framey is starting again…")).toBeVisible();
		await fits(page);
	});
});
