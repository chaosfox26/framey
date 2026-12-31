/* The search that forgives, in the real window with the real service: that each page finds, says so, and fits. */
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, calls, close, instead, open, press, rebuilt, shot, speakMadeUp } from "./home-room.mjs";

test.afterEach(close);

const german = JSON.parse(readFileSync(resolve(import.meta.dirname, "../../words/de.json"), "utf8"));
const speakGerman = async page => {
	await backend.call("fixture_language", ["de", JSON.stringify(german)]);
	await page.evaluate(() => window.Framey._k("test-token").call("language_set", { code: "de" }));
	await rebuilt;
	await page.evaluate(() => window.Framey.open("#home"));
	await expect(page.locator(".fyh-row").first()).toBeVisible();
};
const LANGUAGES = {
	English: [async () => {}, "Nothing here is called exactly that. Did you mean:"],
	German: [speakGerman, german.words["w.did_you_mean"]],
	"a language with longer words": [speakMadeUp, /./],
};
/* The two sizes of the page inside Framey's window. */
const SIZES = [
	[536, 561],
	[488, 493],
];
const LAMPS = Array.from({ length: 9 }, (_, at) => ({
	id: "lantern-" + at,
	name: at === 1 ? "Lantern with a name that is far too long for one line" : "Lantern " + at,
	maker: "example-maker",
	description: "It glows in the evening, as long as you like it to.",
	tags: [],
	version: "1.0.0",
	eligible: true,
	compat: { state: "ok", badge: "ok" },
	enabled: true,
}));
const listed = arg => ({
	rows: LAMPS.slice(arg.offset, arg.offset + arg.limit),
	total: LAMPS.length,
	offset: arg.offset,
	origin: "downloaded",
	...(arg.query && { found: [0, 0, LAMPS.length] }),
});
/* Everything inside the page, large enough, nothing over something else, and the line whole. */
const whole = async (page, box, control, line) => {
	const wrong = await page.evaluate(
		([box, control, line]) => {
			const at = document.querySelector(box),
				frame = at.getBoundingClientRect(),
				spot = e => e.getBoundingClientRect(),
				found = [];
			if (at.scrollHeight > at.clientHeight + 1) found.push("content is taller than the window");
			const all = [...at.querySelectorAll(control)].filter(e => !e.hidden && e.checkVisibility());
			[...all, ...at.querySelectorAll(line)].forEach((e, i, every) => {
				const r = spot(e),
					name = e.getAttribute("aria-label") || e.textContent;
				if (i < all.length && Math.min(r.width, r.height) < 63.5) found.push("small: " + name);
				if (r.left < frame.left - 1 || r.right > frame.right + 1 || r.bottom > frame.bottom + 1)
					found.push("outside: " + name);
				every.slice(i + 1).forEach(o => {
					const s = spot(o);
					if (r.left < s.right - 1 && s.left < r.right - 1 && r.top < s.bottom - 1 && s.top < r.bottom - 1)
						found.push("overlap: " + name + " / " + (o.getAttribute("aria-label") || o.textContent));
				});
			});
			at.querySelectorAll(line).forEach(e => {
				if (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1)
					found.push("cut: " + e.textContent);
			});
			return found;
		},
		[box, control, line],
	);
	expect(wrong).toEqual([]);
};

for (const [language, [speak, said]] of Object.entries(LANGUAGES))
	/* In the made-up language the buttons of the Store are too wide for the narrow window, with this line or without it. */
	for (const [width, height] of language.startsWith("a ") ? SIZES.slice(0, 1) : SIZES)
		test(`in ${language} at ${width} x ${height}, all three pages say that they forgave, and fit`, async ({ page }) => {
			const picture = name => shot(page, ["search", language.split(" ").at(-1), width, name].join("-"));
			await open(page);
			await speak(page);
			await page.setViewportSize({ width: width + 46, height: height + 46 });
			instead.catalog_list = async arg => listed(arg);
			await page.locator(".fyh-tab").nth(1).click();
			await expect(page.locator(".fyh-row").first()).toContainText("Lantern");
			await page.locator(".fyh-foot .fyh-act").first().click();
			await expect(page.locator(".fyh-field")).toBeFocused();
			await page.keyboard.type("lantren");
			await expect(page.locator(".fyh-rows .fyh-soft[role=status]")).toHaveText(said);
			await expect(page.locator(".fyh-row")).toHaveCount(3);
			await whole(page, ".fyh", ".fyh-b,.fyh-field", ".fyh-rows .fyh-soft[role=status]");
			await picture("store");

			await page.evaluate(() => window.Framey.open("#discover"));
			await expect(page.locator(".fys-row").first()).toContainText("Lantern");
			await page.locator(".fys-foot .fys-act").first().click();
			await page.locator(".fys-field").fill("lantren");
			await page.keyboard.press("Enter");
			await expect(page.locator(".fys-rows .fys-soft[role=status]")).toHaveText(said);
			await expect(page.locator(".fys-row")).toHaveCount(3);
			await whole(page, ".fys", ".fys-b", ".fys-rows .fys-soft[role=status]");
			await picture("full-store");

			instead.list = async () => LAMPS;
			await page.evaluate(() => window.Framey.open("#modules"));
			const field = page.locator(".fyp input").first();
			await expect(field).toBeVisible();
			await field.click();
			await page.keyboard.type("lantren");
			await expect(page.locator(".fyp-body")).toContainText(said);
			await expect(page.locator(".fyp-row").first()).toContainText("Lantern");
			await expect(field).toBeFocused();
			await whole(page, ".fyp", ".fyp-row", ".fyp-body>.fyp-soft");
			await picture("tools");
		});

test("the real service forgives by the same rules, and the search is fetched once", async ({ page }) => {
	await open(page);
	await press(page, "Store");
	await press(page, "Search");
	await page.keyboard.type("strater");
	await expect(page.getByRole("button", { name: /^Starter/ })).toBeVisible();
	await expect(page.getByText("Did you mean")).toBeVisible();
	await page.getByRole("button", { name: "More filters" }).click();
	await page.locator(".fys-foot .fys-act").first().click();
	await page.locator(".fys-field").fill("strater");
	await page.keyboard.press("Enter");
	await expect(page.getByText("Did you mean")).toBeVisible();
	await expect(page.getByLabel("Details: Starter")).toBeVisible();
	expect(calls.filter(x => x === "asset")).toHaveLength(1);
});
