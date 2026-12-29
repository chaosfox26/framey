import { test, expect } from "@playwright/test";
import { SIZES, fits, picture, start } from "./controls-kit.mjs";

/* A menu at what was pressed, in a real browser: place, size, and every way out. */
const menus = (box, api) => {
	const items = [
		{ id: "play", label: "Play" },
		{ id: "hide", label: "Hide", sub: "Only on this list" },
		{ id: "off", label: "Move to another list", sub: "There is only this one", disabled: true },
		{ id: "gone", label: "Remove", danger: true },
	];
	const menu = async more => window.told.push(await api.ui.menu({ title: "This game", items, ...more }));
	const many = Array.from({ length: 12 }, (_, i) =>
		i ? "Thing " + i : "A thing with a name that is far too long for one line",
	);
	box.append(
		api.ui.button({ label: "More", onclick: () => menu() }),
		api.ui.button({ label: "Many", css: "margin-top:10px", onclick: () => menu({ items: many }) }),
		api.ui.list({
			items: [
				{ id: 1, label: "Game one" },
				{ id: 2, label: "Game two" },
			],
			onselect: () => void menu(),
		}),
	);
	box.lastChild.style.marginTop = "10px";
};
for (const size of SIZES)
	test(`menu at ${size.join(" ")}`, async ({ page }) => {
		const { panel, content } = await start(page, size, menus);
		const small = size[0] === "compact",
			menu = page.getByRole("dialog", { name: "This game" }),
			item = name => menu.getByRole("menuitem", { name }),
			back = menu.getByRole("button", { name: "Back" });
		const at = async (button, name) => {
			await button.click();
			await expect(item("Play")).toBeFocused();
			await fits(menu);
			await picture(panel, `${name}-${size[1]}`);
			const card = await menu.boundingBox(),
				from = await button.boundingBox();
			if (!small) {
				expect(card.width).toBe(340);
				const under = Math.abs(card.y - from.y - from.height - 8) < 1,
					above = Math.abs(from.y - 8 - card.y - card.height) < 1;
				/* Over the button only when there is no room on either side. */
				const area = await panel.boundingBox(),
					room = Math.max(area.y + area.height - from.y - from.height, from.y - area.y) - 16;
				expect(under || above || room < card.height).toBe(true);
				if (!under && !above) expect(card.x - from.x).toBeGreaterThan(120); // Its name can be read.
			}
		};
		await at(content.getByRole("button", { name: "More" }), "menu");
		/* Arrow keys reach Back and every row that is on, and no other. */
		for (const next of small ? [] : ["Hide", "Remove"]) {
			await page.keyboard.press("ArrowDown");
			await expect(item(next)).toBeFocused();
		}
		await page.keyboard.press("Escape");
		await expect(menu).toHaveCount(0);
		await expect(content.getByRole("button", { name: "More" })).toBeFocused();
		await at(content.getByRole("option", { name: "Game one" }), "menu-row");
		await page.keyboard.press("ArrowUp");
		await expect(back).toBeFocused();
		await page.keyboard.press("Enter");
		await expect(menu).toHaveCount(0);
		await expect(content.getByRole("option", { name: "Game one" })).toBeFocused();
		/* A double press opens it and picks nothing; a later press beside a card leaves it. */
		await content.getByRole("button", { name: "More" }).dblclick();
		await expect(menu).toHaveCount(1);
		await page.waitForTimeout(550);
		if (small) await back.click();
		else {
			/* At the bottom of the window, on the side where the card is not. */
			const area = await panel.boundingBox(),
				card = await menu.boundingBox(),
				left = card.x - area.x > 40;
			await page.mouse.click(left ? area.x + 20 : area.x + area.width - 20, area.y + area.height - 20);
		}
		await expect(menu).toHaveCount(0);
		await content.getByRole("button", { name: "More" }).press("Enter");
		await expect(item("Play")).toBeFocused();
		await page.keyboard.press("Enter");
		await expect(menu).toHaveCount(0);
		/* Too many for a card: the whole page, with arrows. */
		await content.getByRole("button", { name: "Many" }).click();
		await fits(menu);
		await picture(panel, `menu-many-${size[1]}`);
		await page.waitForTimeout(550);
		for (const next = menu.getByRole("button", { name: "Next page" }); await next.isVisible();) {
			await next.click();
			await fits(menu);
		}
		await item("Thing 11").click();
		await expect.poll(() => page.evaluate(() => window.told)).toEqual([null, null, null, "play", "Thing 11"]);
		expect(page.problems).toEqual([]);
	});
