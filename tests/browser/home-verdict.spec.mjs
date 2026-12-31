/* "How did it go?" with the real service: every screen fits, also in German and at the smallest size. */
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, calls, close, instead, open, press, rebuilt, shot } from "./home-room.mjs";

test.afterEach(close);
/* The room inside the window. Around it are its own edge, 24, and that of Steam's page, 22. */
const SIZES = [
	[536, 561],
	[488, 493],
];
const LINE = "On and off work. After sleep, the first press does nothing until it was opened again.";
const german = readFileSync(resolve(import.meta.dirname, "../../words/de.json"), "utf8");
const words = { en: k => k[0], de: k => k[1] };
const SAY = {
	more: ["More for Pocket Timer", "Mehr zu Pocket Timer"],
	report: ["How did it go?", "Wie lief es?"],
	names: ["Name the other plugins", "Andere Plugins nennen"],
	fails: ["It doesn't", "Es geht nicht"],
	next: ["Next page", "Nächste Seite"],
	copy: ["Copy", "Kopieren"],
	starter: ["More for Starter", "Mehr zu Starter"],
	works: ["It works", "Es geht"],
	open: ["Open on GitHub", "Zu GitHub"],
	back: ["Back", "Zurück"],
	by_hand: ["Copy it yourself", "Selbst kopieren"],
	is_open: ["The page is open in the browser", "Die Seite ist im Browser offen"],
};

const speakGerman = async page => {
	await backend.call("fixture_language", ["de", german]);
	await page.evaluate(() => window.Framey._k("test-token").call("language_set", { code: "de" }));
	await rebuilt;
	await page.evaluate(() => window.Framey.open("#home"));
};

for (const lang of ["en", "de"])
	for (const [width, height] of SIZES)
		test(`from the card to the finished text, ${lang}, ${width} x ${height}`, async ({ page }) => {
			const say = key => words[lang](SAY[key]);
			await open(page);
			/* The made-up plugins come from nowhere, so that no other one would be named. Here they are all there. */
			instead.report_draft = async arg => ({ ...(await backend.call("report_draft", arg)), named: 2 });
			if (lang === "de") await speakGerman(page);
			const small = async () => {
				await page.setViewportSize({ width: width + 46, height: height + 46 });
				await expect(page.locator(".fyh")).toBeVisible();
			};
			await page.getByRole("button", { name: /^Pocket Timer/ }).click();
			await page.getByRole("button", { name: say("more") }).click();
			await small();
			const name = step => `verdict-${lang}-${width}-${step}`;
			await shot(page, name("1-options"), page);
			await page.getByRole("button", { name: say("report") }).click();
			const field = page.locator(".fyh-field");
			await expect(field).toBeVisible();
			await field.fill(LINE);
			await page.getByRole("switch", { name: say("names") }).click();
			await shot(page, name("2-answer"), page);
			await inside(page);
			instead.report_draft = undefined;
			await page.getByRole("button", { name: say("fails") }).click();
			await expect(page.getByRole("button", { name: say("copy") })).toBeVisible();
			await shot(page, name("3-text"), page);
			await inside(page);
			let text = await page.locator(".fyh-long").textContent();
			const next = page.getByRole("button", { name: say("next") });
			while (await next.isVisible()) {
				await next.click();
				await inside(page);
				text += "\n" + (await page.locator(".fyh-long").textContent());
			}
			await shot(page, name("4-end"), page);
			for (const part of ["Pocket Timer 1.0.0", LINE, "of unknown origin", "TypeError: made-up problem"])
				expect(text.replace(/\s+/g, " ")).toContain(part);
			expect(calls).not.toContain("report_open");
		});

/* fits() wants the large window, so this looks at what a person would miss in either. */
const inside = async page => {
	const wrong = await page.evaluate(() => {
		const box = document.querySelector(".fyh"),
			frame = document.querySelector(".fy-panel").getBoundingClientRect(),
			about = box.querySelector(".fyh-about"),
			found = [];
		if (about.scrollHeight > about.clientHeight + 1) found.push("cut off: " + about.textContent.slice(0, 60));
		box.querySelectorAll(".fyh-b").forEach(e => {
			const r = e.getBoundingClientRect();
			if (e.hidden || !e.checkVisibility()) return;
			if (Math.min(r.width, r.height) < 63.5) found.push("small: " + e.getAttribute("aria-label"));
			if (r.right > frame.right || r.bottom > frame.bottom) found.push("outside: " + e.getAttribute("aria-label"));
		});
		box.querySelectorAll(".fyh-act,.fyh-text,.fyh-report>*").forEach(e => {
			if (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1) found.push("cut: " + e.textContent);
		});
		return found;
	});
	expect(wrong).toEqual([]);
};

/* The line at the bottom is fullest here: both buttons and the pages. */
for (const lang of ["en", "de"])
	for (const [width, height] of SIZES)
		test(`a plugin of the Store opens its page on GitHub, ${lang}, ${width} x ${height}`, async ({ page }) => {
			const say = key => words[lang](SAY[key]);
			await open(page);
			await press(page, "Store");
			await press(page, "Search");
			await page.getByLabel("Search the Store").fill("starter");
			await press(page, /^Starter/);
			await press(page, "Install");
			await expect(page.getByText("Starter is ready")).toBeVisible();
			if (lang === "de") await speakGerman(page);
			else await page.evaluate(() => window.Framey.open("#home"));
			await page.setViewportSize({ width: width + 46, height: height + 46 });
			for (const name of [/^Plugins$/, say("next"), /^Starter/, say("starter"), say("report"), say("works")])
				await page
					.getByRole("button", { name, exact: typeof name === "string" })
					.or(page.getByRole("tab", { name }))
					.first()
					.click();
			await expect(page.locator(".fyh-long")).toContainText("Framey's Store, github.com/");
			await shot(page, `verdict-${lang}-${width}-5-store`, page);
			await inside(page);
			expect(calls).not.toContain("report_open");
			await page.getByRole("button", { name: say("open") }).click();
			await expect(page.locator(".fyh-long")).toContainText(say("is_open"));
			await shot(page, `verdict-${lang}-${width}-6-open`, page);
			await inside(page);
		});

/* Above the text stands what its title on GitHub will be, and a failed Copy leaves the text in a field. */
const ADDRESSES = {
	usual: "github.com/example-makers/a-plugin-with-quite-a-long-name-for-the-steam-frame",
	longest: "github.com/" + "example-maker-".repeat(3).slice(0, 39) + "/" + "long-name-".repeat(6),
};
for (const lang of ["en", "de"])
	for (const [width, height] of SIZES)
		test(`a long address is whole, and so is the text after a failed Copy, ${lang}, ${width} x ${height}`, async ({
			page,
		}) => {
			const say = key => words[lang](SAY[key]);
			await open(page);
			if (lang === "de") await speakGerman(page);
			await page.setViewportSize({ width: width + 46, height: height + 46 });
			await page.getByRole("button", { name: /^Pocket Timer/ }).click();
			await page.getByRole("button", { name: say("more") }).click();
			for (const [which, where] of Object.entries(ADDRESSES))
				for (const kind of ["list", "maker"]) {
					instead.report_draft = async arg => {
						const reply = await backend.call("report_draft", arg);
						return arg.went ? reply : { ...reply, named: 2, to: { kind, where } };
					};
					await page.getByRole("button", { name: say("report") }).click();
					await expect(page.locator(".fyh-went>.fyh-text")).toContainText(where);
					await shot(page, `verdict-${lang}-${width}-7-${which}-${kind}`, page);
					await inside(page);
					await page.getByRole("button", { name: say("back"), exact: true }).click();
				}
			await page.getByRole("button", { name: say("report") }).click();
			await page.evaluate(() =>
				Object.defineProperty(navigator, "clipboard", {
					configurable: true,
					value: { writeText: () => Promise.reject(new Error("made up")) },
				}),
			);
			await page.getByRole("button", { name: say("fails") }).click();
			await expect(page.locator(".fyh-report .fyh-sub")).toHaveText("Test report: Pocket Timer 1.0.0 does not work");
			await page.getByRole("button", { name: say("copy") }).click();
			const field = page.getByRole("textbox", { name: say("by_hand") });
			await expect(field).toBeFocused();
			const [chosen, all] = await field.evaluate(e => [e.value.slice(e.selectionStart, e.selectionEnd), e.value]);
			expect(chosen).toBe(all);
			expect(all).toContain("**What does not:** It does not work for me.");
			await shot(page, `verdict-${lang}-${width}-8-by-hand`, page);
			await inside(page);
		});
