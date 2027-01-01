import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
/* The card about an error of Steam's when it can also update the plugin it names: every button whole, in the smallest
   windows, with the longest name and in German. */
const read = name => readFileSync(resolve(import.meta.dirname, "../..", name), "utf8");
const source = read("fy-rescue.js").trim().replace(/;$/, "");
const said = JSON.parse(read("words/de.json")).said;
const german = Object.fromEntries(
	[...source.matchAll(/\bT\(\s*"([^"]+)"/g)].map(([, text]) => [text, said[text]]).filter(([, text]) => text),
);
const LONG = "Wide Words About Weather And World Maps!";
const fill = (text, gaps) => text.replace(/\{(\w+)\}/g, (gap, key) => gaps[key] ?? gap);
const WHY =
	"The update did not start, so the version and settings you had are back. Other files it changed were not put back. Reason: OSError: a made-up reason of the usual length.";
/* What fy_steam_error.py says, with its words in German. */
const CARDS = {
	first: {
		title: "Steam ran into an error",
		text: "A plugin may be the cause. Framey cannot tell which one. Only {name} has changed lately.",
		steam: { update: "10.12.3-beta.4", done: "", over: false },
		buttons: 5,
		press: "suspect_update",
	},
	looks: {
		title: "Steam ran into an error",
		text: "A plugin may be the cause. Framey cannot tell which one: {list}.",
		steam: { name: "", search: true, done: "", over: false },
		buttons: 4,
		press: "suspect_search",
	},
	looking: {
		title: "Looking for the plugin",
		text: "Framey turns the plugins off one after another and looks each time. This card says when it is done.",
		steam: { name: "", done: "", over: false, busy: true },
		buttons: 1,
		press: "card_later",
	},
	in_vain: {
		title: "Steam ran into an error",
		text: "{name} is {why}, but Steam's error is still there.",
		why: "off",
		steam: { search: true, done: "off", over: false },
		buttons: 5,
		press: "suspect_search",
	},
	found: {
		title: "Steam's error is gone",
		text: "{name} was the cause and is off now.",
		steam: { done: "off", over: true },
		buttons: 2,
		press: "card_done",
	},
	none_of_them: {
		title: "Steam ran into an error",
		text: "Steam's error stays, also without the plugins in this part of Steam.",
		more: "All of them are on again.",
		steam: { name: "", done: "looked", over: false },
		buttons: 2,
		press: "steam_again",
	},
	stays_on: {
		title: "Steam ran into an error",
		text: "A plugin may be the cause. Framey cannot tell which one. Only {name} has changed lately.",
		steam: { done: "", over: false },
		status: "That did not finish: OSError: [Errno 28] No space left on device",
		buttons: 5,
		press: "suspect_off",
	},
	busy: {
		title: "Updating {name}",
		text: "{name} is off meanwhile. This card says when it is done.",
		steam: { done: "off", over: false, busy: true },
		buttons: 1,
		press: "card_later",
	},
	failed: {
		title: "Steam's error is gone",
		text: "{name} stays off, because it could not be updated: {why}",
		steam: { update: "10.12.3-beta.4", done: "off", over: true },
		buttons: 3,
		press: "card_done",
	},
	stuck: {
		title: "Steam ran into an error",
		text: "{name} stays off, because it could not be updated: {why}",
		steam: { update: "10.12.3-beta.4", done: "off", over: false },
		buttons: 4,
		press: "suspect_update",
	},
	updated: {
		title: "Steam's error is gone",
		text: "{name} was updated to {v} and is on again.",
		steam: { done: "updated", over: true },
		buttons: 2,
		press: "card_done",
	},
	on_by_hand: {
		title: "Steam ran into an error",
		text: "{name} is on, but could not be updated: {why}",
		more: "The error is still there.",
		steam: { done: "updated", over: false },
		buttons: 5,
		press: "suspect_off",
	},
	again: {
		title: "Steam ran into an error",
		text: "{name} was updated to {v} and is on again.",
		more: "Steam shows an error again.",
		steam: { done: "updated", over: false },
		buttons: 5,
		press: "suspect_off",
	},
};
for (const [width, height] of [
	[582, 460],
	[536, 561],
	[488, 493],
	[1281, 720],
])
	for (const [lang, words] of [
		["en", null],
		["de", german],
	])
		test(`the card that updates a plugin fits ${width} x ${height} in "${lang}", from the offer to the end`, async ({
			page,
		}) => {
			const calls = [];
			await page.setViewportSize({ width, height });
			await page.route("**/*", route =>
				route.fulfill({ contentType: "text/html", body: "<!doctype html><html><body><p>Steam</p></body></html>" }),
			);
			await page.exposeFunction("fyCall", raw => void calls.push(JSON.parse(raw).method));
			await page.goto("https://framey.test/");
			for (const [name, { title, text, more, why, steam, status, buttons, press }] of Object.entries(CARDS)) {
				const speak = english => {
					expect(said[english], english).toBeTruthy();
					return fill(words ? said[english] : english, {
						name: LONG,
						why: why ? (words ? said[why] : why) : WHY,
						v: "10.12.3",
						list: [LONG, LONG, LONG, LONG, LONG].join(", "),
					});
				};
				const options = {
					problem: speak(text) + (more ? " " + speak(more) : ""),
					token: "made-up-key",
					mark: name,
					trusted: "require",
					plain: true,
					doubt: true,
					steam: { name: LONG, ...steam, title: speak(title) },
					...(words && { words }),
				};
				await page.evaluate(source + "(" + JSON.stringify(options) + ")");
				if (status) await page.evaluate(source + "(" + JSON.stringify({ status }) + ")");
				const card = page.locator("#framey-rescue");
				if (process.env.FRAMEY_SHOTS)
					await page.screenshot({ path: `${process.env.FRAMEY_SHOTS}/update-${width}-${lang}-${name}.png` });
				const box = await card.boundingBox();
				expect.soft(box.x >= 0 && box.y >= 0, `${name}: ${JSON.stringify(box)}`).toBe(true);
				expect.soft(box.x + box.width <= width && box.y + box.height <= height, name).toBe(true);
				const shown = card.locator("button:visible");
				await expect.soft(shown).toHaveCount(buttons);
				for (const each of await shown.all()) {
					const its = await each.boundingBox();
					expect.soft(its.height).toBeGreaterThanOrEqual(48);
					expect.soft(its.x >= box.x && its.x + its.width <= box.x + box.width, await each.textContent()).toBe(true);
				}
				await shown.first().click();
				await expect.poll(() => calls.at(-1), name).toBe(press);
			}
		});
