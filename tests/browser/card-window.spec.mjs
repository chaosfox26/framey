/* The card about an error of Steam's over Framey's own window: the page behind the window is larger than what a person
   sees of Framey, and the card belongs inside what they see. The window is the real one. */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { test, expect } from "@playwright/test";
import { build, close, open, rebuilt } from "./home-room.mjs";

const read = name => readFileSync(resolve(import.meta.dirname, "../..", name), "utf8");
const source = read("fy-rescue.js").trim().replace(/;$/, "");
const said = JSON.parse(read("words/de.json")).said;
const german = Object.fromEntries(
	[...source.matchAll(/\bT\(\s*"([^"]+)"/g)].map(([, text]) => [text, said[text]]).filter(([, text]) => text),
);
const LONG = "Wide Words About Weather And World Maps!";
const fill = (text, gaps) => text.replace(/\{(\w+)\}/g, (gap, key) => gaps[key] ?? gap);
const ERROR = "Steam ran into an error";
const WHY =
	"The update did not start, so the version and settings you had are back. Other files it changed were not put back. Reason: OSError: a made-up reason of the usual length.";
/* One line of buttons, two, the most there can be with the longest name, and the longest text. */
const CARDS = {
	found: {
		title: "Steam's error is gone",
		text: "{name} was the cause and is off now.",
		name: "Made up, guilty",
		steam: { done: "off", over: true },
	},
	which: {
		title: ERROR,
		text: "A plugin may be the cause. Framey cannot tell which one: {list}.",
		name: "",
		list: "Made up, guilty, Made up, innocent",
		steam: { search: true, done: "", over: false },
	},
	most: {
		title: ERROR,
		text: "A plugin may be the cause. Framey cannot tell which one. Only {name} has changed lately.",
		name: LONG,
		steam: { update: "10.12.3-beta.4", done: "", over: false },
	},
	longest: {
		status: "Nothing was started. If you did press the button, press it once more.",
		title: ERROR,
		text: "{name} stays off, because it could not be updated: {why}",
		name: LONG,
		steam: { update: "10.12.3-beta.4", done: "off", over: false },
	},
};
const draw = (page, name, lang = "en") => {
	const { title, text, list, status, steam, name: plugin } = CARDS[name];
	const speak = english => fill(lang === "de" ? said[english] : english, { name: plugin, list, why: WHY });
	const options = {
		problem: speak(text),
		token: "made-up-key",
		mark: name,
		trusted: "require",
		plain: true,
		doubt: true,
		steam: { name: plugin, ...steam, title: speak(title) },
		...(lang === "de" && { words: german }),
	};
	const scripts = [options, ...(status ? [{ status: speak(status) }] : [])].map(
		it => source + "(" + JSON.stringify(it) + ")",
	);
	return page.evaluate(scripts.join(";"));
};
/* What stands out over which edge, and how far the card is from the lower one. */
const edges = (page, apart = 4) =>
	page.evaluate(apart => {
		const card = document.getElementById("framey-rescue").getBoundingClientRect(),
			seen = document.querySelector(".fy-panel").getBoundingClientRect();
		const over = {
			left: seen.left - card.left,
			right: card.right - seen.right,
			top: seen.top - card.top,
			bottom: card.bottom - seen.bottom,
		};
		return Object.entries(over)
			.filter(([, by]) => by > -apart)
			.map(([edge, by]) => `${edge} by ${Math.round(by)}`);
	}, apart);
const whole = page =>
	page.evaluate(() => {
		const card = document.getElementById("framey-rescue"),
			frame = card.getBoundingClientRect(),
			found = card.scrollHeight > card.clientHeight + 1 ? ["its text is cut off"] : [];
		for (const button of card.querySelectorAll("button")) {
			const r = button.getBoundingClientRect();
			if (!button.checkVisibility()) continue;
			if (r.height < 48 || button.scrollWidth > button.clientWidth) found.push("small or cut: " + button.textContent);
			if (r.right > frame.right - 12 || r.bottom > frame.bottom - 12) found.push("outside: " + button.textContent);
		}
		return found;
	});
/* As far from the lower edge as the card has always been in a page without Framey's window. */
const asBefore = page =>
	expect
		.poll(() =>
			page.evaluate(() =>
				Math.abs(innerHeight * 0.92 - document.getElementById("framey-rescue").getBoundingClientRect().bottom),
			),
		)
		.toBeLessThan(1);
const shot = (page, name) =>
	process.env.FRAMEY_SHOTS && page.screenshot({ path: resolve(process.env.FRAMEY_SHOTS, name + ".png") });

test.afterEach(close);

for (const [width, height] of [
	[536, 561],
	[488, 493],
	[582, 460],
	[800, 720],
])
	for (const lang of ["en", "de"])
		test(`every card stands inside Framey's window at ${width} x ${height} in "${lang}"`, async ({ page }) => {
			await open(page);
			if (lang === "de") {
				await page.evaluate(() => window.Framey._k("test-token").call("language_set", { code: "de" }));
				await rebuilt;
				await page.evaluate(() => window.Framey.open("#home"));
				await expect(page.locator(".fyh-row").first()).toBeVisible();
			}
			await page.setViewportSize({ width, height });
			for (const name of Object.keys(CARDS)) {
				await draw(page, name, lang);
				await shot(page, `card-${width}-${lang}-${name}`);
				await expect.soft.poll(() => edges(page, CARDS[name].status ? 0 : 4), name).toEqual([]);
				expect.soft(await whole(page), name).toEqual([]);
			}
		});

test("the card follows the window: it opens, closes, gets another size and comes anew", async ({ page }) => {
	await open(page);
	await page.evaluate(() => window.Framey.toggle());
	await expect(page.locator(".fy-panel")).toBeHidden();
	await draw(page, "which");
	await asBefore(page);
	await page.evaluate(() => window.Framey.open("#home"));
	await expect.poll(() => edges(page)).toEqual([]);
	await page.setViewportSize({ width: 700, height: 500 });
	await expect.poll(() => edges(page)).toEqual([]);
	await page.setViewportSize({ width: 800, height: 720 });
	/* As after a plugin was turned on or off: the whole window goes and a new one comes. The card stays. */
	const card = await page.locator("#framey-rescue").elementHandle();
	await page.evaluate(() => document.querySelectorAll("[data-fy],.fy-panel").forEach(e => e.remove()));
	await asBefore(page);
	await build(page);
	await page.evaluate(() => window.Framey.open("#home"));
	await expect.poll(() => edges(page)).toEqual([]);
	expect(await card.evaluate(e => e.isConnected)).toBe(true);
});

test("in the small menu there is no room, so the card stands as it does without a window", async ({ page }) => {
	await open(page);
	await draw(page, "which");
	await expect.poll(() => edges(page)).toEqual([]);
	await page.evaluate(() => (document.querySelector(".fy-panel").style.height = "72px"));
	await asBefore(page);
});

test("without the parts of the browser that tell of a new size the card is there all the same", async ({ page }) => {
	await open(page);
	await page.evaluate(() => {
		delete window.ResizeObserver;
		delete window.MutationObserver;
	});
	await draw(page, "which");
	expect(await edges(page)).toEqual([]);
	expect(await whole(page)).toEqual([]);
});

test("a card that is gone listens to nothing any more", async ({ page }) => {
	await open(page);
	await page.evaluate(() => {
		window.watching = 0;
		for (const name of ["ResizeObserver", "MutationObserver"]) {
			const { observe, disconnect } = window[name].prototype;
			window[name].prototype.observe = function (...all) {
				if (!this.counted) window.watching++;
				this.counted = true;
				return observe.apply(this, all);
			};
			window[name].prototype.disconnect = function () {
				if (this.counted) window.watching--;
				this.counted = false;
				return disconnect.call(this);
			};
		}
	});
	await draw(page, "which");
	await draw(page, "found");
	expect(await page.evaluate(() => window.watching)).toBeGreaterThan(0);
	await page.evaluate(source + '({"close":1})');
	await expect.poll(() => page.evaluate(() => window.watching)).toBe(0);
});

test("a damaged window that stands outside of what one sees does not take the card along", async ({ page }) => {
	await open(page);
	for (const place of ["left:-2000px", "left:5000px", "top:-3000px;bottom:auto"]) {
		await page.evaluate(place => (document.querySelector(".fy-panel").style.cssText += ";" + place), place);
		await page.evaluate(source + '({"close":1})');
		await draw(page, "which");
		await asBefore(page);
		expect(
			await page.evaluate(() => {
				const card = document.getElementById("framey-rescue").getBoundingClientRect();
				return card.left >= 0 && card.top >= 0 && card.right <= innerWidth && card.bottom <= innerHeight;
			}),
			place,
		).toBe(true);
		await page.evaluate(() => Object.assign(document.querySelector(".fy-panel").style, { left: "11px", top: "11px" }));
	}
});
