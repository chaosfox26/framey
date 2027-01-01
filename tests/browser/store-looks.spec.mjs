/* When a listed version was checked and how that ended: read whole under the plugin's name, and every part of it under
   All details, in the smallest window too. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import * as kit from "./catalog-kit.mjs";
import { backend, close, fits, instead, open, press, rebuilt, shot } from "./home-room.mjs";

const LONG = "Catalog module with quite a long name, as some of them really have one";
const SIZES = [
	[488, 493],
	[536, 561],
	[800, 720],
];
const WORDS = {
	en: ["Checked Dec 31, 2026", "How it was checked", "No person has written down yet that they read this version."],
	de: [
		"Geprüft am 31. Dez. 2026",
		"Wie es geprüft wurde",
		"Noch hat kein Mensch aufgeschrieben, dass er diese Version gelesen hat.",
	],
};
/* The real result of the largest listed plugin, and one where nearly everything ended in another way. */
const raw = JSON.parse(readFileSync(resolve(kit.root, "catalog/looked-at.json"), "utf8")).looked.find(
	x => x.id === "battery",
);
const full = checks =>
	Object.fromEntries(Object.entries(checks).map(([key, x]) => [key, { names: [], why: "", ...x }]));
const REAL = { day: "2026-12-31", checks: full(raw.checks), read: raw.read.map(x => ({ not_read: [], ...x })) };
const WORST = {
	day: "2026-12-31",
	checks: {
		...full(raw.checks),
		files: { end: "not_run", names: [], why: "proof" },
		package: { end: "fault", names: ["main.js or backend.py is required"], why: "" },
		opened: { end: "not_run", names: [], why: "browser" },
	},
	read: [],
};
const cut = (page, selector) =>
	page.locator(selector).evaluateAll(all =>
		all
			.filter(node => node.checkVisibility())
			.filter(node => node.scrollHeight > node.clientHeight + 1 || node.scrollWidth > node.clientWidth + 1)
			.map(node => node.textContent),
	);
const MORE = {
	real: { looked: REAL, supported: true, updated: "2026-12-01", version: "0.3.4" },
	worst: {
		looked: WORST,
		name: LONG,
		maker: "A maker with a long name",
		updated: "2024-06-01",
		version: "1.0.0-beta.12",
		archived: true,
	},
};

for (const lang of ["en", "de"])
	for (const [width, height] of SIZES)
		test(`the full Store says it whole: ${lang}, ${width}`, async ({ page }) => {
			const [checked, title, nobody] = WORDS[lang];
			for (const [what, extra] of Object.entries(MORE)) {
				await kit.open(
					page,
					{ width, height },
					false,
					{ description: "What it does.", ...extra },
					null,
					lang === "de" && kit.GERMAN,
				);
				const box = page.locator("#catalog-fixture"),
					name = `${lang}-${width}-${what}`;
				await box.locator("[data-catalog-result]").first().click();
				await expect(box.locator(".fys-head")).toContainText(checked);
				await kit.shot(page, "looks-page-" + name);
				await kit.fitsIn(page);
				expect(await cut(page, ".fys-head .fys-sub"), "read whole").toEqual([]);
				await box.getByRole("button", { name: lang === "de" ? "Alle Details" : "All details", exact: true }).click();
				const row = box.getByRole("button", { name: new RegExp(title) });
				while (!(await row.count())) await box.getByRole("button", { name: /^(Next page|Nächste Seite)$/ }).click();
				await kit.shot(page, "looks-rows-" + name);
				await row.click();
				const read = [];
				for (;;) {
					read.push(await box.innerText());
					await kit.shot(page, `looks-read-${name}-${read.length}`);
					await kit.fitsIn(page);
					const next = box.getByRole("button", { name: /^(Next page|Nächste Seite)$/ });
					if (!(await next.count()) || (await next.getAttribute("aria-disabled")) === "true") break;
					await next.click();
				}
				expect(read.join("\n").replace(/\s+/g, " ")).toContain(nobody);
			}
		});

test.describe("Framey's own Store page", () => {
	test.afterEach(close);
	for (const lang of ["en", "de"])
		for (const [width, height] of SIZES)
			test(`says it whole: ${lang}, ${width}`, async ({ page }) => {
				await open(page);
				if (lang === "de") {
					await page.evaluate(code => window.Framey._k("test-token").call("language_set", { code }), lang);
					await rebuilt;
					await page.evaluate(() => window.Framey.open("#home"));
				}
				await page.setViewportSize({ width, height });
				const list = await backend.call("catalog_list", { source: "stable" });
				const starter = list.rows.find(x => x.id === "starter");
				for (const [what, more] of Object.entries(MORE)) {
					instead.catalog_list = async () => ({ ...list, rows: [{ ...starter, ...more }] });
					await press(page, "Store");
					/* Not by press(), which measures at once: the picture is there also when something does not fit. */
					await page.getByRole("button", { name: more.name ? /^Catalog module/ : /^Starter/ }).click();
					await expect(page.locator(".fyh-head")).toContainText(WORDS[lang][0]);
					await shot(page, `looks-home-${lang}-${width}-${what}`);
					expect(await cut(page, ".fyh-head .fyh-sub"), "read whole").toEqual([]);
					await fits(page);
					await press(page, lang === "de" ? "Zurück" : "Back");
				}
			});
});
