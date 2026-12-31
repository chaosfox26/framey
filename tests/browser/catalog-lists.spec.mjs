import { test, expect } from "@playwright/test";
import { GERMAN, fitsIn, open, shot } from "./catalog-kit.mjs";

/* Other lists than the ordinary one: how they are chosen, what they say, and the way back. */
for (const german of [false, true])
	for (const dimensions of [
		{ width: 746, height: 608 },
		{ width: 488, height: 493 },
	])
		test(`an own list without a plugin fits ${dimensions.width} × ${dimensions.height}, with the way back${german ? ", in German" : ""}`, async ({
			page,
		}) => {
			const own = { source: { id: "custom", url: "https://example.com/list.json" } };
			const errors = await open(page, dimensions, false, null, own, german && GERMAN);
			const box = page.locator("#catalog-fixture");
			const button = async name =>
				box.getByLabel(await page.evaluate(words => window.fixtureSay(words), name), { exact: true });
			await expect(await button("Back to Framey's own list")).toBeVisible();
			await page.evaluate(empty => {
				window.fixtureRows = [];
				window.fixtureEmpty = empty;
			}, "Every plugin on this list is marked as not finished, so none is shown. Ask whoever made the list.");
			await (await button("Search")).click();
			await box.locator("input").fill("nothing");
			await box.locator("input").press("Enter");
			await expect(box.locator("[data-catalog-result]")).toHaveCount(0);
			await expect(await button("Back to Framey's own list")).toBeVisible();
			await shot(page, `own-list-empty-${dimensions.width}-${german ? "de" : "en"}`);
			await fitsIn(page);
			await page.evaluate(() => {
				window.fixtureEmpty = "";
			});
			await (await button("Search")).click();
			await box.locator("input").press("Enter");
			await expect(await button("Reset filters")).toBeVisible();
			await shot(page, `own-list-no-match-${dimensions.width}-${german ? "de" : "en"}`);
			await fitsIn(page);
			expect(errors).toEqual([]);
		});

for (const dimensions of [
	{ width: 746, height: 608 },
	{ width: 488, height: 493 },
])
	test(`somebody's own Decky list fits ${dimensions.width} × ${dimensions.height}, from its address to the way back`, async ({
		page,
	}) => {
		const errors = await open(page, dimensions, true, { id: "decky-7" });
		const box = page.locator("#catalog-fixture");
		const button = name => box.getByLabel(name, { exact: true });
		await button("Filters").click();
		await fitsIn(page);
		await button("Next page").click();
		await button("Custom catalog URL").click();
		await shot(page, `decky-own-address-${dimensions.width}`);
		await fitsIn(page);
		await box.locator("input").fill("https://example.com/plugins");
		await button("Apply source").click();
		await expect(button("Back to Decky's own list")).toBeVisible();
		await shot(page, `decky-own-list-${dimensions.width}`);
		await fitsIn(page);
		await button("Filters").click();
		/* Filters open again on the page where they were left. */
		await expect(button("Back to Decky's own list")).toBeVisible();
		await shot(page, `decky-own-filters-${dimensions.width}`);
		await fitsIn(page);
		await button("Back to Decky's own list").click();
		await expect(button("Back to Decky's own list")).toHaveCount(0);
		expect(errors).toEqual([]);
	});

const SMALL = [
	{ width: 488, height: 493 },
	{ width: 536, height: 561 },
];
const OWN = { source: { id: "custom", url: "https://example.com/list.json" } };
const NO_LIST =
	"There is no plugin list that Framey can read at this address. Check it with whoever gave it to you. Framey's own list is not affected.";
const NOT_USABLE =
	"That address cannot be used. It has to begin with https://, be open to everybody on the internet and have no ? or # in it.";
/* Words that a person sees only a part of. */
const cutIn = (page, where) =>
	page
		.locator("#catalog-fixture")
		.locator(where)
		.evaluateAll(found =>
			found
				.filter(e => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1)
				.map(e => e.textContent),
		);
const inWords = async (page, german) => {
	const box = page.locator("#catalog-fixture");
	return async name =>
		box.getByLabel(german ? await page.evaluate(words => window.fixtureSay(words), name) : name, { exact: true });
};

for (const german of [false, true])
	for (const size of SMALL) {
		const where = `${size.width} × ${size.height}${german ? ", in German" : ""}`,
			end = `${size.width}-${german ? "de" : "en"}`;

		test(`an own address without a list leaves room for the way back, ${where}`, async ({ page }) => {
			for (const decky of [false, true]) {
				await open(page, size, decky, decky ? { id: "decky-7" } : null, decky ? undefined : OWN, german && GERMAN);
				const button = await inWords(page, german);
				await page.evaluate(error => {
					window.fixtureReplies = { catalog_list: { error, code: "no_list" } };
				}, NO_LIST);
				if (decky) {
					await (await button("Filters")).click();
					await (await button("Next page")).click();
					await (await button("Custom catalog URL")).click();
					await page.locator("#catalog-fixture input").fill("https://example.com/plugins");
					await (await button("Apply source")).click();
				} else {
					await (await button("Search")).click();
					await page.locator("#catalog-fixture input").press("Enter");
				}
				await expect(await button("Retry")).toBeVisible();
				await expect(await button(decky ? "Back to Decky's own list" : "Back to Framey's own list")).toBeVisible();
				await shot(page, `no-list-${decky ? "decky" : "framey"}-${end}`);
				await fitsIn(page);
				expect(await cutIn(page, ".fys-title")).toEqual([]);
			}
		});

		test(`a refused address says why, and Filters say it in short words, ${where}`, async ({ page }) => {
			await open(page, size, false, null, undefined, german && GERMAN);
			const button = await inWords(page, german);
			await page.evaluate(error => {
				window.fixtureReplies = { catalog_sources: { error, code: "bad_source" } };
			}, NOT_USABLE);
			await (await button("Filters")).click();
			await (await button("Custom catalog URL")).click();
			await page.locator("#catalog-fixture input").fill("http://example.com/list.json");
			await (await button("Apply source")).click();
			await expect(await button("Back to Framey's own list")).toBeVisible();
			await shot(page, `refused-${end}`);
			await fitsIn(page);
			expect(await cutIn(page, ".fys-title,.fys-none")).toEqual([]);
			await (await button("Filters")).last().click();
			await expect(page.locator("#catalog-fixture .fys-said")).toBeVisible();
			await shot(page, `refused-filters-${end}`);
			expect(await cutIn(page, ".fys-said")).toEqual([]);
			await fitsIn(page);
		});

		test(`choosing somebody's own list without an address says what is missing, ${where}`, async ({ page }) => {
			await open(page, size, false, null, undefined, german && GERMAN);
			const button = await inWords(page, german);
			await (await button("Filters")).click();
			await (await button("Source")).click();
			await shot(page, `sources-${end}`);
			expect(await cutIn(page, ".fys-sub")).toEqual([]);
			await (await button("Custom")).click();
			/* That leads back to Filters. */
			await expect(page.locator("#catalog-fixture .fys-said")).toBeVisible();
			await shot(page, `no-address-filters-${end}`);
			expect(await cutIn(page, ".fys-said")).toEqual([]);
		});

		test(`the title names the list whole and in one language, ${where}`, async ({ page }) => {
			for (const [decky, list, english, chosen] of [
				[false, "Custom", "Store: Custom", "Store: Eigene"],
				[false, "Testing", "Store: Testing", "Store: Testliste"],
				[true, "Custom", "Decky: Custom", "Decky: Eigene"],
				[true, "Decky Store Testing", "Decky: Testing", "Decky: Testliste"],
			]) {
				const known = ["stable", "testing", "custom"].map(id => ({ id, label: id[0].toUpperCase() + id.slice(1) }));
				const sources = {
					source: { id: "stable" },
					sources: known,
					custom_url: "https://example.com/list.json",
				};
				await open(page, size, decky, decky ? { id: "decky-7" } : null, sources, german && GERMAN);
				const button = await inWords(page, german);
				await (await button("Filters")).click();
				await (await button("Source")).click();
				await shot(page, `sources-${decky ? "decky" : "framey"}-${end}`);
				expect(await cutIn(page, ".fys-sub")).toEqual([]);
				await (await button(list)).click();
				/* Without an address the page stays on Filters. The others go on to the list. */
				if (decky && list === "Custom") await (await button("Back")).click();
				await expect(page.locator("#catalog-fixture .fys-title")).toHaveText(german ? chosen : english);
				expect(await cutIn(page, ".fys-title")).toEqual([]);
				await shot(page, `title-${decky ? "decky" : "framey"}-${list.split(" ").at(-1)}-${end}`);
			}
		});

		test(`why somebody's own list cannot add or update a plugin is read whole, ${where}`, async ({ page }) => {
			for (const [name, extra] of [
				[
					"taken",
					{
						eligible: false,
						reason: "This name belongs to a plugin on Framey's own list, so it cannot come from this one.",
					},
				],
				[
					"taken-here",
					{
						eligible: false,
						installed: true,
						update_available: true,
						reason:
							"This name belongs to a plugin on Framey's own list, so it gets no updates from this one. To have Framey's, remove it under Plugins first.",
					},
				],
				[
					"no-list-named",
					{
						eligible: false,
						installed: true,
						reason:
							"Framey does not know which list it came from. Remove it under Plugins, then install it again from its list.",
					},
				],
			]) {
				await open(page, size, false, { description: "Made up.", ...extra }, OWN, german && GERMAN);
				const box = page.locator("#catalog-fixture");
				await box.locator("[data-catalog-result]").first().click();
				await expect(box).toContainText(
					german ? await page.evaluate(words => window.fixtureSay(words), extra.reason) : extra.reason,
				);
				await shot(page, `reason-${name}-${end}`);
				await fitsIn(page);
			}
		});
	}
