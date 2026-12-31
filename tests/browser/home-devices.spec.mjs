/* A plugin asks for a device at home, in the real window with the real service and a made-up home network. */
import { test, expect } from "@playwright/test";
import { backend, build, calls, close, fits, instead, open, press, shot } from "./home-room.mjs";

test.afterEach(close);

const LONG = {
	name: "The Wonderful Lamp Switch And Light Show For Rooms",
	lamp: {
		label: "the lamp or light strip in your room",
		why: "Follows the colours of the game, and turns off at its end",
	},
};
const FULL = "192.168.100.200";

/* The plugin's own page has one button, which asks. What it hears stands beside it. */
const begin = async (page, says = {}) => {
	await open(page);
	await backend.call("fixture_home", says);
	await backend.call("enable", "switch");
	await build(page);
	await page.evaluate(name => {
		window.Framey._k("test-token")
			.bind("switch", "switch-token", { name })
			.register({
				/* Its page is drawn anew when the person comes back, so it keeps what it heard. */
				render(box, api) {
					const heard = document.createElement("p"),
						ask = document.createElement("button"),
						hears = words => (document.querySelector(".fy-panel p").textContent = window.heard = words);
					heard.textContent = window.heard || "";
					ask.textContent = "Choose a lamp";
					ask.onclick = () =>
						api.home.choose("lamp").then(
							x => hears(x ? "Using " + x.name : "Not now, then"),
							e => hears("Refused: " + e.code),
						);
					box.append(ask, heard);
				},
			});
		window.Framey.open("switch");
	}, says.name || "Lamp Switch");
	/* The service's test room hands over what a plugin's page may ask as itself. */
	instead.home_state = arg => backend.call("home_state", arg);
};
const ask = async page => {
	await page.getByRole("button", { name: "Choose a lamp" }).click();
	await expect(page.getByRole("button", { name: /^Living room lamp|^Living/ })).toBeVisible();
	await fits(page);
	await whole(page);
};
/* Every word of a question can be read: nothing is cut off, hidden behind "…" or lies below the buttons. */
const whole = async page =>
	expect(
		await page.evaluate(() => {
			const box = document.querySelector(".fyh"),
				foot = box.querySelector(".fyh-foot").getBoundingClientRect(),
				cut = [];
			box.querySelectorAll(".fyh-q,.fyh-who,.fyh-q+.fyh-sub,.fyh-notes>div,.fyh-text,.fyh-title").forEach(e => {
				const at = e.getBoundingClientRect();
				if (e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1 || at.bottom > foot.top + 1)
					cut.push(e.textContent);
			});
			return cut;
		}),
	).toEqual([]);
/* Neither answer counts at once, so a person's press comes a moment later. */
const answer = async (page, name) => {
	await page.waitForTimeout(600);
	await page.getByRole("button", { name, exact: true }).click();
};

test("from the plugin's button to its lamp, and back again", async ({ page }) => {
	await begin(page);
	await page.getByRole("button", { name: "Choose a lamp" }).click();
	await expect(page.getByText("Looking for devices in your home network…")).toBeVisible();
	await shot(page, "1-looking");
	await expect(page.getByRole("button", { name: /^Living room lamp/ })).toBeVisible();
	await fits(page);
	await whole(page);
	await shot(page, "2-list");
	await page.getByRole("button", { name: /^Living room lamp/ }).click();
	await expect(page.getByText("Let Lamp Switch use “Living room lamp”?")).toBeVisible();
	await expect(page.getByRole("button", { name: "Not now" })).toBeFocused();
	await fits(page);
	await whole(page);
	await shot(page, "3-question");
	await answer(page, "Allow");
	await expect(page.getByText("Using Living room lamp")).toBeVisible();
	expect((await backend.call("home_list", { id: "switch" })).devices).toHaveLength(1);

	await page.evaluate(() => {
		window.Framey._k("test-token").homePlugin = "switch";
		window.Framey.open("#home");
	});
	await expect(page.getByRole("button", { name: "Devices at home" })).toBeVisible();
	await fits(page);
	const line = page.getByRole("button", { name: "Add-on dev? Check here" });
	const before = (await line.boundingBox()).y;
	await shot(page, "7-plugin");
	await press(page, "Devices at home");
	await expect(page.getByRole("button", { name: "Remove Living room lamp" })).toBeVisible();
	expect((await line.boundingBox()).y, "the last line stays at the bottom").toBe(before);
	await shot(page, "8-taking-back");
	await press(page, "Remove Living room lamp");
	await expect(page.getByText("may use no device")).toBeVisible();
	expect((await backend.call("home_list", { id: "switch" })).devices).toEqual([]);
});

test("a double press on a device answers nothing", async ({ page }) => {
	await begin(page);
	for (const part of [0.1, 0.3, 0.5, 0.7, 0.9]) {
		await ask(page);
		const rows = await page.getByRole("button", { name: /^Router/ }).boundingBox();
		const at = await page.getByRole("button", { name: /^Living room lamp/ }).boundingBox();
		for (const y of [at.y + at.height / 2, rows.y + rows.height / 2]) {
			if (!(await page.getByRole("button", { name: /^Living room lamp/ }).count())) break;
			await page.mouse.click(at.x + at.width * part, y, { clickCount: 1 });
			await page.waitForTimeout(150);
			await page.mouse.click(at.x + at.width * part, y, { clickCount: 2 });
			await page.keyboard.press("Enter");
			await page.waitForTimeout(100);
		}
		expect(calls.filter(x => x === "home_answer")).toEqual([]);
		await page.evaluate(() => window.Framey.open("switch"));
		await expect(page.getByText("Not now, then")).toBeVisible();
		await page.evaluate(() => (document.querySelector(".fy-panel p").textContent = window.heard = ""));
	}
});

test("a script in the page can neither ask nor allow", async ({ page }) => {
	await begin(page);
	const click = name =>
		page.evaluate(
			name =>
				[...document.querySelectorAll("[aria-label],button")]
					.filter(e => (e.getAttribute("aria-label") || e.textContent) === name)
					.forEach(e => e.click()),
			name,
		);
	await click("Choose a lamp");
	await page.waitForTimeout(300);
	expect(calls.filter(x => x === "home_ask")).toEqual([]);
	await ask(page);
	await page.getByRole("button", { name: /^Living room lamp/ }).click();
	await expect(page.getByRole("button", { name: "Allow" })).toBeVisible();
	await page.waitForTimeout(600);
	await click("Allow");
	await page.waitForTimeout(300);
	expect(calls.filter(x => x === "home_answer")).toEqual([]);
});

test("an address is typed without a keyboard", async ({ page }) => {
	await begin(page);
	await ask(page);
	await page.getByRole("button", { name: "Type its address" }).click();
	await expect(page.getByRole("textbox", { name: "Address" })).toBeVisible();
	await shot(page, "4-number-pad");
	await fits(page);
	await whole(page);
	for (const key of ["4", "0"]) await press(page, key);
	await expect(page.getByRole("textbox", { name: "Address" })).toHaveValue("192.168.1.40");
	await press(page, "Next");
	await expect(page.getByText(/^Let Lamp Switch use/)).toBeVisible();
	await fits(page);
	await whole(page);
	await answer(page, "Not now");
	await expect(page.getByText("Not now, then")).toBeVisible();
	await ask(page);
	await press(page, "Type its address");
	for (const key of ["9", "9"]) await press(page, key);
	await press(page, "Next");
	await shot(page, "5-not-found");
	await expect(page.getByRole("textbox", { name: "Address" })).toHaveValue("192.168.1.99");
});

test("an address is typed with a keyboard too", async ({ page }) => {
	await begin(page);
	await ask(page);
	await page.getByRole("button", { name: "Type its address" }).click();
	const field = page.locator(".fyh-field");
	await field.click();
	await page.keyboard.type("40");
	await expect(field).toHaveValue("192.168.1.40");
});

test("the router gets a stricter question", async ({ page }) => {
	await begin(page);
	await ask(page);
	await page.getByRole("button", { name: /^Router/ }).click();
	await expect(page.getByText("This is your router.")).toBeVisible();
	await fits(page);
	await whole(page);
	await shot(page, "6-router");
	await answer(page, "Allow anyway");
	await expect(page.getByText("Using Router")).toBeVisible();
});

for (const [width, height] of [
	[800, 720],
	[582, 542],
])
	test("the longest words fit at " + width + " x " + height, async ({ page }) => {
		await begin(page, LONG);
		await page.setViewportSize({ width, height });
		const name = "W".repeat(12) + " lamp in the big living room";
		const seen = { ticket: "t", name: name.slice(0, 40), address: FULL, port: 65535, sure: true, router: false };
		await ask(page);
		await shot(page, "long-list-" + width);
		for (const [i, more] of [
			{},
			{ encrypted: true, own_certificate: true },
			{ router: true, name: FULL },
			{ router: true },
			{ sure: false },
			{ sure: false, encrypted: true, own_certificate: true },
		].entries()) {
			instead.home_look = async () => ({ ...seen, ...more });
			await page.getByRole("button", { name: /^Living room lamp/ }).click();
			await expect(page.locator(".fyh-q")).toBeVisible();
			await shot(page, "long-question-" + width + "-" + i);
			await fits(page);
			await whole(page);
			await press(page, "Back");
			await expect(page.getByRole("button", { name: /^Living room lamp/ })).toBeVisible();
		}
		await press(page, "Type its address");
		await whole(page);
		await shot(page, "long-pad-" + width);
		await press(page, "Back");
		instead.home_search = async () => ({ devices: [], searched: true });
		await press(page, "Search again");
		await expect(page.getByText("No device announced itself")).toBeVisible();
		await fits(page);
		await whole(page);
		await shot(page, "long-nothing-" + width);
		await page.getByRole("button", { name: "Back" }).click();
		await expect(page.getByText("Not now, then")).toBeVisible();
		instead.home_list = async () => ({
			devices: ["a", "b", "c"].map(key => ({ key, name: seen.name, address: FULL, label: LONG.lamp.label })),
		});
		await page.evaluate(() => {
			window.Framey._k("test-token").homePlugin = "switch";
			window.Framey.open("#home");
		});
		await press(page, "Devices at home");
		await shot(page, "long-taking-back-" + width);
	});
