import { test, expect } from "@playwright/test";
import { SIZES, fits, picture, start } from "./controls-kit.mjs";

/* A page with a side list, in a real browser: both columns or one line, size, and the way in and out of the content. */
const sections = (box, api) => {
	const inside = name => part =>
		part.append(
			api.ui.toggle({ label: "Use " + name }),
			api.ui.button({ label: "Test " + name, css: "margin-top:10px", onclick: () => window.told.push("test") }),
		);
	const names = [
		"Sound",
		"Picture and colours",
		"Buttons",
		"Saved games",
		"Notifications",
		"Downloads",
		"Friends",
		"About",
	];
	box.append(
		api.ui.sections({
			label: "Settings",
			items: names
				.slice(0, window.many ? 8 : 4)
				.map((label, id) => ({ id, label, disabled: id === 2, render: inside(label) })),
			onchange: id => window.told.push(id),
		}),
	);
};
for (const size of SIZES)
	for (const many of [false, true])
		test(`${many ? "many" : "a few"} sections at ${size.join(" ")}`, async ({ page }) => {
			const { panel, content } = await start(page, size, many ? `(window.many = true, ${sections})` : sections);
			const small = size[0] === "compact",
				name = text => page.getByRole(small ? "option" : "tab", { name: text }),
				line = content.getByRole("button", { name: /^Settings, / }),
				list = page.getByRole("dialog", { name: "Settings" });
			const shot = `sections${many ? "-many" : ""}`;
			await expect(content.getByRole("button", { name: "Test Sound" })).toBeVisible();
			await fits(content, small);
			await picture(panel, `${shot}-${size[1]}`);
			if (small) {
				await line.click();
				await fits(list);
				await picture(panel, `${shot}-open-${size[1]}`);
				await page.waitForTimeout(550);
				await list.getByRole("button", { name: "Next page" }).click();
				await fits(list);
				await list.getByRole("button", { name: "Previous page" }).click();
				await name("Picture and colours").click();
				await expect(list).toHaveCount(0);
				await expect(line).toBeFocused();
				await expect(line).toHaveAccessibleName("Settings, Picture and colours");
			} else {
				await name("Sound").focus();
				await page.keyboard.press("ArrowDown");
				await expect(name("Picture and colours")).toBeFocused();
				await page.keyboard.press("Enter");
				await page.keyboard.press("ArrowRight");
				await expect(content.getByRole("switch")).toBeFocused();
				await page.keyboard.press("ArrowLeft");
				await expect(name("Picture and colours")).toBeFocused();
				if (many) {
					await page.keyboard.press("ArrowDown");
					await page.keyboard.press("ArrowDown");
					await page.keyboard.press("ArrowDown");
					const next = content.getByRole("button", { name: "Next page" });
					await expect(next).toBeFocused();
					await page.keyboard.press("Enter");
					await expect(name("About")).toBeVisible();
					await fits(content);
					await picture(panel, `${shot}-2-${size[1]}`);
				}
			}
			await expect(content.getByRole("button", { name: "Test Picture and colours" })).toBeVisible();
			expect(await page.evaluate(() => window.told)).toEqual([1]);
			/* Everything stands inside the window; nothing has to be scrolled to be reached. */
			if (!small) expect(await content.evaluate(e => e.scrollHeight - e.clientHeight)).toBeLessThan(2);
			expect(page.problems).toEqual([]);
		});
