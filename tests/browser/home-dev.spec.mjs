/* "Make your own": the line under Framey's first screens, and the cards behind it. */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { test, expect } from "@playwright/test";
import { backend, build, calls, close, fits, instead, open, press, rebuilt, shot } from "./home-room.mjs";

test.afterEach(close);

const LINE = "Add-on dev? Check here";
/* Lines that end in "…" are fine for other people's words, not for Framey's own. */
const whole = async page =>
	expect(
		await page.evaluate(() =>
			[...document.querySelectorAll(".fyh-sub,.fyh-name,.fyh-text,.fyh-hi,.fyh-line-dev b")]
				.filter(e => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 2)
				.map(e => e.textContent),
		),
	).toEqual([]);
const live = page => page.locator(".fyh-live");
/* The card may be on a later page. */
const find = async (page, card) => {
	while (!(await page.getByRole("button", { name: card }).count())) await press(page, "Next page");
};
const into = async (page, card) => {
	await press(page, LINE);
	await find(page, card);
	await press(page, card);
};

test("the line is under every first screen, and leads in and back out", async ({ page }) => {
	await open(page);
	for (const place of ["Store", "Settings", "Plugins"]) {
		await press(page, place);
		await expect(page.getByRole("button", { name: LINE })).toBeVisible();
	}
	await press(page, LINE);
	await expect(page.getByText("Welcome!")).toBeVisible();
	await expect(page.getByRole("button", { name: LINE })).toHaveCount(0);
	await page.mouse.move(2, 2);
	await whole(page);
	await shot(page, "dev-cards");
	await press(page, "Next page");
	await whole(page);
	await shot(page, "dev-cards-2");
	await press(page, "Back");
	await expect(page.getByRole("button", { name: /^Night Clock/ })).toBeVisible();
});

test("a slider remembers while the card is open, and Framey forgets it afterwards", async ({ page }) => {
	await open(page);
	await into(page, /^A slider that remembers/);
	await whole(page);
	await shot(page, "dev-card");
	await press(page, "Try it");
	const slider = page.getByRole("slider", { name: "Brightness" });
	await expect(slider).toHaveAttribute("aria-valuenow", "50");
	await slider.focus();
	await page.keyboard.press("ArrowRight");
	await expect(slider).toHaveAttribute("aria-valuenow", "51");
	await page.mouse.move(2, 2);
	await shot(page, "dev-slider");
	await press(page, "Show the code");
	await expect(page.locator(".fyh-code")).toContainText('api.call("save", level)');
	await shot(page, "dev-code");
	await press(page, "Next page");
	await expect(page.locator(".fyh-code")).toContainText('fy.settings.set("level", arg)');
	await press(page, "Back");
	await expect(page.getByRole("slider", { name: "Brightness" })).toHaveAttribute("aria-valuenow", "51");
	await press(page, "Back");
	await press(page, /^A slider that remembers/);
	await press(page, "Try it");
	await expect(page.getByRole("slider", { name: "Brightness" })).toHaveAttribute("aria-valuenow", "50");
	expect((await backend.call("list")).some(x => x.id === "framey-example")).toBe(false);
});

for (const [card, act, sees] of [
	["A button", page => page.getByRole("button", { name: "Press me" }).click(), "Pressed: 1"],
	["A switch", page => page.getByRole("switch", { name: "Light" }).click(), "Bright"],
	["A list", page => page.getByText("Pink", { exact: true }).click(), "Looks good!"],
	["A clock", () => {}, /\d:\d\d/],
	["Battery", () => {}, /%|No battery found/],
	["Two buttons", page => page.getByRole("button", { name: "No", exact: true }).click(), "Are you sure?"],
	["Something later", page => page.getByText("Press this egg").click(), "It is ready!"],
	["Something that moves", () => {}, ""],
	["A picture", page => expect(page.locator(".fyh-live img")).toHaveJSProperty("naturalWidth", 150), ""],
	["News from Python", page => page.getByRole("button", { name: "Count to five" }).click(), "Now at 5"],
	["A folder of its own", () => {}, "pear.txt"],
	["More than one language", () => {}, "Good evening!"],
	["Where am I?", () => {}, "framey-example"],
	["Ask Steam", () => {}, "Steam did not answer"],
	["Good night", () => {}, "Wide awake"],
	["The charger", () => {}, "71 % left"],
	["A diary", page => page.getByRole("button", { name: "Write a line" }).click(), "Two lines are in the log"],
])
	test(`${card}: Try it does the real thing, and fits`, async ({ page }) => {
		await open(page);
		await into(page, new RegExp("^" + card.replace("?", "\\?") + ","));
		await press(page, "Try it");
		await act(page);
		await expect(live(page)).toContainText(sees);
		await fits(page);
		expect(await live(page).evaluate(e => e.scrollHeight <= e.clientHeight + 1)).toBe(true);
		await page.mouse.move(2, 2);
		await shot(page, "dev-" + card.toLowerCase().replaceAll(/\W+/g, "-"));
	});

/* The cards of the controls that load on use: pressed and changed as somebody new would, without a word of code. */
const button = (page, name) => page.getByRole("button", { name });
const later = page => page.waitForTimeout(550); // A list that has just opened takes no press yet.
for (const [card, act, sees] of [
	[
		"One of many",
		async page => {
			await button(page, /^Planet,/).click();
			await later(page);
			await page.getByRole("option", { name: "Mars" }).click();
		},
		"Off to Mars!",
	],
	[
		"A text field",
		async page => {
			const field = page.getByRole("textbox", { name: "Your name" });
			await field.fill(" ");
			await field.press("Enter");
			await expect(live(page)).toContainText("One letter will do.");
			await field.fill("Kim");
			await field.press("Enter");
		},
		"Hello, Kim!",
	],
	[
		"A check box",
		async page => {
			await expect(button(page, "Take off")).toHaveAttribute("aria-disabled", "true");
			await page.getByRole("checkbox", { name: "My seat belt is on" }).click();
			await button(page, "Take off").click();
		},
		"We are flying!",
	],
	[
		"A colour",
		async page => {
			await button(page, /^Colour of the star,/).click();
			await later(page);
			await page.getByRole("option", { name: "Red", exact: true }).click();
			await expect(page.getByText("★")).not.toHaveCSS("color", "rgb(85, 133, 255)");
		},
		"Red",
	],
	["A number to read", page => button(page, "Score a point").click(), "1"],
	[
		"Your own order",
		async page => {
			await button(page, /^My day,/).click();
			await later(page);
			await button(page, "Eat up").click();
			await button(page, "Back").last().click();
		},
		"Eat is first.",
	],
	["Tabs", page => page.getByRole("tab", { name: "Night" }).click(), "The owl is awake."],
	["A list at the side", page => page.getByRole("tab", { name: "Winter" }).click(), "Stay in and play."],
	[
		"A question first",
		async page => {
			await button(page, "Eat the cake").click();
			await later(page);
			await shot(page, "dev-question-open");
			await button(page, "Eat it").click();
		},
		"That was good.",
	],
	[
		"A small menu",
		async page => {
			await button(page, "The cat").click();
			await later(page);
			await shot(page, "dev-menu-open");
			await page.getByRole("menuitem", { name: "Pet it" }).click();
		},
		"Pet it: it purrs.",
	],
	["How far it is", page => button(page, "Start the oven").click(), "Your bread is ready!"],
	[
		"Still busy",
		async page => {
			await button(page, "Look for the treasure").click();
			await expect(live(page)).toContainText("Digging");
		},
		"You found it!",
	],
])
	test(`${card}: the control loads in the test place, does what the card says, and fits`, async ({ page }) => {
		await open(page);
		await into(page, new RegExp("^" + card + ","));
		await whole(page);
		await press(page, "Try it");
		await expect(live(page).locator("[aria-busy=true]")).toHaveCount(0);
		await act(page);
		await expect(live(page)).toContainText(sees, { timeout: 8000 });
		await fits(page);
		expect(await live(page).evaluate(e => e.scrollHeight <= e.clientHeight + 1)).toBe(true);
		await page.mouse.move(2, 2);
		await shot(page, "dev-" + card.toLowerCase().replaceAll(/\W+/g, "-"));
		/* Leaving takes everything along, and the way back works. */
		await press(page, "Back");
		await expect(page.locator(".fy-ly")).toHaveCount(0);
	});

test("a message and a corner label show outside the page, and go away with it", async ({ page }) => {
	await open(page);
	await into(page, /^A message/);
	await press(page, "Try it");
	await page.getByRole("button", { name: "Send a message" }).click();
	await expect(page.getByText("Tea or coffee?")).toBeVisible();
	await expect(page.getByText("From your plugin: A message")).toBeVisible();
	/* It may cover neither the title and Close, nor the buttons at the bottom. */
	const note = await page.getByRole("status").filter({ hasText: "Tea or coffee?" }).boundingBox();
	const panel = await page.locator(".fy-panel").boundingBox();
	const buttons = await page.getByRole("button", { name: "Make a plugin" }).boundingBox();
	expect(note.y).toBeGreaterThanOrEqual(buttons.y + buttons.height);
	expect(note.x).toBeGreaterThanOrEqual(panel.x - 1);
	expect(note.y + note.height).toBeLessThanOrEqual(720);
	for (const name of ["Tea", "Coffee", "Dismiss"]) {
		const answer = page.getByRole("button", { name, exact: true });
		expect((await answer.boundingBox()).height).toBeGreaterThanOrEqual(48);
		await expect(answer).toHaveCSS("background-color", "rgb(42, 42, 58)");
	}
	await page.mouse.move(2, 2);
	await shot(page, "dev-message", page);
	await page.getByRole("button", { name: "Tea", exact: true }).click();
	await expect(live(page)).toContainText("You chose tea");
	await press(page, "Back");
	await find(page, /^Something in the corner/);
	await press(page, /^Something in the corner/);
	await press(page, "Try it");
	await page.getByRole("switch", { name: "Show it" }).click();
	await expect(page.getByText("Hello from the corner")).toBeVisible();
	await shot(page, "dev-corner", page);
	await press(page, "Back");
	await expect(page.getByText("Hello from the corner")).toHaveCount(0);
});

const speakGerman = async page => {
	const words = readFileSync(resolve(import.meta.dirname, "../../words/de.json"), "utf8");
	await backend.call("fixture_language", ["de", words]);
	await page.evaluate(() => window.Framey._k("test-token").call("language_set", { code: "de" }));
	await rebuilt;
	await page.evaluate(() => window.Framey.open("#home"));
	await expect(page.locator(".fyh-row").first()).toBeVisible();
};
for (const [language, speak, words] of [
	["English", async () => {}, ["Settings", /^Advanced/, "Developer mode", /^Developer tools/, "Next page"]],
	["German", speakGerman, ["Optionen", /^Erweitert/, "Entwicklermodus", /^Werkzeuge zum Entwickeln/, "Nächste Seite"]],
])
	test(
		"in " + language + ", Developer tools fits right under its switch, and so do the pages after it",
		async ({ page }) => {
			const [settings, advanced, mode, tools, next] = words;
			await open(page);
			await speak(page);
			instead.state_get = async () => {
				const state = await backend.call("state_get");
				return { ...state, prefs: { ...state.prefs, dev: { enabled: true } } };
			};
			await press(page, settings);
			await press(page, advanced);
			await expect(page.getByRole("switch", { name: mode })).toHaveAttribute("aria-checked", "true");
			const names = await page
				.locator(".fyh-row .fyh-open")
				.evaluateAll(all => all.map(e => e.getAttribute("aria-label")));
			expect(names[2]).toMatch(tools);
			await page.mouse.move(2, 2);
			await whole(page);
			await shot(page, "tools-row-" + language);
			await press(page, next);
			await whole(page);
			await press(page, next);
			await whole(page);
		},
	);

test("the switches for developer mode and for starting without plugins fit, and do what they say", async ({ page }) => {
	await open(page);
	await press(page, "Settings");
	await press(page, /^Advanced/);
	await page.mouse.move(2, 2);
	await whole(page);
	await shot(page, "switches");
	await press(page, "Next page");
	await press(page, "Previous page");
	await press(page, /^Developer mode,/);
	await whole(page);
	/* Each line in one row: more parts of Framey will add theirs, and the warning below must not be pushed out. */
	const rows = await page.locator(".fyh-card").evaluate(e =>
		[...e.querySelectorAll("*")]
			.filter(x => !x.children.length && x.textContent.trim() && x.tagName !== "B")
			.filter(x => x.getBoundingClientRect().height > 40)
			.map(x => x.textContent),
	);
	expect(rows).toEqual([]);
	await shot(page, "switch-developer");
	await press(page, "Turn on");
	await expect(page.getByRole("switch", { name: "Developer mode" })).toHaveAttribute("aria-checked", "true");
	await press(page, "Developer mode", "switch");
	await expect(page.getByRole("switch", { name: "Developer mode" })).toHaveAttribute("aria-checked", "false");
	await press(page, /^Start without plugins/);
	await whole(page);
	await shot(page, "switch-plain");
	await press(page, "Turn on");
	await expect(page.getByText("Framey is starting again…")).toBeVisible();
	/* The service would start again now. Here the window is only built anew. */
	await page.evaluate(() => (window.Framey._k("test-token").closePanel(), window.Framey.open("#home")));
	await expect(page.getByText("On. No plugin runs")).toBeVisible();
	await press(page, "Back");
	await press(page, "Plugins");
	await expect(page.getByText("No plugin runs now")).toBeVisible();
	await fits(page);
	await shot(page, "no-plugins");
	await page.getByRole("button", { name: "Start plugins" }).click();
	await expect.poll(async () => (await backend.call("state_get")).safe).toBe(false);
});

test("from the first screen to one's own running plugin, and on to the others", async ({ page }) => {
	test.setTimeout(60000);
	await open(page);
	await into(page, /^A slider that remembers/);
	await press(page, "Try it");
	await press(page, "Make a plugin");
	await whole(page);
	await shot(page, "own-name");
	await press(page, "Make it");
	await expect(page.getByText("It is yours now, and it runs.")).toBeVisible();
	await expect(page.getByRole("slider", { name: "Brightness" })).toBeVisible();
	await page.mouse.move(2, 2);
	await whole(page);
	await shot(page, "own-running");
	await press(page, "Change it");
	await whole(page);
	await shot(page, "own-change");
	await press(page, /^Where its files are/);
	await whole(page);
	await shot(page, "own-files");
	await press(page, "Back");
	await press(page, "Back");

	/* A mistake in the page: Chromium names the line. */
	const broken = "Framey.register({\n  render(box) {\n    box.append(lamp);\n  },\n});\n";
	await backend.call("fixture_write", ["my-slider/main.js", broken]);
	await press(page, "Change it");
	await press(page, /^Start fresh/);
	await expect(page.getByText("Line 3 of main.js")).toBeVisible();
	await expect(live(page)).toContainText("lamp is not defined");
	await expect(live(page)).toContainText("box.append(lamp);");
	await shot(page, "own-mistake");
	await press(page, "Show the log");
	await press(page, "Back");
	await backend.call("fixture_write", [
		"my-slider/main.js",
		"Framey.register({ render: box => box.append('Mended') });",
	]);
	await press(page, "Try again");
	await expect(live(page)).toContainText("Mended");

	await press(page, "It's ready");
	await whole(page);
	await shot(page, "own-ready");
	await press(page, /^Get it into the Store/);
	await expect(page.locator(".fyh-path")).toContainText("docs/get-listed.md");
	await whole(page);
	await shot(page, "own-store");
	await press(page, "Back");
	await press(page, "Move it");
	expect((await backend.call("list")).some(x => x.id === "my-slider")).toBe(true);
	await expect(page.locator(".fyh")).toContainText("Night Clock");
	await expect(page.locator(".fyh")).toContainText("My slider");
});

test("opened again, one's own plugin waits for a press", async ({ page }) => {
	const place = { tab: "dev", own: "my-button" };
	await open(page);
	await into(page, /^A button/);
	await press(page, "Try it");
	await press(page, "Make a plugin");
	await press(page, "Make it");
	await expect(page.getByText("It is yours now, and it runs.")).toBeVisible();
	await page.evaluate(at => localStorage.setItem("fyHome", JSON.stringify(at)), {
		...place,
		at: Date.now() - 20 * 60000,
	});
	await build(page);
	await page.evaluate(() => window.Framey.open("#home"));
	/* This made-up service is inside Steam's page, where Framey cannot end a plugin that hangs. */
	await expect(page.getByText("Steam gets stuck too")).toBeVisible();
	await whole(page);
	await shot(page, "own-inside-steam");
	await press(page, "Try it");
	await expect(page.getByText("Running in the test room")).toBeVisible();
	await press(page, "Back");
	await press(page, "Back");
	await backend.call("fixture_surface", "panel");
	await press(page, LINE);
	await press(page, /^My button/);
	await expect(page.getByText("It starts when you press Try it.")).toBeVisible();
	await whole(page);
	await shot(page, "own-waits");
});

test("one's own plugin is named with a keyboard, and Enter makes it", async ({ page }) => {
	await open(page);
	await into(page, /^A button/);
	await press(page, "Try it");
	await press(page, "Make a plugin");
	const field = page.locator(".fyh-field");
	await field.fill("");
	await field.pressSequentially("Kim");
	await expect(field).toHaveValue("Kim");
	await field.press("Enter");
	await expect(page.getByText("It is yours now, and it runs.")).toBeVisible();
	expect((await backend.call("own_list")).plugins.map(x => x.name)).toEqual(["Kim"]);
});

test("removing one's own plugin asks first", async ({ page }) => {
	await open(page);
	await into(page, /^A button/);
	await press(page, "Try it");
	await press(page, "Make a plugin");
	await press(page, "Make it");
	await press(page, "Change it");
	await press(page, "Remove");
	await whole(page);
	await shot(page, "own-remove");
	await press(page, "Remove");
	await expect(page.getByText("Welcome!")).toBeVisible();
	expect((await backend.call("own_list")).plugins).toEqual([]);
});

test("every page of cards fits, and no line is cut off", async ({ page }) => {
	await open(page);
	await press(page, LINE);
	for (;;) {
		await whole(page);
		const next = page.getByRole("button", { name: "Next page" });
		if (!(await next.isVisible())) break;
		await press(page, "Next page");
	}
	/* The way into the Store stands last, after the cards. */
	await expect(page.getByRole("button", { name: /^Get it into the Store/ })).toBeVisible();
	const look = page.getByRole("button", { name: /^Change Steam's look/ });
	while (!(await look.count())) await press(page, "Previous page");
	await press(page, /^Change Steam's look/);
	await expect(live(page)).toContainText("only to read");
	await expect(page.getByRole("button", { name: "Try it" })).toHaveCount(0);
	await whole(page);
	await shot(page, "dev-only-to-read");
	await press(page, "Show the code");
	await expect(page.locator(".fyh-code")).toContainText('api.target("main")');
});

test("the card for a device at home is only to read, looks for nothing, and shows its whole code", async ({ page }) => {
	await open(page);
	await into(page, /^A lamp at home/);
	await expect(live(page)).toContainText("only to read");
	await expect(page.getByRole("button", { name: "Try it" })).toHaveCount(0);
	await whole(page);
	await shot(page, "dev-home");
	await press(page, "Show the code");
	await expect(page.locator(".fyh-code")).toContainText('api.home.choose("lamp")');
	await whole(page);
	await shot(page, "dev-home-code");
	expect(calls.filter(call => /^home_|^fetch$|^try_start$/.test(call))).toEqual([]);
});

test("the big page opens over everything and leads back", async ({ page }) => {
	await open(page);
	await into(page, /^A page of its own/);
	await press(page, "Try it");
	await page.getByRole("button", { name: "Open the big page" }).click();
	await expect(page.getByText("So much room!")).toBeVisible();
	await page.getByRole("button", { name: "Close", exact: true }).last().click();
	await expect(page.getByText("So much room!")).toHaveCount(0);
});

test("a loop that never ends can be ended, and the window works again", async ({ page }) => {
	test.setTimeout(60000);
	await open(page);
	await into(page, /^A button/);
	await press(page, "Try it");
	await press(page, "Make a plugin");
	await press(page, "Make it");
	const endless =
		'Framey.register({\n  render(box, api) {\n    box.append(api.ui.button({ label: "Forever", onclick() { for (;;); } }));\n  },\n});\n';
	await backend.call("fixture_write", ["my-button/main.js", endless]);
	await press(page, "Change it");
	await press(page, /^Start fresh/);
	const chromium = await page.context().newCDPSession(page);
	const click = page.getByRole("button", { name: "Forever" }).click({ noWaitAfter: true });
	/* Exactly what fy_guest.py sends once the page has not answered for a while. */
	await new Promise(done => setTimeout(done, 1500));
	const answer = chromium.send("Runtime.evaluate", { expression: "1+1" }).then(() => "answered");
	expect(await Promise.race([answer, new Promise(done => setTimeout(done, 1000, "stuck"))])).toBe("stuck");
	await chromium.send("Runtime.terminateExecution");
	await click;
	expect(await answer).toBe("answered");
	await page.evaluate(() =>
		window.Framey._k("test-token").event(
			"_core",
			"guest",
			{ id: "test-my-button", msg: "It did not answer any more" },
			0,
		),
	);
	await expect(page.getByText("It did not answer any more")).toBeVisible();
	await press(page, "Back");
	await expect(page.getByText("Welcome back!")).toBeVisible();
});

test("in a lower page the line gives way, and the first screens still fit", async ({ page }) => {
	await open(page);
	await page.setViewportSize({ width: 800, height: 560 });
	await expect(page.getByRole("button", { name: LINE })).toBeHidden();
	for (const place of ["Store", "Settings", "Plugins"]) await press(page, place);
});
