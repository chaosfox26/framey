/* A plugin's options page in the real window: whatever the plugin has, everything fits, with whole words. */
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, close, instead, open, rebuilt, shot, speakMadeUp } from "./home-room.mjs";

test.afterEach(close);

const speakGerman = async page => {
	const words = readFileSync(resolve(import.meta.dirname, "../../words/de.json"), "utf8");
	await backend.call("fixture_language", ["de", words]);
	await page.evaluate(() => window.Framey._k("test-token").call("language_set", { code: "de" }));
	await rebuilt;
	await page.evaluate(() => window.Framey.open("#home"));
	await expect(page.locator(".fyh-row").first()).toBeVisible();
};
const SPEECH = { English: async () => {}, German: speakGerman, "a language with longer words": speakMadeUp };
/* The two sizes of the page inside Framey's window. */
const SIZES = [
	[536, 561],
	[488, 493],
];
const LONG = "A name of forty letters, which is a lot!";
const HOME = { home: { lamp: { label: "your lamp" } } };
/* What the plugin has, and how many buttons stand under the three rows. */
const KINDS = {
	nothing: [{}, 4],
	devices: [HOME, 5],
	messages: [{ messages: true }, 5],
	both: [{ ...HOME, messages: true }, 6],
	kept: [{ held: true }, 4],
	folders: [{ picked: true }, 5],
	"devices and folders": [{ ...HOME, picked: true }, 5],
	all: [
		{
			...HOME,
			messages: true,
			held: true,
			name: LONG,
			own_name: LONG,
			maker_name: "Pocket Timer",
			maker: "example-maker",
		},
		6,
	],
};
const looksWrong = page =>
	page.evaluate(() => {
		const box = document.querySelector(".fyh"),
			frame = box.getBoundingClientRect(),
			spot = e => e.getBoundingClientRect(),
			found = [];
		if (box.scrollHeight > box.clientHeight + 1) found.push("content is taller than the window");
		const all = [...box.querySelectorAll(".fyh-b,.fyh-line-dev")].filter(e => !e.hidden && e.checkVisibility());
		all.forEach((e, i) => {
			const r = spot(e),
				name = e.getAttribute("aria-label") || e.className;
			if (e.matches(".fyh-b") && Math.min(r.width, r.height) < 63.5) found.push("small: " + name);
			if (r.left < frame.left - 1 || r.right > frame.right + 1 || r.bottom > frame.bottom + 1)
				found.push("outside: " + name);
			all.slice(i + 1).forEach(o => {
				const s = spot(o);
				if (e.contains(o) || o.contains(e)) return;
				if (r.left < s.right - 1 && s.left < r.right - 1 && r.top < s.bottom - 1 && s.top < r.bottom - 1)
					found.push("overlap: " + name + " / " + (o.getAttribute("aria-label") || o.className));
			});
		});
		box.querySelectorAll(".fyh-row :is(.fyh-name,.fyh-sub)").forEach(e => {
			if (e.scrollWidth > e.clientWidth + 1) found.push("cut: " + e.textContent);
		});
		/* A word may go to the next line, but no word may break. */
		box.querySelectorAll(".fyh-half>div:not(.fyh-track)").forEach(e => {
			for (const { index, 0: word } of e.textContent.matchAll(/\S+/g)) {
				const range = document.createRange();
				range.setStart(e.firstChild, index);
				range.setEnd(e.firstChild, index + word.length);
				if (new Set([...range.getClientRects()].map(r => Math.round(r.top))).size > 1) found.push("broken: " + word);
			}
			if (spot(e).height > spot(e.parentElement).height) found.push("too tall: " + e.textContent);
			if (e.scrollWidth > e.clientWidth + 1) found.push("too wide: " + e.textContent);
		});
		const buttons = [...box.querySelectorAll(".fyh-half")].map(spot),
			last = buttons.at(-1);
		if (!last) return found;
		if (
			buttons.some(r => r.right > last.right + 1 || r.bottom > last.bottom + 1) ||
			last.left < frame.left + frame.width / 2 - 1
		)
			found.push("Remove is not at the bottom right");
		return found;
	});

for (const [language, speak] of Object.entries(SPEECH))
	for (const [width, height] of SIZES)
		test(`in ${language} at ${width} x ${height}, everything for a plugin fits with whole words`, async ({ page }) => {
			test.slow();
			await open(page);
			await speak(page);
			await page.setViewportSize({ width: width + 46, height: height + 46 });
			const wrong = {},
				tabs = page.locator(".fyh-tab");
			for (const [kind, [more, count]] of Object.entries(KINDS)) {
				instead.list = async () => (await backend.call("list")).map(x => (x.id === "timer" ? { ...x, ...more } : x));
				/* Another tab and back, so that the list is asked for again. */
				await tabs.nth(1).click();
				await tabs.nth(0).click();
				await page
					.locator(".fyh-row .fyh-open")
					.filter({ hasText: more.name || "Pocket Timer" })
					.click();
				await page.locator(".fyh-top .fyh-b:not(.fyh-way)").click();
				await expect(page.locator(".fyh-half")).toHaveCount(count);
				await expect(page.locator(".fyh-options>.fyh-row")).toHaveCount(3);
				await expect(page.locator(".fyh-go,.fyh-stop,.fyh-foot")).toHaveCount(0);
				expect(await page.locator(".fyh").evaluate(e => [e.clientWidth, e.clientHeight])).toEqual([width, height]);
				await shot(page, ["options", language.split(" ").at(-1), width, kind].join("-"));
				const found = await looksWrong(page);
				if (found.length) wrong[kind] = found;
				await page.locator(".fyh-back").click();
				await page.locator(".fyh-back").click();
			}
			expect(wrong).toEqual({});
		});

/* A plugin that stopped offers several ways out on its card, and the line has room for three. */
const FAIL = { fail: { what: "render", msg: "TypeError: made up" } };
const OWN_CODE = { scripts: { state: "yes", text: "Its own code runs in Steam's windows." } };
const STOPPED = {
	only: FAIL,
	devices: { ...FAIL, ...HOME },
	code: { ...FAIL, ...OWN_CODE },
	both: { ...FAIL, ...HOME, ...OWN_CODE },
};
for (const [language, speak] of Object.entries(SPEECH))
	for (const [width, height] of SIZES)
		test(`in ${language} at ${width} x ${height}, the card of a plugin that stopped fits`, async ({ page }) => {
			await open(page);
			await speak(page);
			await page.setViewportSize({ width: width + 46, height: height + 46 });
			const wrong = {},
				tabs = page.locator(".fyh-tab");
			for (const [kind, more] of Object.entries(STOPPED)) {
				instead.list = async () => (await backend.call("list")).map(x => (x.id === "timer" ? { ...x, ...more } : x));
				await tabs.nth(1).click();
				await tabs.nth(0).click();
				await page.locator(".fyh-row .fyh-open").filter({ hasText: "Pocket Timer" }).click();
				await expect(page.locator(".fyh-foot .fyh-go")).toBeVisible();
				await shot(page, ["stopped", language.split(" ").at(-1), width, kind].join("-"));
				const found = await looksWrong(page);
				if (found.length) wrong[kind] = found;
				await page.locator(".fyh-back").click();
			}
			expect(wrong).toEqual({});
		});
