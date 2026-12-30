import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
/* The repair card alone in a page, as when nothing else of Framey works. Only a browser can make a real press. */
const source = readFileSync(resolve(import.meta.dirname, "../../fy-rescue.js"), "utf8")
	.trim()
	.replace(/;$/, "");
const CARD = {
	problem: "Its window cannot open because this part of it is damaged: fy_made_up.",
	token: "made-up-key",
	previous: true,
	mark: "first",
};
const REPAIR = "Repair Framey",
	BACK = "Use previous version";
let calls;
const open = async (page, trusted) => {
	calls = [];
	await page.setViewportSize({ width: 800, height: 720 });
	await page.route("**/*", route =>
		route.request().url() === "https://framey.test/"
			? route.fulfill({ contentType: "text/html", body: "<!doctype html><html><body><p>Steam</p></body></html>" })
			: route.abort(),
	);
	await page.exposeFunction("fyCall", raw => void calls.push(JSON.parse(raw)));
	await page.goto("https://framey.test/");
	await page.evaluate(source + "(" + JSON.stringify({ ...CARD, trusted }) + ")");
};
const button = (page, name) => page.getByRole("button", { name, exact: true });
const byScript = (page, name) => button(page, name).evaluate(e => e.click());

test("a mouse press and a key press start a repair, a script does not", async ({ page }) => {
	await open(page, "require");
	await byScript(page, REPAIR);
	await expect(page.getByRole("status")).toHaveText(
		"Nothing was started. If you did press the button, use the Framey App to repair Framey.",
	);
	expect(calls).toEqual([]);
	await button(page, REPAIR).click();
	await expect.poll(() => calls.length).toBe(1);
	expect(calls[0]).toMatchObject({ gen: "rescue", method: "loader_update", t: CARD.token });
	await button(page, BACK).focus();
	await page.keyboard.press("Enter");
	await expect.poll(() => calls.length).toBe(2);
	expect(calls[1].method).toBe("loader_roll");
	await byScript(page, BACK);
	expect(await page.evaluate(() => document.documentElement.outerHTML)).not.toContain(CARD.token);
	expect(calls.length).toBe(2);
});

test("on its usual setting the card refuses scripts after any press in the page, also one from before it came", async ({
	page,
}) => {
	await open(page, "auto");
	await page.evaluate(() => document.getElementById("framey-rescue").remove());
	await page.getByText("Steam", { exact: true }).click();
	await page.evaluate(source + "(" + JSON.stringify({ ...CARD, trusted: "auto" }) + ")");
	await byScript(page, REPAIR);
	await expect(page.getByRole("status")).toHaveText(/^Nothing was started/);
	expect(calls).toEqual([]);
	await button(page, REPAIR).click();
	await expect.poll(() => calls.length).toBe(1);
});

/* The service's own way in: the debugging connection adds the line and draws the card, which counts as no press. */
const connect = async (page, heard) => {
	const line = await page.context().newCDPSession(page);
	line.on("Runtime.bindingCalled", event => heard.push(JSON.parse(event.payload).method));
	await line.send("Runtime.addBinding", { name: "fyCall" });
	await line.send("Runtime.evaluate", {
		expression: source + "(" + JSON.stringify({ ...CARD, trusted: "auto" }) + ")",
	});
	return line;
};
test("the card still reaches the service after the connection broke and came back", async ({ page }) => {
	await page.route("**/*", route => route.fulfill({ contentType: "text/html", body: "<!doctype html><p>Steam</p>" }));
	await page.goto("https://framey.test/");
	const before = [],
		after = [];
	const line = await connect(page, before);
	const card = await page.locator("#framey-rescue").elementHandle();
	await line.detach();
	await connect(page, after);
	expect(await card.evaluate(e => e.isConnected), "it is still the same card").toBe(true);
	await button(page, REPAIR).click();
	await expect.poll(() => after).toEqual(["loader_update"]);
	expect(before).toEqual([]);
	await expect(page.getByRole("status")).toHaveText(/^Repairing\./);
});

/* Both windows' widths, and the longest names there are. */
for (const width of [800, 540])
	for (const [what, more] of [
		["damage", { plain: true }],
		["damage, with Framey 1.0.1 to go back to", { plain: true, previous: false, first: "1.0.1" }],
		["a plugin", { plain: true, doubt: true, problem: "A plugin may be in the way." }],
	])
		test(`the card about ${what} fits a page ${width} wide, with every button whole`, async ({ page }) => {
			await open(page, "auto");
			await page.setViewportSize({ width, height: 720 });
			await page.evaluate(source + "(" + JSON.stringify({ ...CARD, ...more, mark: "more", trusted: "auto" }) + ")");
			const card = page.locator("#framey-rescue");
			await expect(button(page, "Start without plugins")).toBeVisible();
			const look = e => {
				const frame = e.getBoundingClientRect(),
					rects = [...e.querySelectorAll("button")]
						.filter(b => b.checkVisibility())
						.map(b => [b.textContent, b.getBoundingClientRect(), b]);
				const found = frame.top < 0 || frame.bottom > innerHeight ? ["the card is cut off"] : [];
				rects.forEach(([name, r, b], i) => {
					if (r.height < 48 || b.scrollWidth > b.clientWidth) found.push("small or cut: " + name);
					if (r.right > frame.right - 12 || r.bottom > frame.bottom - 12) found.push("outside: " + name);
					rects.slice(i + 1).forEach(([other, s]) => {
						const apart = s.left - r.right >= 8 || r.left - s.right >= 8 || s.top - r.bottom >= 8;
						if (!apart) found.push("too close: " + name + " / " + other);
					});
				});
				return found;
			};
			const shot = name =>
				process.env.FRAMEY_SHOTS && page.screenshot({ path: `${process.env.FRAMEY_SHOTS}/card-${name}-${width}.png` });
			expect(await card.evaluate(look)).toEqual([]);
			await shot(more.doubt ? "plugin" : more.first ? "first" : "damage");
			if (!more.first) return;
			await expect(button(page, "Later")).toBeVisible();
			await button(page, "Use Framey 1.0.1").click();
			await expect(button(page, "Go back")).toBeVisible();
			await expect(button(page, "Start without plugins")).toBeHidden();
			expect(await card.evaluate(look)).toEqual([]);
			await shot("first-question");
		});

/* An error of Steam's own. The longest name, in the smallest window that Framey is made for and in Steam's own. */
const LONG = "Wide Words About Weather And World Maps!";
const ABOUT = {
	...CARD,
	previous: false,
	doubt: true,
	plain: true,
	problem: `A plugin may be the cause. Framey cannot tell which one. Only ${LONG} has changed lately.`,
	steam: { title: "Steam ran into an error", name: LONG, done: "", over: false },
};
for (const [width, height] of [
	[582, 460],
	[1281, 720],
])
	test(`the card about an error of Steam's fits ${width} x ${height}, also while it asks`, async ({ page }) => {
		await open(page, "require");
		await page.setViewportSize({ width, height });
		await page.evaluate(source + "(" + JSON.stringify({ ...ABOUT, mark: "second" }) + ")");
		const fits = async (name, count) => {
			const card = await page.locator("#framey-rescue").boundingBox();
			expect(card.x >= 0 && card.y >= 0 && card.x + card.width <= width && card.y + card.height <= height, name).toBe(
				true,
			);
			const shown = page.locator("#framey-rescue button:visible");
			expect(await shown.count()).toBe(count);
			for (const each of await shown.all()) {
				const box = await each.boundingBox();
				expect(box.height).toBeGreaterThanOrEqual(48);
				expect(box.x >= card.x && box.x + box.width <= card.x + card.width, await each.textContent()).toBe(true);
				expect(await each.evaluate(e => e.scrollWidth <= e.clientWidth), "its words are not cut off").toBe(true);
			}
			if (process.env.FRAMEY_SHOTS)
				await page.screenshot({ path: `${process.env.FRAMEY_SHOTS}/steam-error-${width}-${name}.png` });
		};
		await fits("first", 5);
		await page.getByRole("button", { name: "Remove it" }).click();
		await expect(page.getByRole("status")).toContainText("Its settings are kept.");
		await fits("question", 2);
		expect(calls).toEqual([]);
		await page.getByRole("button", { name: "Remove", exact: true }).click();
		await expect.poll(() => calls.map(c => c.method)).toEqual(["suspect_remove"]);
	});

test("the card that names nobody fits 582 x 460 with three long names", async ({ page }) => {
	await open(page, "require");
	await page.setViewportSize({ width: 582, height: 460 });
	const problem = `A plugin may be the cause. Framey cannot tell which one: ${LONG}, ${LONG}, ${LONG} and 12 more.`;
	const steam = { ...ABOUT.steam, name: "" };
	await page.evaluate(source + "(" + JSON.stringify({ ...ABOUT, problem, steam, mark: "second" }) + ")");
	const card = await page.locator("#framey-rescue").boundingBox();
	expect(card.y >= 0 && card.y + card.height <= 460).toBe(true);
	await expect(page.locator("#framey-rescue button:visible")).toHaveText([
		"Start without plugins",
		"Try again",
		"Later",
	]);
});

test("only a person's press counts on the card about an error of Steam's", async ({ page }) => {
	await open(page, "auto");
	await page.evaluate(source + "(" + JSON.stringify({ ...ABOUT, trusted: "auto", mark: "second" }) + ")");
	await page.getByRole("button", { name: /^Turn off/ }).evaluate(e => e.click());
	expect(calls).toEqual([]);
	await page.getByRole("button", { name: /^Turn off/ }).click();
	await expect.poll(() => calls.map(c => c.method)).toEqual(["suspect_off"]);
});
