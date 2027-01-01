/* Every version of a plugin, in the real window: that forty of them are pages without scrolling, in two sizes and two
   languages, and that the real service goes back and forth between the two copies on the headset. */
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, close, fits, instead, open, press, rebuilt, shot, speakMadeUp } from "./home-room.mjs";

test.afterEach(close);

const speakGerman = async page => {
	const words = readFileSync(resolve(import.meta.dirname, "../../words/de.json"), "utf8");
	await backend.call("fixture_language", ["de", words]);
	await page.evaluate(() => window.Framey._k("test-token").call("language_set", { code: "de" }));
	await rebuilt;
	await page.evaluate(() => window.Framey.open("#home"));
	await expect(page.locator(".fyh-row").first()).toBeVisible();
};
const SPEECH = { English: async () => {}, German: speakGerman, "made-up": speakMadeUp };
const SIZES = [
	[536, 561],
	[488, 493],
];
const NOTES = "The light is softer in the evening, the list of lamps opens faster, and a lamp without power says so. ";
const forty = Array.from({ length: 40 }, (_, i) => ({
	key: "key-" + i,
	identity: "identity-" + i,
	version: i === 6 ? "4.33.0-beta.12" : "4." + (39 - i) + ".0",
	day: "2026-1" + (i < 20 ? 1 : 0) + "-" + String(28 - (i % 20)),
	notes: i === 0 ? NOTES.repeat(4) : "",
	newest: i === 0,
	test: i === 6,
	here: i === 1,
	kept: i === 2,
	worked: true,
	fits: i !== 3,
	why: i === 3 ? "This plugin needs Framey 9.0.0 or newer." : "",
}));
/* The clock with an older copy beside it, held at its version, and a list with everything that a row can say. */
const madeUp = held => {
	const kept = { version: "4.37.0", older: true, worked: true };
	instead.list = async () =>
		(await backend.call("list")).map(x => (x.id === "clock" ? { ...x, version: "4.38.0", kept, nosource: "" } : x));
	instead.state_get = async () => {
		const state = await backend.call("state_get");
		return { ...state, frozen: held ? { clock: { at: 1, version: "4.38.0" } } : {} };
	};
	const note = "Older ones could not be fetched. Check the Wi-Fi, then open this page again.";
	instead.versions_list = async arg =>
		arg.page
			? { ok: true }
			: { id: "clock", version: "4.38.0", stays: held, note: held ? note : "", more: 0, versions: forty };
};
/* Everything inside the window, large enough, and no button, message or sentence cut off. */
const whole = async (page, [width, height]) => {
	const wrong = await page.evaluate(() => {
		const box = document.querySelector(".fyh"),
			frame = box.getBoundingClientRect(),
			found = [];
		if (box.scrollHeight > box.clientHeight + 1) found.push("content is taller than the window");
		const all = [...box.querySelectorAll(".fyh-b")].filter(e => !e.hidden && e.checkVisibility());
		all.forEach((e, i) => {
			const r = e.getBoundingClientRect(),
				name = e.getAttribute("aria-label");
			if (Math.min(r.width, r.height) < 63.5) found.push("small: " + name);
			if (r.left < frame.left - 1 || r.right > frame.right + 1 || r.bottom > frame.bottom + 1)
				found.push("outside: " + name);
			all.slice(i + 1).forEach(o => {
				const s = o.getBoundingClientRect();
				if (r.left < s.right - 1 && s.left < r.right - 1 && r.top < s.bottom - 1 && s.top < r.bottom - 1)
					found.push("overlap: " + name + " / " + o.getAttribute("aria-label"));
			});
		});
		box.querySelectorAll(".fyh-act,.fyh-who,.fyh-name,.fyh-why,.fyh-pages,.fyh-soft.fyh-text").forEach(e => {
			if (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 2) found.push("cut: " + e.textContent);
		});
		return { found, size: [box.clientWidth, box.clientHeight] };
	});
	expect(wrong).toEqual({ found: [], size: [width, height] });
};
const act = (page, at) => page.locator(".fyh-foot .fyh-act").nth(at);
const row = (page, name) => page.locator(".fyh-row .fyh-open").filter({ hasText: name });

for (const [language, speak] of Object.entries(SPEECH))
	for (const size of SIZES)
		for (const held of [false, true])
			test(`forty versions in ${language} at ${size.join(" x ")}${held ? ", held" : ""}`, async ({ page }) => {
				test.setTimeout(90000); // Up to fourteen pages and back. On a busy headset that takes longer than one test may.
				const picture = name => shot(page, ["versions", language, size[0], held ? "held" : "free", name].join("-"));
				await open(page);
				await speak(page);
				madeUp(held);
				await page.setViewportSize({ width: size[0] + 46, height: size[1] + 46 });
				/* A press on it in the list opens its own page, so this is the way of its dots and then Back. */
				await page.evaluate(() => {
					localStorage.setItem("fyHome", JSON.stringify({ tab: "plugins", plugin: "clock", at: Date.now() }));
					window.Framey.open("#home");
					window.Framey.redraw();
				});
				await expect(page.locator(".fyh-head")).toBeVisible();
				await whole(page, size);
				await picture("plugin");
				await page.locator(".fyh-top .fyh-b:not(.fyh-way)").click();
				await whole(page, size);
				await picture("options");
				await page.locator(".fyh-options .fyh-half").nth(1).click();
				await expect(row(page, "4.39.0")).toBeVisible();
				await whole(page, size);
				await picture("list");
				const pages = held ? 14 : 10;
				for (let i = 1; i < pages; i++) {
					await page.locator(".fyh-pages .fyh-b").last().click();
					await whole(page, size);
				}
				await expect(row(page, "4.0.0")).toBeVisible();
				await picture("last");
				for (let i = 1; i < pages; i++) await page.locator(".fyh-pages .fyh-b").first().click();
				for (const [version, buttons] of [
					["4.39.0", 2],
					["4.38.0", 1],
					["4.37.0", 1],
					["4.36.0", 0],
					["4.35.0", 1],
				]) {
					if (!(await row(page, version).count())) await page.locator(".fyh-pages .fyh-b").last().click();
					await row(page, version).click();
					await expect(page.locator(".fyh-head")).toContainText(version);
					await expect(page.locator(".fyh-foot .fyh-act")).toHaveCount(buttons);
					await whole(page, size);
					await picture(version);
					await page.locator(".fyh-back").click();
				}
			});

/* Where somebody with a broken plugin looks first, with as much on it as there can be, and its dots. */
for (const [language, speak] of Object.entries(SPEECH))
	for (const size of SIZES)
		for (const system of [false, true])
			test(`one that stopped, in ${language} at ${size.join(" x ")}${system ? ", with a system part" : ""}`, async ({
				page,
			}) => {
				await open(page);
				await speak(page);
				const more = {
					version: "4.38.0",
					fail: { msg: "TypeError: made-up fault", what: "backend" },
					held: true,
					own_way: system,
					kept: system ? null : { version: "4.37.0", older: true, worked: true },
					nosource: "",
					messages: true,
					aside: system ? "" : "~/.config/framey/plugins/clock.settings-4.39.0-2 (+1)",
				};
				instead.list = async () => (await backend.call("list")).map(x => (x.id === "clock" ? { ...x, ...more } : x));
				await page.setViewportSize({ width: size[0] + 46, height: size[1] + 46 });
				await page.evaluate(() => {
					localStorage.setItem("fyHome", JSON.stringify({ tab: "plugins", plugin: "clock", at: Date.now() }));
					window.Framey.open("#home");
					window.Framey.redraw();
				});
				const picture = name => shot(page, ["stopped", language, size[0], system ? "whole" : "own", name].join("-"));
				await expect(page.locator(".fyh-head")).toBeVisible();
				await picture("plugin");
				await whole(page, size);
				await expect(page.locator(".fyh-about .fyh-row")).toHaveCount(system ? 0 : 1);
				await page.locator(".fyh-top .fyh-b:not(.fyh-way)").click();
				await expect(page.locator(".fyh-options .fyh-row")).toHaveCount(system ? 3 : 2);
				await picture("options");
				await whole(page, size);
			});

const manifest = version => ({
	"plugin.json": JSON.stringify({ id: "desklamp", name: "Desk Lamp", version, platform: ["linux-aarch64"] }),
	"main.js": "1",
});
test("back and forth between two copies with the real service, one press each, and it stays where it was put", async ({
	page,
}) => {
	await open(page);
	for (const version of ["1.0.0", "1.2.0"]) {
		const path = await backend.call("fixture_zip", ["lamp-" + version + ".zip", manifest(version)]);
		expect(path).toBeTruthy();
	}
	const fromFile = async version => {
		await press(page, "Store");
		await press(page, "File or link");
		await page.getByRole("button", { name: /^From a file/ }).click();
		const picker = page.getByRole("dialog"),
			file = picker.getByRole("option", { name: new RegExp("^lamp-" + version.replaceAll(".", "\\.")) });
		await expect(picker.getByRole("option").first()).toBeVisible();
		while (!(await file.count())) await picker.getByRole("button", { name: "Next" }).click();
		await file.click();
		await press(page, /^(Install|Update)$/);
		await expect(page.getByText("Desk Lamp is ready")).toBeVisible();
	};
	await fromFile("1.0.0");
	await fromFile("1.2.0");
	await press(page, /^Desk Lamp/);
	await fits(page);
	await act(page, -1).waitFor();
	await press(page, "Go back");
	await expect(page.getByText("Version 1.0.0 is back")).toBeVisible();
	const now = async () => (await backend.call("list")).find(x => x.id === "desklamp");
	expect((await now()).version).toBe("1.0.0");
	expect((await backend.call("state_get")).frozen.desklamp.version).toBe("1.0.0");
	await expect(page.getByRole("button", { name: "Let it update" })).toBeVisible();
	await press(page, "More for Desk Lamp");
	await press(page, /^Versions/);
	await expect(page.locator(".fyh-who")).toContainText("It stays at version 1.0.0.");
	await fits(page);
	await press(page, /^1\.2\.0/);
	await press(page, "Use this version");
	await expect(page.getByText("Version 1.2.0 is back")).toBeVisible();
	expect((await now()).version).toBe("1.2.0");
	expect((await backend.call("state_get")).frozen.desklamp).toBeUndefined();
});
