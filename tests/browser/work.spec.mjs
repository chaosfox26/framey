/* What a plugin does for a while, in the real window: the line on its page with Stop, "Working" in the list, and
   api.run of a page with a made-up answer from the service. Downloads: downloads.spec.mjs. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, bringPart, calls, close, instead, open, rebuilt, shot } from "./home-room.mjs";

const german = readFileSync(resolve(import.meta.dirname, "../../words/de.json"), "utf8");
const goesOn = (page, ...all) => page.evaluate(x => window.Framey._k("test-token").work.now(x), all);
const job = { job: "a", plugin: "clock", kind: "work", state: "running", part: 0.4, text: "Converting film.webm" };
const LONG =
	"Converting a holiday film with a really long name from the summer of 2026, part one of three, for the headset";

test.afterEach(close);

const inLanguage = async (page, code, width, height) => {
	await open(page);
	await page.setViewportSize({ width, height });
	if (code === "en") return;
	await backend.call("fixture_language", [code, german]);
	await page.evaluate(lang => window.Framey._k("test-token").call("language_set", { code: lang }), code);
	await rebuilt;
	await page.evaluate(() => window.Framey.open("#home"));
};

for (const code of ["en", "de"])
	for (const [width, height] of [
		[536, 561],
		[488, 493],
	])
		test(`a plugin that works says so in the list and on its page, ${code}, ${width} x ${height}`, async ({ page }) => {
			await inLanguage(page, code, width, height);
			const working = code === "de" ? "Arbeitet" : "Working";
			const row = page.getByRole("button", { name: /^Night Clock/ });
			const before = await row.getAttribute("aria-label");
			await bringPart(page, "work");
			await goesOn(page, job);
			await expect(row).toContainText(working);
			await expect(row).toHaveAttribute("aria-label", new RegExp(working));
			await shot(page, `work-list-${code}-${width}`, page);
			await goesOn(page);
			await expect(row).toHaveAttribute("aria-label", before);

			await row.click();
			await page.getByRole("button", { name: /^(More for|Mehr zu) Night Clock/ }).click();
			await page.getByRole("button", { name: /^(Back|Zurück)$/ }).click();
			const said = [];
			instead.work_stop = async what => (said.push(what), { ok: true });
			const line = page.locator("[data-loads=clock]"),
				stop = line.getByRole("button");
			for (const [name, words, all] of [
				["one", /film\.webm, 40\s?%/, [job]],
				[
					"long",
					/…, 100\s?%/,
					[
						{ ...job, part: 1, text: LONG },
						{ ...job, job: "b" },
					],
				],
				["silent", working, [{ ...job, part: null, text: "" }]],
				["stopping", code === "de" ? "Wird gestoppt" : "Stopping", [{ ...job, state: "stopping" }]],
			]) {
				await goesOn(page, ...all);
				await expect(line).toContainText(words);
				await expect(stop).toBeInViewport({ ratio: 1 });
				const box = await stop.boundingBox();
				expect(Math.min(box.width, box.height)).toBeGreaterThanOrEqual(44);
				for (const button of await page.locator(".fyh").getByRole("button").all())
					await expect(button).toBeInViewport({ ratio: 1 });
				await shot(page, `work-line-${code}-${width}-${name}`, page);
				const cut = e => e.scrollHeight > e.clientHeight + 1;
				expect(await line.locator("span").first().evaluate(cut), "the words are all there").toBe(false);
				expect(await page.locator(".fyh-about").evaluate(cut), "nothing below is cut off").toBe(false);
			}
			await stop.click();
			expect(said).toEqual([{ job: "a" }]);
			await goesOn(page);
			await expect(line).toBeEmpty();
		});

test("a plugin's page runs a function, follows it, and finds it again when it opens anew", async ({ page }) => {
	await open(page);
	const asked = [];
	const film = { job: "j", name: "convert" };
	const answers = {
		run: [{ ...film, turn: 0, state: "running", part: null, text: "" }],
		watch: [
			{ jobs: [{ ...film, turn: 1, state: "running", part: 0.4, text: "Copying" }] },
			{ jobs: [{ ...film, turn: 2, state: "done", result: '{"file":"film.webm"}' }] },
			{ jobs: [{ ...film, turn: 2, state: "failed", code: "exception", error: "The disk is full" }] },
		],
		jobs: [{ jobs: [film] }],
		heard: [{ ok: true }, { ok: true }],
	};
	instead.work = async what => (asked.push([what.do, what.pid]), answers[what.do].shift());
	const said = await page.evaluate(async () => {
		const api = window.Framey._k("test-token")
			.bind("clock", "clock-token", { name: "Night Clock" })
			.register({ render() {} });
		const heard = [];
		const { file } = await api.run("convert", "film", 3).progress(now => heard.push([now.part, now.text]));
		const [again] = await api.jobs();
		return { heard, file, name: again.name, error: await again.catch(error => [error.code, error.message]) };
	});
	expect(said).toEqual({
		heard: [
			[null, ""],
			[0.4, "Copying"],
		],
		file: "film.webm",
		name: "convert",
		error: ["exception", "The disk is full"],
	});
	expect(new Set(asked.map(x => x[1]))).toEqual(new Set(["clock"]));
	expect(calls.filter(x => x === "asset")).toHaveLength(1);
});
