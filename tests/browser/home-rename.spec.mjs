/* A name of the person's own for a plugin, in the real window with the real service: that it fits, and that it stays. */
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, calls, close, instead, open, rebuilt, shot, speakMadeUp } from "./home-room.mjs";

test.afterEach(close);

const speakGerman = async page => {
	const words = readFileSync(resolve(import.meta.dirname, "../../words/de.json"), "utf8");
	await backend.call("fixture_language", ["de", words]);
	await page.evaluate(() => window.Framey._k("test-token").call("language_set", { code: "de" }));
	await rebuilt;
	await page.evaluate(() => window.Framey.open("#home"));
	await expect(page.locator(".fyh-row").first()).toBeVisible();
};
/* How to speak it, and what stands there after a new name and after the maker's. The made-up language only has to fit. */
const SPEECH = {
	English: [async () => {}, "Renamed", "It has its maker's name again"],
	German: [speakGerman, "Umbenannt", "Es hat wieder seinen eigentlichen Namen"],
	"a language with longer words": [speakMadeUp, /./, /./],
};
/* The two sizes of the page inside Framey's window. */
const SIZES = [
	[536, 561],
	[488, 493],
];
const LONG = "A name of forty letters, which is a lot!";
/* On the second page of the list, and with a name of its own on the first. */
const NAMES = /Wrist Map|A name of forty/;
const first = page => page.locator(".fyh-row .fyh-name").first();
/* As a window that opens later. */
const fresh = page =>
	page.evaluate(() => {
		localStorage.clear();
		window.Framey.open("#home");
		window.Framey.redraw();
	});
const act = (page, at) => page.locator(".fyh-foot .fyh-act").nth(at);
/* Everything inside the window, large enough, and no label, message or sentence cut off. */
const whole = async (page, [width, height]) => {
	const wrong = await page.evaluate(() => {
		const box = document.querySelector(".fyh"),
			frame = box.getBoundingClientRect(),
			spot = e => e.getBoundingClientRect(),
			found = [];
		if (box.scrollHeight > box.clientHeight + 1) found.push("content is taller than the window");
		const all = [...box.querySelectorAll(".fyh-b,.fyh-field")].filter(e => !e.hidden && e.checkVisibility());
		all.forEach((e, i) => {
			const r = spot(e),
				name = e.getAttribute("aria-label");
			if (Math.min(r.width, r.height) < 63.5) found.push("small: " + name);
			if (r.left < frame.left - 1 || r.right > frame.right + 1 || r.bottom > frame.bottom + 1)
				found.push("outside: " + name);
			all.slice(i + 1).forEach(o => {
				const s = spot(o);
				if (r.left < s.right - 1 && s.left < r.right - 1 && r.top < s.bottom - 1 && s.top < r.bottom - 1)
					found.push("overlap: " + name + " / " + o.getAttribute("aria-label"));
			});
		});
		box.querySelectorAll(".fyh-act,.fyh-said,.fyh-text").forEach(e => {
			if (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1) found.push("cut: " + e.textContent);
		});
		return { found, size: [box.clientWidth, box.clientHeight] };
	});
	expect(wrong).toEqual({ found: [], size: [width, height] });
};

for (const [language, [speak, renamed, again]] of Object.entries(SPEECH))
	for (const size of SIZES)
		test(`in ${language} at ${size.join(" x ")}, a plugin gets a name and its maker's back`, async ({ page }) => {
			const picture = name => shot(page, ["rename", language.split(" ").at(-1), size[0], name].join("-"));
			await open(page);
			await speak(page);
			await page.setViewportSize({ width: size[0] + 46, height: size[1] + 46 });
			const options = async () => {
				if (!(await page.locator(".fyh-row", { hasText: NAMES }).count()))
					await page.locator(".fyh-pages .fyh-b").last().click();
				await page.locator(".fyh-row .fyh-open").filter({ hasText: NAMES }).click();
				await page.locator(".fyh-top .fyh-b:not(.fyh-way)").click();
				await whole(page, size);
			};
			await options();
			await picture("options");
			expect(calls).not.toContain("mod_name");
			await page.locator(".fyh-half").nth(1).click();
			const field = page.locator(".fyh-field");
			await expect(field).toBeFocused();
			await whole(page, size);
			await picture("page");
			await expect(page.locator(".fyh-go")).toHaveCount(1);
			/* The present name is selected, so typing replaces it. */
			await page.keyboard.type(LONG);
			await expect(field).toHaveValue(LONG);
			await page.keyboard.press("Enter");
			await expect(page.locator(".fyh-about")).toContainText(renamed);
			await expect(page.locator(".fyh-head .fyh-name")).toHaveText(LONG);

			/* Also in the next window, where the list is sorted by what the person sees. */
			await fresh(page);
			await expect(first(page)).toHaveText(LONG);
			await picture("list");
			await options();
			await expect(page.locator(".fyh-named .fyh-sub")).toContainText("Wrist Map");
			await picture("renamed");
			await page.locator(".fyh-half").nth(1).click();
			await expect(field).toHaveValue(LONG);
			await whole(page, size);
			await picture("back");
			await act(page, 1).click();
			await expect(page.locator(".fyh-about")).toContainText(again);
			await expect(page.locator(".fyh-head .fyh-name")).toHaveText("Wrist Map");
		});

for (const [language, words] of [
	["English", "A name has at most 40 letters."],
	["German", "Ein Name hat höchstens 40 Zeichen."],
])
	test(`a maker's long name shortened by one letter is still too long, and that is said in ${language}`, async ({
		page,
	}) => {
		await open(page);
		await SPEECH[language][0](page);
		const name = "The very best pocket timer of all the timers";
		instead.list = async () => (await backend.call("list")).map(x => (x.id === "timer" ? { ...x, name } : x));
		await fresh(page);
		await page.setViewportSize({ width: 534, height: 539 });
		await page.locator(".fyh-row .fyh-open").filter({ hasText: "The very best" }).click();
		await page.locator(".fyh-top .fyh-b:not(.fyh-way)").click();
		await page.locator(".fyh-half").nth(1).click();
		await page.locator(".fyh-field").press("End");
		await page.keyboard.press("Backspace");
		await page.keyboard.press("Enter");
		await expect(page.locator(".fyh-bad")).toHaveText(words);
		await whole(page, [488, 493]);
		await shot(page, "rename-too-long-" + language);
	});

test("nothing for others has the name: the test report, a problem report, a copied log", async ({ page, context }) => {
	await context.grantPermissions(["clipboard-read", "clipboard-write"]);
	await open(page);
	for (const [id, name] of [
		["timer", "Kitchen corner"],
		["clock", "Bedroom"],
	])
		await backend.call("mod_name", { id, name });
	await fresh(page);
	const out = [];
	for (const method of ["report_draft", "report_link", "report_open"])
		instead[method] = async arg => {
			const reply = await backend.call(method, arg);
			out.push([method, arg, reply]);
			return reply;
		};
	const card = async () => {
		await page.evaluate(() => window.Framey.open("#home"));
		await page.getByRole("button", { name: /^Kitchen corner/ }).click();
	};
	await card();
	await page.getByRole("button", { name: "Show the log" }).click();
	await page.getByRole("button", { name: "Copy" }).click();
	await expect(page.locator(".fyh-says")).toContainText("Copied");
	out.push(["log", await page.evaluate(() => navigator.clipboard.readText())]);
	await page.locator(".fyh-back").click();
	await page.getByRole("button", { name: "More for Kitchen corner" }).click();
	await page.getByRole("button", { name: "How did it go?" }).click();
	await page.getByRole("button", { name: "Partly" }).click();
	await expect(page.locator(".fyh-long")).toBeVisible();
	for (let i = 0; i < 3; i++) await page.locator(".fyh-back").click();
	await page.getByRole("button", { name: "Report", exact: true }).click();
	await expect.poll(() => out.filter(([, arg]) => arg.code === "plugin_failed").length).toBe(1);
	expect(JSON.stringify(out)).toContain("Pocket Timer");
	expect(JSON.stringify(out)).not.toMatch(/Kitchen corner|Bedroom/);
});

test("the plugin's own page has the name in its title", async ({ page }) => {
	await open(page);
	expect(await backend.call("mod_name", { id: "clock", name: "Bedroom" })).toMatchObject({
		names: { clock: "Bedroom" },
	});
	await fresh(page);
	await page.getByRole("button", { name: /^Bedroom/ }).click();
	await expect(page.locator(".fy-panel")).toContainText("The clock's own page");
	await expect(page.locator(".fy-panel")).toContainText("Bedroom");
	await expect(page.locator(".fy-panel")).not.toContainText("Night Clock");
	await shot(page, "rename-its-page");
});
