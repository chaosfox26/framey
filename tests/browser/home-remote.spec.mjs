/* Remote access in the real window: every state, the question and the news fit, and each word can be read.
   The service in tests/fixtures/home_service.py does not know where SteamOS is, so it can look at nothing and turn on
   nothing (test_fy_remote.py, "Locked"). Here its answers are made up. */
import { test, expect } from "@playwright/test";
import { build, calls, close, instead, open, press, shot } from "./home-room.mjs";

test.afterEach(close);

const SIZES = [
	[800, 720],
	[582, 542],
];
const answer = (state, more) => async () => ({ state, news: "", can: true, ...more });
const whole = page =>
	page
		.locator(".fyh-about, .fyh-about .fyh-text, .fyh-about .fyh-long")
		.evaluateAll(all =>
			all.filter(e => e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1).map(e => e.textContent),
		);

test("each state, and the question, fit in both sizes of the window", async ({ page }) => {
	test.slow(); /* A tour: about a hundred presses, often on three busy cores. */
	await open(page);
	for (const [width, height] of SIZES) {
		await page.setViewportSize({ width, height });
		for (const [state, can] of [
			["on", true],
			["now", true],
			["later", true],
			["off", true],
			["off", false],
			["turning", true],
			["unknown", false],
		]) {
			instead.remote_state = answer(state, { can });
			await press(page, "Settings");
			await press(page, /^Advanced/);
			await press(page, /^Remote access/);
			expect(await whole(page)).toEqual([]);
			await shot(page, "remote-" + state + "-" + can + "-" + width);
			if (state === "off" && can) {
				await press(page, "Turn on");
				await expect(page.getByText("Turn on remote access?")).toBeVisible();
				expect(await whole(page)).toEqual([]);
				await shot(page, "remote-question-" + width);
				await press(page, "Leave it off");
			}
			await press(page, "Back");
			await press(page, "Back");
			await press(page, "Plugins");
		}
	}
});

test("a real press on the yes turns it on, and a script's press does not", async ({ page }) => {
	await open(page);
	instead.remote_state = answer("off");
	instead.remote_on = answer("on");
	await press(page, "Settings");
	await press(page, /^Advanced/);
	await press(page, /^Remote access/);
	await press(page, "Turn on");
	await page.getByRole("button", { name: "Turn on", exact: true }).evaluate(e => e.click());
	await page.waitForTimeout(100);
	expect(calls).not.toContain("remote_on");
	await press(page, "Turn on");
	await expect(page.getByText(/^Computers in your network can sign in/)).toBeVisible();
	expect(calls.filter(x => x === "remote_on")).toHaveLength(1);
});

test("the news can be read to its end, comes back until it is dismissed, and then is over", async ({ page }) => {
	await open(page);
	instead.remote_state = answer("on", { news: "steam" });
	for (const [width, height] of SIZES) {
		await page.setViewportSize({ width, height });
		await build(page);
		await page.evaluate(() => window.Framey.open("#home"));
		const end = page.getByText(/Settings, Advanced shows how\.$/);
		await expect(end).toBeInViewport({ ratio: 1 });
		await shot(page, "remote-news-" + width, page); // All of it: the body itself has no height, and a picture of it waits for ever.
	}
	expect(calls).not.toContain("remote_seen");
	await page.getByRole("button", { name: "Dismiss" }).click();
	await expect.poll(() => calls.filter(x => x === "remote_seen").length).toBe(1);
	await expect(page.getByText("Remote access was turned on")).toHaveCount(0);
});
