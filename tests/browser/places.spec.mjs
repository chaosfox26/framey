/* A press on the page of a Decky plugin, which is a frame inside Framey's window: with the browser's real mouse. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { close, instead, open } from "./home-room.mjs";

test.afterEach(close);
const places = readFileSync(resolve(import.meta.dirname, "../../decky_runtime/compat/decky-places.js"), "utf8");

test("a press on a Decky plugin's page opens one place of that plugin, also a moment later", async ({ page }) => {
	const asked = [];
	await open(page);
	instead.steam_open = async arg => (asked.push([arg.pid, arg.address]), { opened: true });
	await page.evaluate(places + "\nwindow.makePlaces = createFrameyDeckyPlaces;");
	await page.evaluate(() => {
		const said = (window.said = []);
		const go = (window.go = {});
		for (const id of ["lamp", "clock2"])
			window.Framey._k("test-token")
				.bind(id, id + "-token", { name: id })
				.register({
					render(box, api) {
						const made = window.makePlaces({
							api: {
								...api,
								_toPlace: place =>
									api._toPlace(place).then(
										() => said.push(id),
										error => said.push(id + " " + error.code),
									),
							},
							routes: null,
							inSteam: false,
							active() {},
							isDisposed: () => false,
							recordError() {},
						});
						go[id] = number => made.navigation.Navigate("/library/app/" + number);
						const frame = document.createElement("iframe");
						frame.title = id;
						box.append(frame);
						const button = frame.contentDocument.createElement("button");
						button.textContent = "Show in library";
						button.onclick = () => setTimeout(() => (go[id](1), setTimeout(() => go[id](2), 50)), 300);
						frame.contentDocument.body.append(button);
						made.hearPresses(frame.contentWindow);
					},
				});
		window.Framey.open("clock2");
		window.Framey.open("lamp");
	});
	const heard = () => page.evaluate(() => window.said);
	const button = page.frameLocator('iframe[title="lamp"]').getByText("Show in library");
	await button.evaluate(it => it.click());
	await expect.poll(heard).toEqual(["lamp not_pressed", "lamp not_pressed"]);
	await button.click();
	await expect.poll(heard).toEqual(["lamp not_pressed", "lamp not_pressed", "lamp", "lamp not_pressed"]);
	expect(asked).toEqual([["lamp", "/library/app/1"]]);
	await button.click();
	await page.evaluate(() => window.go.clock2(3));
	await expect.poll(heard).toContain("clock2 not_pressed");
	await expect.poll(() => asked.length).toBe(2);
	expect(asked[1]).toEqual(["lamp", "/library/app/1"]);
});
