import { test, expect } from "@playwright/test";
import { SIZES, fits, picture, start } from "./controls-kit.mjs";

/* What a page is laid out with, in a real browser and in German, whose words are the longest: rows, titled parts, a
   moving text, hints, and what a slider and the others learned. */
const ALL = [...SIZES, ["window", 488, 493]];
const LONG = "Ein sehr langer Name eines sehr langen Liedes, der in keine Zeile dieser Welt passt";

const rows = (box, api) => {
	const { ui } = api;
	box.append(
		ui.part({
			label: "Benachrichtigungen",
			note: "Gilt für alle Spiele",
			render: part =>
				part.append(
					ui.row({
						label: "Nachtuhr",
						note: "Läuft seit gestern",
						icon: "clock",
						end: ui.button({ label: "Anhalten", onclick: () => window.told.push("stop") }),
					}),
					ui.row({
						label: "Einstellungen",
						note: "Neun Titelbilder",
						onclick: () => window.told.push("row"),
						end: "12 MB",
					}),
					ui.row({ label: window.LONG, end: [ui.button({ label: "Umbenennen" }), ui.button({ label: "Löschen" })] }),
				),
		}),
	);
};
const faults = (box, api) => {
	const { ui } = api;
	box.append(
		ui.part({
			label: "Lautstärke",
			busy: true,
			render: part => {
				if (!window.works) throw new Error("made up");
				part.append(ui.button({ label: "Lauter" }));
			},
		}),
		ui.ticker({ label: window.LONG }),
		ui.hints({
			items: [
				{ button: "x", key: "Delete", label: "Entfernen", onpress: () => window.told.push("remove") },
				{ button: "a", label: "Auswählen" },
			],
		}),
	);
};
const sliders = (box, api) => {
	const { ui } = api;
	const told = value => window.told.push(value);
	box.append(
		ui.slider({
			label: "Lautstärke",
			note: "Auch für Videos",
			min: 0,
			max: 100,
			value: 30,
			marks: [{ value: 0, label: "Stumm" }, 50, { value: 100, label: "Laut" }],
			reset: 50,
			exact: true,
			onchange: told,
		}),
		ui.toggle({ label: "Meldungen anzeigen", note: "Nur solange kein Spiel läuft" }),
		ui.dropdown({ label: "Größe", items: ["Klein", "Groß"], value: "Klein", note: "Gilt nach dem nächsten Start" }),
	);
};
const extras = (box, api) => {
	const { ui } = api;
	const words = text => part => part.append(text);
	box.append(
		ui.tabs({
			items: [
				{ label: "Neuigkeiten", badge: 12, render: words("Zwölf") },
				{ label: "Alles", icon: "layers", render: words("Alles") },
			],
		}),
		ui.button({ label: "Aktualisieren", icon: "update" }),
		ui.toggle({ label: "Lüfter", icon: "fan", note: "Leise in der Nacht" }),
		ui.text({ label: "Suche", value: "Katze", clear: true, note: "Findet auch Teile von Wörtern" }),
	);
};
const long = render => `(box, api) => { window.LONG = ${JSON.stringify(LONG)}; (${render})(box, api); }`;
const told = page => page.evaluate(() => window.told);

for (const size of ALL) {
	const at = size.slice(1).join("x");

	test(`rows in a titled part at ${at}`, async ({ page }) => {
		const { panel, content } = await start(page, size, long(rows));
		await expect(content.getByRole("region", { name: "Benachrichtigungen" })).toBeVisible();
		await expect(content.getByRole("button", { name: "Löschen" })).toBeVisible();
		await fits(content, true);
		await picture(panel, `rows-${at}`);
		await content.getByRole("button", { name: "Anhalten" }).click();
		await content.getByRole("button", { name: "Einstellungen, Neun Titelbilder" }).click();
		expect(await told(page)).toEqual(["stop", "row"]);
		expect(page.problems).toEqual([]);
	});

	test(`a fault in a part, a moving text and hints at ${at}`, async ({ page }) => {
		const { panel, content } = await start(page, size, long(faults));
		const again = content.getByRole("button", { name: "Try again" });
		await expect(again).toBeVisible();
		await fits(content, true);
		await picture(panel, `faults-${at}`);
		const words = content.locator(".fy-tk");
		await expect(words).toHaveAttribute("data-long", "");
		await words.focus();
		await expect(words.locator("span")).not.toHaveCSS("animation-name", "none");
		await page.evaluate(() => (window.works = true));
		await again.click();
		await expect(content.getByRole("button", { name: "Lauter" })).toBeFocused();
		await page.keyboard.press("Delete");
		await expect.poll(() => told(page)).toEqual(["remove"]);
		expect(page.problems).toEqual([]);
	});

	test(`drawings, marks and a field that can be emptied at ${at}`, async ({ page }) => {
		const { panel, content } = await start(page, size, long(extras));
		const field = content.getByRole("textbox", { name: "Suche" });
		await expect(field).toBeVisible();
		await expect(content.getByRole("tab", { name: "Neuigkeiten, 12" })).toBeVisible();
		await fits(content, true);
		await picture(panel, `extras-${at}`);
		await content.getByRole("button", { name: "Clear" }).click();
		await expect(field).toHaveValue("");
		await expect(field).toBeFocused();
		expect(page.problems).toEqual([]);
	});

	test(`a slider with marks, a way back and an exact number at ${at}`, async ({ page }) => {
		const { panel, content } = await start(page, size, long(sliders));
		const slider = content.getByRole("slider"),
			screen = page.getByRole("dialog", { name: "Lautstärke" });
		await expect(content.locator(".fy-mk")).toHaveCount(3);
		await expect(content.getByText("Gilt nach dem nächsten Start")).toBeVisible();
		await fits(content, true);
		await picture(panel, `slider-${at}`);
		await content.locator(".fy-mk", { hasText: "Laut" }).click();
		await content.locator("[data-reset]").click();
		expect(await told(page)).toEqual([100, 50]);
		await slider.focus();
		await page.keyboard.press("Enter");
		await expect(screen.getByRole("textbox")).toBeFocused();
		await fits(screen);
		await picture(panel, `slider-exact-${at}`);
		await screen.getByRole("textbox").fill("72");
		/* A press right after it opened is not meant for it, so it does nothing. */
		await expect(async () => {
			if (await screen.count()) await screen.getByRole("button", { name: "Done" }).click();
			await expect(screen).toHaveCount(0, { timeout: 200 });
		}).toPass();
		await expect(slider).toHaveAttribute("aria-valuenow", "72");
		await expect(slider).toBeFocused();
		expect(await told(page)).toEqual([100, 50, 72]);
		expect(page.problems).toEqual([]);
		expect(await content.evaluate(e => e.scrollWidth - e.clientWidth)).toBeLessThanOrEqual(0);
	});
}
