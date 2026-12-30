/* Choosing Framey's language, in the real window with the real service. The made-up language is longer than English,
   so what it cuts off, German would cut off too. */
import { test, expect } from "@playwright/test";
import { backend, close, fits, madeUp, open, press, shot } from "./home-room.mjs";

test.afterEach(close);
/* Settings has no way there yet, so the test takes the page's front door. */
const choose = async page => {
	await page.evaluate(async () => {
		const core = window.Framey._k("test-token"),
			found = await core.call("language_list", { page: true }),
			ui = core.homeKit.make(document.querySelector(".fyh"), () => null);
		core.homeLanguage(Object.assign(ui, { remember: () => {} }), () => {}, found);
	});
	await fits(page);
};
/* Who made a language must be readable to the end, in every language. */
const whole = async page => {
	const cut = await page
		.locator(".fyh .fyh-text")
		.evaluateAll(all => all.filter(e => e.scrollHeight > e.clientHeight + 1).map(e => e.textContent));
	expect(cut).toEqual([]);
};
const row = (page, name) => page.getByRole("button", { name });

test("a language is chosen, Framey speaks it, and English is the way back", async ({ page }) => {
	await open(page);
	const language = madeUp();
	await backend.call("fixture_language", ["en-XA", JSON.stringify(language)]);
	await backend.call("fixture_language", [
		"fr",
		JSON.stringify({ ...language, name: "Français", read_by: "Example Reader" }),
	]);
	const half = Object.fromEntries(Object.entries(language.words).slice(0, 200));
	await backend.call("fixture_language", ["de", JSON.stringify({ name: "Deutsch", read_by: "", words: half })]);
	await backend.call("fixture_language", ["zz", "{"]);
	await choose(page);
	await expect(row(page, /^English, .*In use$/)).toBeVisible();
	await expect(row(page, "Français, Read by Example Reader")).toBeVisible(); // Complete, so no number stands there.
	await shot(page, "language-list");
	await press(page, /^Deutsch/);
	await expect(page.getByText(/Nobody who speaks it has read it yet/)).toBeVisible();
	await shot(page, "language-machine");
	await whole(page);
	await press(page, "Back");
	await press(page, /Mâdé/);
	await page.locator(".fyh .fyh-go").click();
	await expect.poll(() => page.evaluate(() => window.Framey.i18n.t("core", "c.back"))).toBe("[Bâçk ~]");
	await choose(page);
	/* Nothing on the page was forgotten: every text is in brackets, but for names and the sign for a share. */
	await shot(page, "language-list-long");
	await press(page, /^Deutsch/);
	const loose = await page
		.locator(".fyh .fyh-text, .fyh .fyh-act, .fyh .fyh-said")
		.evaluateAll(all => all.map(e => e.textContent).filter(text => text && !/^\[.*\]$/.test(text)));
	expect(loose).toEqual([]);
	await shot(page, "language-machine-long");
	await whole(page);
	await page.locator(".fyh-back").click();
	await press(page, /^English/);
	await page.locator(".fyh .fyh-go").click();
	await expect.poll(() => page.evaluate(() => window.Framey.i18n.t("core", "c.back"))).toBe("Back");
});
