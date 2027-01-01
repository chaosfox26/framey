/* The buttons that a Decky plugin gave something to do, in Framey's real window: on a keyboard, and what the line under
   the window says of them before they are pressed. */
import { test, expect } from "@playwright/test";
import { compatSource } from "../js/decky-compat-source.cjs";
import { close, open, shot } from "./home-room.mjs";

test.afterEach(close);
const TILES = `export default () => {
	const said = parent.said, R = SP_REACT, h = R.createElement;
	const tile = name => h(DFL.DialogButton, { key: name, id: name, style: { display: "block", width: 200, height: 60 }, onClick: () => said.push("open " + name), onOKActionDescription: "Open",
		onSecondaryButton: () => said.push("delete " + name), onSecondaryActionDescription: "Delete " + name }, name);
	return { content: h(() => { const [on, set] = R.useState(false);
		return h(DFL.Focusable, { id: "all", onOptionsButton: () => { said.push("sort"); set(!on); }, onOptionsActionDescription: on ? "Save order" : "Reorder" },
			["One", "Two", "Three"].map(tile),
			h("p", { id: "words", style: { height: 40 } }, "Some words"),
			h(DFL.Focusable, { onMenuButton: () => said.push("menu"), onMenuActionDescription: "All the things that this menu can do for you", onButtonDown: event => said.push("down " + event.detail.button),
				actionDescriptionMap: { 5: "The page before this one", 6: "The page after this one", 13: "Look at the details" } }, h("button", { id: "many" }, "Many"))); }) };
};`;
/* A Decky plugin on its page in Framey's window. */
const start = async (page, source = TILES) => {
	await open(page);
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
	}, source);
	await expect(inside(page, "#One")).toBeVisible();
};
const inside = (page, selector) => page.frameLocator("iframe").locator(selector);
const said = page => page.evaluate(() => window.said.splice(0));
const line = page => page.locator(".fy-hints");
/* The ring on a control, brought there with the keys. */
const ringOn = async (page, id) => {
	await page.keyboard.press("ArrowDown");
	await expect(page.locator("html")).toHaveAttribute("data-fy-by", "keys");
	await inside(page, "#" + id).focus();
	await expect(inside(page, "#" + id)).toBeFocused();
};

test("the line says what each button does here, and the letter does it", async ({ page }) => {
	await start(page);
	await ringOn(page, "Two");
	await expect(line(page)).toHaveText("EnterOpenXDelete TwoYReorderEscBack");
	await shot(page, "decky-buttons", page);
	await page.keyboard.press("x");
	expect(await said(page)).toEqual(["delete Two"]);
	await page.keyboard.press("y");
	expect(await said(page)).toEqual(["sort"]);
	await expect(line(page), "the plugin has changed its words").toHaveText("EnterOpenXDelete TwoYSave orderEscBack");
	await page.keyboard.press("m");
	expect(await said(page), "nothing waits for Menu here").toEqual([]);
	await page.keyboard.press("Enter");
	expect(await said(page)).toEqual(["open Two"]);
	await page.keyboard.press("Escape");
	await expect(page.locator(".fyh-row").first()).toBeVisible();
});

test("when the line has no room, what A and B do stays, and it never leaves the window", async ({ page }) => {
	await start(page);
	for (const width of [800, 534]) {
		await page.setViewportSize({ width, height: 720 });
		await ringOn(page, "One");
		await ringOn(page, "many");
		await expect(line(page)).toHaveText(/^EnterChooseYReorder.*EscBack$/);
		/* The line from before the window became smaller may still stand there for a moment. */
		await expect
			.poll(async () => {
				const box = await line(page).boundingBox();
				return !!box && box.x >= 0 && box.x + box.width <= width;
			})
			.toBe(true);
		await shot(page, "decky-buttons-many-" + width, page);
	}
	await said(page); // The arrows that led here were heard, too.
	await page.keyboard.press("PageDown");
	await page.keyboard.press("v");
	expect(await said(page), "it works all the same").toEqual(["down 6", "down 13"]);
});

test("while the pointer is used, a letter is for what it is on, not for what still has the focus", async ({ page }) => {
	await start(page);
	await inside(page, "#One").click();
	await inside(page, "#Three").hover();
	await expect(line(page)).toHaveCount(0);
	await page.keyboard.press("x");
	expect(await said(page)).toEqual(["open One", "delete Three"]);
	await ringOn(page, "Two"); // The pointer still rests on Three.
	await page.keyboard.press("x");
	expect(await said(page)).toEqual(["delete Two"]);
});

/* As Steam sends a button to Framey's window. */
const steamInFramey = (page, button) =>
	page.evaluate(
		number =>
			document.body.dispatchEvent(
				new CustomEvent("vgp_onbuttondown", { bubbles: true, cancelable: true, detail: { button: number } }),
			),
		button,
	);
test("after a press on the controller the marked part is seen, until the pointer is used again", async ({ page }) => {
	await start(page);
	const ring = id => inside(page, "#" + id).evaluate(e => getComputedStyle(e).outlineStyle);
	await inside(page, "#One").click();
	expect(await ring("One"), "a click needs no ring").toBe("none");
	await page.mouse.move(2, 2);
	await steamInFramey(page, 10);
	await expect(inside(page, "#Two")).toBeFocused();
	expect(await ring("Two")).toBe("solid");
	await shot(page, "decky-buttons-ring", page);
	const box = await inside(page, "#Three").boundingBox();
	await page.mouse.move(box.x + 10, box.y + 30);
	await page.mouse.move(box.x + 140, box.y + 30, { steps: 5 }); // More than a hand trembles.
	await expect.poll(() => ring("Two")).toBe("none");
});

test("the controller's own buttons: named by their signs, for the ring, and for what the pointer is on", async ({
	page,
}) => {
	await start(page);
	await inside(page, "#One").click();
	await inside(page, "#Three").hover();
	await steamInFramey(page, 3);
	expect(await said(page)).toEqual(["open One", "delete Three"]);
	await steamInFramey(page, 9);
	await expect(page.locator("html")).toHaveAttribute("data-fy-by", "keys");
	await inside(page, "#Two").focus();
	await expect(line(page)).toHaveText("AOpenXDelete TwoYReorderBBack");
	await shot(page, "decky-buttons-controller", page);
	for (const button of [3, 4, 14]) await steamInFramey(page, button);
	expect(await said(page)).toEqual(["delete Two", "sort"]);
	await inside(page, "#many").focus();
	for (const button of [14, 13, 7]) await steamInFramey(page, button);
	expect(await said(page)).toEqual(["down 14", "menu", "down 13", "down 7"]);
});

test("a press on the controller shows the ring also where a click has put the focus, and nothing moves", async ({
	page,
}) => {
	await start(page);
	const ring = () => inside(page, "#One").evaluate(e => getComputedStyle(e).outlineStyle);
	await inside(page, "#One").click();
	await page.mouse.move(2, 2);
	expect(await ring()).toBe("none");
	await steamInFramey(page, 1);
	await expect(page.locator("html")).toHaveAttribute("data-fy-by", "keys");
	await expect(inside(page, "#One")).toBeFocused();
	await expect.poll(ring).toBe("solid");
});

test("whoever walks with Tab means what has the ring, not what the resting pointer is on", async ({ page }) => {
	await start(page);
	await inside(page, "#One").hover();
	await inside(page, "#One").focus();
	await page.keyboard.press("Tab");
	await expect(inside(page, "#Two")).toBeFocused();
	await page.keyboard.press("x");
	expect(await said(page)).toEqual(["delete Two"]);
	await inside(page, "#Three").hover();
	await page.keyboard.press("x");
	expect(await said(page), "the pointer has moved since").toEqual(["delete Three"]);
});

test("a field that stands in the shadow of a plain part takes its letters", async ({ page }) => {
	await start(page);
	await inside(page, "#words").evaluate(at => {
		const host = at.ownerDocument.createElement("div");
		at.after(host);
		host.attachShadow({ mode: "open" }).innerHTML = "<input id='hidden-field'>";
	});
	await inside(page, "#hidden-field").click();
	await page.keyboard.type("yxy");
	await expect(inside(page, "#hidden-field")).toHaveValue("yxy");
	expect(await said(page)).toEqual([]);
});

const ROWS = `export default () => {
	const said = parent.said, R = SP_REACT, h = R.createElement;
	return { content: h(() => { const [rows, set] = R.useState(["One", "Two", "Three"]);
		return h("div", null, rows.map(name => h(DFL.DialogButton, { key: name, id: name, style: { display: "block", width: 200, height: 60 },
			onSecondaryButton: () => { said.push("delete " + name); set(rows.filter(each => each !== name)); }, onSecondaryActionDescription: "Delete " + name }, name))); }) };
};`;
test("after a row was deleted the ring and the line go on to the next one, and a second press at once does nothing", async ({
	page,
}) => {
	await start(page, ROWS);
	await ringOn(page, "One");
	await expect(line(page)).toHaveText("EnterChooseXDelete OneEscBack");
	await page.keyboard.press("x");
	await page.keyboard.press("x");
	await expect(inside(page, "#Two")).toBeFocused();
	await expect(line(page)).toHaveText("EnterChooseXDelete TwoEscBack");
	expect(await said(page)).toEqual(["delete One"]);
});
