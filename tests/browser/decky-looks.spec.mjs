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

test("a slider stays where it is while it is moved, at every width", async ({ page }) => {
	const inside = await start(
		page,
		[600, 420],
		`h(window.Controls??=function(){const [watts,setWatts]=R.useState(10),[part,setPart]=R.useState(5);
			return h("div",null,
				h(DFL.SliderField,{label:"Power limit of the chip",value:watts,min:3,max:15,step:0.5,showValue:true,valueSuffix:" W",onChange:setWatts}),
				h(DFL.SliderField,{label:"How strong the light at the front is",value:part,showValue:true,onChange:setPart}))})`,
	);
	const values = inside.locator(".fy-decky-value"),
		rooms = await values.evaluateAll(all => all.map(value => value.dataset.room));
	expect(rooms).toEqual(["14.5 W", "100"]);
	/* Every number a person can reach fits into the room that is kept for it. */
	const wide = await values.evaluateAll(all =>
		all.map((value, index) => {
			const width = () => value.getBoundingClientRect().width,
				before = width(),
				words = value.textContent;
			const reached = index
				? Array.from({ length: 101 }, (_, i) => String(i))
				: Array.from({ length: 25 }, (_, i) => 3 + i / 2 + " W");
			const moved = reached.filter(text => ((value.textContent = text), Math.abs(width() - before) > 0.5));
			value.textContent = words;
			return moved;
		}),
	);
	expect(wide).toEqual([[], []]);
	expect(page.problems).toEqual([]);
});

test("the words beside a button name it for a screen reader", async ({ page }) => {
	const inside = await start(
		page,
		SIZES[0],
		`h("div",null,...[
			{label:"Dropbox",children:h("svg",{width:20,height:20})},
			{description:"Open the settings",children:h("svg",{width:20,height:20})},
			{label:"Reset",description:"This cannot be undone.",children:"Run"},
			{label:"Look now",description:"Takes a minute."},
			{label:"Reset","aria-label":"Its own name",children:"Run"},
			{children:"Plain"},
		].map((p,key)=>h(DFL.ButtonItem,{key,onClick(){},...p})))`,
	);
	const button = name => inside.getByRole("button", { name, exact: true });
	for (const name of ["Dropbox", "Open the settings", "Reset Run", "Look now", "Its own name", "Plain"])
		await expect(button(name), name).toHaveCount(1);
	await expect(button("Reset Run")).toHaveAccessibleDescription("This cannot be undone.");
	await expect(button("Look now")).toHaveAccessibleDescription("Takes a minute.");
	expect(page.problems).toEqual([]);
});

/* The narrowest is a plugin's page in the smallest window. */
for (const size of [...SIZES, [300, 420]]) {
	const name = size.join("x");

	test(`ordinary controls show all their words on ${name}, with nothing overlapping`, async ({ page }) => {
		const inside = await start(
			page,
			size,
			`h(window.Controls??=function(){const [value,set]=R.useState(95);return h("div",null,
				h(DFL.SliderField,{label:"Limit",description:"For each game",value,min:5,max:100,step:5,showValue:true,valueSuffix:" W",onChange:set}),
				h(DFL.SliderField,{label:"The highest speed that the fan may reach at night",value:1500,min:0,max:5000,showValue:true,valueSuffix:" turns a minute",onChange(){}}),
				h(DFL.ButtonItem,{label:"Delete all saves",description:"This removes them from this headset for good.",onClick(){}},"Run"),
				h(DFL.ButtonItem,{label:"Look for a newer list of every game in the library",onClick(){}},"Look now"),
				h(DFL.TextField,{label:"Name"}))})`,
		);
		await expect(inside.locator(".fy-decky-value").first()).toHaveText("95 W");
		await picture(page, "decky-ordinary-" + name);
		const parts = await inside.locator("main :is(span,input,button,small)").evaluateAll(all =>
			all
				.filter(node => !node.querySelector("input"))
				.map(node => {
					const { left, top, right, bottom } = node.getBoundingClientRect();
					const cut = node.scrollWidth > node.clientWidth + 1 && !["INPUT", "SPAN", "SMALL"].includes(node.tagName);
					return { left, top, right, bottom, cut, what: node.textContent || node.type };
				}),
		);
		expect(parts.length).toBe(14);
		for (const [index, one] of parts.entries()) {
			expect(one.left, one.what).toBeGreaterThanOrEqual(0);
			expect(one.right, one.what).toBeLessThanOrEqual(size[0]);
			expect(one.cut, one.what).toBe(false);
			for (const two of parts.slice(index + 1))
				expect(
					one.left < two.right - 0.5 &&
						two.left < one.right - 0.5 &&
						one.top < two.bottom - 0.5 &&
						two.top < one.bottom - 0.5,
					one.what + " / " + two.what,
				).toBe(false);
		}

		const slider = inside.getByRole("slider", { name: "Limit" }),
			before = await slider.boundingBox();
		await slider.focus();
		await page.keyboard.press("End");
		await expect(inside.locator(".fy-decky-value").first()).toHaveText("100 W");
		expect(await slider.boundingBox(), "The slider stays under the pointer while its number grows").toEqual(before);
		await page.keyboard.press("Home");
		await expect(inside.locator(".fy-decky-value").first()).toHaveText("5 W");
		expect(await slider.boundingBox()).toEqual(before);
		expect(page.problems).toEqual([]);
	});
}
