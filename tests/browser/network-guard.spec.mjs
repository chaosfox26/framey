import { test, expect } from "@playwright/test";
import { createServer } from "node:http";

test("a window test can reach this computer and made-up pages, but no other computer", async ({ page }) => {
	const server = createServer((_, reply) => reply.end("local")).listen(0, "127.0.0.1");
	await new Promise(ready => server.once("listening", ready));
	await page.goto("http://127.0.0.1:" + server.address().port);
	await expect(page.locator("body")).toHaveText("local");
	server.close();
	await page.route("https://steamloopback.host/**", route => route.fulfill({ body: "made up" }));
	await page.goto("https://steamloopback.host/x");
	await expect(page.locator("body")).toHaveText("made up");
	for (const url of ["http://fixture.invalid/", "http://192.0.2.1/"]) {
		const error = await page.goto(url).catch(refusal => refusal);
		expect(String(error)).toContain("ERR_NAME_NOT_RESOLVED");
	}
});
