/* A Decky plugin from a file or a link, before the one press that installs it: whether everything that has to be said fits
   the window, in three languages and at the two sizes that the headset has. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { close, fits, instead, open, press, shot, speakMadeUp, backend, rebuilt } from "./home-room.mjs";

test.afterEach(close);

const root = resolve(import.meta.dirname, "../..");
const read = file => readFileSync(resolve(root, file), "utf8");
/* The two files of Decky support that say what works here, and nothing else of it. */
const source =
	"() => {const FRAMEY_DECKY_HELD = {};" +
	read("decky_runtime/frontend/known.js") +
	read("decky_runtime/frontend/expect.js") +
	"return { abi: 1, attach() {}, expected: frameyDeckyFile };}";
const SIZES = [
	[536, 561],
	[488, 493],
];
const speakGerman = async page => {
	await backend.call("fixture_language", ["de", read("words/de.json")]);
	await page.evaluate(() => window.Framey._k("test-token").call("language_set", { code: "de" }));
	await rebuilt;
	await page.evaluate(() => window.Framey.open("#home"));
	await expect(page.locator(".fyh-row").first()).toBeVisible();
};
const SPEECH = { en: async () => {}, de: speakGerman, "en-XA": speakMadeUp };
const SEEN = {
	format: "decky",
	id: "decky-desk-lamp",
	name: "Desk Lamp",
	version: "1.2.0",
	maker: "example-maker",
	page: true,
	program: true,
	eligible: true,
	code: "",
	reason: "",
	installed: "",
	older: false,
	listed: "",
	administrator: "",
	rights_here: false,
	note: "",
	lacks: [],
	programs: { needs: [], words: [] },
	identity: "d".repeat(64),
};
const CASES = {
	plain: {},
	"most-to-say": {
		name: "A Desk Lamp With A Very Long Name That Goes On",
		maker: "A Maker With A Long Name And A Company",
		installed: "10.20.30",
		version: "10.19.0-preview.4",
		older: true,
		listed: "name",
		administrator: "backend",
		rights_here: true,
		lacks: ["7", "5"],
	},
	elsewhere: { administrator: "backend", lacks: ["7"] },
	"another-maker": {
		name: "A Desk Lamp With A Very Long Name That Goes On",
		maker: "A Maker With A Long Name And A Company",
		installed: "10.20.30",
		replaces: "A Desk Lamp With A Very Long Name That Goes On by Somebody",
		listed: "name",
		administrator: "backend",
		rights_on: true,
		lacks: ["7", "5"],
	},
	source: {
		page: false,
		eligible: false,
		code: "not_built",
		reason:
			"This is only the source of a Decky plugin, without its finished page, so it cannot run. Look for a ZIP under Releases on its project page.",
	},
	off: {
		eligible: false,
		code: "decky_off",
		starts: false,
		reason: "This is a Decky plugin, and Decky support is off. Turn it on to add this one.",
	},
};
const FILES = Array.from({ length: 6 }, (_, i) => ({
	name: ["desk-lamp-for-the-steam-deck", "desk-lamp-debug"][i % 2] + "-v1." + i + ".zip",
	link: "https://github.com/example-maker/lamp/releases/download/v1/" + i + ".zip",
}));
/* By link, because that page has the longest title. Its words are found by their place, as they are not English in each run. */
const toLook = async (page, reply) => {
	instead.link_look = async () => reply;
	instead.decky_runtime_frontend = async () => ({ abi: 1, generation: 1, version: "1.0.0", source });
	await page.locator(".fyh-tab").nth(1).click();
	await page.locator(".fyh-foot .fyh-act").last().click();
	await page.locator(".fyh-rows .fyh-b").nth(1).click();
	await page.locator("input.fyh-field").fill("https://github.com/example-maker/lamp");
	await page.locator(".fyh-go").click();
	await expect(page.locator(".fyh-late")).toHaveCount(0);
};

for (const [language, speak] of Object.entries(SPEECH))
	for (const size of SIZES)
		test(`everything before a Decky install fits in ${language} at ${size.join(" x ")}`, async ({ page }) => {
			test.setTimeout(90000); // Six pages, one after another. On a busy headset that takes longer than one test may.
			await open(page);
			await speak(page);
			await page.setViewportSize({ width: size[0] + 22, height: size[1] + 22 });
			const picture = name => shot(page, ["decky-file", name, size[0], language].join("-"));
			for (const [name, more] of Object.entries(CASES)) {
				await toLook(page, { ...SEEN, ...more });
				await picture(name);
				await fits(page);
				await page.evaluate(() => window.Framey.open("#home"));
			}
			await toLook(page, { format: "choice", name: "lamp", files: FILES });
			await picture("choice");
			await fits(page);
		});

test("the programs of a Decky package are read before the press that fetches them", async ({ page }) => {
	await open(page);
	const needs = [{ name: "lampd", host: "example.com", bytes: 4e6, sha256: "a".repeat(64) }];
	const words = ["Framey gets lampd from example.com (4 MB) and checks it. It may run as part of the plugin."];
	let sent;
	instead.file_install = async arg => ((sent = arg), { error: "Made up: it stops here.", code: "made_up" });
	await toLook(page, { ...SEEN, programs: { needs, words } });
	await press(page, "Next");
	await expect(page.locator(".fyh")).toContainText("lampd from example.com");
	await shot(page, "decky-file-programs");
	await press(page, "Fetch it too");
	expect(sent.programs).toEqual(["a".repeat(64)]);
	expect(sent.identity).toBe(SEEN.identity);
});
