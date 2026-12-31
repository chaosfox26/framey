/* Pinning a plugin in the real window with the real service: how many presses, that it fits, and that it stays. */
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, close, open, rebuilt, shot, speakMadeUp } from "./home-room.mjs";

test.afterEach(close);

const speakGerman = async page => {
	const words = readFileSync(resolve(import.meta.dirname, "../../words/de.json"), "utf8");
	await backend.call("fixture_language", ["de", words]);
	await page.evaluate(() => window.Framey._k("test-token").call("language_set", { code: "de" }));
	await rebuilt;
	await page.evaluate(() => window.Framey.open("#home"));
	await expect(page.locator(".fyh-row").first()).toBeVisible();
};
/* How to speak it, and the words on the button and beside it. The made-up language only has to fit. */
const SPEECH = {
	English: [async () => {}, "Pin to the top", "Pinned. It comes first now.", "Unpin"],
	German: [speakGerman, "Oben anheften", "Angeheftet. Es steht jetzt vorn.", "Nicht mehr anheften"],
	"a language with longer words": [speakMadeUp, /./, /./, /./],
};
/* The two sizes of the page inside Framey's window. */
const SIZES = [
	[536, 561],
	[488, 493],
];
const button = (page, name) => page.getByRole("button", { name, exact: typeof name === "string" });
const names = page => page.locator(".fyh-row .fyh-name").allTextContents();
/* Everything inside the window, large enough, and no label or message cut off. */
const whole = async (page, [width, height]) => {
	const wrong = await page.evaluate(() => {
		const box = document.querySelector(".fyh"),
			frame = box.getBoundingClientRect(),
			found = [];
		if (box.scrollHeight > box.clientHeight + 1) found.push("content is taller than the window");
		const all = [...box.querySelectorAll(".fyh-b")].filter(e => !e.hidden && e.checkVisibility()),
			spot = e => e.getBoundingClientRect();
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
		box.querySelectorAll(".fyh-act,.fyh-tab,.fyh-pages,.fyh-said").forEach(e => {
			if (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1) found.push("cut: " + e.textContent);
		});
		return { found, size: [box.clientWidth, box.clientHeight] };
	});
	expect(wrong).toEqual({ found: [], size: [width, height] });
};

for (const [language, [speak, pin, done, unpin]] of Object.entries(SPEECH))
	for (const size of SIZES)
		test(`in ${language} at ${size.join(" x ")}, the last plugin is pinned, stands first and goes back`, async ({
			page,
		}) => {
			const act = page.locator(".fyh-half").first();
			const picture = name => shot(page, ["pin", language.split(" ").at(-1), size[0], name].join("-"));
			await open(page);
			await speak(page);
			await page.setViewportSize({ width: size[0] + 46, height: size[1] + 46 });
			const before = await names(page);
			await expect(button(page, /^Wrist Map/)).toHaveCount(0);
			await expect(page.locator("[data-pinned]")).toHaveCount(0);
			await picture("before");
			await page.locator(".fyh-pages .fyh-b").last().click();
			await button(page, /^Wrist Map/).click();
			await page.locator(".fyh-top .fyh-b:not(.fyh-way)").click();
			await whole(page, size);
			await expect(page.locator(".fyh-go")).toHaveCount(0);
			await picture("menu");
			await expect(act).toHaveText(pin);
			await act.click();
			await expect(page.locator(".fyh-said")).toHaveText(done);
			expect(await names(page)).toEqual(["Wrist Map", ...before.slice(0, 3)]);
			await whole(page, size);
			await picture("pinned");

			/* One press from the first page now, also in the next window. */
			await page.evaluate(() => {
				localStorage.clear();
				window.Framey.open("#home");
				window.Framey.redraw();
			});
			await expect(page.locator(".fyh-row .fyh-name").first()).toHaveText("Wrist Map");
			await button(page, /^Wrist Map/).click();
			await page.locator(".fyh-top .fyh-b:not(.fyh-way)").click();
			await whole(page, size);
			await expect(act).toHaveText(unpin);
			await act.click();
			await expect(page.locator("[data-pinned]")).toHaveCount(0);
			await expect(button(page, /^Wrist Map/)).toBeVisible();
			await whole(page, size);
			await picture("unpinned");
			expect((await backend.call("state_get")).pinned).toEqual([]);
		});

for (const [language, speak, options, pin] of [
	["English", async () => {}, "More options", "Pin to the top"],
	["German", speakGerman, "Weitere Optionen", "Oben anheften"],
])
	test(`in ${language}, Plugin tools has the pin beside Hide, and its words fit`, async ({ page }) => {
		const rows = page.locator(".fyp-row");
		/* Turns pages until the row shows. */
		const choose = async text => {
			await expect(page.locator(".fyp-row,.fyp-turn")).not.toHaveCount(0);
			while (!(await rows.filter({ hasText: text }).count())) await page.locator(".fyp-turn").last().click();
			return rows.filter({ hasText: text });
		};
		const check = async name => {
			await shot(page, "pin-tools-" + name + "-" + language);
			const cut = await page.evaluate(() =>
				[...document.querySelectorAll(".fyp-name,.fyp-sub")]
					.filter(e => e.checkVisibility() && e.scrollWidth > e.clientWidth + 1)
					.map(e => e.textContent),
			);
			expect(cut).toEqual([]);
		};
		await open(page);
		await speak(page);
		await page.setViewportSize({ width: 534, height: 539 });
		await page.evaluate(() => window.Framey.open("#modules"));
		await (await choose("Pocket Timer")).click();
		await (await choose(options)).click();
		await expect(rows.first()).toContainText(pin);
		await check("before");
		await rows.first().click();
		await expect(rows.first()).not.toContainText(pin);
		expect((await backend.call("state_get")).pinned).toEqual(["timer"]);
		await check("pinned");
	});

test("a removed plugin keeps its pin with its settings, and loses it with them", async ({ page }) => {
	await open(page);
	for (const id of ["notes", "timer"]) await backend.call("mod_order", { id, pinned: true });
	expect((await backend.call("state_get")).pinned).toEqual(["notes", "timer"]);
	await backend.call("uninstall", { id: "timer", purge: true });
	await backend.call("uninstall", { id: "notes", purge: false });
	expect((await backend.call("state_get")).pinned).toEqual(["notes"]);
});
