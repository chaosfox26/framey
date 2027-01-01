import { test, expect } from "@playwright/test";
import { SIZES, fits, picture, start } from "./controls-kit.mjs";

/* Pictures, an area that scrolls and a screen of the maker's own, in a real browser and in German. */
const ALL = [...SIZES, ["window", 488, 493]];
const drawn = color =>
	"data:image/svg+xml," +
	encodeURIComponent(
		`<svg xmlns="http://www.w3.org/2000/svg" width="200" height="120"><rect width="200" height="120" fill="${color}"/></svg>`,
	);
const COLORS = ["#334a8a", "#8a3360", "#2f7a55", "#7a5a2f", "#55338a"];

const pictures = (box, api) => {
	const { ui } = api;
	box.append(
		ui.pictures({
			label: "Titelbilder",
			value: 1,
			items: Array.from({ length: 12 }, (_, id) => ({
				id,
				label: id === 1 ? "Weltreise im tiefen Winter" : "Spiel " + id,
				src: id === 2 ? "data:image/png,none" : window.PICTURES[id % 5],
			})),
			onselect: id => window.told.push(id),
		}),
		ui.picture({ label: "Hintergrundbild", src: "data:image/png,none", height: 130 }),
	);
};
const scrolls = (box, api) => {
	const { ui } = api;
	box.append(
		ui.button({ label: "Davor" }),
		ui.scroll({
			label: "Änderungen",
			height: 150,
			text: Array.from({ length: 20 }, (_, i) => "Zeile " + i).join("\n"),
		}),
		ui.button({
			label: "Neuer Wecker",
			onclick: () =>
				void ui
					.screen({
						title: "Neuer Wecker",
						render: (inside, close) =>
							inside.append(
								ui.toggle({ label: "Jeden Tag", note: "Auch am Wochenende" }),
								ui.button({ label: "Speichern", primary: true, css: "margin-top:14px", onclick: () => close("saved") }),
							),
					})
					.then(answer => window.told.push(answer)),
		}),
	);
};
const given = render =>
	`(box, api) => { window.PICTURES = ${JSON.stringify(COLORS.map(drawn))}; (${render})(box, api); }`;
const told = page => page.evaluate(() => window.told);

for (const size of ALL) {
	const at = size.slice(1).join("x");

	test(`pictures at ${at}`, async ({ page }) => {
		const { panel, content } = await start(page, size, given(pictures));
		await expect(content.getByText("The picture did not load.")).toBeVisible();
		await expect(content.getByRole("option").first().locator("img:not([data-coming])")).toBeVisible();
		await fits(content, true);
		await picture(panel, `pictures-${at}`);
		const first = await content.getByRole("option").count();
		expect(first).toBeGreaterThan(size[1] < 400 ? 1 : 2);
		await content.getByRole("option").first().focus();
		for (let i = 0; i < first; i++) await page.keyboard.press("ArrowRight");
		await expect(content.getByRole("option", { name: "Spiel " + first })).toBeFocused();
		await page.keyboard.press("Enter");
		expect(await told(page)).toEqual([first]);
		await fits(content, true);
		expect(page.problems).toEqual([]);
	});

	test(`an area that scrolls, and a screen, at ${at}`, async ({ page }) => {
		const { panel, content } = await start(page, size, given(scrolls));
		const area = content.getByRole("region", { name: "Änderungen" }),
			top = () => area.evaluate(e => e.scrollTop);
		await expect(area).toBeVisible();
		await fits(content, true);
		await picture(panel, `scroll-${at}`);
		await content.getByRole("button", { name: "Davor" }).focus();
		await page.keyboard.press("Tab");
		await expect(area).toBeFocused();
		await page.keyboard.press("ArrowDown");
		await expect.poll(top).toBeGreaterThan(0);
		await page.keyboard.press("End");
		await page.keyboard.press("ArrowDown");
		await expect(content.getByRole("button", { name: "Neuer Wecker" })).toBeFocused();
		await page.keyboard.press("Enter");
		const screen = page.getByRole("dialog", { name: "Neuer Wecker" });
		await expect(screen.getByRole("switch")).toBeFocused();
		await fits(screen);
		await picture(panel, `screen-${at}`);
		/* A press right after it opened is not meant for it, so it does nothing. */
		await expect(async () => {
			if (await screen.count()) await screen.getByRole("button", { name: "Speichern" }).click();
			await expect(screen).toHaveCount(0, { timeout: 200 });
		}).toPass();
		await expect(content.getByRole("button", { name: "Neuer Wecker" })).toBeFocused();
		expect(await told(page)).toEqual(["saved"]);
		expect(page.problems).toEqual([]);
	});
}
