/* Tiles, pictures and makers' names as a person sees them, with made-up plugins and pictures drawn here. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import deckyFrontend from "../js/decky-frontend.cjs";

const root = resolve(import.meta.dirname, "../..");
const read = file => readFileSync(resolve(root, file), "utf8");
const files = [
	...read("fy_frontend.py")
		.match(/\nPANEL_JS = \(([^)]*)\)/)[1]
		.matchAll(/"([^"]+)"/g),
].map(m => m[1]);
/* FRAMEY_SHOTS=FOLDER also saves what each test ends with. */
const save = (page, name) =>
	process.env.FRAMEY_SHOTS &&
	page.locator(".fy-panel").screenshot({ path: resolve(process.env.FRAMEY_SHOTS, name + ".png") });

const LONG = "a-very-long-organisation-name-for-a-maker";
const mine = [
	["clock", "Night Clock", { icon: "icon.png" }],
	["lamp", "Lamp", {}],
	["lantern", "Lantern", {}],
	["lists", "Lists", { icon: "broken.png" }],
	["library", "Library", { enabled: false }],
	["map", "Wrist Map", { icon: "icon.png", enabled: false }],
].map(([id, name, more]) => ({ id, name, version: "1.0.0", enabled: true, compat: { state: "ok" }, ...more }));
const listed = [
	["rain", "Rain Window", "example", "Quiet rain on the desk, with a timer that ends it.", true],
	["orbit", "Orbit", LONG, "Planets that go around your hand.", false],
	["lamp", "Lamp", "somebody", "", true],
	[
		"words",
		"A Plugin With The Longest",
		"tiny-studio",
		"One new word every day, with its story and how to say it.",
		true,
	],
	["fish", "Fish", "example", "They swim.", true],
].map(([id, name, maker, description, picture]) => ({
	id,
	name,
	maker,
	description,
	picture,
	version: "1.2.0",
	identity: id,
	eligible: true,
	category: "tools",
	compat: { state: "ok" },
	platform_declared: true,
	compatibility: { status: "compatible", basis: "declared_requirements", reason: "Declared requirements match." },
	source: { repository: "https://github.com/" + maker + "/" + id, commit: "a".repeat(40), path: "" },
}));

const VERSIONS = [{ name: "1.2.0", identity: "one", hash: "b".repeat(64) }];
const open = async (page, { decky = false, refused = "" } = {}) => {
	const errors = [];
	page.on("pageerror", error => errors.push(error.message));
	await page.setViewportSize({ width: 800, height: 720 });
	await page.route("**/*", route =>
		route.request().url() === "https://framey.test/"
			? route.fulfill({
					contentType: "text/html",
					body: "<!doctype html><body style='margin:0;background:#000'></body>",
				})
			: route.abort(),
	);
	await page.goto("https://framey.test/");
	await page.evaluate(
		({ mine, listed, icon, decky }) => {
			window.FY_ICON_URL = icon;
			window.FY_RUNTIME = {
				version: "1.1.0",
				lang: "en",
				platform: "linux-aarch64",
				trusted_input: "off",
				panel_navigation: "launcher",
				panel_layout: "window",
			};
			/* A small scene with a sun and hills, so that cutting it wrongly shows. */
			const draw = (id, width, height) => {
				const canvas = document.createElement("canvas"),
					pen = canvas.getContext("2d"),
					hue = [...id].reduce((sum, letter) => sum + letter.charCodeAt(0) * 37, 0) % 360;
				Object.assign(canvas, { width, height });
				const sky = pen.createLinearGradient(0, 0, 0, height);
				sky.addColorStop(0, `hsl(${hue} 60% 22%)`);
				sky.addColorStop(1, `hsl(${(hue + 50) % 360} 70% 60%)`);
				pen.fillStyle = sky;
				pen.fillRect(0, 0, width, height);
				pen.fillStyle = "#ffe9b0";
				pen.beginPath();
				pen.arc(width * 0.62, height * 0.42, height * 0.17, 0, 7);
				pen.fill();
				pen.fillStyle = `hsl(${hue} 50% 14%)`;
				pen.beginPath();
				pen.ellipse(width * 0.3, height * 1.15, width * 0.5, height * 0.5, 0, 0, 7);
				pen.fill();
				return canvas.toDataURL("image/png");
			};
			window.asked = [];
			window.most = 0;
			let now = 0;
			const answers = {
				list: () => mine,
				state_get: () => ({ order: mine.map(x => x.id), hidden: [], prefs: {} }),
				status: () => ({ settings_state: "ok" }),
				decky_runtime_status: () => ({ installed: true, enabled: true, generation: 1, phase: "enabled" }),
				catalog_list: () => ({ rows: listed, total: listed.length, origin: "downloaded" }),
				catalog_sources: () => ({ source: { id: "stable" } }),
				catalog_details: arg => ({ entry: listed.find(x => x.id === arg.id), origin: "downloaded" }),
				picture: async arg => {
					window.asked.push(arg);
					window.most = Math.max(window.most, ++now);
					await new Promise(done => setTimeout(done, 20));
					now--;
					if (arg.plugin === "lists") return { url: "data:image/png;base64,AAAA" };
					if (arg.id === "lamp" && !decky) return { none: "none" };
					return { url: arg.plugin ? draw(arg.plugin, 256, 256) : draw(arg.id, decky ? 1280 : 256, decky ? 800 : 256) };
				},
			};
			window.fyCall = function (raw) {
				const call = JSON.parse(raw);
				if (!call.id) return;
				Promise.resolve((answers[call.method] || (() => ({})))(call.arg)).then(reply =>
					window.Framey._reply(call.gen, call.id, reply),
				);
			}.bind(null);
		},
		{
			mine,
			listed: decky
				? listed.map(x => ({ ...x, picture: x.id !== "orbit", format: "decky", read_only: true, versions: VERSIONS }))
				: listed.map(x => (x.id === refused ? { ...x, eligible: false } : x)),
			icon: "data:image/svg+xml," + encodeURIComponent(read("icon.svg")),
			decky,
		},
	);
	/* The Decky Store comes with the optional support package. */
	const store = `const FRAMEY_DECKY_HELD = {};
${deckyFrontend.SOURCE}
__FY._k(__fyt).optionalRuntime = { store: context => Promise.resolve(createFrameyDeckyStore({
	...context, generation: 1, current: () => true, alive: context.alive, importEnabled: false })) };`;
	/* fy-optional.js would fetch the real package. */
	const source =
		files
			.filter(file => !decky || file !== "fy-optional.js")
			.map(read)
			.join("\n") + (decky ? "\n" + store : "");
	await page.addScriptTag({ content: "(function(__fyt){" + source + "\n})('test-token')" });
	await page.evaluate(plugins => {
		const core = window.Framey._k("test-token");
		plugins
			.filter(x => x.enabled)
			.forEach(x => core.bind(x.id, x.id + "-token", { name: x.name, icon: x.icon }).register({ render() {} }));
	}, mine);
	return errors;
};
const quiet = async page => {
	await expect
		.poll(async () => {
			const before = await page.evaluate(() => window.asked.length);
			await page.waitForTimeout(250);
			return (await page.evaluate(() => window.asked.length)) - before;
		})
		.toBe(0);
	expect(await page.evaluate(() => window.most)).toBeLessThan(2);
};
/* No line leaves its row, a maker is whole, and no picture is larger than its tile. */
const whole = async page =>
	expect(
		await page.evaluate(() => {
			const wrong = [];
			document.querySelectorAll(".fyh-made,.fys-made").forEach(words => {
				const maker = words.querySelector(".fyh-maker,.fys-maker"),
					room = words.getBoundingClientRect(),
					at = maker.getBoundingClientRect();
				if (
					maker.scrollHeight > maker.clientHeight + 1 ||
					maker.scrollWidth > maker.clientWidth + 1 ||
					at.bottom > room.bottom + 1
				)
					wrong.push("maker cut: " + maker.textContent);
				const name = words.querySelector(".fyh-name,.fys-name");
				/* Below the line there has to be room for a g or a p. */
				if (name.scrollHeight > name.clientHeight + 1) wrong.push("name cut: " + name.textContent);
				const sub = words.querySelector(".fyh-sub,.fys-sub"),
					line = sub && sub.getBoundingClientRect();
				if (line && line.top < room.bottom - 3 && line.bottom > room.bottom + 1)
					wrong.push("half a line: " + sub.textContent);
			});
			document.querySelectorAll(".fyi").forEach(tile => {
				const image = tile.querySelector("img");
				if (image && image.getBoundingClientRect().width > tile.getBoundingClientRect().width)
					wrong.push("picture too large");
			});
			const box = document.querySelector(".fyh,.fys");
			if (box && box.scrollHeight > box.clientHeight + 1) wrong.push("taller than the window");
			return wrong;
		}),
	).toEqual([]);

test("the Plugins page", async ({ page }) => {
	const errors = await open(page);
	await page.evaluate(() => window.Framey.open("#home"));
	await expect(page.locator(".fyh .fyi img")).toHaveCount(1);
	await quiet(page);
	await save(page, "1-plugins");
	await whole(page);
	await page.getByRole("button", { name: /^Night Clock/ }).hover();
	await page.getByRole("button", { name: "Next page" }).click();
	await expect(page.locator(".fyh .fyi-off img")).toHaveCount(1);
	await save(page, "2-plugins-off");
	expect(await page.evaluate(() => window.asked)).toEqual([
		{ plugin: "clock" },
		{ plugin: "lists" },
		{ plugin: "map" },
	]);
	expect(errors).toEqual([]);
});

test("the Store page and one plugin", async ({ page }) => {
	const errors = await open(page);
	await page.evaluate(() => window.Framey.open("#home"));
	await page.getByRole("button", { name: "Store", exact: true }).click();
	/* Three plugins stand on the first page, above the row to Decky's list (design/easy-decky.md). */
	await expect(page.locator(".fyh .fyi img")).toHaveCount(1);
	await quiet(page);
	await save(page, "3-store");
	await whole(page);
	expect(await page.evaluate(() => window.asked.filter(x => x.id).map(x => x.id))).toEqual(["rain", "lamp"]);
	await page.getByRole("button", { name: "Next page" }).click();
	await expect(page.locator(".fyh .fyi img")).toHaveCount(2);
	await quiet(page);
	await save(page, "3-store-next");
	await whole(page);
	expect(await page.evaluate(() => window.asked.filter(x => x.id).map(x => x.id))).toEqual([
		"rain",
		"lamp",
		"words",
		"fish",
	]);
	await page.getByRole("button", { name: "Previous page" }).click();
	await page.getByRole("button", { name: /^Orbit/ }).click();
	await expect(page.locator(".fyh-maker")).toHaveText("By " + LONG);
	await save(page, "4-store-plugin");
	await whole(page);
	expect(errors).toEqual([]);
});

test("the full Store", async ({ page }) => {
	const errors = await open(page);
	await page.evaluate(() => window.Framey.open("#discover"));
	await expect(page.locator(".fys .fyi img")).toHaveCount(2);
	await quiet(page);
	await save(page, "5-full-store");
	await whole(page);
	await page.getByRole("button", { name: "Details: Rain Window" }).click();
	await expect(page.locator(".fys-head .fyi img")).toHaveCount(1);
	await save(page, "6-full-store-plugin");
	await whole(page);
	expect(errors).toEqual([]);
});

test("a long maker's name is whole beside the widest label", async ({ page }) => {
	const errors = await open(page, { refused: "orbit" });
	await page.evaluate(() => window.Framey.open("#home"));
	await page.getByRole("button", { name: "Store", exact: true }).click();
	await expect(page.getByRole("button", { name: /^Orbit/ })).toContainText("Can't add here");
	await quiet(page);
	await save(page, "11-store-wide-label");
	await whole(page);
	await page.evaluate(() => window.Framey.open("#discover"));
	await expect(page.locator(".fys-row", { hasText: "Orbit" })).toContainText("By " + LONG);
	await quiet(page);
	await save(page, "12-full-store-wide-label");
	await whole(page);
	expect(errors).toEqual([]);
});

test("Decky's pictures are wide, and open large and whole", async ({ page }) => {
	const errors = await open(page, { decky: true });
	await page.evaluate(() => window.Framey.open("#decky-store"));
	await expect(page.locator(".fys .fyi img")).toHaveCount(3);
	await quiet(page);
	await save(page, "7-decky-store");
	await whole(page);
	await page.getByRole("button", { name: "Details: Rain Window" }).click();
	await expect(page.locator(".fys-head .fyi img")).toHaveCount(1);
	await save(page, "8-decky-plugin");
	await whole(page);
	await page.getByRole("button", { name: "See the picture" }).click();
	const large = await page.locator(".fys-shot").boundingBox();
	expect(large.width).toBeGreaterThan(480);
	expect(Math.abs(large.width / large.height - 1.6)).toBeLessThan(0.02);
	await save(page, "9-decky-picture");
	expect(errors).toEqual([]);
});

test("the launcher", async ({ page }) => {
	const errors = await open(page);
	await page.evaluate(() => window.Framey._k("test-token").openLauncher());
	await expect(page.locator(".fy-launcher-mark img").nth(1)).toBeVisible();
	await quiet(page);
	await page.waitForTimeout(400);
	await save(page, "10-launcher");
	expect(errors).toEqual([]);
});
