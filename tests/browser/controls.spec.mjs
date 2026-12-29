import { test, expect } from "@playwright/test";
import { SIZES, fits, picture, start } from "./controls-kit.mjs";

/* The controls that load when they are asked for, in a real browser: size, place, focus and rest. */
const dropdown = (box, api) => {
	const games = Array.from({ length: 23 }, (_, i) => ({
		id: i,
		label: i % 5 ? "Game " + i : "A game with a very long name that does not fit on one line, number " + i,
		sub: i % 4 ? "" : "Played yesterday",
	}));
	box.append(
		api.ui.dropdown({ label: "Game", items: games, value: 12, onchange: v => window.told.push(v) }),
		api.ui.button({ label: "Under it", css: "margin-top:10px", onclick: () => window.told.push("under") }),
	);
};
for (const size of SIZES)
	test(`dropdown at ${size.join(" ")}`, async ({ page }) => {
		const { panel, content } = await start(page, size, dropdown);
		const closed = content.getByRole("button", { name: "Game, Game 12" });
		await fits(content, size[0] === "compact");
		await picture(panel, `dropdown-${size[1]}`);
		await closed.click();
		const list = page.getByRole("dialog", { name: "Game" });
		await expect(list.getByRole("option", { name: "Game 12", exact: true })).toBeFocused();
		await fits(list);
		await picture(panel, `dropdown-open-${size[1]}`);
		/* Two rows a page in the small window, or 23 games would be 23 pages. */
		expect(await list.getByRole("option").count()).toBe(size[0] === "compact" ? 2 : 5);
		/* Every item is on exactly one page. */
		const seen = [];
		const names = () => list.getByRole("option").evaluateAll(all => all.map(e => e.getAttribute("aria-label")));
		const before = list.getByRole("button", { name: "Previous page" }),
			next = list.getByRole("button", { name: "Next page" });
		await page.waitForTimeout(550);
		while (await before.isVisible()) await before.click();
		for (;;) {
			seen.push(...(await names()));
			await fits(list);
			if (!(await next.isVisible())) break;
			await next.click();
		}
		expect(seen.length).toBe(23);
		expect(new Set(seen).size).toBe(23);
		/* Arrow keys alone reach Back, the rows and the pages. */
		await list.getByRole("option").last().focus();
		await page.keyboard.press("ArrowDown");
		await expect(before).toBeFocused();
		await page.keyboard.press("ArrowUp");
		await expect(list.getByRole("option").last()).toBeFocused();
		await list.getByRole("option").first().focus();
		await page.keyboard.press("ArrowUp");
		await expect(list.getByRole("button", { name: "Back" })).toBeFocused();
		await page.keyboard.press("ArrowDown");
		await expect(list.getByRole("option").first()).toBeFocused();
		await list.getByRole("option", { name: "Game 22" }).click();
		await expect(list).toHaveCount(0);
		await expect(content.getByRole("button", { name: "Game, Game 22" })).toBeFocused();
		/* A press beside the controls keeps the keys working. */
		const again = content.getByRole("button", { name: "Game, Game 22" });
		await again.press("Enter");
		await list.locator(".fy-ly-title").click();
		await page.keyboard.press("ArrowDown");
		await expect(list.getByRole("option", { name: "Game 22" })).toBeFocused();
		await list.locator(".fy-ly-title").click();
		await page.keyboard.press("Escape");
		await expect(list).toHaveCount(0);
		await expect(again).toBeFocused();
		/* A real double press on the closed control opens the list and picks nothing. */
		await content.getByRole("button", { name: "Game, Game 22" }).dblclick();
		await expect(list).toBeVisible();
		await page.keyboard.press("Escape");
		await expect(list).toHaveCount(0);
		expect(await page.evaluate(() => window.told)).toEqual([22]);
		expect(page.problems).toEqual([]);
	});

const fields = (box, api) => {
	const told = v => window.told.push(v);
	box.append(
		api.ui.text({ label: "Name of this list", placeholder: "Type a name", max: 40, onchange: told }),
		api.ui.text({ label: "How many", kind: "number", min: 1, max: 10, value: 4, onchange: told }),
	);
	[...box.children].forEach(e => (e.style.marginBottom = "10px"));
};
for (const size of SIZES)
	test(`text fields at ${size.join(" ")}`, async ({ page }) => {
		const { panel, content } = await start(page, size, fields);
		const name = content.getByRole("textbox", { name: "Name of this list" }),
			count = content.getByRole("textbox", { name: "How many" });
		await fits(content, size[0] === "compact");
		await name.click();
		await page.keyboard.type("Evening games");
		await page.keyboard.press("Enter");
		await count.fill("12");
		await name.focus();
		await expect(content.getByText("Type a number from 1 to 10.")).toBeVisible();
		await picture(panel, `text-${size[1]}`);
		await count.fill("7");
		await name.focus();
		await expect(content.getByText("Type a number from 1 to 10.")).toHaveCount(0);
		/* Enter and leaving the field both finish it in a browser. Each change is told once. */
		expect(await page.evaluate(() => window.told)).toEqual(["Evening games", 7]);
		expect(page.problems).toEqual([]);
	});

test("several lines keep their height and take Enter", async ({ page }) => {
	const { content } = await start(page, SIZES[0], (box, api) =>
		box.append(api.ui.text({ label: "Notes", lines: 4, onchange: v => window.told.push(v) })),
	);
	const notes = content.getByRole("textbox", { name: "Notes" });
	await notes.click();
	const before = (await notes.boundingBox()).height;
	await page.keyboard.type("one");
	for (let i = 0; i < 8; i++) await page.keyboard.press("Enter");
	expect((await notes.boundingBox()).height).toBe(before);
	expect(before).toBeGreaterThan(130);
	await notes.blur();
	expect(await page.evaluate(() => window.told)).toEqual(["one" + "\n".repeat(8)]);
});

const showing = (box, api) => {
	const all = [
		api.ui.progress({ label: "Copying your pictures", value: 5, max: 12, note: "5 of 12 files" }),
		api.ui.progress({ label: "Getting ready" }),
		api.ui.spinner({ label: "Looking for games" }),
	];
	all.forEach(e => (e.style.marginBottom = "10px"));
	box.append(...all);
	window.copying = all[0];
};
const moving = page =>
	page.evaluate(() => document.getAnimations().filter(a => a.animationName && a.playState === "running").length);
for (const size of SIZES)
	test(`progress and spinner at ${size.join(" ")}`, async ({ page }) => {
		const { panel, content } = await start(page, size, showing);
		const bar = content.getByRole("progressbar", { name: "Copying your pictures" });
		await expect(bar).toHaveAttribute("aria-valuenow", "41");
		await picture(panel, `show-${size[1]}`);
		const filled = () =>
			bar.evaluate(e => e.firstChild.getBoundingClientRect().width / e.getBoundingClientRect().width);
		await expect.poll(filled).toBeCloseTo(5 / 12, 1);
		await page.evaluate(() => (window.copying.value = 12));
		await expect.poll(filled).toBeCloseTo(1, 1);
		/* Hidden means still. */
		expect(await moving(page)).toBe(2);
		await page.evaluate(() => window.Framey.toggle());
		await expect(panel).toBeHidden();
		expect(await moving(page)).toBe(0);
		expect(page.problems).toEqual([]);
	});

const parts = (box, api) => {
	const tab = label => ({ label, render: part => part.append(api.ui.toggle({ label: "Use " + label })) });
	box.append(api.ui.tabs({ label: "Settings", items: ["Sound", "Picture and colours", "Buttons", "About"].map(tab) }));
};
for (const size of SIZES)
	test(`tabs at ${size.join(" ")}`, async ({ page }) => {
		const { panel, content } = await start(page, size, parts);
		const tab = name => content.getByRole("tab", { name });
		await expect(tab("Sound")).toHaveAttribute("aria-selected", "true");
		await fits(content, size[0] === "compact");
		await tab("Buttons").click();
		await expect(content.getByRole("switch", { name: "Use Buttons" })).toBeVisible();
		await expect(content.getByRole("switch")).toHaveCount(1);
		await expect(tab("Buttons")).toBeFocused();
		await page.keyboard.press("ArrowDown");
		await page.keyboard.press("Enter");
		await expect(content.getByRole("switch")).toHaveAttribute("aria-checked", "true");
		await page.keyboard.press("ArrowUp");
		await page.keyboard.press("ArrowLeft");
		await page.keyboard.press("Enter");
		await expect(content.getByRole("switch", { name: "Use Picture and colours" })).toBeVisible();
		await fits(content, size[0] === "compact");
		await picture(panel, `tabs-${size[1]}`);
		expect(page.problems).toEqual([]);
	});

const LONG =
	"This list has forty games in it. They stay in your library. Only the list goes, and it cannot be brought back. ";
const question = (box, api) => {
	const ask = more => () =>
		api.ui
			.ask({ title: "Remove the list of evening games?", yes: "Remove", no: "Keep it", danger: true, ...more })
			.then(v => window.told.push(v));
	box.append(
		api.ui.button({ label: "Short", onclick: ask({ text: "The games stay. Only the list goes." }) }),
		api.ui.button({ label: "Long", css: "margin-top:10px", onclick: () => ask({ text: window.long })() }),
	);
};
for (const size of SIZES)
	test(`question at ${size.join(" ")}`, async ({ page }) => {
		const { panel, content } = await start(page, size, question);
		await page.evaluate(text => (window.long = text), LONG.repeat(size[0] === "compact" ? 3 : 12)); // Several pages in each size.
		await content.getByRole("button", { name: "Short" }).click();
		const asked = page.getByRole("alertdialog", { name: "Remove the list of evening games?" });
		await expect(asked.getByRole("button", { name: "Keep it" })).toBeFocused();
		await expect(asked.getByRole("button", { name: "Next page" })).toHaveCount(0);
		await fits(asked);
		await picture(panel, `ask-${size[1]}`);
		await page.waitForTimeout(550);
		await asked.getByRole("button", { name: "Remove", exact: true }).click();
		await content.getByRole("button", { name: "Long" }).click();
		await fits(asked);
		await picture(panel, `ask-long-${size[1]}`);
		/* The two answers stand beside each other, as large as each other. */
		const [no, yes] = await Promise.all(
			["Keep it", "Remove"].map(name => asked.getByRole("button", { name, exact: true }).boundingBox()),
		);
		expect([no.y, no.height]).toEqual([yes.y, yes.height]);
		/* Every line is shown once, whole. */
		const next = asked.getByRole("button", { name: "Next page" });
		const shown = () =>
			asked.locator(".fy-ak").evaluate(e => {
				const top = e.getBoundingClientRect().top - e.firstChild.getBoundingClientRect().top;
				return [top / 30, e.getBoundingClientRect().height / 30, e.firstChild.getBoundingClientRect().height / 30];
			});
		let [from, lines, all] = await shown();
		expect(from).toBeCloseTo(0, 1);
		await page.waitForTimeout(550);
		while (await next.isVisible()) {
			await next.click();
			const now = await shown();
			expect(now[0]).toBeCloseTo(from + lines, 1);
			from = now[0];
			await fits(asked);
		}
		expect(from + lines).toBeGreaterThan(all - 0.1);
		await asked.getByRole("button", { name: "Keep it" }).click();
		expect(await page.evaluate(() => window.told)).toEqual([true, false]);
		expect(page.problems).toEqual([]);
	});

const small = (box, api) => {
	const told = v => window.told.push(v);
	const tiles = ["Clock", "Music", "Weather outside, with the next three days", "Battery", "Friends", "Notes", "Timer"];
	box.append(
		api.ui.check({ label: "Also when it is on the charger", value: true, onchange: told }),
		api.ui.value({ label: "Battery", value: "80%" }),
		api.ui.color({ label: "Light", value: "#5585ff", onchange: told }),
		api.ui.order({ label: "Tiles", items: tiles, onchange: ids => told(ids.join(",")) }),
	);
	[...box.children].forEach(e => (e.style.marginBottom = "10px"));
};
for (const size of SIZES)
	test(`check box, value, colour and order at ${size.join(" ")}`, async ({ page }) => {
		const { panel, content } = await start(page, size, small);
		const button = name => page.getByRole("button", { name });
		await fits(content, size[0] === "compact");
		await picture(panel, `small-${size[1]}`);
		await content.getByRole("checkbox").click();
		await button(/^Light,/).click();
		const light = page.getByRole("dialog", { name: "Light" });
		await fits(light);
		await picture(panel, `color-${size[1]}`);
		await page.waitForTimeout(550);
		await light.getByRole("button", { name: "Mix your own" }).click();
		await fits(light);
		await expect(light.getByRole("slider").first()).toBeFocused();
		/* Inside its row is not enough: the part one drags must be long enough to aim at. */
		expect((await light.locator(".fy-rw").first().boundingBox()).width).toBeGreaterThan(100);
		await picture(panel, `color-mix-${size[1]}`);
		await page.keyboard.press("Home");
		await light.getByRole("button", { name: "Use this colour" }).click();
		await expect(light).toHaveCount(0);
		await button(/^Tiles,/).click();
		const tiles = page.getByRole("dialog", { name: "Tiles" });
		await fits(tiles);
		await picture(panel, `order-${size[1]}`);
		await page.waitForTimeout(550);
		await tiles.getByRole("button", { name: "Clock down" }).click();
		await expect(tiles.getByRole("button", { name: "Clock down" })).toBeFocused();
		await page.keyboard.press("Enter");
		await tiles.getByRole("button", { name: "Back" }).click();
		const [checked, colour, once, twice] = await page.evaluate(() => window.told);
		expect(checked).toBe(false);
		expect(colour).toMatch(/^#[0-9a-f]{6}$/);
		expect(once.startsWith("Music,Clock,Weather")).toBe(true);
		expect(twice.startsWith("Music,Weather outside, with the next three days,Clock")).toBe(true);
		expect(page.problems).toEqual([]);
	});
