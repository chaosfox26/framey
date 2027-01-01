/* Sorting in the real browser: all orders fit on one page, in both sizes and languages, and the cards say what they stand by. */
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { GERMAN, fitsIn, open as openStore, shot as picture } from "./catalog-kit.mjs";
import { backend, close, fits, open, press, rebuilt, shot, speakMadeUp } from "./home-room.mjs";

test.afterEach(async () => backend && close());

const SIZES = [
	{ width: 536, height: 561 },
	{ width: 488, height: 493 },
];
const ROWS = ["Volume Mixer", "A plugin with a name that needs both lines of its card", "Bluetooth"].map(
	(name, at) => ({
		id: "decky-" + (at + 1),
		name,
		maker: "example-maker",
		updated: new Date(Date.now() - (at * 40 + 2) * 86400000).toISOString(),
		description: "It does one thing, and does it well.",
	}),
);

for (const german of [false, true])
	for (const size of SIZES)
		test(`Decky's list, ${size.width} x ${size.height}${german ? ", in German" : ""}`, async ({ page }) => {
			await page.addInitScript(rows => {
				window.fixtureReplies = {
					catalog_list: { rows, total: rows.length, origin: "downloaded", counted: true, used: [1720815, 533235, 9] },
				};
			}, ROWS);
			const errors = await openStore(page, size, true, { id: "decky-1" }, null, german && GERMAN);
			const say = english => page.evaluate(words => window.fixtureSay(words), english),
				word = key => (german ? GERMAN.words[key] : null);
			const at = name => `store-sort-decky-${name}-${size.width}-${german ? "de" : "en"}`;
			const box = page.locator("#catalog-fixture");
			const sort = async name => {
				await box.getByLabel(await say("Sort"), { exact: true }).click();
				await fitsIn(page);
				await box.getByLabel(name, { exact: true }).click();
				await expect(box.locator("[data-catalog-result]")).toHaveCount(3);
				await fitsIn(page);
			};
			await sort(word("ht.most_used") || "Most used");
			await expect(box.locator("[data-catalog-result]").first()).toContainText(german ? "1.720.815" : "1,720,815");
			await picture(page, at("used"));
			await sort(word("ht.newest") || "Newest first");
			await picture(page, at("newest"));
			await box.getByLabel(await say("Sort"), { exact: true }).click();
			await expect(box.locator("[aria-pressed]")).toHaveCount(7);
			await picture(page, at("choices"));
			/* The title is whole beside its four buttons. */
			await page.keyboard.press("Escape");
			const title = box.locator(".fys-title");
			expect(
				await title.evaluate(e => e.scrollWidth <= e.clientWidth + 1 && e.scrollHeight <= e.clientHeight + 1),
			).toBe(true);
			expect(errors).toEqual([]);
		});

const speakGerman = async page => {
	const words = readFileSync(resolve(import.meta.dirname, "../../words/de.json"), "utf8");
	await backend.call("fixture_language", ["de", words]);
	await page.evaluate(() => window.Framey._k("test-token").call("language_set", { code: "de" }));
	await rebuilt;
	await page.evaluate(() => window.Framey.open("#home"));
	await expect(page.locator(".fyh-row").first()).toBeVisible();
};
for (const [language, speak] of Object.entries({
	English: async () => {},
	German: speakGerman,
	"made-up": speakMadeUp,
}))
	/* In the made-up language the Store's buttons are too wide for the narrow window, with Sort or without it. */
	for (const { width, height } of language === "made-up" ? SIZES.slice(0, 1) : SIZES)
		test(`the first Store page with the real service, ${width} x ${height}, ${language}`, async ({ page }) => {
			const at = name => ["store-sort-home", name, width, language].join("-");
			await open(page);
			await speak(page);
			await page.setViewportSize({ width: width + 46, height: height + 46 });
			await page.locator(".fyh-tab").nth(1).click();
			await expect(page.locator(".fyh-row").first()).toBeVisible();
			await page.locator(".fyh-foot .fyh-act").first().click();
			await expect(page.locator(".fyh-field")).toBeFocused();
			await fits(page);
			const sort = page.locator(".fyh-top .fyh-icon").nth(1);
			await sort.click();
			await expect(page.locator("[aria-pressed]")).toHaveCount(4);
			await fits(page);
			await page.locator("[aria-pressed]").nth(2).click();
			await expect(page.locator(".fyh-row").first()).toContainText("Battery Limit");
			await fits(page);
			await shot(page, at("newest"));
			await page.keyboard.type("lamp");
			await sort.click();
			await expect(page.locator("[aria-pressed]")).toHaveCount(5);
			await expect(page.locator('[aria-pressed="true"]')).toHaveCount(1);
			await fits(page);
			await shot(page, at("choices"));
		});

test("the order that was chosen holds in both Stores", async ({ page }) => {
	await open(page);
	await press(page, "Store");
	await press(page, "Search");
	await press(page, "Sort");
	await press(page, "Name, Z to A");
	await expect(page.locator(".fyh-row").first()).toContainText("Starter");
	await page.getByRole("button", { name: "More filters" }).click();
	await expect(page.locator("[data-catalog-result]").first()).toContainText("Starter");
	await page.getByLabel("Sort", { exact: true }).click();
	await expect(page.locator('[aria-pressed="true"]')).toHaveText("Name, Z to A");
});
