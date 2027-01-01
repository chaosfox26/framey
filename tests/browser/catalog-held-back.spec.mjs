/* The plugins that were held back: what each card and its details say, in both languages and both sizes of the window. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { GERMAN, fitsIn, open, root, shot } from "./catalog-kit.mjs";

const known = readFileSync(resolve(root, "decky_runtime/frontend/known.js"), "utf8");
const starting = words => Object.keys(GERMAN.said).find(text => text.startsWith(words));
const HELD = {
	"web browser": starting("It shows websites in a window"),
	"quick user switcher": starting("To switch, it empties"),
	"decky lsfg-vk": starting("It adds pictures between"),
};
const SAYS = {
	"CSS Loader": ["Its themes stay in Steam's windows until Steam restarts, also after you turn it off"],
	VARTA: ["It tells its maker how you use it and when it fails. Framey brings its updates, not its own button"],
	"Decky-Framegen": ["For PC games. Nobody has seen it in a game on this headset"],
	LetMeReShade: ["For PC games. Nobody has seen it in one here, and you set the launch options yourself"],
	"Web Browser": [HELD["web browser"]],
	"Quick User Switcher": [HELD["quick user switcher"]],
	"Decky LSFG-VK": [HELD["decky lsfg-vk"]],
};
for (const german of [null, GERMAN])
	for (const [width, height] of [
		[536, 561],
		[488, 493],
	])
		for (const [name, words] of Object.entries(SAYS))
			test(`${name} says the truth and it fits, ${german ? "German" : "English"}, ${width}`, async ({ page }) => {
				const hash = known.match(new RegExp("^([0-9a-f]{12}) \\S+ " + name + "(?: \\||$)", "m"))[1].padEnd(64, "0");
				await page.addInitScript(held => Object.assign(window, { fixtureHeld: held, fixtureRooms: true }), HELD);
				const item = {
					name,
					description: "A made-up description.",
					versions: [{ name: "1", identity: "version-one", hash }],
				};
				const errors = await open(page, { width, height }, true, item, null, german);
				const box = page.locator("#catalog-fixture"),
					say = text => page.evaluate(text => window.fixtureSay(text), text),
					picture = what => shot(page, `held-${name.replace(/\W+/g, "-")}-${what}-${german ? "de" : "en"}-${width}`);
				await box.locator("[data-catalog-result]").first().click();
				for (const text of words) await expect(box).toContainText(await say(text));
				await picture("card");
				await fitsIn(page);
				const install = await say("Install"),
					offered = !Object.hasOwn(HELD, name.toLowerCase());
				await expect(box.getByLabel(install, { exact: true })).toHaveCount(offered ? 1 : 0);
				const cut = await box
					.locator(".fys-about>*")
					.evaluateAll(all =>
						all
							.filter(node => node.scrollHeight > node.clientHeight + 1 || node.scrollWidth > node.clientWidth + 1)
							.map(node => node.textContent),
					);
				expect(cut, "nothing is cut off").toEqual([]);
				await box.getByLabel(await say("All details"), { exact: true }).click();
				await picture("details");
				await fitsIn(page);
				expect(errors).toEqual([]);
			});
