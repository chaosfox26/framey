import { test, expect } from "@playwright/test";
import { compatSource } from "../js/decky-compat-source.cjs";
// The actions of a controller's buttons, reached with a real pointer: small tiles, a page's edge, a dialog.
const SOURCE = `export default () => {
	const said = parent.said, R = SP_REACT, h = R.createElement;
	const tile = name => h(DFL.DialogButton, { key: name, style: { width: 150, height: 60 }, onClick: () => said.push("open " + name),
		onSecondaryButton: () => said.push("delete " + name), onSecondaryActionDescription: "Delete " + name }, name);
	const dialog = () => DFL.showModal(h(DFL.ModalRoot, null, h(DFL.DialogButton, { onOptionsButton: () => said.push("inside") }, "In the dialog")));
	return { content: h(DFL.Focusable, { id: "all", onMenuButton: dialog, onMenuActionDescription: "Open a dialog" },
		h("div", { id: "tiles", style: { display: "flex", flexWrap: "wrap", gap: 8 } }, ["One", "Two", "Three", "Four", "Five", "Six"].map(tile)),
		h(DFL.ToggleField, { label: "Night", checked: false, onChange: () => said.push("switched"), onSecondaryButton: () => said.push("reset"), onSecondaryActionDescription: "Reset" }),
		h("p", { id: "words" }, "Some words"), h("div", { style: { height: 900 } })) };
};`;

/* A plugin's page as wide as Framey's window, in a real host. `window.said` is what it wrote down. */
async function open(page, source, width = 582, height = 460) {
	await page.setViewportSize({ width, height });
	await page.route("**/*", route =>
		route.request().url() === "https://framey.test/"
			? route.fulfill({
					contentType: "text/html",
					body: `<!doctype html><body style="margin:0"><div id="panel" style="height:${height}px"></div>`,
				})
			: route.abort(),
	);
	await page.goto("https://framey.test/");
	await page.addScriptTag({
		content:
			compatSource() +
			"\nwindow.made=[createFrameyDeckyHost,createFrameyViewRuntime,createFrameyDeckyMenus];window.said=[];",
	});
	await page.evaluate(async source => {
		const [makeHost, createViewRuntime, createMenus] = window.made;
		const api = { call: async () => null, cleanup() {}, events: { on: () => () => {} } };
		window.host = makeHost(api, { name: "Example", nativeRoutes: true, createViewRuntime, createMenus });
		await window.host.load(source, "esm", document.getElementById("panel"));
	}, source);
}

test("a pointer reaches every action, and nothing on the page moves for it", async ({ page }, info) => {
	await open(page, SOURCE, 488, 493);
	const frame = page.frameLocator("iframe"),
		more = frame.getByRole("button", { name: "More actions" }),
		tile = name => frame.getByRole("button", { name, exact: true });
	const places = () =>
		frame
			.locator("#tiles")
			.evaluate(box => [...box.children].map(each => JSON.stringify(each.getBoundingClientRect())));
	const before = await places();

	for (const name of ["Two", "Three", "Six"]) {
		await tile(name).hover();
		const box = await more.boundingBox();
		expect(box.x >= 0 && box.y >= 0 && box.x + box.width <= 488, "whole and in sight").toBe(true);
		expect(Math.min(box.width, box.height)).toBeGreaterThanOrEqual(48);
		expect(await places()).toEqual(before);
		const at = await tile(name).boundingBox();
		expect(box.x >= at.x && box.x + box.width <= at.x + at.width + 1, "on its own tile, not on the next").toBe(true);
		// The way a hand goes: from the middle of the tile to the button, over what lies between.
		await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 12 });
		if (name === "Two") await page.screenshot({ path: info.outputPath("more.png") });
		await more.click();
		if (name === "Two") await page.screenshot({ path: info.outputPath("menu.png") });
		await expect(frame.getByRole("menuitem", { name: "Open a dialog" })).toBeVisible();
		await frame.getByRole("menuitem", { name: "Delete " + name }).click();
	}
	await tile("Five").click();
	expect(await page.evaluate(() => window.said)).toEqual(["delete Two", "delete Three", "delete Six", "open Five"]);

	const night = await frame.getByText("Night").boundingBox();
	await page.mouse.move(night.x + 4, night.y + night.height / 2, { steps: 5 });
	await expect(more).toBeVisible();
	await frame.getByRole("checkbox").click(); // Not covered by the small button.
	await more.click();
	await frame.getByRole("menuitem", { name: "Reset" }).click();
	expect(await page.evaluate(() => window.said.slice(-2))).toEqual(["switched", "reset"]);

	await frame.locator("#words").hover();
	await more.click();
	await frame.getByRole("menuitem", { name: "Open a dialog" }).click();
	await tile("In the dialog").hover();
	await more.click();
	await frame.getByRole("menuitem", { name: "Y button" }).click();
	expect(await page.evaluate(() => window.said.at(-1))).toBe("inside");
	const { unsupported, errors } = await page.evaluate(() => window.host.status());
	expect([unsupported.filter(name => name.startsWith("DFL.")), errors]).toEqual([[], []]);
});

/* A page made of `content`, with `small` buttons of 40 x 40 that write down their name. */
const made = content => `export default () => {
	const said = parent.said, R = SP_REACT, h = R.createElement, act = name => () => { said.push(name); };
	const small = (name, more) => h(DFL.DialogButton, { key: name, style: { width: 40, height: 40, minWidth: 0, padding: 0, flex: "none" }, onClick: act(name), ...more }, name);
	return { content: ${content} };
};`;
const at = place => `{ style: { position: "absolute", ${place} } }`;
const corners = ["top:0,left:0", "top:0,right:0", "bottom:0,left:0", "bottom:0,right:0"];
const around = handler =>
	made(`h(DFL.Focusable, { ${handler}: act("page"), style: { position: "relative", height: 440 } },
		${corners.map((place, n) => `h("div", ${at(place)}, small("s${n}"))`).join()}, h("p", { style: { padding: 80 } }, "Words"))`);

/* Presses the middle of each small button after resting on it, as a hand does. */
async function pressEach(page, names) {
	const frame = page.frameLocator("iframe"),
		more = frame.getByRole("button", { name: "More actions" });
	for (const name of names) {
		const button = frame.getByRole("button", { name, exact: true }),
			box = await button.boundingBox();
		await page.mouse.move(box.x + 20, box.y + 20, { steps: 4 });
		if (await more.count()) {
			const its = await more.boundingBox();
			const apart =
				its.x >= box.x + box.width ||
				its.x + its.width <= box.x ||
				its.y >= box.y + box.height ||
				its.y + its.height <= box.y;
			expect(apart, `the button on ${name} covers none of it`).toBe(true);
		}
		await page.mouse.click(box.x + 20, box.y + 20);
		expect(await page.evaluate(() => window.said.at(-1))).toBe(name);
	}
	return more;
}

for (const handler of ["onMenuButton", "onCancel"])
	test(`small buttons in every corner stay in reach, with ${handler} around the page`, async ({ page }) => {
		await open(page, around(handler));
		const more = await pressEach(page, ["s0", "s1", "s2", "s3"]);
		await more.click();
		await page.frameLocator("iframe").getByRole("menuitem").first().click();
		expect(await page.evaluate(() => window.said.at(-1))).toBe("page");
	});

for (const top of [0, 12, 20])
	test(`small buttons ${top} px from the top stay in reach`, async ({ page }) => {
		const own = name =>
			`small("${name}", { onOptionsButton: act("more ${name}"), onOptionsActionDescription: "More" })`;
		await open(
			page,
			made(`h("div", { style: { paddingTop: ${top} } },
				h(DFL.Focusable, { id: "row", style: { display: "flex", gap: 4 }, onOptionsButton: act("row") }, small("a"), small("b"), small("c")),
				h("p", null, "Words"), h("div", { style: { display: "flex", gap: 4 } }, ${own("d")}, ${own("e")}, ${own("f")}))`),
		);
		const more = await pressEach(page, ["a", "b", "c", "d", "e", "f"]);
		const frame = page.frameLocator("iframe"),
			box = await more.boundingBox();
		await page.mouse.move(box.x + 24, box.y + 24, { steps: 12 }); // The way there leads past nothing else.
		await more.click();
		await frame.getByRole("menuitem", { name: "More" }).click();
		expect(await page.evaluate(() => window.said.at(-1))).toBe("more f");
	});

test("where there is no room beside small buttons, none of them is covered", async ({ page }) => {
	const names = Array.from({ length: 140 }, (_, n) => "n" + n);
	await open(
		page,
		made(`h("div", { style: { display: "flex", flexWrap: "wrap", width: 560 } },
			${JSON.stringify(names)}.map(name => small(name, { onOptionsButton: act("more " + name) })))`),
	);
	await pressEach(page, ["n0", "n13", "n30", "n75"]);
	const frame = page.frameLocator("iframe");
	await frame.getByRole("button", { name: "n30", exact: true }).click({ button: "right" });
	await frame.getByRole("menuitem", { name: "Y button" }).click();
	expect(await page.evaluate(() => window.said.at(-1))).toBe("more n30");
});

test("what only listens for a press is not covered either", async ({ page }) => {
	await open(
		page,
		made(`h(DFL.Focusable, { onMenuButton: act("page"), style: { position: "relative", height: 300 } },
			h("div", { role: "img", "aria-label": "gear", onClick: act("gear"), style: { position: "absolute", top: 0, right: 0, width: 30, height: 30 } }))`),
	);
	const gear = page.frameLocator("iframe").getByLabel("gear");
	await gear.hover();
	await gear.click({ timeout: 2000 });
	expect(await page.evaluate(() => window.said)).toEqual(["gear"]);
});

test("a button that arrives where the small button stands is free once the pointer moves", async ({ page }) => {
	await open(
		page,
		made(`h(() => { const [late, set] = R.useState(false); parent.come = () => set(true);
			return h(DFL.Focusable, { onMenuButton: act("page"), style: { position: "relative", height: 400 } }, h("p", null, "Words"),
				late && h("div", ${at("top:0,right:0")}, small("late"))); })`),
	);
	const frame = page.frameLocator("iframe");
	await frame.getByText("Words").hover();
	await expect(frame.getByRole("button", { name: "More actions" })).toBeVisible();
	await page.evaluate(() => window.come());
	await expect(frame.getByRole("button", { name: "late" })).toBeVisible();
	await page.mouse.move(300, 300);
	await page.mouse.move(300, 20, { steps: 4 });
	await pressEach(page, ["late"]);
});

test("a page with a thousand parts answers the pointer at once", async ({ page }) => {
	await open(
		page,
		made(
			`h(DFL.Focusable, { onMenuButton: act("page") }, Array.from({ length: 1000 }, (_, n) => small("n" + n, { onOptionsButton: act("more") })))`,
		),
	);
	const each = await page
		.frameLocator("iframe")
		.locator("body")
		.evaluate(body => {
			const all = [...body.querySelectorAll("button")].slice(0, 20),
				began = performance.now();
			for (const node of all) node.dispatchEvent(new PointerEvent("pointerover", { bubbles: true }));
			return (performance.now() - began) / all.length;
		});
	console.log("ms for each part pointed at: " + each.toFixed(1));
	expect(each).toBeLessThan(150); // 10 to 28 measured, on a busy headset at half speed.
});

test("the small button waits for a pointer on its way there, over the row around its control", async ({ page }) => {
	const row = `n => h(DFL.Field, { key: n, label: "Row " + n, focusable: true, onOptionsButton: act("row " + n), onOptionsActionDescription: "Of the row" },
		small("b" + n, { onSecondaryButton: act("button " + n), onSecondaryActionDescription: "Of the button" }))`;
	await open(page, made(`h("div", null, [1, 2, 3, 4].map(${row}))`));
	const frame = page.frameLocator("iframe"),
		more = frame.getByRole("button", { name: "More actions" });
	for (const n of [1, 2, 3, 4]) {
		const its = await frame.getByText("b" + n, { exact: true }).boundingBox();
		await page.mouse.move(its.x + 20, its.y + 20, { steps: 5 });
		const box = await more.boundingBox();
		await page.mouse.move(box.x + 24, box.y + 24, { steps: 40 }); // Slowly, over all that lies between.
		await page.mouse.down();
		await page.mouse.up();
		await frame.getByRole("menuitem", { name: "Of the button" }).click({ timeout: 2000 });
		expect(await page.evaluate(() => window.said.at(-1))).toBe("button " + n);
		// The row's own list is still there for who points at the row.
		await frame.getByText("Row " + n, { exact: true }).hover();
		await more.click();
		await frame.getByRole("menuitem", { name: "Of the row" }).click({ timeout: 2000 });
		expect(await page.evaluate(() => window.said.at(-1))).toBe("row " + n);
	}
});

test("a list never belongs to another row than the one its button stands on", async ({ page }) => {
	const row = `name => h(DFL.Field, { key: name, label: name, focusable: true, onSecondaryButton: act("delete " + name), onSecondaryActionDescription: "Delete" })`;
	await open(
		page,
		made(
			`h(() => { const [rows, set] = R.useState(["A", "B"]); parent.come = () => set(["New", ...rows]); return h("div", null, rows.map(${row})); })`,
		),
	);
	const frame = page.frameLocator("iframe"),
		more = frame.getByRole("button", { name: "More actions" }),
		on = async name => {
			const its = await more.boundingBox(),
				box = await frame
					.locator("label,div")
					.filter({ hasText: new RegExp(`^${name}$`) })
					.first()
					.boundingBox();
			return its.y + 24 >= box.y && its.y + 24 <= box.y + box.height;
		};
	await frame.getByText("A", { exact: true }).hover();
	const first = await more.boundingBox();
	await page.mouse.move(first.x + 24, first.y + 24, { steps: 4 });
	await page.evaluate(() => window.come());
	await expect(frame.getByText("New", { exact: true })).toBeVisible();
	await page.mouse.click(first.x + 24, first.y + 24);
	await expect(frame.getByRole("menuitem")).toHaveCount(0);
	expect(await page.evaluate(() => window.said)).toEqual([]);
	expect(await on("New")).toBe(false);
	await more.click();
	await frame.getByRole("menuitem", { name: "Delete" }).click();
	expect(await page.evaluate(() => window.said)).toEqual(["delete A"]);
});
