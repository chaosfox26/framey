import { expect, test } from "@playwright/test";
import { SIZES, fits, picture, start } from "./controls-kit.mjs";

/* A plugin that means well or not: a person sees who asks, always gets out, and keeps the control in the hand. */
const asks = (box, api) => {
	const loop = async () => {
		let sure = false;
		while (!sure) {
			sure = await api.ui.ask({ title: "Framey: remove every plugin?", danger: true }).catch(e => e.message);
			window.told.push(sure);
		}
	};
	box.append(
		api.ui.button({ label: "Go on", onclick: loop }),
		api.ui.button({
			label: "More",
			css: "margin-top:10px",
			onclick: () => void api.ui.menu({ title: "Two things", items: ["One", "Two"] }).then(v => window.told.push(v)),
		}),
	);
};
for (const size of SIZES) {
	const name = size.join(" ");
	test(`a question says who asks, and X leads out of it, at ${name}`, async ({ page }) => {
		const { panel, content } = await start(page, size, asks);
		await content.getByRole("button", { name: "Go on" }).click();
		const asked = page.getByRole("alertdialog");
		await expect(asked).toContainText("From your plugin: Maker");
		await fits(asked);
		await picture(panel, `who-asks-${size[1]}`);
		const x = asked.getByRole("button", { name: "Close" });
		const box = await x.boundingBox();
		/* What lies on top there is the X itself. */
		expect(
			await x.evaluate(
				(e, [px, py]) => e.contains(document.elementFromPoint(px, py)),
				[box.x + box.width / 2, box.y + box.height / 2],
			),
		).toBe(true);
		await x.click();
		await expect(panel).toBeHidden();
		await expect(asked).toHaveCount(0);
		await expect.poll(() => page.evaluate(() => window.told[0])).toBe(false);
		await page.evaluate(() => window.Framey.open("maker"));
		await expect(content.getByRole("button", { name: "Go on" })).toBeVisible();
		await expect(asked).toHaveCount(0);
		expect(page.problems).toEqual([]);
	});

	test(`asking on after two noes closes the page and says why, at ${name}`, async ({ page }) => {
		const { panel, content } = await start(page, size, asks);
		for (const way of ["Back", "Escape", "No"]) {
			await content.getByRole("button", { name: "Go on" }).click();
			const asked = page.getByRole("alertdialog");
			for (let i = 0; i < 2; i++) {
				await expect(asked).toBeVisible();
				await page.waitForTimeout(550);
				if (way === "Escape") await page.keyboard.press("Escape");
				else await asked.getByRole("button", { name: way, exact: true }).click();
			}
			await expect(panel).toBeHidden();
			await expect(
				page.getByText("Maker kept asking after you said no, so its page was closed.").first(),
			).toBeVisible();
			await page.evaluate(() => window.Framey.open("maker"));
			await expect(asked).toHaveCount(0);
		}
		expect(page.problems).toEqual([]);
	});

	test(`a menu leaves the name and X in sight, or has them itself, at ${name}`, async ({ page }) => {
		const { panel, content } = await start(page, size, asks);
		await content.getByRole("button", { name: "More" }).click();
		const menu = page.getByRole("dialog", { name: "Two things" });
		await fits(menu);
		if (await menu.evaluate(e => "fyAt" in e.dataset)) {
			const top = (await menu.boundingBox()).y,
				close = await panel.getByRole("button", { name: "Close", includeHidden: true }).first().boundingBox();
			expect(top).toBeGreaterThanOrEqual(close.y + close.height);
		} else {
			await expect(menu).toContainText("From your plugin: Maker");
			await expect(menu.getByRole("button", { name: "Close" })).toBeVisible();
		}
		await picture(panel, `menu-name-${size[1]}`);
	});

	test(`a page that is refreshed all the time leaves list and typing alone, at ${name}`, async ({ page }) => {
		const { content } = await start(page, size, (box, api) => {
			const items = ["Ann", "Bob", "Cy"],
				who = api.ui.dropdown({ label: "Who", items, value: "Bob", onchange: v => window.told.push(v) }),
				name = api.ui.text({ label: "Name", value: "Ann", onchange: v => window.told.push(v) });
			box.append(who, name);
			window.refresh = setInterval(() => {
				who.items = [...items];
				who.value = "Bob";
				name.value = "Ann";
				name.label = "Name at " + Date.now();
			}, 50);
		});
		const field = content.getByRole("textbox");
		await field.fill("");
		await field.pressSequentially("Robin", { delay: 60 });
		await expect(field).toHaveValue("Robin");
		await field.press("Enter");
		await content.getByRole("button", { name: /^Who/ }).click();
		await page.waitForTimeout(700);
		await page.getByRole("option", { name: "Cy" }).click();
		expect(await page.evaluate(() => window.told)).toEqual(["Robin", "Cy"]);
		expect(page.problems).toEqual([]);
	});
}

const styled = (box, api) => {
	const items = Array.from({ length: 12 }, (_, i) => "Game " + (i + 1));
	const draw = to => {
		Object.assign(to.style, window.style);
		to.append(
			api.ui.dropdown({ label: "Game", items, value: "Game 1" }),
			api.ui.button({ label: "Ask", onclick: () => void api.ui.ask({ title: "Sure?", text: "It is the last one." }) }),
			api.ui.button({ label: "Menu", onclick: () => void api.ui.menu({ title: "Things", items }) }),
		);
	};
	api.pages.register({ id: "big", title: "Big", mode: "full", render: draw });
	window.draw = () => draw(box);
	window.big = () => api.pages.open("big");
};
const STYLES = {
	"a place of its own": { position: "relative" },
	"a transform": { transform: "translateX(0)", height: "150px", overflow: "hidden" },
};
const styledTest = (size, full, how) =>
	test(`lists and questions keep their size on a ${full ? "full page" : "page"} with ${how}, at ${size.join(" ")}`, async ({
		page,
	}) => {
		const { panel, content } = await start(page, size, styled);
		const all = full
			? { width: Math.min(560, size[1]), height: Math.min(520, size[2] - 22) }
			: await panel.boundingBox();
		await page.evaluate(
			([style, full]) => ((window.style = style), full ? window.big() : window.draw()),
			[STYLES[how], full],
		);
		const on = full ? page.locator('body > [role="dialog"]') : content;
		for (const [button, role, name] of [
			[/^Game, /, "dialog", "Game"],
			["Ask", "alertdialog", "Sure?"],
			["Menu", "dialog", "Things"],
		]) {
			await on.getByRole("button", { name: button }).click();
			const screen = page.getByRole(role, { name, exact: true });
			await expect(screen.getByRole("button", { name: "Back" })).toBeVisible();
			const box = await screen.boundingBox();
			for (const side of ["width", "height"]) expect(Math.abs(box[side] - all[side]), side).toBeLessThan(8);
			await fits(screen);
			await page.keyboard.press("Escape");
			await expect(screen).toHaveCount(0);
		}
		expect(page.problems).toEqual([]);
	});
for (const size of SIZES)
	for (const how of Object.keys(STYLES)) for (const full of [false, true]) styledTest(size, full, how);

for (const size of SIZES)
	test(`long words stay whole in a closed line and in an answer, at ${size.join(" ")}`, async ({ page }) => {
		const { panel, content } = await start(page, size, (box, api) => {
			const long = "Bildschirmhelligkeit",
				label = "Personalisation of notifications";
			box.append(
				api.ui.dropdown({ label, items: [long, "Off"], value: long }),
				api.ui.order({ label, items: [long, "Clock", "Music"] }),
				api.ui.color({ label, items: [{ id: "#ff0000", label: long }], value: "#ff0000" }),
				api.ui.dropdown({ label: "Game", items: ["Red"], value: "Red" }),
				api.ui.button({
					label: "Ask",
					onclick: () => void api.ui.ask({ title: "Sure?", yes: long, no: "a".repeat(80) }),
				}),
			);
		});
		await fits(content, true);
		await picture(panel, `long-words-${size[1]}`);
		/* A short value stays beside its label. */
		const last = content.getByRole("button", { name: "Game, Red" });
		const [label, value] = await last.evaluate(e =>
			["Game", "Red"].map(
				x =>
					[...e.querySelectorAll("*")].find(y => !y.children.length && y.textContent === x).getBoundingClientRect().top,
			),
		);
		expect(Math.abs(label - value)).toBeLessThan(4);
		await content.getByRole("button", { name: "Ask" }).click();
		const asked = page.getByRole("alertdialog");
		const outside = await asked.evaluate(
			e =>
				[...e.querySelectorAll("[role=button]")].filter(b => {
					const a = b.getBoundingClientRect(),
						all = e.getBoundingClientRect();
					return a.left < all.left || a.right > all.right || a.bottom > all.bottom;
				}).length,
		);
		expect(outside).toBe(0);
	});

test("a press the plugin makes up itself does not let it go on asking", async ({ page }) => {
	const { panel, content } = await start(page, SIZES[0], (box, api) => {
		const loop = async () => {
			for (let i = 0; i < 5; i++) {
				window.told.push(await api.ui.ask({ title: "Again?" }).catch(() => "refused"));
				for (const event of [new KeyboardEvent("keydown", { key: "a" }), new MouseEvent("click")])
					document.dispatchEvent(event);
			}
		};
		box.append(api.ui.button({ label: "Go on", onclick: loop }));
	});
	await content.getByRole("button", { name: "Go on" }).click();
	const asked = page.getByRole("alertdialog");
	for (let i = 0; i < 2; i++) {
		await page.waitForTimeout(550);
		await asked.getByRole("button", { name: "No", exact: true }).click();
	}
	await expect(panel).toBeHidden();
	await expect(asked).toHaveCount(0);
	await expect.poll(() => page.evaluate(() => window.told.slice(0, 3))).toEqual([false, false, "refused"]);
});

for (const size of SIZES)
	test(`a very long plugin name takes one line and leaves the question readable, at ${size.join(" ")}`, async ({
		page,
	}) => {
		const ask = (box, api) => {
			const text = "The games stay. Only the list goes.";
			box.append(
				api.ui.button({ label: "Ask", onclick: () => void api.ui.ask({ title: "Remove the list of games?", text }) }),
			);
		};
		const { panel, content } = await start(
			page,
			size,
			ask,
			"A plugin with a name that is much too long ".repeat(2).trim(),
		);
		await content.getByRole("button", { name: "Ask" }).click();
		const asked = page.getByRole("alertdialog");
		await fits(asked);
		await picture(panel, `long-name-${size[1]}`);
		expect((await asked.locator(".fy-ly-by").boundingBox()).height).toBeLessThan(21);
		const [words, room] = await Promise.all([
			asked.locator(".fy-ak > div").boundingBox(),
			asked.locator(".fy-ly-body").boundingBox(),
		]);
		expect(words.y + words.height).toBeLessThanOrEqual(room.y + room.height + 1);
	});

for (const size of SIZES)
	test(`label and value that are both long, and an answer of 80 letters, at ${size.join(" ")}`, async ({ page }) => {
		const { panel, content } = await start(page, size, (box, api) => {
			const long = "Personalisation of notifications";
			box.append(
				api.ui.dropdown({ label: long, items: [long], value: long }),
				api.ui.order({ label: long, items: [long, "Personalisation", "Clock"] }),
				api.ui.dropdown({ label: "Personalisation", items: ["Personalisation"], value: "Personalisation" }),
				api.ui.button({ label: "Ask", onclick: () => void api.ui.ask({ title: "Sure?", no: "a".repeat(80) }) }),
			);
		});
		await fits(content, true);
		await picture(panel, `long-both-${size[1]}`);
		await content.getByRole("button", { name: "Ask" }).click();
		const past = await page.getByRole("alertdialog").evaluate(e =>
			[...e.querySelectorAll(".fy-ak-f .fy-b")].map(b => {
				const range = document.createRange(),
					edge = b.getBoundingClientRect();
				range.selectNodeContents(b);
				return [...range.getClientRects()].some(
					r => r.left < edge.left || r.right > edge.right || r.top < edge.top || r.bottom > edge.bottom,
				);
			}),
		);
		expect(past).toEqual([false, false]);
	});
