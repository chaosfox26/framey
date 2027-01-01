/* What Framey or a plugin says while the small menu is open can be read and answered there: the menu is 140 pixels high. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
const root = resolve(import.meta.dirname, "../..");
const read = file => readFileSync(resolve(root, file), "utf8");
const FILES = ["inject", "fy-registry", "fy-shell", "fy-launcher", "fy-api", "fy-move", "fy-notes", "fy-pages"];
const script = "(function(__fyt){" + FILES.map(file => read(file + ".js")).join("\n") + "\n})('small-menu-token');";
const german = JSON.parse(read("words/de.json"));

const menu = async (page, width, early = null) => {
	await page.setViewportSize({ width, height: 140 });
	await page.route("**/*", route =>
		route.request().url() === "https://framey.test/"
			? route.fulfill({ contentType: "text/html", body: '<!doctype html><body style="background:#09090f">' })
			: route.abort(),
	);
	await page.goto("https://framey.test/");
	await page.evaluate(() => {
		window.FY_RUNTIME = { panel_layout: "compact", panel_navigation: "launcher" };
		window.fyCall = function (payload) {
			const asked = JSON.parse(payload);
			if (asked.id) queueMicrotask(() => window.Framey._reply(asked.gen, asked.id, {}));
		}.bind(null); // Framey takes only one that shows no source, as the browser's own does.
	});
	await page.addScriptTag({ content: script });
	await page.evaluate(early => {
		const K = window.Framey._k("small-menu-token");
		window.lamp = K.bind("lamp", "small-menu-lamp-token", { name: "Desk Lamp" }).register({ render() {} });
		if (early) window.lamp.notify(early);
		K.openLauncher();
	}, early);
	await expect(page.getByRole("toolbar", { name: "Framey launcher" })).toBeVisible();
};
/* Everything of it that is cut off by the window or by its own box. */
const lost = part =>
	part.evaluate(box =>
		[box, ...box.querySelectorAll("div,span,button")]
			.filter(e => e.textContent && (e === box || !e.childElementCount))
			.map(e => [e.textContent, e.getBoundingClientRect(), e])
			.filter(([, r]) => r.top < 0 || r.left < 0 || r.right > innerWidth || r.bottom > innerHeight || r.height < 10)
			.map(([text, r]) => `${text.slice(0, 30)}: ${[r.left, r.top, r.right, r.bottom].map(Math.round)}`),
	);
const shot = (page, name) =>
	process.env.FRAMEY_SHOTS && page.screenshot({ path: resolve(process.env.FRAMEY_SHOTS, name + ".png") });

const NOTES = {
	short: { title: "The bulb is warm", duration: 0 },
	answers: {
		title: "Update available",
		body: "Desk Lamp 2.0.0 and Night Clock 1.4.0 are ready to install.",
		actions: [
			{ id: "a", label: "Open plugins" },
			{ id: "b", label: "Not today" },
			{ id: "c", label: "Never" },
		],
		duration: 0,
	},
	longest: { title: "Made-up title ".repeat(6), body: "Made-up words that go on. ".repeat(16), duration: 0 },
};
for (const width of [382, 462, 662])
	for (const [name, note] of Object.entries(NOTES))
		test(`a message over the small menu at ${width}: ${name}`, async ({ page }) => {
			await menu(page, width);
			await page.evaluate(note => {
				window.heard = [];
				window.lamp.notify({ ...note, onaction: id => window.heard.push(id), onclose: why => window.heard.push(why) });
			}, note);
			const said = page.locator('[role="status"][data-fy="lamp"]');
			await shot(page, `note-${width}-${name}`);
			expect(await lost(said)).toEqual([]);
			for (const button of await said.getByRole("button").all()) {
				expect((await button.boundingBox()).height).toBeGreaterThanOrEqual(48);
				const words = await button.textContent();
				expect(await button.evaluate(e => e.scrollWidth - e.clientWidth), words + " is whole").toBe(0);
			}
			await page.waitForTimeout(600);
			await said.getByRole("button").last().click({ timeout: 2000 });
			expect(await page.evaluate(() => window.heard)).toEqual(["dismiss"]);
			await expect(page.getByRole("button", { name: "Desk Lamp" })).toBeVisible();
		});

test("over the small menu they come one after the other, and a press meant for the menu answers none", async ({
	page,
}) => {
	await menu(page, 462);
	const tile = await page.getByRole("button", { name: "Desk Lamp" }).boundingBox();
	await page.evaluate(() => {
		window.heard = [];
		for (const title of ["First", "Second"])
			window.lamp.notify({ title, duration: 0, onclose: () => window.heard.push(title) });
	});
	await expect(page.getByText("First")).toBeVisible();
	await expect(page.getByText("Second")).toHaveCount(0);
	await page.mouse.click(tile.x + tile.width / 2, tile.y + tile.height / 2);
	expect(await page.evaluate(() => window.heard)).toEqual([]);
	await page.waitForTimeout(600);
	await page.getByRole("button", { name: "Dismiss" }).click();
	await expect(page.getByText("Second")).toBeVisible();
});

const PART = "Part of Framey did not load: {names}. Reload or update Framey.";
for (const width of [382, 462])
	test("a passing line stands inside the small menu at " + width, async ({ page }) => {
		await menu(page, width);
		const all = { ...german.said, ...german.words };
		const lines = ["Could not open Framey. Try again.", PART.replace("{names}", "fy-home.js, fy-notes.js")];
		const de = all["Could not open Framey. Try again."];
		if (de) lines.push(de);
		for (const [i, words] of lines.entries()) {
			await page.evaluate(words => window.Framey.toast(words, 60000), words);
			const line = page.getByText(words, { exact: true });
			await shot(page, `line-${width}-${i}`);
			expect(await lost(line)).toEqual([]);
			await line.evaluate(e => e.remove());
		}
	});

test("a message from before the menu opened, as a plugin's page starts, stands in it too", async ({ page }) => {
	await menu(page, 462, NOTES.answers);
	const said = page.locator('[role="status"][data-fy="lamp"]');
	await shot(page, "early-462");
	expect(await lost(said)).toEqual([]);
	await page.waitForTimeout(600);
	await said.getByRole("button", { name: "Dismiss" }).click({ timeout: 2000 });
	await expect(said).toHaveCount(0);
});

test("as many messages wait over the small menu as fit in the window, and none that needs an answer goes", async ({
	page,
}) => {
	await menu(page, 462);
	await page.evaluate(() => {
		window.heard = [];
		for (let i = 1; i < 6; i++)
			window.lamp.notify({
				title: "Question " + i,
				actions: [{ id: "yes", label: "Yes" }],
				duration: 0,
				onclose: why => window.heard.push(i + why),
			});
	});
	expect(await page.evaluate(() => window.heard)).toEqual([]);
});

const speakGerman = page =>
	page.evaluate(words => {
		const core = window.Framey._k("small-menu-token"),
			before = core.word;
		core.word = key => (key === "notify.dismiss" ? words[key] : before(key));
	}, german.words);
for (const width of [382, 462])
	test("the German word for Dismiss is whole at " + width, async ({ page }) => {
		await menu(page, width);
		await speakGerman(page);
		await page.evaluate(note => window.lamp.notify(note), NOTES.answers);
		const button = page.getByRole("button", { name: german.words["notify.dismiss"] });
		await shot(page, "german-" + width);
		expect(await button.evaluate(e => e.scrollWidth - e.clientWidth)).toBe(0);
	});

/* The logo in a Decky plugin's message, 48 pixels in the window and 22 over the small menu. */
const large = async page => {
	await menu(page, 536);
	await page.setViewportSize({ width: 536, height: 561 });
	await page.evaluate(() => {
		window.FY_RUNTIME.panel_layout = "window";
		window.Framey._k("small-menu-token").setPanelLayout("window");
		window.Framey.open("lamp");
	});
};
const PICTURED = {
	words: { title: "Made-up song saved", body: "It is in your made-up list now.", duration: 0 },
	bare: { body: "It is in your made-up list now.", duration: 0 },
	full: { ...NOTES.answers, icon: "" },
	longest: NOTES.longest,
};
for (const [width, size] of [
	[382, 22],
	[536, 48],
])
	for (const late of [false, true])
		for (const [name, note] of Object.entries(PICTURED))
			test(`a picture in a message at ${width}: ${name}${late ? ", a moment after the words" : ""}`, async ({
				page,
			}) => {
				await (width === 536 ? large(page) : menu(page, width));
				await page.evaluate(
					([note, late]) => {
						const made = Object.assign(document.createElement("canvas"), { width: 96, height: 64 }),
							pen = made.getContext("2d");
						pen.fillStyle = "#7ac";
						pen.fillRect(0, 0, 96, 64);
						const url = made.toDataURL("image/png");
						const picture = late ? new Promise(yes => (window.ready = () => yes(url))) : url;
						window.lamp.notify({ ...note, picture });
					},
					[note, late],
				);
				const said = page.locator('[role="status"][data-fy="lamp"]'),
					image = said.locator("img");
				if (late) {
					await expect(said).toBeVisible();
					await expect(image).toHaveCount(0);
					await page.evaluate(() => window.ready());
				}
				await expect(image).toBeVisible();
				await expect.poll(() => image.evaluate(e => e.naturalWidth)).toBe(96);
				await shot(page, `picture-${width}-${name}${late ? "-late" : ""}`);
				expect(await lost(said)).toEqual([]);
				const found = await said.evaluate(box => {
					const image = box.querySelector("img"),
						r = image.getBoundingClientRect(),
						b = box.getBoundingClientRect(),
						host = box.parentElement.getBoundingClientRect(),
						parts = [...box.querySelectorAll(".fy-note-from,.fy-note-t,.fy-note-m,.fy-note-b")].map(e => [
							e.className,
							e.getBoundingClientRect(),
						]);
					const over = [];
					parts.forEach(([name, one], i) =>
						parts.slice(i + 1).forEach(([other, two]) => {
							if (
								one.left < two.right - 1 &&
								two.left < one.right - 1 &&
								one.top < two.bottom - 1 &&
								two.top < one.bottom - 1
							)
								over.push(name + " / " + other);
						}),
					);
					return {
						size: [r.width, r.height],
						inside: r.left >= b.left && r.right <= b.right && r.top >= b.top && r.bottom <= b.bottom,
						seen: b.top >= host.top - 1 && b.bottom <= host.bottom + 1 && b.bottom <= innerHeight,
						top: document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) === image,
						over,
					};
				});
				expect(found).toEqual({ size: [size, size], inside: true, seen: true, top: true, over: [] });
			});
