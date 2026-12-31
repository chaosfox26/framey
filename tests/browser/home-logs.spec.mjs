/* The Log page in the real window with the real service: it is brought when it is opened, every line fits, and what is
   copied holds nothing private. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, build, close, fits, instead, open, press, shot } from "./home-room.mjs";

const root = resolve(import.meta.dirname, "../..");
const SIZES = [
	[800, 720],
	[582, 542],
];
const AT = Date.UTC(2025, 11, 30, 13, 2, 11) / 1000;
const entry = (tone, ...lines) => ({ at: AT, tone, lines });
const LONG = "a very long line without an end ".repeat(9);
const LOG = {
	about: "Pocket Timer 1.0.0 on Framey 1.1.0",
	short: false,
	parts: [
		{
			kind: "stopped",
			title: "why it stopped",
			at: AT,
			code: "",
			entries: [{ at: null, tone: "bad", lines: ["TypeError: made-up problem"] }],
		},
		{
			kind: "log",
			title: "plugin.log",
			at: AT,
			code: "",
			entries: [
				entry("", "INFO " + LONG),
				entry(
					"bad",
					"ERROR no lamp",
					"Traceback (most recent call last):",
					'  File "~/framey/plugins/timer/backend.py", line 3, in call',
					"OSError: no lamp",
				),
				entry("ask", "WARNING slow answer"),
				...Array.from({ length: 30 }, (_, i) => entry("", "INFO tick " + i)),
			],
		},
	],
};
/* What is copied is kept here. The real clipboard is never touched. */
const listen = page =>
	page.evaluate(() => {
		window.copied = [];
		Object.defineProperty(navigator, "clipboard", {
			configurable: true,
			value: { writeText: async words => void window.copied.push(words) },
		});
	});
/* No line is cut at its side, and the last one stands whole above the buttons. */
const whole = async page => {
	await fits(page);
	const wrong = await page.locator(".fyh-log").evaluate(box => {
		const found = [];
		if (box.scrollWidth > box.clientWidth + 1) found.push("a line is wider than the page");
		if (box.scrollHeight > box.clientHeight + 1) found.push("more lines than there is room for");
		const says = document.querySelector(".fyh-says");
		if (says.scrollHeight > says.clientHeight + 1) found.push("cut: " + says.textContent);
		return found;
	});
	expect(wrong).toEqual([]);
};
const speakGerman = async page => {
	await backend.call("fixture_language", ["de", readFileSync(resolve(root, "words/de.json"), "utf8")]);
	await backend.call("language_set", { code: "de" });
	await build(page);
	await page.evaluate(() => window.Framey.open("#home"));
	await expect(page.locator(".fyh-row").first()).toBeVisible();
};

test.afterEach(close);

test("from a plugin that stopped to its log, and what is copied", async ({ page }) => {
	await open(page);
	await listen(page);
	await press(page, /^Pocket Timer/);
	await shot(page, "logs-card");
	await press(page, "Show the log");
	await expect(page.locator(".fyh-log .fyh-bad").first()).toHaveText("TypeError: made-up problem");
	await whole(page);
	await press(page, "Copy");
	await expect(page.locator(".fyh-says")).toContainText("Copied");
	const [copied] = await page.evaluate(() => window.copied);
	expect(copied).toMatch(/^Pocket Timer .*on Framey /);
	expect(copied).toContain("TypeError: made-up problem");
	await press(page, "Back");
	await expect(page.getByRole("button", { name: "Show the log" })).toBeVisible();
});

test("in the narrowest window nothing is pushed out at the side, in German too", async ({ page }) => {
	await open(page);
	await speakGerman(page);
	instead.log_read = async () => LOG;
	await page.setViewportSize({ width: 512, height: 539 });
	const go = name => page.getByRole("button", { name }).click();
	await go(/^Pocket Timer/);
	await go("Protokoll zeigen");
	for (let i = 0; i < 2; i++) {
		await go(/^Nächste Seite/);
		await expect(page.getByRole("button", { name: /^Vorige Seite/ })).toBeVisible();
		expect(await page.locator(".fyh-foot").evaluate(e => e.scrollWidth - e.clientWidth)).toBeLessThanOrEqual(0);
	}
	await shot(page, "logs-narrow-German");
});

test("from Settings to every log", async ({ page }) => {
	await open(page);
	await press(page, "Settings");
	await press(page, /^Help/);
	await press(page, "Logs");
	await expect(page.locator(".fyh-name").first()).toHaveText("Framey");
	await expect(page.locator(".fyh-name").nth(1)).toHaveText("Pocket Timer");
	await shot(page, "logs-list");
	await press(page, /^Night Clock/);
	await expect(page.locator(".fyh")).toContainText("Night Clock has written nothing yet");
	await press(page, "Back");
	await press(page, /^Framey/);
	await fits(page);
});

for (const [language, prepare, name, only, back] of [
	["English", async () => {}, "Show the log", "Mistakes only", "Next page"],
	["German", speakGerman, "Protokoll zeigen", "Nur Fehler", /^Nächste Seite/],
])
	test("a long log fits in both sizes of the window, " + language, async ({ page }) => {
		test.slow();
		await open(page);
		await prepare(page);
		instead.log_read = async () => LOG;
		for (const [width, height] of SIZES) {
			await page.setViewportSize({ width, height });
			await press(page, /^Pocket Timer/);
			await shot(page, ["logs-card", language, width].join("-"));
			await press(page, name);
			await whole(page);
			await shot(page, ["logs-first", language, width].join("-"));
			await press(page, back);
			await whole(page);
			await press(page, back);
			await whole(page);
			await shot(page, ["logs-last", language, width].join("-"));
			await press(page, only);
			await whole(page);
			await shot(page, ["logs-mistakes", language, width].join("-"));
			await press(page, language === "German" ? "Zurück" : "Back");
			await press(page, language === "German" ? "Zurück" : "Back");
		}
	});

/* The room inside the window. Around it are its own edge, 24, and that of Steam's page, 22. */
for (const [width, height] of [
	[536, 561],
	[488, 493],
])
	for (const [language, prepare, names] of [
		["English", async () => {}, ["Settings", /^Help/, "Logs", /^Pocket Timer/, "Copy", "Copy it yourself", "Back"]],
		[
			"German",
			speakGerman,
			["Optionen", /^Hilfe/, "Protokolle", /^Pocket Timer/, "Kopieren", "Selbst kopieren", "Zurück"],
		],
	])
		test(`three buttons under Help, and a failed Copy leaves the text, ${language}, ${width} x ${height}`, async ({
			page,
		}) => {
			const [settings, help, logs, plugin, copy, byHand, back] = names;
			const go = name => page.getByRole("button", { name, exact: typeof name === "string" }).click();
			/* Nothing is outside the window, no word is cut, and every button is large enough. */
			const tidy = async step => {
				await shot(page, ["logs-room", language, width, step].join("-"), page);
				const wrong = await page.locator(".fyh").evaluate(box => {
					const edge = box.getBoundingClientRect(),
						cut = e => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1;
					const buttons = [...box.querySelectorAll(".fyh-b")].filter(e => {
						const r = e.getBoundingClientRect();
						return (
							!e.hidden &&
							e.checkVisibility() &&
							(r.right > edge.right + 1 || r.bottom > edge.bottom + 1 || r.height < 63.5)
						);
					});
					const words = [...box.querySelectorAll(".fyh-foot,.fyh-act,.fyh-title,.fyh-text,.fyh-long,.fyh-about")];
					return [...buttons, ...words.filter(cut)].map(e => e.className + ": " + e.textContent.slice(0, 60));
				});
				expect(wrong).toEqual([]);
			};
			await open(page);
			await prepare(page);
			instead.log_read = async () => LOG;
			await page.setViewportSize({ width: width + 46, height: height + 46 });
			await page.evaluate(() =>
				Object.defineProperty(navigator, "clipboard", {
					configurable: true,
					value: { writeText: () => Promise.reject(new Error("made up")) },
				}),
			);
			await page
				.getByRole("tab", { name: settings })
				.or(page.getByRole("button", { name: settings }))
				.first()
				.click();
			await go(help);
			await expect(page.getByRole("button", { name: logs, exact: true })).toBeVisible();
			await tidy("1-help");
			await go(logs);
			await expect(page.locator(".fyh-title")).toHaveText(logs);
			await tidy("2-list");
			await go(plugin);
			await go(copy);
			const field = page.getByRole("textbox", { name: byHand });
			await expect(field).toBeFocused();
			const [chosen, all] = await field.evaluate(e => [e.value.slice(e.selectionStart, e.selectionEnd), e.value]);
			expect(chosen).toBe(all);
			expect(all).toContain("OSError: no lamp");
			await tidy("3-by-hand");
			await go(back);
			await expect(page.locator(".fyh-log")).toBeVisible();
		});
