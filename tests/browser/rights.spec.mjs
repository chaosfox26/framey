/* The switch "Administrator rights" with its orange warning, in the real window: in the Store, on the card and above the
   plugin's own page. The entry is the one of Framey's own list. The service is made up here, and gives no rights. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, close, fits, instead, open, press, rebuilt, shot } from "./home-room.mjs";

test.afterEach(close);
const file = name => JSON.parse(readFileSync(resolve(import.meta.dirname, "../..", name), "utf8"));
const german = file("words/de.json");
const entry = file("catalog/index.json").plugins.find(x => x.id === "battery");
const NOTE = Object.values(file("decky_runtime/compat/reviewed.json").packages)
	.map(x => x.note)
	.toSorted((a, b) => b.length - a.length)[0];
const MOST = 146; // As tall as before the words about the command, in the taller of the two fonts.
const ORANGE = "rgb(255, 159, 67)";
const state = more => ({
	right: "service",
	does: entry.administrator.does,
	on: false,
	has: false,
	waits: "",
	wrong: "",
	own: false,
	...more,
});
const store = {
	...entry,
	identity: "f".repeat(64),
	eligible: true,
	maker: "EpicGazel",
	compat: { state: "ok" },
	platform_declared: true,
};

for (const [code, words] of [
	["en", null],
	["de", german.words],
]) {
	const w = (key, english) => (words ? words[key] : english);
	const TITLE = w("rights.title", "Administrator rights");
	/* The clock of the test room stands in for Battery Limit: it has a page of its own. */
	const start = async (page, administrator) => {
		await open(page);
		if (words) {
			await backend.call("fixture_language", [code, JSON.stringify(german)]);
			await page.evaluate(code => window.Framey._k("test-token").call("language_set", { code }), code);
			await rebuilt;
			await page.evaluate(() => window.Framey.open("#home"));
		}
		let now = administrator;
		instead.list = async () =>
			(await backend.call("list")).map(x =>
				x.id === "clock" ? { ...x, name: "Battery Limit", version: "0.3.4", administrator: now, supported: true } : x,
			);
		instead.admin_state = async id => (id === "clock" ? now : {});
		instead.admin_on = async id => ((now = state({ on: true, has: true })), { ok: id });
		instead.admin_off = async id => ((now = state()), { ok: id });
	};
	/* The words are read whole, and they are orange before anything was pressed. */
	const readable = async (page, name) => {
		await fits(page);
		await shot(page, `rights-${code}-${name}`);
		for (const line of await page.locator(".fyh-rights :is(b,.fyh-warn)").all()) {
			await expect(line).toBeInViewport({ ratio: 1 });
			expect(await line.evaluate(e => getComputedStyle(e).color)).toBe(ORANGE);
		}
	};
	/* A press on the row opens the page of a plugin that runs, and its card is behind that. */
	const card = async (page, runs = true) => {
		await press(page, new RegExp("^" + w("h.plugins", "Plugins")));
		await page.getByRole("button", { name: /^Battery Limit/ }).click();
		if (runs) {
			await page.locator(".fy-panel .fy-hd").nth(1).click();
			await page.locator(".fyh-back").click();
		}
		await expect(page.locator(".fyh-rights")).toBeVisible();
	};

	test(`the switch is read before it is pressed, on the card and on the page, ${code}`, async ({ page }) => {
		await start(page, state());
		await card(page);
		const toggle = page.getByRole("switch", { name: TITLE });
		await expect(toggle).toHaveAttribute("aria-checked", "false");
		await readable(page, "card-off");
		await toggle.click();
		await expect(toggle).toHaveAttribute("aria-checked", "true");
		await readable(page, "card-on");
		await page.evaluate(() => window.Framey.open("clock"));
		await expect(page.getByText("The clock's own page")).toBeVisible();
		await expect(toggle).toHaveAttribute("aria-checked", "true");
		await shot(page, `rights-${code}-page-on`);
		await toggle.click();
		await expect(toggle).toHaveAttribute("aria-checked", "false");
		await shot(page, `rights-${code}-page-off`);
		/* The page below it needs the room: with GitHub's wider font too, the block may not grow. */
		expect(await page.locator(".fyh-strip").evaluate(e => e.offsetHeight)).toBeLessThanOrEqual(MOST);
		await expect(page.locator(".fyh-rights .fyh-warn")).toBeInViewport({ ratio: 1 });
		await page.evaluate(() => window.Framey.open("notes"));
		await expect(page.locator(".fyh-rights")).toHaveCount(0);
		await expect(page.locator(".fyh-over")).toBeHidden();
	});

	test(`everything the card may say has room, ${code}`, async ({ page }) => {
		const wrong =
			"The part for administrator rights does not answer. Restart the headset. If that does not help, open the Framey App and press Install / Update.";
		const behind =
			"Its newest settings stayed behind: there is not enough free space. They count again when you turn this on, unless some are changed before.";
		/* A Decky plugin with the flag "root", also with the longest thing that Framey says about one. */
		const whole = { right: "backend", does: {} };
		const all = {
			"all-off": state(whole),
			"all-on": state({ ...whole, on: true, has: true }),
			"all-wrong": state({ ...whole, wrong }),
			"all-behind": state({ ...whole, wrong: behind }),
		};
		const states = {
			app: state({ on: true, waits: "app" }),
			wrong: state({ wrong }),
			own: state({ own: true }),
			still: state({ on: true, has: true, still: true, wrong }),
			"not-started": state({ on: true, has: true, wrong: "Its part with administrator rights did not start." }),
			older: state({ wrong: "Only its newest version can get administrator rights. Update it first.", update: true }),
			...all,
			...Object.fromEntries(Object.entries(all).map(([name, now]) => [name + "-noted", now])),
			stopped: state(whole),
		};
		/* It only catches a hang: each card is opened by hand, and a busy computer takes 2 seconds for one. */
		test.setTimeout(10_000 + 5000 * Object.keys(states).length);
		await start(page, state());
		for (const [name, now] of Object.entries(states)) {
			const more = {
				...(name.endsWith("-noted") && { decky_compat: { note: NOTE } }),
				...(name === "stopped" && { fail: { msg: "Permission denied, made up" } }),
			};
			instead.list = async () =>
				(await backend.call("list")).map(x =>
					x.id === "clock" ? { ...x, name: "Battery Limit", administrator: now, ...more } : x,
				);
			await card(page, !more.fail);
			await readable(page, name);
			await page.locator(".fyh-back").click();
		}
	});

	test(`a plugin that can have none shows the reason instead, and which list it came from, ${code}`, async ({
		page,
	}) => {
		const refused =
			"It asks for administrator rights. Framey can give those only to plugins from Decky's ordinary list.";
		await start(page, null);
		const news = instead.update_news || (() => backend.call("update_news"));
		for (const [name, where, key, english] of [
			["test", "decky_testing", "rights.from_decky_testing", "Decky's test list"],
			[
				"own",
				{ source: "decky_custom", url: "https://example.com/plugins" },
				"rights.from_own_list",
				"Somebody's own list",
			],
		]) {
			instead.update_news = async arg => ({ ...(await news(arg)), decky: { clock: where } });
			instead.list = async () =>
				(await backend.call("list")).map(x =>
					x.id === "clock"
						? { ...x, name: "Made-Up Lamp", version: "2.1.0", administrator: { right: "backend", does: {}, refused } }
						: x,
				);
			await press(page, new RegExp("^" + w("h.plugins", "Plugins")));
			await page.getByRole("button", { name: /^Made-Up Lamp/ }).click();
			await page.locator(".fy-panel .fy-hd").nth(1).click();
			await page.locator(".fyh-back").click();
			await expect(page.getByText(words ? german.said[refused] : refused)).toBeVisible();
			await expect(page.getByText(w(key, english))).toBeVisible();
			await expect(page.locator(".fyh-rights")).toHaveCount(0);
			await fits(page);
			await shot(page, `refused-${name}-536-${code}`);
			/* fits() measures the usual size only. In the smaller window the words have to be whole. */
			await page.setViewportSize({ width: 510, height: 515 });
			for (const line of [page.getByText(words ? german.said[refused] : refused), page.getByText(w(key, english))]) {
				await expect(line).toBeInViewport({ ratio: 1 });
				expect(await line.evaluate(e => e.scrollWidth - e.clientWidth + e.scrollHeight - e.clientHeight)).toBeLessThan(
					2,
				);
			}
			await shot(page, `refused-${name}-488-${code}`);
			await page.setViewportSize({ width: 800, height: 720 });
			await page.locator(".fyh-back").click();
		}
	});

	test(`the Store shows the orange mark before the install, ${code}`, async ({ page }) => {
		await start(page, state());
		instead.catalog_list = async () => ({ rows: [store], total: 1, origin: "network" });
		await press(page, w("h.store", "Store"));
		await page.getByRole("button", { name: /^Battery Limit/ }).click();
		await expect(page.locator(".fyh-rights")).toBeVisible();
		await expect(page.getByText(w("rights.supported", "Supported by Framey"))).toBeVisible();
		await expect(page.locator(".fyh-maker")).toContainText("EpicGazel");
		await readable(page, "store");
	});

	test(`the longest sentence that an entry may say has room, ${code}`, async ({ page }) => {
		const does = {
			en: "This one sets how bright the lamps beside the lenses are, and turns them off when the headset gets too warm to wear.",
		};
		does.en = does.en.slice(0, 109) + ".";
		await start(page, state({ does }));
		instead.catalog_list = async () => ({
			rows: [{ ...store, administrator: { ...entry.administrator, does } }],
			total: 1,
			origin: "network",
		});
		await press(page, w("h.store", "Store"));
		await page.getByRole("button", { name: /^Battery Limit/ }).click();
		await readable(page, "store-long");
		await expect(page.getByText(w("press.trust", "It can do anything you can do on this headset."))).toBeInViewport({
			ratio: 1,
		});
		await page.locator(".fyh-back").click();
		await card(page);
		await readable(page, "card-long");
	});
}
