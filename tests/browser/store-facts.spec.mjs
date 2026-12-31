/* When a plugin last changed, and that its project was closed: both fit on every page of the Store that says them. */
import { test, expect } from "@playwright/test";
import * as kit from "./catalog-kit.mjs";
import { backend, close, fits, instead, open, press, rebuilt, shot } from "./home-room.mjs";

const day = days => new Date(Date.now() - days * 86400000).toISOString();
const LONG = "Catalog module with quite a long name, as some of them really have one";
const WORDS = {
	en: ["No longer looked after", "It may be finished, or have moved.", /Last changed 3 weeks ago|Last changed in/],
	de: ["Nicht mehr gepflegt", "Vielleicht ist es fertig oder umgezogen.", /Zuletzt geändert (vor 3 Wochen|im)/],
};
const whole = (page, selector) =>
	page.locator(selector).evaluateAll(all =>
		all
			.filter(node => node.checkVisibility())
			.filter(node => node.scrollHeight > node.clientHeight + 1 || node.scrollWidth > node.clientWidth + 1)
			.map(node => node.textContent),
	);

/* The words on a card can be read to their last letter: they lie inside every box that could cut them off. */
const readWhole = async (page, selector, words) => {
	const said = await page.locator(selector).evaluateAll(
		(all, words) =>
			all.map(line => {
				const at = line.textContent.indexOf(words),
					range = document.createRange();
				if (at < 0) return "not said: " + line.textContent;
				range.setStart(line.firstChild, at);
				range.setEnd(line.firstChild, at + words.length);
				const boxes = [line, line.parentElement, line.closest(".fys-row,.fyh-open")].map(e =>
					e.getBoundingClientRect(),
				);
				const inside = [...range.getClientRects()].every(r =>
					boxes.every(b => r.top >= b.top - 2 && r.bottom <= b.bottom + 2 && r.right <= b.right + 1),
				);
				return inside ? "whole" : "cut off: " + line.textContent;
			}),
		words,
	);
	expect(new Set(said), "the words on the card").toEqual(new Set(["whole"]));
};

for (const lang of ["en", "de"])
	for (const decky of [false, true])
		for (const [width, height] of [
			[536, 561],
			[488, 493],
		])
			test(`the full Store says both and it fits: ${lang}, ${decky ? "Decky" : "Framey"}, ${width}`, async ({
				page,
			}) => {
				const [closed, , changed] = WORDS[lang];
				for (const [what, extra] of [
					["short", { updated: day(22), version: "1.0.0" }],
					["long", { name: LONG, maker: "A maker with a long name", updated: day(900), version: "1.0.0-beta.12" }],
					["here", { updated: day(100), installed: true, catalog_managed: true, installed_version: "1" }],
				]) {
					await kit.open(
						page,
						{ width, height },
						decky,
						{ description: "What it does, in a line or two that a person reads first.", ...extra, archived: true },
						null,
						lang === "de" && kit.GERMAN,
					);
					const box = page.locator("#catalog-fixture");
					await readWhole(page, "[data-catalog-result] .fys-maker", closed);
					await kit.fitsIn(page);
					const name = `${lang}-${decky ? "decky" : "framey"}-${width}-${what}`;
					await kit.shot(page, "list-" + name);
					await box.locator("[data-catalog-result]").first().click();
					await expect(box.locator(".fys-head")).toContainText(closed);
					await expect(box.locator(".fys-head")).toContainText(changed);
					await kit.shot(page, "page-" + name);
					await kit.fitsIn(page);
					expect(await whole(page, ".fys-head .fys-sub"), "both are read whole").toEqual([]);
				}
			});

test.describe("Framey's own Store page", () => {
	test.afterEach(close);
	for (const lang of ["en", "de"])
		for (const [width, height] of [
			[800, 720],
			[582, 542],
		])
			test(`says both and it fits: ${lang}, ${width}`, async ({ page }) => {
				const [closed, means, changed] = WORDS[lang];
				await open(page);
				if (lang === "de") {
					await page.evaluate(code => window.Framey._k("test-token").call("language_set", { code }), lang);
					await rebuilt;
					await page.evaluate(() => window.Framey.open("#home"));
				}
				await page.setViewportSize({ width, height });
				const list = await backend.call("catalog_list", { source: "stable" });
				const starter = list.rows.find(x => x.id === "starter");
				for (const [what, more] of [
					["short", { updated: day(22) }],
					["long", { name: LONG, maker: "A maker with a long name", supported: true, updated: day(900) }],
					["here", { installed: true, eligible: false, updated: day(100) }],
				]) {
					instead.catalog_list = async () => ({ ...list, rows: [{ ...starter, ...more, archived: true }] });
					await press(page, "Store");
					const name = `${lang}-${width}-${what}`;
					await readWhole(page, ".fyh-row .fyh-maker", closed);
					await shot(page, "home-list-" + name);
					await press(page, more.name ? /^Catalog module/ : /^Starter/);
					await expect(page.locator(".fyh-head")).toContainText(closed);
					await expect(page.locator(".fyh-head")).toContainText(changed);
					await shot(page, "home-page-" + name);
					expect(await whole(page, ".fyh-head .fyh-sub"), "both are read whole").toEqual([]);
					await fits(page);
					if (what === "short") {
						await press(page, lang === "de" ? "Mehr lesen" : "Read more");
						await expect(page.locator(".fyh-about")).toContainText(means);
						await shot(page, "home-read-" + name);
						await press(page, lang === "de" ? "Zurück" : "Back");
					}
					await press(page, lang === "de" ? "Zurück" : "Back");
				}
			});

	for (const lang of ["en", "de"])
		for (const [width, height] of [
			[800, 720],
			[582, 542],
		])
			test(`the page of a plugin that is here says it too: ${lang}, ${width}`, async ({ page }) => {
				const [closed] = WORDS[lang];
				await open(page);
				if (lang === "de") {
					await page.evaluate(code => window.Framey._k("test-token").call("language_set", { code }), lang);
					await rebuilt;
				}
				await page.setViewportSize({ width, height });
				/* It runs in the background, so a press on its card opens the page about it. */
				const mine = { ...(await backend.call("list"))[0], id: "rain", name: "Rain Window", has_page: false };
				for (const [what, more] of [
					["short", {}],
					["long", { name: LONG, supported: true }],
				]) {
					instead.list = async () => [{ ...mine, ...more, archived: true }];
					await page.evaluate(() => window.Framey.open("#home"));
					await press(page, "Plugins");
					await press(page, new RegExp("^" + (more.name || mine.name)));
					await expect(page.locator(".fyh-head")).toContainText(closed);
					await shot(page, `mine-${lang}-${width}-${what}`);
					expect(await whole(page, ".fyh-head .fyh-sub"), "read whole").toEqual([]);
					await fits(page);
					await press(page, lang === "de" ? "Zurück" : "Back");
				}
			});
});
