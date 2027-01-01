/* Large downloads in the real window: the question before a really large file, and api.download and api.stream of a
   plugin's page with a made-up answer from the service. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, bringPart, calls, close, instead, open, rebuilt, shot } from "./home-room.mjs";

const read = name => readFileSync(resolve(import.meta.dirname, "../..", name), "utf8");
const german = read("words/de.json");
const ask = (page, question) => page.evaluate(q => window.Framey._k("test-token").downloads.question(q), question);

test.afterEach(close);

for (const code of ["en", "de"])
	for (const [width, height] of [
		[536, 561],
		[488, 493],
	])
		test(`the question can be read and answered, ${code}, ${width} x ${height}`, async ({ page }) => {
			await open(page);
			await page.setViewportSize({ width, height });
			if (code !== "en") {
				await backend.call("fixture_language", [code, german]);
				await page.evaluate(lang => window.Framey._k("test-token").call("language_set", { code: lang }), code);
				await rebuilt;
				await page.evaluate(() => window.Framey.open("#home"));
			}
			await bringPart(page, "download");
			const told = [];
			instead.download_answer = async answer => (told.push(answer), { ok: true });
			const yes = page.getByRole("button", { name: code === "de" ? "Herunterladen" : "Download", exact: true });
			for (const [bytes, size] of [
				[5.24e9, /5[.,]2 GB/],
				[null, /2 GB/],
			]) {
				await ask(page, { ticket: "t" + bytes, plugin: "Film Night", bytes, free: 90.1e9 });
				const note = page.locator('[role="status"]', { hasText: "Film Night" });
				await expect(note).toContainText(size);
				await expect(yes).toBeInViewport({ ratio: 1 });
				for (const button of await note.getByRole("button").all()) {
					const box = await button.boundingBox();
					expect(Math.min(box.width, box.height)).toBeGreaterThanOrEqual(44);
					await expect(button).toBeInViewport({ ratio: 1 });
				}
				await shot(page, `download-${code}-${width}-${bytes ? "size" : "unknown"}`, page);
				await (bytes ? yes : note.getByRole("button").last()).click();
				await expect(note).toHaveCount(0);
			}
			await expect
				.poll(() => told)
				.toEqual([
					{ ticket: "t5240000000", yes: true },
					{ ticket: "tnull", yes: false },
				]);
		});

for (const code of ["en", "de"])
	for (const [width, height] of [
		[536, 561],
		[488, 493],
	])
		test(`a plugin's page says what loads and can stop it, ${code}, ${width} x ${height}`, async ({ page }) => {
			await open(page);
			await page.setViewportSize({ width, height });
			if (code !== "en") {
				await backend.call("fixture_language", [code, german]);
				await page.evaluate(lang => window.Framey._k("test-token").call("language_set", { code: lang }), code);
				await rebuilt;
				await page.evaluate(() => window.Framey.open("#home"));
			}
			await page.getByRole("button", { name: /^Night Clock/ }).click();
			await page.getByRole("button", { name: /^(More for|Mehr zu) Night Clock/ }).click();
			await page.getByRole("button", { name: /^(Back|Zurück)$/ }).click();
			await bringPart(page, "download");
			const said = [];
			instead.download_stop = async what => (said.push(what), { ok: true });
			const load = all => page.evaluate(x => window.Framey._k("test-token").work.now(x), all);
			const film = {
				job: "a",
				plugin: "clock",
				name: "a-holiday-film-with-a-long-name-2026-part-one.webm",
				state: "running",
				bytes: 1.2e9,
				total: 1.9e9,
			};
			const line = page.locator("[data-loads=clock]");
			const stop = line.getByRole("button");
			const without = await line.evaluate(e => e.getBoundingClientRect().height);
			expect(without).toBe(0);
			for (const [name, all] of [
				["one", [film]],
				[
					"more",
					[
						{ ...film, state: "waiting" },
						{ ...film, job: "b" },
						{ ...film, job: "c" },
					],
				],
			]) {
				await load(all);
				await expect(line).toContainText(/1[.,]2/);
				await expect(stop).toBeInViewport({ ratio: 1 });
				const box = await stop.boundingBox();
				expect(Math.min(box.width, box.height)).toBeGreaterThanOrEqual(44);
				for (const button of await page.locator(".fyh").getByRole("button").all())
					await expect(button).toBeInViewport({ ratio: 1 });
				await shot(page, `download-line-${code}-${width}-${name}`, page);
				const cut = e => e.scrollHeight > e.clientHeight + 1;
				expect(await line.locator("span").first().evaluate(cut), "the words are all there").toBe(false);
				expect(await page.locator(".fyh-about").evaluate(cut), "nothing below is cut off").toBe(false);
			}
			await stop.click();
			expect(said).toEqual([{ job: "b" }]);
			await load([]);
			await expect(line).toBeEmpty();
		});

test("a plugin's page saves a file and reads a large answer", async ({ page }) => {
	await open(page);
	const asked = [];
	const answers = [
		{ job: "a", turn: 0, state: "waiting", bytes: 0, total: null },
		{ job: "a", turn: 1, state: "running", bytes: 1, total: 4 },
		{ job: "a", turn: 2, state: "done", bytes: 4, total: 4, root: "data", path: "film.webm" },
		{ job: "b", status: 200, headers: { "content-type": "application/json" }, b64: btoa('{"games":'), done: false },
		{ job: "b", b64: btoa("[1,2]}"), done: true },
		{ error: "There is not enough free space", code: "no_space" },
	];
	instead.fetch = async what => (asked.push([what.do, what.pid]), answers.shift());
	const said = await page.evaluate(async () => {
		const api = window.Framey._k("test-token")
			.bind("clock", "clock-token", { name: "Night Clock" })
			.register({ render() {} });
		const heard = [];
		const file = await api.download("https://example.com/film.webm", {
			to: "film.webm",
			onprogress: now => heard.push(now.part),
		});
		const games = await (await api.stream("https://example.com/all.json")).json();
		const code = await api.download("https://example.com/film.webm", { to: "film.webm" }).catch(error => error.code);
		return { heard, file, games, code };
	});
	expect(said).toEqual({
		heard: [null, 0.25, 1],
		file: { root: "data", path: "film.webm", bytes: 4 },
		games: { games: [1, 2] },
		code: "no_space",
	});
	expect(asked.map(x => x[0])).toEqual(["download", "watch", "watch", "open", "next", "download"]);
	expect(new Set(asked.map(x => x[1]))).toEqual(new Set(["clock"]));
	expect(calls.filter(x => x === "asset")).toHaveLength(1);
});
