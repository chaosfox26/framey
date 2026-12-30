/* The first screens in English and in the made-up language, whose texts are longer: nothing is cut off, and no text of
   these screens was forgotten in the code. */
import { test, expect } from "@playwright/test";
import { close, fits, instead, open, shot, speakMadeUp } from "./home-room.mjs";

test.afterEach(close);
const LANGUAGES = [
	["English", async () => {}],
	["a longer language", speakMadeUp],
];
/* The real tools in the open window, and what they draw. */
const draw = (page, what, arg) =>
	page.evaluate(
		([source, value]) => {
			const core = window.Framey._k("test-token"),
				ui = core.homeKit.make(document.querySelector(".fyh"), () => null);
			return (0, eval)("(" + source + ")")(core, ui, value);
		},
		[String(what), arg],
	);
const texts = (page, css) => page.locator(css).evaluateAll(all => all.map(e => e.textContent).filter(Boolean));

for (const [name, speak] of LANGUAGES) {
	const long = speak === speakMadeUp;

	test("the three tabs and their ways out fit in " + name, async ({ page }) => {
		await open(page);
		await speak(page);
		const tabs = page.locator(".fyh-tab");
		await expect(tabs).toHaveCount(3);
		for (const at of [0, 1, 2]) {
			await tabs.nth(at).click();
			await expect(tabs.nth(at)).toHaveAttribute("aria-selected", "true");
			await fits(page);
			await shot(page, "tabs-" + at + (long ? "-long" : ""));
		}
		if (long) for (const text of await texts(page, ".fyh-tab")) expect(text).toMatch(/^\[.*\]$/);
	});

	test("the shared screens fit in " + name, async ({ page }) => {
		await open(page);
		await speak(page);
		const screens = {
			failed: (core, ui) =>
				ui.problem(
					"Clock",
					"It stopped. ".repeat(60).trim(),
					() => {},
					() => {},
				),
			working: (core, ui) => ui.working("Clock", { name: "Clock", maker: "Ada" }, 0, "Adding", () => {}),
			empty: (core, ui) => ui.reader("Clock", "", () => {}),
		};
		for (const [screen, what] of Object.entries(screens)) {
			await draw(page, what);
			await expect(page.locator(".fyh-about")).toBeVisible();
			await fits(page);
			await shot(page, "shared-" + screen + (long ? "-long" : ""));
			const cut = await page
				.locator(screen === "failed" ? ".fyh-text:not(.fyh-why)" : ".fyh-text")
				.evaluateAll(all => all.filter(e => e.scrollHeight > e.clientHeight + 1).map(e => e.textContent));
			expect(cut).toEqual([]);
			if (long) for (const text of await texts(page, ".fyh-act")) expect(text).toMatch(/^\[.*\]$/);
		}
	});

	test("what is known about a plugin fits on its card in " + name, async ({ page }) => {
		await open(page);
		await speak(page);
		const no = reason => ({ state: "incompatible", reasons: [reason] });
		const plugins = [
			{ compat: { state: "ok" }, platform: "linux", api: 1, enabled: true },
			{ compat: no("needs Framey 10.20.30") },
			{ compat: no("needs API generation 9"), enabled: true },
			{ compat: no("supports Framey up to 0.9") },
			{ compat: no("built for x86"), enabled: true },
			{ compat: no("") },
			{ compat: { state: "ok", badge: "name" }, decky_runtime_available: false },
			{ fail: {} },
			{ paused: true },
			{ waiting: true },
		];
		for (const [at, plugin] of plugins.entries()) {
			await draw(
				page,
				(core, ui, x) =>
					ui.show([
						ui.top(() => {}, "Night Clock"),
						ui.about({ name: "Night Clock" }, 0, core.fit(x, true).short, "soft", ui.card(core.fit(x, true))),
					]),
				plugin,
			);
			await fits(page);
			const cut = await page
				.locator(".fyh-card b, .fyh-card .fyh-line span, .fyh-sub")
				.evaluateAll(all =>
					all
						.filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== "inline")
						.map(e => e.textContent),
				);
			expect(cut).toEqual([]);
			await shot(page, "card-" + at + (long ? "-long" : ""));
		}
	});
}

test("a failure of any length is whole: beside the button, or on a screen of its own", async ({ page }) => {
	await open(page);
	const seen = new Set();
	for (const words of ["It did not work this time. ", "WWWW MMMM ", "Ünglaublich!", "設定を保存できませんでした。"])
		for (const length of [10, 30, 40, 45, 50, 60, 75, 90, 120, 200, 420]) {
			const error = words.repeat(50).slice(0, length).trim();
			await draw(
				page,
				async (core, ui, error) => {
					const redraw = message =>
						ui.show([
							ui.top(() => {}, "Clock"),
							ui.foot(
								ui.act("Check for updates", () => {}),
								ui.said(message, "bad"),
							),
						]);
					redraw("");
					await ui.failedOn("Clock", redraw, () => {})(error);
				},
				error,
			);
			await fits(page);
			const own = page.locator(".fyh-why");
			seen.add(await own.count());
			if (!(await own.count())) await expect(page.locator(".fyh-said")).toHaveText(error);
			else {
				await expect(own).toHaveText(error);
				const cut = await own.evaluate(e => e.scrollHeight > e.clientHeight + 1);
				await expect(page.getByRole("button", { name: "Read all" })).toHaveCount(cut ? 1 : 0);
			}
		}
	expect([...seen].sort()).toEqual([0, 1]);
});

test("a long text is whole over its pages, also in wide letters and without spaces", async ({ page }) => {
	await open(page);
	for (const words of ["The clock shows the time. ", "WWWW MMMM ", "時計は今の時刻を表示します。", "one\nline\n"]) {
		const story = words.repeat(60).slice(0, 1500).trim();
		await draw(page, (core, ui, story) => ui.reader("Clock", story, () => {}), story);
		let read = "";
		for (;;) {
			await fits(page);
			read += await page.locator(".fyh-long").textContent();
			const next = page.getByRole("button", { name: "Next page" });
			if (!(await next.count()) || !(await next.isVisible())) break;
			await next.click();
		}
		expect(read.replace(/\s/g, "")).toBe(story.replace(/\s/g, ""));
	}
});
