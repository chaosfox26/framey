/* Remove on a plugin's page in the Store: it fits, nothing is removed by a double press, and it comes back to the Store. */
import { expect, test } from "@playwright/test";
import * as kit from "./catalog-kit.mjs";
import { backend, build, close, fits, instead, open, press, rebuilt, shot } from "./home-room.mjs";

const SIZES = [
	{ width: 800, height: 720 },
	{ width: 582, height: 537 },
];
const inside = (box, point) =>
	point.x > box.x && point.x < box.x + box.width && point.y > box.y && point.y < box.y + box.height;
const middle = box => ({ x: box.x + box.width / 2, y: box.y + box.height / 2 });
const WORDS = {
	en: {
		remove: "Remove",
		keep: "Keep it",
		install: "Install",
		manage: "Manage",
		gone: "Starter was removed",
		next: "Next page",
		store: "Store",
	},
	de: {
		remove: "Entfernen",
		keep: "Behalten",
		install: "Installieren",
		manage: "Verwalten",
		gone: "Starter wurde entfernt",
		next: "Nächste Seite",
		store: "Store",
	},
};

test.describe("in Framey's first window", () => {
	test.afterEach(close);
	const speak = async (page, code) => {
		if (code === "en") return;
		await backend.call("fixture_language", [code, JSON.stringify(kit.GERMAN)]);
		await page.evaluate(lang => window.Framey._k("test-token").call("language_set", { code: lang }), code);
		await rebuilt;
		await page.evaluate(() => window.Framey.open("#home"));
	};
	const toStarter = async (page, say) => {
		await press(page, say.store);
		while (!(await page.getByRole("button", { name: /^Starter/ }).isVisible())) await press(page, say.next);
		await press(page, /^Starter/);
	};
	for (const [code, say] of Object.entries(WORDS))
		for (const size of SIZES)
			test(`two presses, and back to the Store: ${code}, ${size.width} x ${size.height}`, async ({ page }) => {
				const name = `remove-${code}-${size.height}`;
				await open(page);
				await page.setViewportSize(size);
				await speak(page, code);
				await toStarter(page, say);
				await press(page, say.install);
				await toStarter(page, say);
				await shot(page, name + "-1-store");
				const remove = page.getByRole("button", { name: say.remove, exact: true }),
					at = middle(await remove.boundingBox());
				/* A real double press: the second half falls on "Keep it", or comes too soon for anything else. */
				await page.mouse.dblclick(at.x, at.y);
				await page.waitForTimeout(300);
				expect((await backend.call("list")).some(x => x.id === "starter")).toBe(true);
				if (await page.getByRole("button", { name: say.keep }).isVisible()) await press(page, say.keep);
				await press(page, say.remove);
				await shot(page, name + "-2-question");
				expect(inside(await page.getByRole("button", { name: say.keep }).boundingBox(), at)).toBe(true);
				await press(page, say.remove);
				await expect(page.getByText(say.gone)).toBeVisible();
				await expect(page.getByRole("button", { name: say.install, exact: true })).toBeVisible();
				await shot(page, name + "-3-removed");
				expect((await backend.call("list")).some(x => x.id === "starter")).toBe(false);
			});

	/* The longest buttons beside it: a saved list that has to be refreshed, and one that needs a newer Framey. */
	for (const code of Object.keys(WORDS))
		for (const reason of ["old", "newer_list"])
			test(`it fits beside the longest button: ${code}, ${reason}`, async ({ page }) => {
				await open(page);
				await speak(page, code);
				instead.catalog_list = async arg => {
					const reply = await backend.call("catalog_list", arg);
					reply.rows.forEach(x => Object.assign(x, { installed: true, update_available: true, eligible: true }));
					return { ...reply, stale: true, hold: { reason, message: "This list is made up, and it is too old." } };
				};
				await build(page);
				await page.evaluate(() => window.Framey.open("#home"));
				await toStarter(page, WORDS[code]);
				await expect(page.getByRole("button", { name: WORDS[code].remove, exact: true })).toBeVisible();
				await shot(page, `remove-${code}-${reason}`);
				await fits(page);
			});

	test("Enter pressed twice on Remove removes nothing", async ({ page }) => {
		await open(page);
		await toStarter(page, WORDS.en);
		await press(page, "Install");
		await toStarter(page, WORDS.en);
		await page.getByRole("button", { name: "Remove", exact: true }).focus();
		await page.keyboard.press("Enter");
		await expect(page.getByRole("button", { name: "Keep it" })).toBeFocused();
		await page.keyboard.press("Enter");
		await page.waitForTimeout(300);
		expect((await backend.call("list")).some(x => x.id === "starter")).toBe(true);
	});

	test("the larger Store leads to the same question and back to its own page", async ({ page }) => {
		await open(page);
		await toStarter(page, WORDS.en);
		await press(page, "Install");
		await page.evaluate(() => window.Framey._k("test-token").openInStore("starter"));
		await page.getByRole("button", { name: "Remove Starter" }).click();
		await expect(page.getByText("Remove this plugin?")).toBeVisible();
		await page.waitForTimeout(600);
		await page.getByRole("button", { name: "Remove", exact: true }).click();
		await expect(page.getByText("Starter was removed")).toBeVisible();
		await rebuilt;
		await expect(page.getByRole("button", { name: "Install Starter" })).toBeVisible();
		await shot(page, "remove-large-after");
	});
});

const DECKY = { installed: true, installed_version: "1", eligible: true };
const PAGES = {
	framey: [false, { installed: true, eligible: false, update_available: false }],
	"framey-update": [false, { installed: true, eligible: true, update_available: true }],
	decky: [true, { id: "one", ...DECKY }],
};
for (const [kind, [decky, extra]] of Object.entries(PAGES))
	for (const [width, height] of [
		[536, 561],
		[488, 493],
	])
		for (const german of [false, true])
			test(`larger Store, ${kind}, ${width} x ${height}${german ? ", German" : ""}`, async ({ page }) => {
				const errors = await kit.open(page, { width, height }, decky, extra, undefined, german && kit.GERMAN);
				await page.locator(".fys-row").first().click();
				const remove = page.getByRole("button", {
					name: german ? "Catalog module entfernen" : "Remove Catalog module",
				});
				await expect(remove).toBeVisible();
				await kit.fitsIn(page);
				const [mine, main] = await Promise.all([remove.boundingBox(), page.locator(".fys-go").boundingBox()]);
				expect(mine.x).toBeLessThan(main.x);
				await kit.shot(page, `remove-${kind}-${width}${german ? "-de" : ""}`);
				expect(errors).toEqual([]);
			});

for (const german of [false, true])
	for (const [width, height] of [
		[536, 561],
		[488, 493],
	])
		test(`larger Store, details that cannot be read, ${width} x ${height}${german ? ", German" : ""}`, async ({
			page,
		}) => {
			const extra = { installed: true, eligible: false };
			await kit.open(page, { width, height }, false, extra, undefined, german && kit.GERMAN);
			await page.evaluate(() => (window.fixtureFail = true));
			await page.locator(".fys-row").first().click();
			await expect(page.locator(".fys-foot")).toBeVisible();
			await kit.fitsIn(page);
			await kit.shot(page, `remove-unread-${width}${german ? "-de" : ""}`);
		});
