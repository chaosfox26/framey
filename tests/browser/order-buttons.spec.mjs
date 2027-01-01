/* Small buttons of a plugin's own in the rows of an ordered list: in Framey's list, and in Decky's ReorderableList. */
import { test, expect } from "@playwright/test";
import { compatSource } from "../js/decky-compat-source.cjs";
import { fits, picture, SIZES, start } from "./controls-kit.mjs";
import { close, open, shot } from "./home-room.mjs";

const list = (box, api) => {
	const order = api.ui.order({
		label: "Tiles",
		items: ["Clock", "Music", "Weather outside, with the next three days", "Battery", "Friends", "Notes", "Timer"],
		buttons: [
			{ label: "Rename", icon: "wrench", onclick: id => window.told.push("rename " + id) },
			{ label: "Remove", icon: "bin", onclick: id => (order.items = order.items.filter(x => x !== id)) },
		],
		onchange: ids => window.told.push(ids.join(",")),
	});
	box.append(order);
};
for (const size of SIZES)
	test(`two buttons, two arrows and the name at ${size.join(" ")}`, async ({ page }) => {
		const { panel } = await start(page, size, list);
		await page.getByRole("button", { name: /^Tiles,/ }).click();
		const tiles = page.getByRole("dialog", { name: "Tiles" });
		await fits(tiles);
		await picture(panel, `order-buttons-${size[1]}`);
		await page.waitForTimeout(550); // A press that comes sooner may have been meant for what was there before.
		await expect(tiles.getByRole("button", { name: "Clock down" })).toBeFocused();
		if (size[0] === "compact") {
			/* One row at a time here. Its up arrow is off, because it is the first. */
			for (const name of ["Clock Remove", "Clock Rename"]) {
				await page.keyboard.press("ArrowLeft");
				await expect(tiles.getByRole("button", { name })).toBeFocused();
			}
			await tiles.getByRole("button", { name: "Clock down" }).click();
			await expect(tiles.getByRole("button", { name: "Clock down" })).toBeFocused();
			await expect(tiles).toContainText("2 of 7");
			return expect(page.problems).toEqual([]);
		}
		/* The stick: down along the arrows, left to the plugin's buttons, and up and down among those. */
		await page.keyboard.press("ArrowDown");
		await expect(tiles.getByRole("button", { name: "Music down" })).toBeFocused();
		for (const name of ["Music up", "Music Remove", "Music Rename"]) {
			await page.keyboard.press("ArrowLeft");
			await expect(tiles.getByRole("button", { name })).toBeFocused();
		}
		await page.keyboard.press("Enter");
		await page.keyboard.press("ArrowRight");
		await page.keyboard.press("Enter");
		await expect(tiles.getByRole("button", { name: "Music down" })).toHaveCount(0);
		await expect(tiles.getByRole("button", { name: /^Weather.* Remove$/ })).toBeFocused();
		await tiles.getByRole("button", { name: "Clock down" }).click();
		const [renamed, moved] = await page.evaluate(() => window.told);
		expect(renamed).toBe("rename Music");
		expect(moved.startsWith("Weather outside, with the next three days,Clock,")).toBe(true);
		expect(page.problems).toEqual([]);
	});

/* As the plugins of Decky's store do it: a button of a fixed size with a drawing, or a small row of them. */
const DECKY = `export default () => {
	const said = parent.said, R = SP_REACT, h = R.createElement;
	const small = { height: "40px", width: "40px", minWidth: "40px", maxWidth: "40px", padding: "10px", display: "flex", justifyContent: "center", alignItems: "center" };
	const mark = h("svg", { viewBox: "0 0 24 24", width: 20, height: 20 }, h("path", { d: "M4 4h16v16H4z", fill: "currentColor" }));
	const entries = ["All games", "Games that I want to finish before the summer", "Installed"].map((label, position) => ({ label, position, data: { id: label } }));
	const Own = ({ entry }) => h(DFL.Focusable, { style: { display: "flex", gap: "4px" } }, ["Hide", "More"].map(name =>
		h(DFL.DialogButton, { key: name, style: small, "aria-label": name + " " + entry.label, onClick: () => said.push(name + " " + entry.label) }, mark)));
	return { content: h(DFL.PanelSection, { title: "Tabs" }, h(DFL.ReorderableList, { entries, interactables: Own, onSave: all => said.push(all.map(x => x.label[0]).join("")) })) };
};`;
for (const [width, height] of [
	[536, 561],
	[488, 493],
])
	test(`a Decky plugin's buttons in its ordered list at ${width}`, async ({ page }) => {
		await open(page);
		await page.setViewportSize({ width, height });
		await page.addScriptTag({
			content: compatSource() + "\nwindow.made=[createFrameyDeckyHost,createFrameyViewRuntime,createFrameyDeckyMenus];",
		});
		await page.evaluate(bundle => {
			const [makeHost, createViewRuntime, createMenus] = window.made,
				api = { call: async () => null, cleanup() {}, events: { on: () => () => {} } };
			window.said = [];
			window.Framey._k("test-token")
				.bind("tabs", "tabs-token", { name: "Tabs" })
				.register({
					render(box) {
						const place = document.createElement("div");
						place.style.height = "400px";
						box.append(place);
						makeHost(api, { name: "Tabs", nativeRoutes: true, createViewRuntime, createMenus }).load(
							bundle,
							"esm",
							place,
						);
					},
				});
			window.Framey.open("tabs");
		}, DECKY);
		const inside = page.frameLocator("iframe"),
			button = name => inside.getByRole("button", { name, exact: true });
		await expect(button("Hide All games")).toBeVisible();
		await shot(page, "decky-order-buttons-" + width, page);
		/* In one line with the arrows of its row, also beside a long name. */
		for (const row of await inside.getByRole("listitem").all()) {
			const tops = await row
				.getByRole("button")
				.evaluateAll(all => all.map(e => e.getBoundingClientRect()).map(b => b.top + b.height / 2));
			expect(Math.max(...tops) - Math.min(...tops)).toBeLessThan(6);
		}
		await button("Hide All games").click();
		await button("Move down: All games").focus();
		await page.keyboard.press("ArrowLeft"); // The first row cannot go up, so its up arrow is passed over.
		await expect(button("More All games")).toBeFocused();
		await page.keyboard.press("Enter");
		await page.keyboard.press("ArrowDown");
		await expect(button("More Games that I want to finish before the summer")).toBeFocused();
		await button("Move down: All games").click();
		expect(await page.evaluate(() => window.said)).toEqual(["Hide All games", "More All games", "GAI"]);
		await close();
	});
