import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { SIZES, fits, picture, start } from "./controls-kit.mjs";

/* The card "Every control" in a real browser: each kind and its lines fit on the page, and the lines can be copied. */
const SOURCE = readFileSync(resolve(import.meta.dirname, "../../starters/controls.js"), "utf8");
const card = `(box, api) => {
	const Framey = { el: window.Framey.el, register: made => (window.made = made, api) };
	new Function("Framey", ${JSON.stringify(SOURCE)})(Framey);
	window.made.render(box);
}`;

for (const size of [...SIZES.slice(0, 2), ["window", 488, 493]]) {
	const at = size.slice(1).join("x");
	test(`every control beside its lines at ${at}`, async ({ page }) => {
		test.slow(); // It goes through all of them.
		const { content } = await start(page, size, card);
		await page.evaluate(() => {
			window.taken = [];
			Object.defineProperty(navigator, "clipboard", { value: { writeText: async x => void window.taken.push(x) } });
		});
		await content.getByRole("button", { name: "Show me every control" }).click();
		const all = page.getByRole("dialog", { name: "Every control" }),
			choice = all.getByRole("button", { name: /^Control, / }),
			press = name => all.getByRole("button", { name, exact: true }).click();
		await expect(choice).toHaveAccessibleName("Control, A button");
		const seen = [];
		let place = null;
		for (;;) {
			const name = (await choice.getAttribute("aria-label")).slice(9);
			if (seen.includes(name)) break;
			seen.push(name);
			await expect(all.locator(".fy-w[aria-busy=true]")).toHaveCount(0);
			await fits(all, true);
			/* The buttons stay where they are, so that one can press Next again and again. */
			const next = await all.getByRole("button", { name: "Next", exact: true }).boundingBox();
			place ??= next;
			expect(next.x, name).toBe(place.x);
			expect(Math.abs(next.y - place.y), name).toBeLessThan(12); // With wider letters a long name takes two lines.
			await expect(all.getByRole("region", { name: "The lines that make it" })).toBeInViewport();
			await picture(all, `all-${at}-${String(seen.length).padStart(2, "0")}`);
			await press("Next");
			await expect(choice).not.toHaveAccessibleName("Control, " + name);
		}
		expect(seen.length).toBeGreaterThan(25);
		await press("Copy");
		await expect(all.getByText("Copied")).toBeVisible();
		expect((await page.evaluate(() => window.taken))[0]).toContain("api.ui.button({");
		expect(page.problems).toEqual([]);
	});
}
