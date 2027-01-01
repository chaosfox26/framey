/* Every ordinary page of Framey's window, in German and in the made-up language that is longer still. A person walks
   through them by the words of that language, so a word that was not translated is not found. In German nothing may be
   cut off. In the made-up language every text stands in brackets, so one that was forgotten in the code shows; many
   pages are too tight for it, which is on the list of what is to be mended before a language longer than German comes. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, close, fits, instead, madeUp, open, rebuilt, shot } from "./home-room.mjs";

test.afterEach(close);
const german = JSON.parse(readFileSync(resolve(import.meta.dirname, "../../words/de.json"), "utf8"));
const LANGUAGES = [
	["German", "de", german],
	["a longer language", "en-XA", madeUp()],
];
/* What the service, a plugin or its maker says. These are not Framey's words yet, or never will be. */
const CARDS = JSON.parse(readFileSync(resolve(import.meta.dirname, "../../starters/index.json"), "utf8"));
const NAMES = ["Battery Notes", "~/framey/plugins/TEST/my-button"];
/* Only where a plugin is made: elsewhere a forgotten "Battery" is to be found. */
const OF_CARDS = CARDS.flatMap(one => [one.title, one.make, one.says]).filter(Boolean);
/* Said in English on purpose, beside its own name in the chosen language. */
NAMES.push("Language");
const WHY = "It did not start, because its program is missing on this headset";
const THEIRS = ".fyh-name,.fyh-says,.fyh-code,.fyh-tile,.fyh-maker,.fyh-live,pre,input";

for (const [name, code, language] of LANGUAGES) {
	const choose = async (page, file) => {
		await backend.call("fixture_language", [code, JSON.stringify(file)]);
		await page.evaluate(code => window.Framey._k("test-token").call("language_set", { code }), code);
		await rebuilt;
	};
	const start = async page => {
		await open(page);
		await choose(page, language);
		await page.evaluate(() => window.Framey.open("#home"));
		await expect(page.locator(".fyh-row").first()).toBeVisible();
	};
	const wrong = [];
	const look = async (page, picture) => {
		await expect(page.locator(".fyh .fyh-late")).toHaveCount(0);
		await fits(page).catch(
			error => code === "en-XA" || wrong.push(picture + ": " + error.message.split("\n").slice(0, 14).join(" ")),
		);
		await shot(page, code + "-" + picture);
		const found = await page.evaluate(
			([theirs, bracketed, names]) => {
				const box = document.querySelector(".fyh"),
					found = [];
				box
					.querySelectorAll(".fyh-text:not(.fyh-why),.fyh-hi,.fyh-title,.fyh-long,.fyh-who,.fyh-card b,.fyh-q")
					.forEach(e => {
						if (e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1)
							if (!names.includes(e.textContent)) found.push("cut: " + e.textContent);
					});
				box.querySelectorAll(".fyh-row .fyh-sub").forEach(e => {
					if (e.scrollWidth > e.clientWidth + 1) found.push("cut: " + e.textContent);
				});
				const walk = document.createTreeWalker(box, NodeFilter.SHOW_TEXT);
				while (bracketed && walk.nextNode()) {
					const { data, parentElement } = walk.currentNode;
					if (
						/[A-Za-z]{3}/.test(data) &&
						!/[[\]]/.test(data) &&
						!parentElement.closest(theirs) &&
						!names.some(one => one.startsWith(data))
					)
						found.push("loose: " + data);
				}
				return found;
			},
			[THEIRS, code === "en-XA", [...NAMES, WHY, ...(/^(make|own)/.test(picture) ? OF_CARDS : [])]],
		);
		found.forEach(one => (one.startsWith("cut") && code === "en-XA") || wrong.push(picture + ": " + one));
	};
	/* The same for the full Store, which has a look of its own. A name, a description or
	   the first words of a longer text may end in dots. */
	const whole = async (page, picture) => {
		await shot(page, code + "-" + picture);
		const found = await page.evaluate(() => {
			const box = document.querySelector(".fys"),
				edge = box.getBoundingClientRect(),
				cut = e => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1,
				seen = [...box.querySelectorAll(".fys-b,.fys-field,.fys-card,.fys-foot")].filter(e => !e.hidden);
			return [
				...(cut(box) ? ["the page is larger than the window"] : []),
				...seen
					.filter(e => {
						const at = e.getBoundingClientRect();
						return at.right > edge.right + 1 || at.bottom > edge.bottom + 1 || at.left < edge.left - 1;
					})
					.map(e => "outside: " + (e.getAttribute("aria-label") || e.textContent)),
				...[...box.querySelectorAll(".fys-title,.fys-act,.fys-said,.fys-tag,.fys-line span")]
					.filter(cut)
					.map(e => "cut: " + e.textContent),
			];
		});
		found.forEach(one => wrong.push(picture + ": " + one));
	};
	/* The control that begins with this text of the list. */
	const go = async (page, key, picture, role = "button") => {
		const word = language.words[key].replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
		await page
			.locator(".fyh")
			.getByRole(role, { name: new RegExp("^" + word) })
			.first()
			.click();
		await rebuilt;
		await expect(page.locator(".fyh [data-busy]")).toHaveCount(0);
		if (picture) await look(page, picture);
	};
	const back = page => page.locator(".fyh-back").click();
	const rowAt = (page, i) => page.locator(".fyh-row .fyh-open").nth(i).click();
	const all = page => {
		expect(wrong.splice(0)).toEqual([]);
		return expect(page.locator(".fyh")).toBeVisible();
	};

	test("Plugins and what can be done to one, in " + name, async ({ page }) => {
		await start(page);
		await look(page, "plugins");
		await page.locator(".fyh-sw").first().click();
		await rebuilt;
		await look(page, "plugins-off");
		instead.check = async () => ({ checked: { clock: { state: "update" } } });
		await go(page, "hp.check_for_updates", "plugins-update");
		await rowAt(page, 0);
		await look(page, "plugin");
		await page.locator(".fyh-top .fyh-icon").nth(1).click();
		await look(page, "plugin-more");
		await go(page, "hp.remove", "plugin-remove");
		await back(page);
		instead.reload_one = async () => ({ error: WHY });
		await go(page, "hp.restart", "plugin-failed");
		await all(page);
	});

	test("the Store and adding from a file or a link, in " + name, async ({ page }) => {
		await start(page);
		/* What the makers wrote. A long description may be cut: "Read more" has all of it. */
		const { rows } = await backend.call("catalog_list", { source: "stable", limit: 50, offset: 0 });
		expect(rows.length).toBeGreaterThan(3);
		rows.forEach(row => NAMES.push(row.name, row.description));
		await go(page, "h.store", "store");
		await go(page, "h.next_page", "store-2");
		await page
			.locator(".fyh")
			.getByRole("button", { name: /^Hello/ })
			.click();
		await look(page, "store-plugin");
		await go(page, "ht.read_more", "store-read");
		await back(page);
		await back(page);
		await go(page, "ht.search", "store-search");
		await page.locator(".fyh-field").fill("zzzz");
		await look(page, "store-nothing");
		await back(page);
		await go(page, "ht.file_or_link", "add");
		await go(page, "hi.from_a_link", "add-link");
		await go(page, "hi.look_inside", "add-link-empty");
		await all(page);
	});

	/* The full Store, behind the short one. Its texts are found by their English words, and the made-up language has none
	   of those. The first pictures show how it looked with only the words of the list. */
	if (code === "de")
		test("the full Store, in " + name, async ({ page }) => {
			const speak = async file => {
				await choose(page, file);
				await page.evaluate(() => window.Framey.open("#discover"));
				await expect(page.locator("[data-catalog-result]").first()).toBeVisible();
			};
			const press = async (label, picture) => {
				await page.locator(".fys").getByLabel(label, { exact: true }).click();
				if (picture) await whole(page, picture);
			};
			const plugin = () => page.locator("[data-catalog-result]").first().click();
			await open(page);
			await speak({ ...language, said: {} });
			await shot(page, "de-full-store-before");
			await plugin();
			await expect(page.locator(".fys-about")).toBeVisible();
			await shot(page, "de-full-plugin-before");
			await speak(language);
			await whole(page, "full-store");
			await press("Filter", "full-filters");
			await press("Zurück");
			await press("Suchen", "full-search");
			await press("Zurück");
			await plugin();
			await expect(page.locator(".fys-about")).toBeVisible();
			await whole(page, "full-plugin");
			await press("Alle Details", "full-details");
			expect(wrong.splice(0)).toEqual([]);
		});

	test("Settings and all behind it, in " + name, async ({ page }) => {
		await start(page);
		await go(page, "h.settings", "settings");
		if (code === "de") await expect(page.locator(".fyh-globe")).toHaveText("Language");
		await go(page, "hs.updates", "updates");
		await go(page, "hs.check_every_day", "updates-daily", "switch");
		await go(page, "hs.check_for_updates", "updates-failed");
		await back(page);
		await go(page, "h.next_page", "test-versions");
		await back(page);
		await back(page);
		await go(page, "hs.decky_plugins", "decky");
		await back(page);
		await go(page, "hs.help", "help");
		await back(page);
		await go(page, "hs.advanced", "advanced");
		await go(page, "hs.start_without_plugins", "switch-plain");
		await back(page);
		await go(page, "hs.developer_mode", "switch-dev");
		await back(page);
		await go(page, "h.next_page", "advanced-2");
		await back(page);
		await go(page, "hs.language");
		await expect(page.locator(".fyh-title")).toHaveText(language.words["l.title"] + " · Language");
		await look(page, "language");
		await all(page);
	});

	test("making a plugin, in " + name, async ({ page }) => {
		await start(page);
		await go(page, "hd.addon_dev_check_here", "make");
		await rowAt(
			page,
			CARDS.findIndex(one => one.id === "button"),
		);
		await look(page, "make-card");
		await go(page, "hd.try_it", "make-running");
		await go(page, "hd.make_a_plugin", "make-name");
		await go(page, "ho.make_it", "own");
		await go(page, "ho.change_it", "own-change");
		await go(page, "ho.where_its_files_are", "own-files");
		await back(page);
		await go(page, "ho.remove", "own-remove");
		await back(page);
		await back(page);
		await go(page, "ho.its_ready", "own-ready");
		await all(page);
	});
}

test("a person finds German in Settings, and Framey speaks it at once", async ({ page }) => {
	await open(page);
	const press = async name => {
		await page.locator(".fyh").getByRole("button", { name }).first().click();
		await rebuilt;
	};
	for (const name of [/^Settings/, /^Language/, /^Deutsch, Made by machine/, /^Use it/]) await press(name);
	await expect(page.locator(".fyh-title")).toHaveText("Sprache · Language");
	await expect(page.getByText("Maschinell, Korrekturen willkommen")).toBeVisible();
	await shot(page, "de-chosen");
	await page.locator(".fyh-back").click();
	await press(/^Erweitert/);
	await press(/^Nächste Seite/);
	/* The older pages speak it too. */
	for (const [name, title] of [
		[/^Arbeitsspeicher/, /Nur ein Plugin zugleich/],
		[/^Pflege prüfen/, /gepflegt/],
		[/^Mehr Einstellungen/, /Automatisch suchen/],
	]) {
		await page.locator(".fyh").getByRole("button", { name }).click();
		await expect(page.locator(".fy-panel")).toContainText(title);
		await shot(page, "de-older-" + name.source.slice(1, 5));
		await page.locator(".fy-panel-header .fy-back").click();
		await expect(page.locator(".fyh-row").first()).toBeVisible();
	}
});
