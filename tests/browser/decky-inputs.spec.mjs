/* Decky's sliders, choice lists, text fields and rows as a person meets them: everything can be read and pressed in the
   window's sizes, and the arrow keys and the stick walk through them. The plugin is made up. */
import { test, expect } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { compatSource } from "../js/decky-compat-source.cjs";
import { close, open } from "./home-room.mjs";

test.afterEach(close);
const shots = process.env.FRAMEY_SHOTS;
const PAGE = `function Panel(){
	const [power,setPower]=R.useState(1),[size,setSize]=R.useState(80),[ahead,setAhead]=R.useState(6),[loud,setLoud]=R.useState(50),
		[colour,setColour]=R.useState(null),[name,setName]=R.useState("My headset");
	return h("div",null,
		h(DFL.PanelSection,{title:"Picture"},
			h(DFL.SliderField,{label:"Strength of the effect",value:power,min:0,max:2,notchCount:3,notchTicksVisible:true,bottomSeparator:"standard",
				notchLabels:[{notchIndex:0,label:"Gentle"},{notchIndex:1,label:"Balanced"},{notchIndex:2,label:"Strong"}],onChange:setPower}),
			h(DFL.SliderField,{label:"Size of the text",description:"For each game",value:size,min:50,max:150,step:5,showValue:true,valueSuffix:" %",resetValue:100,onChange:setSize}),
			h(DFL.SliderField,{label:"Look ahead",value:ahead,min:0,max:45,step:3,notchCount:16,notchTicksVisible:true,
				notchLabels:Array.from({length:16},(_,i)=>({notchIndex:i,label:i*3+" ms"})),onChange:setAhead}),
			h(DFL.SliderField,{label:"Loudness",value:loud,min:0,max:150,step:5,showValue:true,editableValue:true,valueSuffix:" %",onChange:setLoud})),
		h(DFL.PanelSection,{title:"Colours"},
			h(DFL.DropdownItem,{label:"Colour of the bar",strDefaultLabel:"Pick one",selectedOption:colour,onChange:o=>setColour(o.data),childrenContainerWidth:"fixed",
				rgOptions:[{label:"None",data:0},{label:"Warm",options:[{label:"Red",data:1},{label:"Orange, as bright as the sun on a summer evening",data:2}]}]}),
			h(DFL.TextField,{label:"Name",bShowClearAction:true,value:name,onChange:event=>setName(event.target.value)}),
			h(DFL.ButtonItem,{layout:"below",label:"All colours",description:"Puts every colour back.",onClick(){}},"Put back")));
}`;
const pack = source => `(()=>{const R=SP_REACT,h=R.createElement;${source};return {content:h(Panel)};})`;
/* A list that shows a picture of the choice in two lines, and rows with more than one control. */
const DRAWN = `function Panel(){
	const [look,setLook]=R.useState(1),names=["Morning","Evening light"];
	return h(DFL.PanelSection,{title:"Looks"},
		h(DFL.Dropdown,{menuLabel:"Look",selectedOption:look,onChange:o=>setLook(o.data),rgOptions:names.map((label,data)=>({label,data})),
			renderButtonValue:()=>h("div",null,h("b",null,names[look]),h("div",null,"Warm, with soft edges"))}),
		h(DFL.Field,{label:"Order",childrenContainerWidth:"max"},h(DFL.DialogButton,null,"Up"),h(DFL.DialogButton,null,"Down")));
}`;

/* The made-up plugin in Framey's own window, as Decky support puts it there. */
async function start(page, size, source = PAGE, first = "Strength of the effect") {
	page.problems = [];
	page.on("pageerror", error => page.problems.push(error.message));
	await open(page);
	await page.setViewportSize({ width: size[0], height: size[1] });
	await expect(page.locator(".fyh-row").first()).toBeVisible();
	await page.addScriptTag({
		content: compatSource() + "\nwindow.make=[createFrameyDeckyHost,createFrameyViewRuntime,createFrameyDeckyMenus];",
	});
	await page.evaluate(async source => {
		const [createHost, createViewRuntime, createMenus] = window.make;
		let ready;
		const done = new Promise(resolve => (ready = resolve));
		window.Framey._k("test-token")
			.bind("mine", "mine-token", { name: "Mine" })
			.register({
				render(box) {
					const host = createHost(
						{ call: async () => null, events: { on: () => () => {} }, cleanup: () => () => {} },
						{ name: "Mine", nativeRoutes: true, createViewRuntime, createMenus },
					);
					ready(host.load(source, "iife", box));
				},
			});
		window.Framey.open("mine");
		await done;
	}, pack(source));
	const inside = page.frameLocator("iframe[title]");
	await expect(inside.getByText(first)).toBeVisible();
	return inside;
}

for (const size of [
	[536, 561],
	[488, 493],
	[382, 420],
]) {
	const name = size.join("x");

	test(`every word can be read and every control pressed on ${name}`, async ({ page }) => {
		const inside = await start(page, size);
		if (shots) {
			mkdirSync(shots, { recursive: true });
			const parts = [0, 1, 2];
			for (const part of parts) {
				await inside.locator("html").evaluate((e, y) => e.scrollTo(0, y), part * (size[1] - 160));
				await page.screenshot({ path: resolve(shots, `decky-inputs-${name}-${part}.png`) });
			}
		}
		const seen = await inside.locator("main").evaluate(main => {
			const all = [...main.querySelectorAll("label,button,select,input,small,.fy-decky-value,.fy-decky-mark")].filter(
					node => getComputedStyle(node).visibility === "visible" && !node.querySelector("input,select"),
				),
				boxes = all.map(node => {
					const { left, top, right, bottom } = node.getBoundingClientRect();
					return { left, top, right, bottom, what: node.textContent.slice(0, 40) || node.type };
				}),
				width = main.ownerDocument.documentElement.clientWidth,
				faults = [];
			for (const [i, one] of boxes.entries()) {
				if (one.left < 0 || one.right > width + 0.5) faults.push("outside: " + one.what);
				for (const two of boxes.slice(i + 1))
					if (
						one.left < two.right - 0.5 &&
						two.left < one.right - 0.5 &&
						one.top < two.bottom - 0.5 &&
						two.top < one.bottom - 0.5
					)
						faults.push(one.what + " over " + two.what);
			}
			for (const node of main.querySelectorAll("button,select,input"))
				if (node.getBoundingClientRect().height < 39.5) faults.push("small: " + (node.textContent || node.type));
			return faults;
		});
		expect(seen).toEqual([]);
		expect(page.problems).toEqual([]);
	});
}

test("a press on a mark's word goes there, and the way back appears without moving anything", async ({ page }) => {
	const inside = await start(page, [536, 561]);
	const strength = inside.getByRole("slider", { name: "Strength of the effect" });
	await inside.locator(".fy-decky-mark", { hasText: "Strong" }).click();
	await expect(strength).toHaveAttribute("aria-valuetext", "Strong");
	const text = inside.getByRole("slider", { name: "Size of the text" }),
		back = inside.getByRole("button", { name: "Reset to 100 %" });
	await expect(back).toBeVisible();
	const before = await text.boundingBox();
	await back.click();
	await expect(text).toHaveAttribute("aria-valuetext", "100 %");
	await expect(back).toBeHidden();
	await expect(text).toBeFocused();
	expect(await text.boundingBox()).toEqual(before);
	expect(page.problems).toEqual([]);
});

test("a mark stands where the handle stops", async ({ page }) => {
	const inside = await start(page, [536, 561]);
	const slider = inside.getByRole("slider", { name: "Look ahead" });
	const ticks = inside.locator("div:has(> input[type=range])", { has: slider }).locator(".fy-decky-tick");
	await expect(ticks).toHaveCount(16);
	for (const i of [0, 1, 7, 14, 15]) {
		const mark = await ticks.nth(i).boundingBox(),
			track = await slider.boundingBox();
		await slider.click({ position: { x: mark.x + mark.width / 2 - track.x, y: track.height / 2 } });
		await expect(slider).toHaveValue(String(i * 3));
	}
});

for (const size of [
	[536, 561],
	[382, 420],
])
	test(`a list that shows a picture looks like a list, and two buttons share a row on ${size.join("x")}`, async ({
		page,
	}) => {
		const inside = await start(page, size, DRAWN, "Warm, with soft edges");
		if (shots) {
			mkdirSync(shots, { recursive: true });
			await page.screenshot({ path: resolve(shots, `decky-inputs-drawn-${size.join("x")}.png`) });
		}
		const list = inside.getByRole("combobox", { name: "Look" }),
			box = await list.boundingBox(),
			words = await inside.locator("div:has(> b)").boundingBox(),
			arrow = await inside.locator(".fy-decky-arrow").boundingBox();
		expect(words.y, "Both lines stand inside the list").toBeGreaterThanOrEqual(box.y);
		expect(words.y + words.height).toBeLessThanOrEqual(box.y + box.height + 0.5);
		expect(arrow.x).toBeGreaterThan(box.x + box.width / 2);
		expect(words.x + words.width, "The arrow stands beside the words").toBeLessThanOrEqual(arrow.x);
		expect(arrow.x + arrow.width).toBeLessThanOrEqual(box.x + box.width);
		await list.selectOption("Morning");
		await expect(inside.locator("b")).toHaveText("Morning");
		const [up, down] = await Promise.all(
			["Up", "Down"].map(name => inside.locator("button", { hasText: name }).boundingBox()),
		);
		expect([down.y, down.x > up.x]).toEqual([up.y, true]);
		expect(page.problems).toEqual([]);
	});

test("the arrow keys reach all of them, and change a value on a plugin's page as in Framey 1.0", async ({ page }) => {
	const inside = await start(page, [536, 561]);
	const now = () =>
		page.evaluate(() => {
			const e = window.Framey._k("test-token").move.active();
			return e.getAttribute("aria-label") || e.labels?.[0]?.querySelector("span")?.textContent || e.textContent;
		});
	const strength = inside.getByRole("slider", { name: "Strength of the effect" });
	await strength.focus();
	await page.keyboard.press("ArrowRight");
	await expect(strength).toHaveAttribute("aria-valuetext", "Strong");
	await page.keyboard.press("ArrowDown"); // Up and down count there, too: fy-move.js leaves them to the field.
	await expect(strength).toHaveAttribute("aria-valuetext", "Balanced");
	/* Every control that a person needs is one the stick can reach. */
	const reached = await page.evaluate(() => {
		const { move } = window.Framey._k("test-token");
		return move
			.controls()
			.filter(e => e.ownerDocument !== document)
			.map(
				e =>
					e.localName +
					(e.type && e.localName === "input" ? " " + e.type : "") +
					" " +
					(e.localName === "button" ? e.textContent : ""),
			);
	});
	expect(reached.map(words => words.trim())).toEqual(
		expect.arrayContaining([
			"input range",
			"button Reset to 100 %",
			"input number",
			"select",
			"input text",
			"button Clear",
			"button Put back",
		]),
	);
	expect(reached.length).toBe(10);
	await inside.locator("select").focus();
	await page.keyboard.press("ArrowDown");
	await expect(inside.locator("select")).toHaveValue("0");
	await inside.getByRole("button", { name: "Clear" }).press("Enter");
	await expect(inside.getByRole("textbox", { name: "Name" })).toHaveValue("");
	await expect(inside.getByRole("textbox", { name: "Name" })).toBeFocused();
	expect(await now()).toBe("Name");
	expect(page.problems).toEqual([]);
});
