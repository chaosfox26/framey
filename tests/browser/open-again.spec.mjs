/* The one line that the window says when it came back by itself: it fits, also in German, and goes away without a press. */
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, calls, open, shot } from "./home-room.mjs";

const root = resolve(import.meta.dirname, "../..");
const german = JSON.parse(readFileSync(resolve(root, "words/de.json"), "utf8")).said;
/* From the service's own file, so that new words are measured too. */
const service = readFileSync(resolve(root, "fy_reopen.py"), "utf8"),
	said = name =>
		[...service.match(new RegExp("\\n" + name + " = \\{([^}]*)\\}"))[1].matchAll(/: "([^"]+)"/g)].map(m => m[1]),
	longest = "The weather for tomorrow"; // 24 letters, NAME_MAX there.
const lines = [...said("BACK"), ...said("JUST")].flatMap(words =>
	[words, german[words.replace("%s", "{name}")]].map(each => each.replace(/%s|\{name\}/, longest)),
);

test.afterEach(async () => {
	await backend.stop();
	expect(calls.filter(x => String(x).startsWith("PAGE ERROR"))).toEqual([]);
});

for (const [width, height] of [
	[536, 561],
	[488, 493],
])
	test("the line about coming back fits at " + width + " x " + height, async ({ page }) => {
		await open(page);
		await page.setViewportSize({ width, height });
		expect(lines.length).toBe(10);
		for (const [i, words] of lines.entries()) {
			await page.evaluate(said => window.Framey.toast(said, 60000), words);
			const line = page.getByText(words, { exact: true });
			const box = await line.boundingBox();
			expect(box.x).toBeGreaterThanOrEqual(0);
			expect(box.y).toBeGreaterThanOrEqual(0);
			expect(box.x + box.width).toBeLessThanOrEqual(width);
			expect(box.y + box.height).toBeLessThanOrEqual(height);
			await shot(page, "line-" + width + "-" + i);
			await line.evaluate(e => e.remove());
		}
		await page.evaluate(() => window.Framey.toast("soon gone", 100));
		await expect(page.getByText("soon gone")).toHaveCount(0);
	});
