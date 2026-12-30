/* Decky's plugins from Framey's Store, and one press for all updates, in the real window. The service's answers about
   Decky are made up here, so nothing is fetched. */
import { test, expect } from "@playwright/test";
import { backend, calls, close, fits, instead, open, press, shot } from "./home-room.mjs";

test.afterEach(close);
const OFF = { installed: false, enabled: false, requested_enabled: false, resting: false, error: null };
/* This page is not one of the first screens, so it is looked at by itself: every button whole and inside the window. */
const inside = async page => {
	const wrong = await page.evaluate(() => {
		const panel = document.querySelector(".fy-panel"),
			frame = panel.getBoundingClientRect();
		return [...panel.querySelectorAll('[role="button"],.fyp-text,[role="progressbar"]')]
			.filter(e => e.checkVisibility())
			.filter(e => {
				const r = e.getBoundingClientRect(),
					small = e.matches('[role="button"]') && Math.min(r.width, r.height) < 63.5;
				return small || r.left < frame.left || r.right > frame.right || r.top < frame.top || r.bottom > frame.bottom;
			})
			.map(e => e.getAttribute("aria-label") || e.textContent);
	});
	expect(wrong).toEqual([]);
};
const openDecky = page => page.getByRole("button", { name: /^Decky plugins/ }).click();
const store = async page => {
	await open(page);
	await press(page, "Store");
	await expect(page.getByRole("button", { name: /^Decky plugins/ })).toBeVisible();
};

for (const height of [720, 600])
	test(`Decky's plugins are the last row of the Store, and open without a switch, ${height} high`, async ({ page }) => {
		await store(page);
		await page.setViewportSize({ width: 800, height });
		const names = await page.locator(".fyh-rows .fyh-name").allTextContents();
		expect(names.at(-1)).toBe("Decky plugins");
		expect(names.length).toBe(4);
		await shot(page, "decks-store-" + height);
		await fits(page);
		expect(calls.filter(name => name === "decky_runtime_enable")).toEqual([]);

		instead.decky_runtime_status = async () => OFF;
		let answer;
		instead.decky_runtime_enable = () => new Promise(done => (answer = done));
		await openDecky(page);
		await expect(page.getByText("Getting Decky support…")).toBeVisible();
		await expect(page.getByRole("progressbar")).toBeVisible();
		await shot(page, "decks-getting-" + height);
		await inside(page);
		answer({ ...OFF, error: "Framey could not download Decky support. Check the internet connection." });
		await expect(page.getByText("Check the internet connection.")).toBeVisible();
		await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
		await shot(page, "decks-offline-" + height);
		await inside(page);
		expect(calls.filter(name => name.startsWith("PAGE ERROR"))).toEqual([]);
	});

test("support that was turned off is not turned on without a press", async ({ page }) => {
	await store(page);
	instead.decky_runtime_status = async () => ({ ...OFF, installed: true });
	await openDecky(page);
	await expect(page.getByText("Decky plugins are turned off.")).toBeVisible();
	await expect(page.getByRole("button", { name: "Turn on" })).toBeVisible();
	await shot(page, "decks-off");
	await inside(page);
	expect(calls).not.toContain("decky_runtime_enable");
});

test("Update 3 is one press, says where it is, and names what stayed as it was", async ({ page }) => {
	await open(page);
	const ids = (await backend.call("list")).filter(x => x.enabled).slice(0, 3);
	expect(ids.length).toBe(3);
	const news = { n: 3, loader: false, plugins: ids.map(x => x.id), store: [], decky: { [ids[2].id]: "decky_stable" } };
	instead.update_news = async () => news;
	let answer;
	instead.batch_apply = () => new Promise(done => (answer = done));
	await press(page, "Settings");
	await press(page, "Plugins");
	await shot(page, "update-3");
	await press(page, "Update 3");
	await page.evaluate(
		([id, name]) => window.Framey._k("test-token").event("_core", "batch", { id, name, at: 2, of: 3 }, 0),
		[ids[1].id, ids[1].name],
	);
	await expect(page.getByText(`2 of 3: ${ids[1].name}`)).toBeVisible();
	await shot(page, "update-3-running");
	await fits(page);
	answer({
		results: [
			{ id: ids[0].id, name: ids[0].name, state: "ok", to: "2.0.0" },
			{
				id: ids[1].id,
				name: ids[1].name,
				state: "failed",
				error: "The download did not arrive whole. Nothing was changed.",
			},
			{ id: ids[2].id, name: ids[2].name, state: "ask", reason: "Its maker is now Someone. It was Somebody Else." },
		],
		ok: 1,
		failed: 1,
	});
	await expect(page.getByText("2 were not updated")).toBeVisible();
	await expect(page.getByText("1 plugin updated")).toBeVisible();
	await shot(page, "update-3-reasons");
	await fits(page);
	await page.getByRole("button", { name: new RegExp("^" + ids[1].name) }).click();
	await expect(page.getByText("The download did not arrive whole.")).toBeVisible();
	await shot(page, "update-3-one");
	await fits(page);
	expect(calls.filter(name => name === "batch_apply").length).toBe(1);
	expect(calls).not.toContain("batch_plan");
});
