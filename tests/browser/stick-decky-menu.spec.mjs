/* The controller's buttons on the lines of a Decky plugin's menu and in the footer of its tabs, in Framey's real window:
   what the line under the window says of them, and the small button that a pointer has instead. */
import { test, expect } from "@playwright/test";
import { compatSource } from "../js/decky-compat-source.cjs";
import { close, open, shot } from "./home-room.mjs";

test.afterEach(close);
const BOOKMARKS = `export default () => {
	const said = parent.said, R = SP_REACT, h = R.createElement;
	const mark = name => h(DFL.MenuItem, { key: name, onClick: () => said.push("open " + name), onOKActionDescription: "Open here",
		onSecondaryButton: () => said.push("delete " + name), onSecondaryActionDescription: "Delete",
		onOptionsButton: () => { said.push("tab " + name); menu.Hide(); }, onOptionsActionDescription: "Open in a new tab" }, name);
	let menu;
	const show = event => (menu = DFL.showContextMenu(h(DFL.Menu, { label: "Bookmarks", onCancel: () => said.push("closed") },
		h(DFL.MenuGroup, { label: "News", onSecondaryButton: () => said.push("delete folder"), onSecondaryActionDescription: "Delete folder" },
			mark("Paper"), mark("The weather of the whole country, hour by hour, for tomorrow")),
		h(DFL.MenuItem, { onClick: () => said.push("settings") }, "Settings")), event.currentTarget));
	const Page = () => { const [tab, set] = R.useState("a"); return h("div", { style: { height: 380 } }, h(DFL.Tabs, { activeTab: tab, onShowTab: set, tabs: [
		{ id: "a", title: "Pages", content: h(DFL.DialogButton, { id: "open", onClick: show }, "Bookmarks"), footer: { onSecondaryButton: () => said.push("filter"), onSecondaryActionDescription: "Filter" } },
		{ id: "b", title: "Own", content: h("p", null, "Nothing") }] })); };
	return { content: h(Page) };
};`;
/* The same with more of them than the window can show. */
const MANY = BOOKMARKS.replace(
	`mark("Paper"),`,
	`mark("Paper"), Array.from({ length: 14 }, (_, n) => mark("Page " + n)),`,
);
const start = async (page, [width, height], bundle = BOOKMARKS) => {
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
			.bind("tiles", "tiles-token", { name: "Tiles" })
			.register({
				render(box) {
					const place = document.createElement("div");
					place.style.height = "400px";
					box.append(place);
					makeHost(api, { name: "Tiles", nativeRoutes: true, createViewRuntime, createMenus }).load(
						bundle,
						"esm",
						place,
					);
				},
			});
		window.Framey.open("tiles");
	}, bundle);
	await expect(inside(page).locator("#open")).toBeVisible();
};
const inside = page => page.frameLocator("iframe");
const item = (page, name) => inside(page).getByRole("menuitem", { name, exact: true });
/* Wide letters, as on GitHub's machine, need more room. This asks the page itself whether these words would still fit. */
const hasRoom = (line, words) =>
	line.evaluate((e, words) => {
		if (e.textContent.includes(words)) return true;
		const more = e.children[1].cloneNode(true);
		more.lastChild.textContent = words;
		e.append(more);
		const style = getComputedStyle(e),
			wide = [...e.children].reduce((sum, one) => sum + one.getBoundingClientRect().width, 0),
			gaps = parseFloat(style.columnGap) * (e.children.length - 1) + parseFloat(style.paddingLeft) * 2;
		more.remove();
		return wide + gaps <= innerWidth - 4;
	}, words);
const said = page => page.evaluate(() => window.said.splice(0));

for (const size of [
	[536, 561],
	[488, 493],
]) {
	test(`with the keys at ${size[0]}: the line names the buttons of each menu line`, async ({ page }) => {
		await start(page, size);
		const line = page.locator(".fy-hints");
		await page.keyboard.press("ArrowDown");
		await inside(page).locator("#open").focus();
		await expect(line).toContainText("Filter");
		await page.keyboard.press("Enter");
		await expect(item(page, "News")).toBeFocused();
		await expect(line).toContainText("Delete folder");
		await page.keyboard.press("ArrowDown");
		await expect(item(page, "Paper")).toBeFocused();
		// In the small window the line leaves out what has no room, from the end.
		for (const words of ["Open here", "Delete"]) await expect(line).toContainText(words);
		if (size[0] > 500 && (await hasRoom(line, "Open in a new tab")))
			await expect(line).toContainText("Open in a new tab");
		await shot(page, "decky-menu-keys-" + size[0], page);
		await page.keyboard.press("x");
		expect(await said(page)).toEqual(["delete Paper"]);
		await expect(item(page, "Paper")).toBeFocused();
		await page.keyboard.press("y");
		expect(await said(page)).toEqual(["tab Paper"]);
		await expect(item(page, "Paper")).toHaveCount(0);
		await expect(inside(page).locator("#open")).toBeFocused();
		await expect(line).toContainText("Filter");
	});
	test(`with the pointer at ${size[0]}: the small button of a menu line`, async ({ page }) => {
		await start(page, size);
		await inside(page).locator("#open").click();
		const more = inside(page).getByRole("button", { name: "More actions: Paper" });
		const box = await more.boundingBox();
		expect(Math.min(box.width, box.height)).toBeGreaterThanOrEqual(47.5);
		await more.click();
		await shot(page, "decky-menu-pointer-" + size[0], page);
		await item(page, "Delete").click();
		expect(await said(page)).toEqual(["delete Paper"]);
		await expect(item(page, "Delete")).toHaveCount(0);
		await item(page, "Settings").click();
		expect(await said(page)).toEqual(["settings"]);
	});
	test(`in a long menu at ${size[0]} what the small button folds out can be seen`, async ({ page }) => {
		await start(page, size, MANY);
		await inside(page).locator("#open").click();
		// A line as it stands at the lower edge after some turning of the wheel.
		await item(page, "Page 9").evaluate(line => line.scrollIntoView({ block: "end" }));
		const more = inside(page).getByRole("button", { name: "More actions: Page 9" }),
			box = await more.boundingBox();
		await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
		await shot(page, "decky-menu-long-" + size[0], page);
		for (const name of ["Page 9", "Delete", "Open in a new tab"])
			await expect(item(page, name)).toBeInViewport({ ratio: 0.9 });
		await item(page, "Open in a new tab").click();
		expect(await said(page)).toEqual(["tab Page 9"]);
	});
	test(`with the pointer at ${size[0]}: the small button of a tab with a footer`, async ({ page }) => {
		await start(page, size);
		await inside(page).locator("#open").hover();
		const more = inside(page).getByRole("button", { name: "More actions" });
		await expect(more).toBeVisible();
		await shot(page, "decky-tab-footer-" + size[0], page);
		await more.click();
		await item(page, "Filter").click();
		expect(await said(page)).toEqual(["filter"]);
		await inside(page).getByRole("tab", { name: "Own" }).click();
		await inside(page).getByText("Nothing").hover();
		await expect(more).toHaveCount(0);
	});
}
