/* "Play sleep" for one's own plugin: the real service plays it, and the plugin on the screen shows it. */
import { readFileSync } from "node:fs";
import { test, expect } from "@playwright/test";
import { backend, close, open, press, rebuilt, shot } from "./home-room.mjs";

test.afterEach(close);

const german = JSON.parse(readFileSync(new URL("../../words/de.json", import.meta.url), "utf8")).words;
const english = readFileSync(new URL("../../fy-words-home.js", import.meta.url), "utf8");
const said = (lang, key) => (lang === "de" ? german[key] : JSON.parse(english.match(`"${key}":\\s*("[^"]*")`)[1]));
const live = page => page.locator(".fyh-live");

for (const [width, height, lang] of [
	[536, 561, "en"],
	[488, 493, "en"],
	[536, 561, "de"],
	[488, 493, "de"],
])
	test(`a plugin says good night and good morning at ${width} x ${height} in "${lang}"`, async ({ page }) => {
		await open(page);
		const made = await backend.call("own_make", { card: "awake", name: "Lamp" });
		expect(made.error).toBeUndefined();
		if (lang === "de") {
			await page.evaluate(() => window.Framey._k("test-token").call("language_set", { code: "de" }));
			await rebuilt;
			await page.evaluate(() => window.Framey.open("#home"));
			await expect(page.locator(".fyh-row").first()).toBeVisible();
		}
		const button = key => page.getByRole("button", { name: said(lang, key), exact: true });
		await page.locator(".fyh-line-dev").click();
		await page.getByRole("button", { name: /^Lamp/ }).click();
		await page.setViewportSize({ width: width + 46, height: height + 46 });
		await button("ho.change_it").click();
		const play = button("ho.play_sleep");
		await expect(play).toBeVisible();
		await page.mouse.move(2, 2);
		await shot(page, `sleep-change-${width}-${lang}`);
		/* All of it can be seen and pressed: nothing lies below the edge. */
		const box = await page.locator(".fyh").evaluate(e => [e.scrollHeight, e.clientHeight]);
		expect(box[0]).toBeLessThanOrEqual(box[1] + 1);
		await play.click();
		await expect(live(page)).toContainText("Good night");
		/* Framey asked the made-up system once to wait with sleep, for this plugin. */
		expect(await backend.call("fixture_locks")).toBe(1);
		await expect(live(page)).toContainText("Good morning after 1 h");
		await expect(page.getByText(said(lang, "ho.it_slept_and_woke_up"))).toBeVisible();
		await shot(page, `sleep-played-${width}-${lang}`);
	});

test("a mistake before sleep is said in the plugin's own words", async ({ page }) => {
	await open(page);
	await backend.call("own_make", { card: "awake", name: "Lamp" });
	await backend.call("fixture_write", [
		"lamp/main.js",
		"const api = Framey.register({ render: box => box.append('Here') });\napi.headset.onSleep(() => lamp.off());\n",
	]);
	await page.locator(".fyh-line-dev").click();
	await press(page, /^Lamp/);
	await press(page, "Change it");
	await press(page, "Play sleep");
	await expect(page.getByText("Before sleep: lamp is not defined")).toBeVisible();
	await expect(live(page)).toContainText("Here");
});
