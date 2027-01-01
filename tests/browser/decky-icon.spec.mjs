import { test, expect } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { compatSource } from "../js/decky-compat-source.cjs";

const root = resolve(import.meta.dirname, "../..");
/* Opens a made-up plugin whose icon is this expression, and says what picture Framey gets of it. */
async function drawn(page, icon, before = "") {
	page.problems = [];
	page.asked = [];
	page.on("pageerror", error => page.problems.push(error.message));
	page.on("console", line => page.problems.push(line.text()));
	await page.route("**/*", route => {
		if (route.request().url() === "https://framey.test/")
			return route.fulfill({ contentType: "text/html", body: '<!doctype html><div id="panel"></div>' });
		page.asked.push(route.request().url());
		return route.abort();
	});
	await page.goto("https://framey.test/");
	await page.addScriptTag({
		content: compatSource() + "\nwindow.make=[createFrameyDeckyHost,createFrameyViewRuntime];",
	});
	return page.evaluate(async source => {
		const [createHost, createViewRuntime] = window.make;
		const host = createHost(
			{ call: async () => null, events: { on: () => () => {} }, cleanup: () => () => {} },
			{ name: "Example", createViewRuntime },
		);
		const early = await host.icon();
		await host.load(source, "iife", document.getElementById("panel"));
		const inner = document.querySelector("iframe").contentDocument,
			page = () => inner.body.innerHTML,
			was = page(),
			picture = await host.icon(),
			{ panel, errors } = host.status();
		return { early, picture, panel, errors, same: page() === was };
	}, `(()=>{const R=SP_REACT,h=R.createElement;window.count=0;${before};return {content:h("p",null,"Page"),icon:${icon}};})`);
}
/* The size of a picture, and how it looks at some points: red, green, blue and how solid. */
const look = (page, url, points) =>
	page.evaluate(
		async ([url, points]) => {
			const image = new Image();
			image.src = url;
			await image.decode();
			const canvas = document.createElement("canvas");
			canvas.width = image.naturalWidth;
			canvas.height = image.naturalHeight;
			const pen = canvas.getContext("2d", { willReadFrequently: true });
			pen.drawImage(image, 0, 0);
			return [canvas.width, canvas.height, ...points.map(([x, y]) => [...pen.getImageData(x, y, 1, 1).data])];
		},
		[url, points],
	);
const pictures = () =>
	readFileSync(resolve(root, "fy-pictures.js"), "utf8")
		.replace("__FY", "window.Framey")
		.replace('typeof __fyt === "string" ? __fyt : ""', '""')
		.replace("core.pictures = ", "window.pictures = ");
const quiet = page => {
	expect(page.asked).toEqual([]);
	expect(page.problems).toEqual([]);
};
const WHITE = [255, 255, 255, 255],
	CLEAR = [0, 0, 0, 0];

test("an icon in the usual form becomes a white picture with room around it", async ({ page }) => {
	const { early, picture, panel, errors, same } = await drawn(
		page,
		"h(Icon)",
		`const Icon=()=>h("svg",{stroke:"currentColor",fill:"currentColor",strokeWidth:"0",viewBox:"0 0 24 24",height:"1em",
			width:"1em",xmlns:"http://www.w3.org/2000/svg"},h("path",{d:"M0 0h24v24H0z",fill:"none"}),h("g",null,h("path",{d:"M2 2h20v20H2z"})))`,
	);
	expect(early, "Nothing of the plugin runs for its icon before its page is open").toBe("");
	expect(picture).toMatch(/^data:image\/png;base64,/);
	expect(picture.length).toBeLessThan(20000);
	expect(
		await look(page, picture, [
			[76, 76],
			[40, 40],
			[20, 76],
			[4, 4],
		]),
	).toEqual([152, 152, WHITE, WHITE, CLEAR, CLEAR]);
	expect([panel, errors, same]).toEqual(["mounted", [], true]);
	quiet(page);
});

test("only the plain shapes come along: nothing runs, nothing is fetched", async ({ page }) => {
	const { picture, panel } = await drawn(
		page,
		`h("svg",{viewBox:"0 0 10 10",onLoad:()=>parent.ran=1,style:{background:"url(https://elsewhere.test/a.png)"},
			dangerouslySetInnerHTML:{__html:PARTS}})`,
		`const PARTS='<script>parent.ran=2</'+'script><image href="https://elsewhere.test/b.png" width="10" height="10"/>'+
			'<foreignObject width="10" height="10"><img xmlns="http://www.w3.org/1999/xhtml" src="x:" onerror="parent.ran=3"/></foreignObject>'+
			'<style>rect{fill:url(https://elsewhere.test/c.svg#a)}</style><use href="https://elsewhere.test/d.svg#a"/>'+
			'<animate attributeName="x" onbegin="parent.ran=4"/>'+
			'<rect width="5" height="10" fill="#f00" onclick="parent.ran=5"/><rect x="5" width="5" height="10" fill="url(#g)"/>'`,
	);
	expect(
		await look(page, picture, [
			[40, 76],
			[4, 4],
		]),
	).toEqual([152, 152, [255, 0, 0, 255], CLEAR]);
	expect(panel).toBe("mounted");
	expect(await page.evaluate(() => new Promise(done => setTimeout(() => done(window.ran), 200)))).toBe(undefined);
	/* The plugin's own frame may try to load its pictures, and its rules stop that. Framey's page asks for nothing. */
	expect(page.asked).toEqual([]);
});

test("gradients and masks of the drawing come along, but no mask inside a mask", async ({ page }) => {
	const { picture } = await drawn(
		page,
		`h("svg",{viewBox:"0 0 10 10"},h("defs",null,
			h("linearGradient",{id:"g:1"},h("stop",{offset:"0",stopColor:"#00f"}),h("stop",{offset:"1",stopColor:"#00f"})),
			h("mask",{id:"m"},h("rect",{width:5,height:10,fill:"#fff",mask:"url(#m)"}))),
			h("rect",{width:10,height:10,fill:"url(#g:1)",mask:"url(#m)"}))`,
	);
	expect(
		await look(page, picture, [
			[40, 76],
			[110, 76],
		]),
	).toEqual([152, 152, [0, 0, 255, 255], CLEAR]);
	quiet(page);
});

test("an icon that is a picture of the plugin is painted as it is", async ({ page }) => {
	const { picture } = await drawn(
		page,
		`h("img",{src:made})`,
		`const canvas=document.createElement("canvas");canvas.width=40;canvas.height=20;const pen=canvas.getContext("2d");
			pen.fillStyle="#0f0";pen.fillRect(0,0,40,20);const made=canvas.toDataURL()`,
	);
	expect(
		await look(page, picture, [
			[76, 76],
			[76, 40],
		]),
	).toEqual([152, 152, [0, 255, 0, 255], CLEAR]);
	quiet(page);
});

test("the list takes the drawing that Framey read from the plugin's text", async ({ page }) => {
	await page.route("**/*", route => route.fulfill({ contentType: "text/html", body: "<!doctype html>" }));
	await page.goto("https://framey.test/");
	const svg =
		'<svg xmlns="http://www.w3.org/2000/svg" width="152" height="152"><rect width="152" height="152" fill="#f00"/></svg>';
	const shown = await page.evaluate(
		async ([source, url]) => {
			window.Framey = { _k: () => ({ ended: () => false, plugins: () => [], call: async () => ({ url }) }) };
			(0, eval)(source);
			const tile = document.createElement("span");
			document.body.append(tile);
			window.pictures.dress(tile, { id: "clock", version: "1", icon: "decky-icon.png" });
			while (!tile.dataset.shown && !tile.querySelector("img")) await new Promise(requestAnimationFrame);
			return tile.querySelector("img").src;
		},
		[pictures(), "data:image/svg+xml;base64," + Buffer.from(svg).toString("base64")],
	);
	expect(shown).toMatch(/^data:image\/webp/);
	const [, , [red, green, blue]] = await look(page, shown, [[76, 76]]);
	expect(red > 240 && green < 20 && blue < 20).toBe(true);
});

test("very fine dashes do not hold up Framey's window: the line is drawn whole", async ({ page }) => {
	const { picture, panel } = await drawn(
		page,
		`h("svg",{viewBox:"0 0 100 100",fill:"none",stroke:"currentColor",strokeWidth:"20"},Array.from({length:40},(_,key)=>
			h("circle",{key,cx:50,cy:50,r:40,strokeDasharray:"0.0001",strokeDashoffset:"1"})))`,
	);
	/* The ring is as white as a line without dashes; with them it would be half as strong. */
	expect(
		await look(page, picture, [
			[36, 76],
			[76, 76],
		]),
	).toEqual([152, 152, WHITE, CLEAR]);
	expect(panel).toBe("mounted");
	quiet(page);
});

for (const [what, icon, before] of [
	["no icon", "undefined"],
	["words for an icon", `"icon.png"`],
	["a letter", `h("span",null,"A")`],
	["an address of a picture", `h("img",{src:"https://elsewhere.test/a.png"})`],
	["a part that breaks", "h(Bad)", `const Bad=()=>{throw new Error("broken")}`],
	["a drawing that is empty", `h("svg",{viewBox:"0 0 10 10"})`],
	["a drawing without a size", `h("svg",null,h("path",{d:"M0 0h9v9z"}))`],
	[
		"far too many shapes",
		`h("svg",{viewBox:"0 0 9 9"},Array.from({length:400},(_,key)=>h("rect",{key,width:9,height:9})))`,
	],
	["a path without an end", `h("svg",{viewBox:"0 0 9 9"},h("path",{d:"M0 0h9v9z".repeat(20000)}))`],
])
	test(`${what} gives no picture, and the page goes on`, async ({ page }) => {
		const { picture, panel, errors, same } = await drawn(page, icon, before);
		expect([picture, panel, errors, same]).toEqual(["", "mounted", [], true]);
		expect(page.asked).toEqual([]);
	});

test("in the list it stands on the plugin's own colour, beside the name", async ({ page }) => {
	const { picture } = await drawn(
		page,
		`h("svg",{viewBox:"0 0 24 24",fill:"none",stroke:"currentColor",strokeWidth:"2"},h("circle",{cx:12,cy:12,r:9}),h("path",{d:"M12 7v5l3 3"}))`,
	);
	await page.evaluate(
		([source, picture]) => {
			window.Framey = {
				_k: () => ({ ended: () => false, plugins: () => [], call: async () => ({ url: picture }) }),
			};
			(0, eval)(source);
			document.body.style.cssText = "margin:0;background:#12121c;color:#fff;font:18px system-ui";
			document.body.innerHTML = "<div style='display:flex;align-items:center;gap:14px;padding:16px'></div>";
			const tile = document.createElement("span");
			tile.textContent = "C";
			tile.style.cssText =
				"display:grid;place-items:center;width:56px;height:56px;border-radius:14px;background:#7565dd;font-size:26px";
			document.body.firstChild.append(tile, "Made-up clock");
			window.pictures.dress(tile, { id: "clock", version: "1", icon: "decky-icon.png" });
		},
		[pictures(), picture],
	);
	await expect(page.locator("span[data-shown] > img")).toBeVisible();
	expect(await page.locator("span > img").evaluate(image => [image.width, image.height])).toEqual([56, 56]);
	if (process.env.FRAMEY_SHOTS) {
		mkdirSync(process.env.FRAMEY_SHOTS, { recursive: true });
		await page.screenshot({
			path: resolve(process.env.FRAMEY_SHOTS, "decky-icon.png"),
			clip: { x: 0, y: 0, width: 260, height: 90 },
		});
	}
});
