/* The question before a plugin works inside Steam, and what its card says afterwards, in the real window. */
import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
import { readFileSync } from "node:fs";
import { backend, build, close, fits, instead, open, press, rebuilt, shot } from "./home-room.mjs";

const root = resolve(import.meta.dirname, "../..");
/* What the service really says, for the smallest and the largest question. */
const LEFT = execFileSync(
	process.env.FRAMEY_PYTHON || "python3",
	["-B", "-c", "from inside_steam import words; print(words.LEFT, end='')"],
	{ cwd: root, encoding: "utf8" },
);
const WAITING = JSON.parse(
	execFileSync(
		process.env.FRAMEY_PYTHON || "python3",
		["-B", "-c", "import json; from inside_steam import words; print(json.dumps(words.WAITING))"],
		{ cwd: root, encoding: "utf8" },
	),
);
const question = (name, uses, helper) =>
	JSON.parse(
		execFileSync(
			process.env.FRAMEY_PYTHON || "python3",
			[
				"-B",
				"-c",
				"import json, sys; from inside_steam import home, words; from types import SimpleNamespace as S; " +
					"name, uses, helper = json.loads(sys.argv[1]); " +
					"print(json.dumps(words.question(S(name=name, uses=uses or home.ORDER, helper=helper, code='c0de'))))",
				JSON.stringify([name, uses, helper]),
			],
			{ cwd: root, encoding: "utf8" },
		),
	);

test.afterEach(close);

for (const [size, name, uses, helper] of [
	["one-use", "Night Clock", ["your games"], false],
	["unnamed", "Night Clock", ["your games", "other parts of Steam"], false],
	["usual", "Night Clock", ["Steam's pages", "your games", "the headset"], true],
	["everything", "Night Clock With A Very Long Name That Never Ends", null, true],
])
	for (const [width, height] of [
		[754, 674],
		[536, 561],
		[488, 493],
	])
		test(`the question before a plugin works inside Steam fits: ${size}, ${width} x ${height}`, async ({ page }) => {
			await open(page);
			await page.setViewportSize({ width: width + 46, height: height + 46 });
			await backend.call("disable", "clock");
			await build(page);
			await page.evaluate(() => window.Framey.open("#home"));
			const ask = question(name, uses, helper);
			instead.enable = arg =>
				arg.yes === ask.answer ? { error: "The end of this test." } : { error: ask.elsewhere, ask };
			await press(page, "Night Clock", "switch");
			for (const words of [ask.trust, ask.may, ask.more, ...ask.out.map(x => x[1])]) {
				const line = page.getByText(words, { exact: true });
				await expect(line).toBeVisible();
				/* One pixel is only the rounding of a letter's height. */
				expect(
					await line.evaluate(e => e.scrollWidth <= e.clientWidth + 1 && e.scrollHeight <= e.clientHeight + 1),
				).toBe(true);
			}
			await expect(page.locator(".fyh-go")).toHaveCount(1);
			await shot(page, "question-" + size + "-" + width);
			await fits(page);
			await page.waitForTimeout(550);
			await press(page, "Yes, turn it on");
			await expect(page.getByText("The end of this test.")).toBeVisible();
		});

const GERMAN = JSON.parse(readFileSync(resolve(root, "words/de.json"), "utf8"));
for (const [width, height] of [
	[536, 561],
	[488, 493],
])
	test(`the longest question fits in German too, ${width} x ${height}`, async ({ page }) => {
		await open(page);
		await page.setViewportSize({ width: width + 46, height: height + 46 });
		await backend.call("disable", "clock");
		await build(page);
		await backend.call("fixture_language", ["de", JSON.stringify(GERMAN)]);
		await page.evaluate(() => window.Framey._k("test-token").call("language_set", { code: "de" }));
		await rebuilt;
		await page.evaluate(() => window.Framey.open("#home"));
		const ask = question("Night Clock With A Very Long Name That Never Ends", null, true);
		instead.enable = () => ({ error: ask.elsewhere, ask });
		await page.getByRole("switch", { name: /^Night Clock/ }).click();
		const texts = page.locator(".fyh-about :is(.fyh-text,.fyh-line)");
		await expect(texts).toHaveCount(7);
		await shot(page, "question-de-" + width);
		await expect(page.locator(".fyh-about")).toContainText("Ohne Plugins starten");
		expect(
			await texts.evaluateAll(all => all.filter(e => e.scrollHeight > e.clientHeight + 1).map(e => e.textContent)),
		).toEqual([]);
		await fits(page);
	});

test("only a person can say yes, and not with the second half of a double press", async ({ page }) => {
	await open(page);
	await backend.call("disable", "clock");
	await build(page);
	await page.evaluate(() => window.Framey.open("#home"));
	const ask = question("Night Clock", ["your games"], false);
	let answers = 0;
	instead.enable = arg => (arg.yes === ask.answer ? { error: "The end.", answers: ++answers } : { error: "x", ask });
	/* Too soon is half a second. It is made four seconds longer here, for a slow computer. */
	await page.evaluate(() => {
		const real = performance.now.bind(performance);
		performance.now = () => real() + 4000;
		window.asBefore = () => (performance.now = real);
	});
	await press(page, "Night Clock", "switch");
	await page.evaluate(() => window.asBefore());
	const yes = page.getByRole("button", { name: "Yes, turn it on" });
	await yes.click();
	await page.waitForTimeout(200);
	expect(answers).toBe(0);
	await page.waitForTimeout(4500);
	await yes.evaluate(e => e.click());
	await page.waitForTimeout(200);
	expect(answers).toBe(0);
	await yes.click();
	await expect(page.getByText("The end.")).toBeVisible();
	expect(answers).toBe(1);
});

test("the card of a plugin that is off says what clears Steam of its changes", async ({ page }) => {
	await open(page);
	await build(page);
	const all = await backend.call("list");
	instead.list = () => all.map(x => (x.id === "clock" ? { ...x, enabled: false, left: LEFT } : x));
	await page.evaluate(() => window.Framey.open("#home"));
	await page.getByRole("button", { name: /^Night Clock/ }).click();
	const line = page.getByText(LEFT, { exact: true });
	await expect(line).toBeVisible();
	expect(await line.evaluate(e => e.scrollHeight - e.clientHeight)).toBe(0);
	await fits(page);
	await shot(page, "left");
});

test("a plugin that waits for an answer says why in the list and on its own screen", async ({ page }) => {
	await open(page);
	await build(page);
	const all = await backend.call("list");
	for (const [kind, why] of Object.entries(WAITING)) {
		instead.list = () => all.map(x => (x.id === "clock" ? { ...x, enabled: false, question: why } : x));
		await page.evaluate(() => window.Framey.open("#home"));
		await expect(page.getByText("Off until you answer", { exact: true })).toBeVisible();
		await page.getByRole("button", { name: /^Night Clock/ }).click();
		const line = page.getByText(why, { exact: true });
		await expect(line).toBeVisible();
		expect(await line.evaluate(e => e.scrollHeight - e.clientHeight)).toBe(0);
		await expect(page.getByRole("button", { name: "See the question" })).toBeVisible();
		await fits(page);
		await shot(page, "waiting-" + kind);
		await press(page, "Back"); // Asked for its home again, Framey stays on the screen that is shown.
	}
});

test("the fullest screen of a plugin that goes on in the background fits", async ({ page }) => {
	const late = JSON.parse(
		execFileSync(
			process.env.FRAMEY_PYTHON || "python3",
			[
				"-B",
				"-c",
				"import json; import fy_early as e; print(json.dumps([e.ONLY_ONE, e.FAILED, e._waits(['A made-up lamp with a rather long name', 'A made-up shelf with a very long name', 'Radio', 'Clock'])]))",
			],
			{ cwd: root, encoding: "utf8" },
		),
	);
	await open(page);
	await build(page);
	const clock = (await backend.call("list")).find(x => x.id === "clock");
	for (const why of [...late, ""]) {
		const more = {
			id: "no-page", // With a page of its own, a press on it would open that instead.
			has_page: false,
			background: true,
			late: why,
			version: "12.10.3",
			name: "Night Clock with a long name of its own",
			decky_compat: { note: "It cannot do this part of its work. ".repeat(4) }, // The longest note there is has 123 letters.
		};
		instead.list = () => [{ ...clock, ...more }];
		await page.evaluate(() => window.Framey.open("#home"));
		const waits = "Its helper waits for room",
			full = why.startsWith(waits);
		await expect(page.getByText(full ? waits : "Keeps running in the background", { exact: true })).toBeVisible();
		await page.getByRole("button", { name: /^Night Clock/ }).click();
		const lines = [page.getByText("Turn it off to end all of it.")];
		if (why) lines.push(page.getByText(full ? why.slice(waits.length + 2) : why, { exact: true }));
		for (const line of lines) {
			await expect(line).toBeVisible();
			expect(await line.evaluate(e => e.scrollHeight - e.clientHeight)).toBe(0);
		}
		await fits(page);
		await shot(page, "late-" + (late.indexOf(why) + 1));
		await press(page, "Back");
	}
});
