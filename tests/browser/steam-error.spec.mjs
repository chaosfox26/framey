import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
/* What Framey asks Steam's page about its error box, in a real browser. The box here has the shape of Steam's, with
   made-up words: one link in a heading, and Steam hears its press at the top of the page. */
const [LOOK, REFRESH] = JSON.parse(
	execFileSync(
		process.env.FRAMEY_PYTHON || "python3",
		[
			"-B",
			"-c",
			"import json, types, fy_platform, fy_steam_error; print(json.dumps(fy_steam_error.scripts(types.SimpleNamespace(use=lambda name: fy_platform))))",
		],
		{ cwd: resolve(import.meta.dirname, "../.."), encoding: "utf8" },
	),
);
const box = name => `<div class="ErrorBoundary" id="${name}" style="overflow:auto;color:white">
	<h1 style="font-size:20px">Made-up words. <div tabindex="0">Refresh</div></h1>
	<div>More made-up words</div></div>`;
const PAGE = `<!doctype html><body><div id="top"><p>A healthy page</p></div><script>
	pressed = [];
	document.getElementById("top").addEventListener("click", e => {
		const it = e.target.closest(".ErrorBoundary");
		pressed.push(e.target.textContent + " in " + it?.id);
		it?.remove();
	});
</script>`;

test("Framey sees the box only while it can be seen, and presses the link in it and nothing else", async ({ page }) => {
	await page.route("**/*", route => route.fulfill({ contentType: "text/html", body: PAGE }));
	await page.goto("https://framey.test/");
	const add = html =>
		page.evaluate(html => {
			document.getElementById("top").insertAdjacentHTML("beforeend", html);
			/* As Steam's page does it. The browser then writes the style down in its own way, which the script looks for. */
			for (const link of document.querySelectorAll("[tabindex]"))
				Object.assign(link.style, { color: "inherit", textDecoration: "underline", cursor: "pointer" });
		}, html);
	expect(await page.evaluate(LOOK)).toBe(false);
	expect(await page.evaluate(REFRESH)).toBe(0);
	await add(`<div style="display:none">${box("hidden")}</div>`);
	expect(await page.evaluate(LOOK), "in a part of Steam that is put away").toBe(false);
	expect(await page.evaluate(REFRESH)).toBe(0);
	await add(box("one") + box("two"));
	expect(await page.evaluate(LOOK)).toBe(true);
	expect(await page.evaluate(REFRESH)).toBe(2);
	expect(await page.evaluate(() => window.pressed)).toEqual(["Refresh in one", "Refresh in two"]);
	expect(await page.evaluate(LOOK)).toBe(false);
	await add(`<div class="ErrorBoundary">A new shape without a link</div>`);
	expect([await page.evaluate(LOOK), await page.evaluate(REFRESH)]).toEqual([true, 0]);
});

test("a look costs next to nothing in a page with ten thousand parts", async ({ page }) => {
	await page.route("**/*", route => route.fulfill({ contentType: "text/html", body: PAGE }));
	await page.goto("https://framey.test/");
	const ms = await page.evaluate(look => {
		document.getElementById("top").innerHTML = "<div><span>x</span></div>".repeat(5000);
		const began = performance.now();
		for (let i = 0; i < 100; i++) {
			document.getElementById("top").firstChild.className = "changed-" + i; // As a page does that is at work.
			(0, eval)(look);
		}
		return (performance.now() - began) / 100;
	}, LOOK);
	console.log("ms for each look: " + ms.toFixed(3));
	expect(ms).toBeLessThan(5);
});
