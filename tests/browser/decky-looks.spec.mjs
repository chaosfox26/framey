import { test, expect } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { compatSource } from "../js/decky-compat-source.cjs";

/* What is left for a plugin's page in Framey's window: large, usual and compact. */
const SIZES = [
	[800, 640],
	[582, 460],
	[382, 250],
];
const shots = process.env.FRAMEY_SHOTS;
const picture = async (page, name) => {
	if (!shots) return;
	mkdirSync(shots, { recursive: true });
	await page.screenshot({ path: resolve(shots, name + ".png") });
};

/* A made-up plugin whose panel is this expression; it may use R, h and DFL. */
async function start(page, [width, height], content) {
	page.problems = [];
	page.on("pageerror", error => page.problems.push(error.message));
	await page.setViewportSize({ width, height });
	await page.route("**/*", route =>
		route.request().url() === "https://framey.test/"
			? route.fulfill({
					contentType: "text/html",
					body: '<!doctype html><style>body{margin:0}#panel{height:100vh}</style><div id="panel"></div>',
				})
			: route.abort(),
	);
	await page.goto("https://framey.test/");
	await page.addScriptTag({
		content: compatSource() + "\nwindow.make=[createFrameyDeckyHost,createFrameyViewRuntime,createFrameyDeckyMenus];",
	});
	await page.evaluate(async source => {
		const [createHost, createViewRuntime, createMenus] = window.make;
		window.host = createHost(
			{ call: async () => null, events: { on: () => () => {} }, cleanup: () => () => {} },
			{ name: "Example", nativeRoutes: true, createViewRuntime, createMenus },
		);
		await window.host.load(source, "iife", document.getElementById("panel"));
	}, `(()=>{const R=SP_REACT,h=R.createElement;window.log=[];return {content:h(function Panel(){return ${content}})};})`);
	return page.frameLocator("iframe");
}
/* Everything a person needs is on the screen at once. */
const inSight = async (inside, selector, [width, height]) => {
	for (const box of await inside.locator(selector).evaluateAll(all =>
		all.map(node => {
			const { left, top, right, bottom } = node.getBoundingClientRect();
			return { left, top, right, bottom, what: node.textContent || node.type };
		}),
	)) {
		expect(box.left, box.what).toBeGreaterThanOrEqual(0);
		expect(box.top, box.what).toBeGreaterThanOrEqual(0);
		expect(box.right, box.what).toBeLessThanOrEqual(width);
		expect(box.bottom, box.what).toBeLessThanOrEqual(height);
	}
};

for (const size of SIZES) {
	const name = size.join("x");

	test(`the colour chooser fits on ${name} and shows the colour it gives back`, async ({ page }) => {
		const inside = await start(
			page,
			size,
			`h(DFL.ButtonItem,{onClick:()=>DFL.showModal(h(DFL.ColorPickerModal,{title:"Bar colour",defaultH:210,defaultS:60,
				defaultL:50,defaultA:1,closeModal(){},onConfirm:color=>window.log.push(color)}))},"Pick a colour")`,
		);
		await inside.getByRole("button", { name: "Pick a colour" }).click();
		await expect(inside.getByRole("heading", { name: "Bar colour" })).toBeVisible();
		await inSight(inside, "dialog :is([role=heading],input,output,button:not([hidden]),.fy-decky-color-seen)", size);
		const scrolls = await inside
			.locator("dialog, dialog *")
			.evaluateAll(all => all.filter(node => node.scrollHeight > node.clientHeight + 1 && node.clientHeight).length);
		await picture(page, "decky-colour-" + name);
		expect(scrolls, "Nothing has to be scrolled").toBe(0);

		const colour = inside.getByRole("slider", { name: /^Colour/ });
		expect((await colour.boundingBox()).height).toBeGreaterThanOrEqual(30);
		await colour.focus();
		for (let i = 0; i < 3; i++) await page.keyboard.press("ArrowRight");
		const seen = await inside
			.locator(".fy-decky-color-seen")
			.evaluate(node => getComputedStyle(node).backgroundImage.match(/rgba?\([^)]*\)/)[0]);
		const same = await page.evaluate(() => {
			const node = document.body.appendChild(document.createElement("i"));
			node.style.color = "hsla(213, 60%, 50%, 1)";
			return getComputedStyle(node).color;
		});
		expect(seen).toBe(same);
		await inside.getByRole("button", { name: "Use this colour" }).click();
		await expect(inside.getByRole("dialog")).toHaveCount(0);
		expect(await page.frames()[1].evaluate(() => window.log)).toEqual(["hsla(213, 60%, 50%, 1)"]);
		expect(page.problems).toEqual([]);
	});

	test(`the carousel keeps the item in front in sight on ${name}`, async ({ page }) => {
		const inside = await start(
			page,
			size,
			`h(DFL.Carousel,{name:"Notes",nNumItems:9,nHeight:160,nItemHeight:150,nItemMarginX:12,
				fnGetColumnWidth:()=>window.innerWidth*0.7,initialColumn:0,
				fnItemRenderer:id=>h("section",{style:{height:"100%",background:"#1b2838",borderRadius:"8px",padding:"12px",boxSizing:"border-box"}},"Note "+id)})`,
		);
		const front = inside.locator("[aria-current=true]"),
			next = inside.getByRole("button", { name: "Next" });
		await expect(front).toHaveText("Note 0");
		expect((await next.boundingBox()).width).toBeGreaterThanOrEqual(44);
		await inSight(inside, "button,[aria-current=true]", size);
		await next.click();
		await next.click();
		await expect(front).toHaveText("Note 2");
		await inSight(inside, "button,[aria-current=true]", size);
		await picture(page, "decky-carousel-" + name);
		for (let i = 0; i < 6; i++) await page.keyboard.press("ArrowRight");
		await expect(front).toHaveText("Note 8");
		await inSight(inside, "button,[aria-current=true]", size);
		await expect(next).toBeDisabled();
		await expect(inside.getByText("Note 0")).toHaveCount(0);
		expect(page.problems).toEqual([]);
	});

	test(`a menu with lines fits on ${name}`, async ({ page }) => {
		const inside = await start(
			page,
			size,
			`h(DFL.DialogButton,{onClick:e=>DFL.showContextMenu(h(DFL.Menu,{label:"Page"},h(DFL.MenuItem,null,"Reload"),
				h("div",{className:DFL.gamepadContextMenuClasses.ContextMenuSeparator}),
				h(DFL.MenuItem,{tone:"destructive",onClick:()=>window.log.push("gone")},"Delete")),e.currentTarget)},"More")`,
		);
		await inside.getByRole("button", { name: "More" }).click();
		await inSight(inside, "[role=menu],[role=menuitem]", size);
		await picture(page, "decky-menu-" + name);
		await inside.getByRole("menuitem", { name: "Delete" }).click();
		expect(await page.frames()[1].evaluate(() => window.log)).toEqual(["gone"]);
		expect(page.problems).toEqual([]);
	});
}

test("a page that is longer than the window has a scroll bar in the window's own colours", async ({ page }) => {
	const inside = await start(page, SIZES[1], `h("div",{style:{height:"2000px"}},"Long")`);
	await inside.getByText("Long").waitFor();
	const [html, body] = await inside
		.locator("html")
		.evaluate(e => [e, e.ownerDocument.querySelector("main")].map(x => getComputedStyle(x).scrollbarColor));
	expect(html).toBe("rgb(115, 139, 158) rgb(14, 20, 27)");
	expect(body, "parts inside that scroll by themselves follow").toBe(html);
});
