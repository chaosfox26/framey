/* The example plugin examples/home-lamp in the real window, with the real service and a lamp that only this test has. */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { test, expect } from "@playwright/test";
import { backend, build, calls, close, instead, open, shot } from "./home-room.mjs";

const source = readFileSync(resolve(import.meta.dirname, "../../examples/home-lamp/main.js"), "utf8");
const CHOOSE = "Choose a lamp",
	TOGGLE = "Turn it on or off";

test.beforeEach(async ({ page }) => {
	await open(page);
	await backend.call("fixture_example");
	await build(page);
	/* As the service does it: whatever a plugin's page asks, it asks as itself. */
	for (const method of ["home_state", "fetch"])
		instead[method] = arg => backend.call(method, { ...arg, id: "home-lamp", pid: "home-lamp" });
	await page.evaluate(code => {
		const mine = window.Framey._k("test-token").bind("home-lamp", "home-lamp-token", { name: "Home Lamp" });
		(0, eval)("(function(Framey){" + code + "\n})")(mine);
		window.Framey.open("home-lamp");
	}, source);
});
test.afterEach(close);

const button = (page, name) => page.getByRole("button", { name, exact: true });
/* Neither answer counts at once, so a person's press comes a moment later. */
const answer = async (page, name) => {
	await page.getByRole("button", { name: /^Living room lamp/ }).click();
	await expect(button(page, "Not now")).toBeVisible();
	await page.waitForTimeout(600);
	await button(page, name).click();
};
const shines = async () => (await backend.call("fixture_light")).on;

test("a person chooses the lamp, and the button turns it on and off", async ({ page }) => {
	await expect(button(page, TOGGLE)).toHaveCount(0);
	await shot(page, "example-1-choose");
	await button(page, CHOOSE).click();
	await answer(page, "Allow");

	await expect(button(page, TOGGLE)).toBeVisible();
	await expect(button(page, CHOOSE)).toHaveCount(0);
	expect(await shines()).toBe(false);
	await button(page, TOGGLE).click();
	await expect(page.getByText("Done")).toBeVisible();
	expect(await shines()).toBe(true);
	await shot(page, "example-2-done");
	await button(page, TOGGLE).click();
	await expect.poll(shines).toBe(false);
	expect(calls.filter(call => /ERROR/.test(call))).toEqual([]);
});

test("after Not now nothing was sent, and the button to choose is still there", async ({ page }) => {
	await button(page, CHOOSE).click();
	await answer(page, "Not now");
	await expect(button(page, CHOOSE)).toBeVisible();
	await expect(button(page, TOGGLE)).toHaveCount(0);
	expect(calls).not.toContain("fetch");
	expect(calls.filter(call => /ERROR/.test(call))).toEqual([]);
});

test("a lamp that was unplugged works again without a new question", async ({ page }) => {
	await button(page, CHOOSE).click();
	await answer(page, "Allow");
	await expect(button(page, TOGGLE)).toBeVisible();
	await backend.call("fixture_light", false);
	await button(page, TOGGLE).click();
	await expect(page.getByText("The device was not found")).toBeVisible();
	await expect(button(page, CHOOSE)).toBeVisible();
	await shot(page, "example-3-not-found");

	await backend.call("fixture_light", true);
	await page.evaluate(() => {
		window.Framey.open("#home");
		window.Framey.open("home-lamp");
	});
	await expect(page.getByText("Your lamp may not be in reach")).toBeVisible();
	const asked = calls.filter(call => call === "home_ask").length;
	await button(page, TOGGLE).click();
	await expect(page.getByText("Done")).toBeVisible();
	expect(await shines()).toBe(true);
	await expect(button(page, CHOOSE)).toHaveCount(0);
	expect(calls.filter(call => call === "home_ask")).toHaveLength(asked);
	expect(calls.filter(call => /ERROR/.test(call))).toEqual([]);
});
