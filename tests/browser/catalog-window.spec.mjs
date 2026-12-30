import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import deckyFrontend from "../js/decky-frontend.cjs";

const root = resolve(import.meta.dirname, "../..");
const files = [
	"inject.js",
	"fy-registry.js",
	"fy-shell.js",
	"fy-launcher.js",
	"fy-api.js",
	"fy-ui.js",
	"fy-pages.js",
	"fy-strings-en.js",
	"fy-page-kit.js",
	"fy-window-kit.js",
	"fy-page-results.js",
	"fy-versions.js",
	"fy-upstream.js",
	"fy-plugin-actions.js",
	"fy-plugins-window.js",
	"fy-modules.js",
	"fy-store-data.js",
	"fy-store-job.js",
	"fy-store-view.js",
	"fy-store-panel.js",
	"fy-store-window.js",
	"fy-catalog.js",
	"fy-decky-store.js",
];
/* Packages with a note that has to be read before the import. */
const NOTED = JSON.parse(readFileSync(resolve(root, "decky_runtime/compat/reviewed.json"), "utf8")).packages;
/* Framey's own German, as the service hands it to the window. Only a test that asks for it gets it. */
const GERMAN = JSON.parse(readFileSync(resolve(root, "words/de.json"), "utf8"));
/* This page has no storage of its own. Without fixtureSorted the Decky Store shows every plugin. */
const script =
	"(function(__fyt){const sessionStorage={fyDeckyShows:window.fixtureSorted?'':'all'};" +
	files.map(file => readFileSync(resolve(root, file), "utf8")).join("\n") +
	`
 const core = __FY._k(__fyt);
 if(window.fixtureGerman){
${readFileSync(resolve(root, "fy-said.js"), "utf8")}
 core.str('de', window.fixtureGerman.words); core.saying(window.fixtureGerman.said); }
 window.fixtureSay = words => core.say(words);
 const FRAMEY_DECKY_HELD = { "made-up plugin": "It changes the picture of the whole screen, to correct a fault of one Steam Deck screen. Nobody has tried that on this headset" };
 const FRAMEY_DECKY_NOTES = ${JSON.stringify(Object.fromEntries(Object.entries(NOTED).map(([hash, { note }]) => [hash, note])))};
${deckyFrontend.SOURCE}

 if(window.fixtureDecky) core.optionalRuntime = { store(context) { return Promise.resolve(createFrameyDeckyStore({...context,generation:1,current:()=>true,alive:context.alive,importEnabled:!!window.fixtureImport})); } };

 window.fixtureProgress = event => core.event('_core', 'catalog_progress', event);
 window.catalogPages = 0;
 const set = core.setPageNavigation;
 core.setPageNavigation = options => { window.catalogPages++; return set(options); };
 window.catalogBox = document.getElementById('catalog-fixture');
 __FY._panel(true);
 __FY.pages[window.fixtureDecky ? 'decky_store' : 'store'].render(window.catalogBox);
})('catalog-window-fixture');`;

/* ProtonDB Badges' package in the list of what is expected: it can be imported, but will probably not work yet. */
const DECKY_HASH = readFileSync(resolve(root, "decky_runtime/frontend/known.js"), "utf8").match(
	/^([0-9a-f]{12}) \d+ ProtonDB Badges$/m,
)[1];
/* TunnelDeck's package has the longest words of its own. */
const LIMITS_HASH = readFileSync(resolve(root, "decky_runtime/frontend/known.js"), "utf8").match(
	/^([0-9a-f]{12}) ok TunnelDeck \|/m,
)[1];
/* The longest reasons of plugins that can be imported from a fresh list. */
const LONGEST = ["MangoPeel", "Audio Loader", "TunnelDeck"].map(name =>
	readFileSync(resolve(root, "decky_runtime/frontend/known.js"), "utf8").match(
		new RegExp("^([0-9a-f]{12}) \\S+ (" + name + ")(?: \\||$)", "m"),
	),
);
/* The plainer look Framey's window gives its own pages (fy-shell.js). The Store has to keep its own look inside it. */
const INSIDE =
	'.fy-panel[data-fy-navigation="single"]:not([data-fy-home="true"]):not([data-fy-owner="plugin"])>[role="tabpanel"]';
const BUTTONS = INSIDE + ' :is([role="button"],[role="switch"])';
const PLAIN = `${BUTTONS}{border-radius:14px!important;border:2px solid transparent!important;background:#1d1d2b!important;font-size:16px!important;outline:0!important}
${BUTTONS}:is(:hover,:focus-visible){border-color:#9b6fe0!important}
${INSIDE} :is(input:not([type="range"]),select,textarea){box-sizing:border-box;min-width:0;background:#1d1d2b;color:#fff;border:2px solid #33334a;border-radius:12px}`;
/* Install takes no pointer in its first half second, so that a double press on the list installs nothing. */
const pressInstall = async (page, name = "Install") => {
	await page.waitForTimeout(600);
	await page.locator("#catalog-fixture").getByLabel(name, { exact: true }).click();
};
const open = async (page, dimensions, decky, extra, sources, german) => {
	const errors = [];
	page.on("pageerror", error => errors.push(error.message));
	await page.setViewportSize({ width: dimensions.width + 40, height: dimensions.height + 40 });
	await page.goto("about:blank");
	await page.setContent(
		`<style>${PLAIN}</style><div class="fy-panel" data-fy-navigation="single" style="width:${dimensions.width + 24}px;height:${dimensions.height + 24}px;display:flex"><div role="tabpanel" style="flex:1"><div id="catalog-fixture" style="height:${dimensions.height}px;box-sizing:border-box"></div></div></div>`,
	);
	await page.evaluate(
		({ decky, extra, sources, german }) => {
			window.fixtureGerman = german;
			window.fixtureDecky = decky;
			window.fixtureImport = !!extra;
			window.FY_RUNTIME = {
				panel_navigation: "launcher",
				panel_layout: "window",
				trusted_input: "off",
				lang: german ? "de" : "en",
			};
			window.fixtureDescription = "Line\r\n".repeat(50) + "\n".repeat(20) + "界".repeat(1000) + "Final complete line";
			window.fixtureCalls = [];
			const entry = {
				id: "one",
				name: "Catalog module",
				identity: "entry-one",
				version: "1",
				description: window.fixtureDescription,
				eligible: true,
				platform_declared: true,
				source: { repository: "https://example.com/module", commit: "a".repeat(40) },
				compat: { state: "compatible", badge: "ok", msg: "Declared requirements match." },
				permissions: ["filesystem", "network"],
				...(decky
					? {
							format: "decky",
							read_only: true,
							versions: [{ name: "1", identity: "version-one", hash: "b".repeat(64) }],
						}
					: {}),
				...extra,
			};
			window.fyCall = (encoded => {
				const c = JSON.parse(encoded);
				window.fixtureCalls.push(c);
				if (!c.id) return;
				let r = {};
				if (c.method === "decky_runtime_status")
					r = {
						installed: true,
						enabled: true,
						requested_enabled: true,
						version: "fixture",
						previous_version: null,
						generation: 1,
						phase: "enabled",
						error: null,
					};
				if (c.method === "catalog_sources") r = sources || { source: { id: "stable" } };
				if (c.method === "catalog_list")
					r = {
						/* As the service does it: the rows from offset on, as many as were asked for. */
						rows: Array.from({ length: Math.min(c.arg.limit, 512 - c.arg.offset) }, (_, place) => {
							const index = c.arg.offset + place;
							return {
								...entry,
								id: (!index && extra && extra.id) || "module-" + index,
								name: index ? "Catalog module " + index : entry.name,
							};
						}),
						total: 512,
						origin: "downloaded",
						...window.fixtureListExtra,
					};
				if (c.method === "catalog_list" && window.fixtureRows) {
					const some = window.fixtureRows.map(row => ({ ...entry, ...row }));
					r = { rows: some.slice(c.arg.offset, c.arg.offset + c.arg.limit), total: some.length, origin: "downloaded" };
				}
				if (c.method === "catalog_details") r = { entry: { ...entry, id: c.arg.id }, origin: "downloaded" };
				if (c.method === "catalog_details" && c.arg.measure) r.download = { bytes: 99_900_000, free: 123.4e9 };
				if (c.method === "catalog_assess") return;
				if (/catalog_(install|import)/.test(c.method)) {
					window.fixtureAnswer = value => window.Framey._reply(c.gen, c.id, value);
					return;
				}
				queueMicrotask(() => window.Framey._reply(c.gen, c.id, r));
			}).bind(null);
		},
		{ decky, extra, sources, german },
	);
	await page.addScriptTag({ content: script });
	return errors;
};
const shot = (page, name) =>
	process.env.FRAMEY_SHOTS && page.screenshot({ path: resolve(process.env.FRAMEY_SHOTS, name + ".png") });
/* Nothing scrolls, nothing sticks out, every control is easy to hit and one button at most is filled. */
const fitsIn = async page => {
	expect(
		await page.evaluate(() => {
			const box = window.catalogBox,
				bounds = box.getBoundingClientRect(),
				name = node => node.getAttribute("aria-label") || node.className;
			const controls = [...box.querySelectorAll(".fys-b:not([hidden]),input")];
			return {
				scroll: box.scrollHeight > box.clientHeight + 1 || box.scrollWidth > box.clientWidth + 1,
				outside: [...box.querySelectorAll("[aria-label],[data-catalog-window],.fys-card,.fys-foot,.fys-read")]
					.filter(node => {
						const rect = node.getBoundingClientRect();
						return (
							rect.right > bounds.right + 1 ||
							rect.bottom > bounds.bottom + 1 ||
							rect.left < bounds.left - 1 ||
							rect.top < bounds.top - 1
						);
					})
					.map(name),
				covered: [...box.querySelectorAll(".fys-card,.fys-about>*,.fys-none")]
					.filter(node => {
						const foot = box.querySelector(".fys-foot").getBoundingClientRect();
						return node.getBoundingClientRect().bottom > foot.top + 1;
					})
					.map(name),
				/* Half a sentence on a card can say the opposite of the whole one. */
				cut: [...box.querySelectorAll(".fys-line span,.fys-about [role=status]")]
					.filter(node => node.scrollWidth > node.clientWidth + 1 || node.scrollHeight > node.clientHeight + 1)
					.map(node => node.textContent),
				small: controls
					.filter(node => node.getBoundingClientRect().width < 64 || node.getBoundingClientRect().height < 64)
					.map(name),
				plain: controls
					.filter(node => {
						const { borderRadius, borderTopWidth, fontSize } = getComputedStyle(node);
						return borderRadius !== "22px" || borderTopWidth !== "3px" || parseFloat(fontSize) < 20;
					})
					.map(name),
				filled: controls.filter(node => getComputedStyle(node).backgroundColor === "rgb(65, 104, 216)").length > 1,
				pages: window.catalogPages,
			};
		}),
	).toEqual({ scroll: false, outside: [], covered: [], cut: [], small: [], plain: [], filled: false, pages: 0 });
};

for (const dimensions of [
	{ width: 746, height: 608 },
	{ width: 536, height: 496 },
	{ width: 488, height: 493 },
]) {
	for (const decky of [false, true]) {
		test(`${decky ? "Decky" : "native"} catalog fits ${dimensions.width} × ${dimensions.height} without scrolling`, async ({
			page,
		}) => {
			const errors = await open(page, dimensions, decky);
			const box = page.locator("#catalog-fixture");
			const button = name => box.getByLabel(name, { exact: true });
			await expect(box.locator("[data-catalog-result]")).toHaveCount(4);
			await expect(box).toContainText("1 of 128");
			const fits = () => fitsIn(page);
			const find = async name => {
				while (!(await button(name).count())) await button("Next page").click();
				await button(name).click();
			};
			await fits();
			await button("Filters").click();
			await fits();
			await button("Source").click();
			await fits();
			await button("Back").click();
			await button("Back").click();
			await button("Search").click();
			await fits();
			await button("Back").click();
			await button("Details: Catalog module").click();
			await expect(box).toContainText("Nobody has recorded a test in VR");
			await fits();
			await button("All details").click();
			await fits();
			await find("Read: Description");
			const reader = box.locator("[data-catalog-reader]");
			expect(await reader.textContent()).toEqual(await page.evaluate(() => window.fixtureDescription));
			await fits();
			/* Each page starts exactly where the one before it ended, up to the last line. */
			let shown = 0;
			for (;;) {
				const at = await reader.evaluate(node => ({
					top: node.scrollTop,
					height: node.clientHeight,
					all: node.scrollHeight,
				}));
				expect(at.top).toBe(shown * at.height);
				shown++;
				if (await button("Next page").isHidden()) {
					expect(at.top + at.height).toBeGreaterThanOrEqual(at.all - 1);
					break;
				}
				await button("Next page").click();
			}
			expect(shown).toBeGreaterThan(5);
			await fits();
			await button("Back").click();
			await button("Back").click();
			if (!decky) {
				await button("Install Catalog module").click();
				await fits();
				await button("Cancel").click();
			}
			expect(
				await page.evaluate(() =>
					window.fixtureCalls.some(c => c.method === "catalog_install" || c.method === "catalog_assess"),
				),
			).toBe(false);
			await button("Back").click();
			/* The arrow keys reach the pager from the list. */
			await button("Details: Catalog module").focus();
			for (let n = 0; n < 4; n++) await page.keyboard.press("ArrowDown");
			await expect(button("Next page").or(button("Search")).and(page.locator(":focus"))).toHaveCount(1);
			await page.evaluate(() => {
				window.fixtureListExtra = { origin: "cache", stale: true, fetch_error: "Saved catalog problem ".repeat(60) };
			});
			await button("Catalog details").click();
			await button("Refresh").click();
			await expect(box).toContainText("Saved list");
			await fits();
			await button("Catalog details").click();
			await fits();
			await find("Report to Framey");
			await fits();
			await page.evaluate(() => {
				window.fixtureListExtra = { error: "Catalog error ".repeat(60) };
			});
			await button("Back").click();
			await button("Refresh").click();
			await expect(button("Retry")).toBeVisible();
			await fits();
			await button("Catalog details").click();
			await find("Read: Catalog error");
			await expect(reader).toContainText("Catalog error");
			await fits();
			expect(errors).toEqual([]);
		});
	}
}

/* The seldom used screens: choosing a page, a custom address, an install under way, and a long list of reasons. */
for (const decky of [false, true]) {
	test(`${decky ? "Decky" : "native"} catalog: the deeper screens fit too`, async ({ page }) => {
		const hash = decky ? DECKY_HASH + "0".repeat(52) : "";
		const errors = await open(page, { width: 536, height: 496 }, decky, {
			hash,
			tags: ["sound", "music"],
			...(decky ? { versions: [{ name: "1", identity: "version-one", hash }] } : {}),
		});
		const box = page.locator("#catalog-fixture");
		const button = name => box.getByLabel(name, { exact: true });
		await button("Page 1 of 128. Choose a page").click();
		await fitsIn(page);
		await button("Next page").click();
		await button("Page 128").click();
		await expect(box).toContainText("128 of 128");
		await fitsIn(page);
		await button("Filters").click();
		await button("Source").click();
		await fitsIn(page);
		if (!decky) {
			await button("Custom").click();
			await button("Custom catalog URL").click();
			await fitsIn(page);
			await expect(box).toContainText("anyone can make");
			await button("Back").click();
			await button("Source").click();
			await button("Stable").click();
		} else {
			await button("Back").click();
			await button("Back").click();
		}
		await box.locator("[data-catalog-result]").first().click();
		await fitsIn(page);
		await expect(box).toContainText(decky ? "Not ready for Framey yet" : "Should work on this headset");
		if (!decky) {
			await box.getByLabel(/^Install Catalog/).click();
			await fitsIn(page);
		}
		await pressInstall(page);
		await expect(box).toContainText("Installing…");
		await fitsIn(page);
		const tell = extra =>
			page.evaluate(extra => {
				const { arg } = window.fixtureCalls.findLast(c => /catalog_(install|import)/.test(c.method));
				window.fixtureProgress({
					job: 1,
					id: arg.id,
					index: 2,
					total: 5,
					state: "running",
					label: "Downloading",
					measured: { done: 1, total: 4 },
					can_cancel: true,
					...extra,
				});
			}, extra);
		await tell({});
		await expect(box).toContainText("Downloading, 25%");
		const left = name => box.locator(name).evaluate(node => Math.round(node.getBoundingClientRect().left));
		expect(await left(".fys-bar"), "the bar starts where its words start").toBe(await left(".fys-step"));
		await fitsIn(page);
		await expect(box.getByLabel(/^Cancel (installation|import)$/)).toBeVisible();
		await tell({ index: 5, label: "Waiting for another change to finish", measured: null, can_cancel: false });
		await expect(box).toContainText("Too late to cancel");
		await fitsIn(page);
		/* A reason of 300 letters is shown to its end. */
		await page.evaluate(() => window.fixtureAnswer({ error: "Example reason. ".repeat(17) + "The very end." }));
		const reason = box.locator(".fys-full");
		await expect(reason).toContainText("The very end.");
		expect(await reason.evaluate(node => node.scrollHeight <= node.clientHeight + 1)).toBe(true);
		await fitsIn(page);
		expect(errors).toEqual([]);
	});
}

/* What the page says before anything is pressed, at the smallest size and with the longest words. */
const LONG = "Catalog module with quite a long name, as some of them really have one";
/* All that a yes can allow, as inside_steam/words.py says it. */
const LIST =
	"It may still change Steam's pages, and use your games, account, headset, settings, files and other parts of Steam.";
const MORE = " If Framey finds that it wants more, it waits for your yes.";
const STILL = [LIST + MORE, LIST, "It may still change Steam's pages, and more."];
const USUAL = ["It may still change Steam's pages, and use your games."];
const REASON = "Example: this one needs a signed setup by the Framey App, which this headset does not have. ".repeat(3);
/* The project's own entry, as the service sends it. */
const FAN = {
	...JSON.parse(readFileSync(resolve(root, "catalog/index.json"), "utf8")).plugins.find(plugin => plugin.id === "fan"),
	version: "1.0.0",
	eligible: false,
	reason: "Requires Framey App signed privileged setup",
};
for (const [name, decky, extra, sources, words, question, later = words] of [
	["cannot be added", false, { eligible: false, reason: REASON }, null, "needs a signed setup"],
	["is installed", false, { installed: true }, null, "It is on this headset"],
	[
		"is an installed Decky plugin",
		true,
		{ installed: true, installed_version: "1.0" },
		null,
		"remove it under Plugins",
	],
	["is Fan Control", false, FAN, null, "Also install or update Fan Control"],
	["asks for administrator rights", true, { name: LONG, tags: ["root"] }, null, "administrator rights"],
	["is held back until someone has tried it", true, { name: "Made-up Plugin" }, null, "Nobody has tried that"],
	[
		"should work with limits",
		true,
		{
			name: LONG,
			versions: [{ name: "1", identity: "version-one", hash: LIMITS_HASH.padEnd(64, "0") }],
		},
		null,
		"Works without administrator rights, too",
		"Works without administrator rights, too",
	],
	...Object.entries(NOTED).flatMap(([hash, { name, note }]) =>
		[null, { installed: true, catalog_managed: true, installed_version: "1.0.0-beta.12", update_available: true }].map(
			here => [
				`has a note, ${name}${here ? ", and can be updated" : ""}`,
				true,
				{
					name: "Catalog module " + name,
					versions: [{ name: "1", identity: "version-one", hash }],
					tags: ["root"],
					...here,
				},
				null,
				here ? "is on this headset" : note,
				note,
				note,
			],
		),
	),
	[
		"can be updated in place",
		true,
		{ name: LONG, installed: true, catalog_managed: true, installed_version: "1.0.0-beta.12", update_available: true },
		null,
		"is on this headset",
		"is on this headset",
	],
	[
		"stays allowed much after an update",
		true,
		{
			name: LONG,
			installed: true,
			catalog_managed: true,
			installed_version: "1.0.0-beta.12",
			update_available: true,
			still_allowed: STILL,
		},
		null,
		"is on this headset",
		"is on this headset",
	],
	[
		"stays allowed the usual and has a short name",
		true,
		{
			installed: true,
			catalog_managed: true,
			installed_version: "1.0",
			update_available: true,
			still_allowed: [USUAL[0] + MORE, USUAL[0], STILL[2]],
		},
		null,
		"is on this headset",
		"is on this headset",
	],
	[
		"is here in its newest version",
		true,
		{ name: LONG, installed: true, catalog_managed: true, installed_version: "1" },
		null,
		"It is on this headset",
	],
	["is a Decky plugin nobody has checked", true, { name: LONG }, null, "Not checked on Frame", "Decky plugin"],
	[
		"comes from a custom catalog",
		false,
		{ name: LONG },
		{ source: { id: "custom", url: "https://example.com/list.json" } },
		"Should work",
		"example.com/module",
	],
])
	test(`a plugin that ${name} says so, and it fits`, async ({ page }) => {
		const errors = await open(page, { width: 488, height: 493 }, decky, extra, sources);
		const box = page.locator("#catalog-fixture");
		await expect(box.locator("[data-catalog-result]")).toHaveCount(4);
		await fitsIn(page);
		await box.locator("[data-catalog-result]").first().click();
		await expect(box).toContainText(words);
		await fitsIn(page);
		if (!(await box.locator(".fys-wrap").count()))
			await expect(box.locator(".fys-text"), "the description goes only when the card needs its room").toBeVisible();
		if (question) {
			if (!decky) await box.getByLabel(/^Install Catalog/).click();
			await expect(box).toContainText("Catalog module");
			await expect(box).toContainText(question);
			await fitsIn(page);
			const cut = await box
				.locator(".fys-about>*")
				.evaluateAll(all =>
					all
						.filter(node => node.scrollHeight > node.clientHeight + 1 || node.scrollWidth > node.clientWidth + 1)
						.map(node => node.textContent),
				);
			expect(cut, "nothing is cut off before the press").toEqual([]);
			/* One press installs (design/easy-decky.md, section 2), so the card itself says what that means. */
			if (decky && !extra.installed)
				await expect(box.getByText("It can do anything you can do on this headset.")).toBeVisible();
			await pressInstall(page, extra?.installed ? "Update" : "Install");
			await box.getByLabel("Back", { exact: true }).click();
			await page.evaluate(() =>
				window.fixtureAnswer({
					error: "Example: the disk is full. Nothing was changed, so please try it again.",
					code: "storage_full",
				}),
			);
			await expect(box).toContainText(extra?.installed ? "Not updated" : "Not installed");
			await expect(page.locator("body")).toContainText(
				`was not ${extra?.installed ? "updated" : "installed"}: Example: the disk is full.`,
			);
			await fitsIn(page);
			/* The message now stands above the card, and both have to stay readable. */
			await box.locator("[data-catalog-result]").first().click();
			await expect(box.locator(".fys-about [role=status]")).toContainText("the disk is full");
			await expect(box.locator(".fys-card")).toContainText(later);
			await expect(box.locator(".fys-line").last()).toContainText(
				/^Nobody has recorded a test in VR$|Nobody has run it here$|^Nobody has tried it in the headset yet$/,
			);
			await shot(page, "after-a-failure-" + name.replace(/\W+/g, "-"));
			await fitsIn(page);
		}
		expect(errors).toEqual([]);
	});

for (const [width, height] of [
	[488, 493],
	[536, 496],
])
	for (const [name, still] of [
		["much", STILL],
		["the usual", [USUAL[0] + MORE, USUAL[0], STILL[2]]],
	])
		test(`an older version is asked about first, with ${name} that stays allowed, at ${width} × ${height}`, async ({
			page,
		}) => {
			const errors = await open(page, { width, height }, true, {
				name: LONG,
				versions: ["2", "1"].map(n => ({ name: n, identity: "version-" + n, hash: n.repeat(64) })),
				installed: true,
				catalog_managed: true,
				installed_version: "2",
				still_allowed: still,
			});
			const box = page.locator("#catalog-fixture"),
				press = name => box.getByLabel(name, { exact: true }).click();
			await box.locator("[data-catalog-result]").first().click();
			await press("All details");
			await fitsIn(page);
			await press("Version");
			await press("1");
			await press("All details");
			await press("Change version");
			await expect(box).toContainText("Change to this older version?");
			await expect(box).toContainText("and you can go back to it.");
			await expect(box).toContainText("It may still change Steam's pages");
			await fitsIn(page);
			const cut = await box
				.locator(".fys-about>*")
				.evaluateAll(all =>
					all.filter(node => node.scrollHeight > node.clientHeight + 1).map(node => node.textContent),
				);
			expect(cut, "nothing in the question is cut off").toEqual([]);
			expect(errors).toEqual([]);
		});

/* A message and a card with long words, at both small sizes: who tried the plugin is still read to its end. */
for (const [width, height] of [
	[488, 493],
	[536, 496],
])
	for (const [, hash, name] of LONGEST)
		test(`${name} on a saved list is told whole at ${width} × ${height}`, async ({ page }) => {
			await page.addInitScript(() => (window.fixtureListExtra = { origin: "cache", stale: true }));
			const errors = await open(page, { width, height }, true, {
				name,
				versions: [{ name: "1", identity: "version-one", hash: hash.padEnd(64, "0") }],
			});
			const box = page.locator("#catalog-fixture");
			await box.locator("[data-catalog-result]").first().click();
			await expect(box.locator(".fys-about [role=status]")).toContainText("Refresh it before installing");
			await expect(box.locator(".fys-line").last()).toContainText("Nobody has run it here");
			await fitsIn(page);
			expect(errors).toEqual([]);
		});

test("three lines of message above a long reason still leave who tried it readable", async ({ page }) => {
	const [, hash, name] = LONGEST[1];
	await open(page, { width: 488, height: 493 }, true, {
		name,
		versions: [{ name: "1", identity: "version-one", hash: hash.padEnd(64, "0") }],
	});
	const box = page.locator("#catalog-fixture");
	await box.locator("[data-catalog-result]").first().click();
	await pressInstall(page);
	await expect(box).toContainText("Installing…");
	await page.evaluate(() =>
		window.fixtureAnswer({ error: "Example: opening https://example.com/plugins/example-one.zip did not work." }),
	);
	const said = box.locator(".fys-about [role=status]");
	await expect(said).toContainText("did not work.");
	expect(await said.evaluate(node => Math.round(node.clientHeight / 26)), "lines of the message").toBe(3);
	await expect(box.locator(".fys-line").last()).toContainText("Nobody has run it here");
	await shot(page, "after-a-long-failure");
	await fitsIn(page);
});

/* What a person reads before Framey fetches programs, in the words of decky_runtime/programs.py: for Decky Cloud Save
   and Game Theme Music, and the most that one package may name. Each program, where it comes from and its size have to
   be read whole in the question; the longer words give way when there is no room, and stay under "All details". */
const PROGRAMS = Object.values(JSON.parse(readFileSync(resolve(root, "decky_runtime/programs.json"), "utf8")).programs);
const MAY =
	"It can read and change your files, as you can. It never gets administrator rights, and it goes when you remove the plugin.";
const hashOf = name =>
	readFileSync(resolve(root, "decky_runtime/frontend/known.js"), "utf8").match(
		new RegExp("^([0-9a-f]{12}) \\S+ " + name + "(?: \\||$)", "m"),
	)[1];
const need = ({ name, does, url, bytes }, replaces) => {
	const host = new URL(url).hostname,
		size = "(" + (bytes ? Math.round(bytes / 1e6) + " MB" : "size not known, up to 100 MB") + ")";
	return {
		short: `${name} from ${host} ${bytes ? size : "(up to 100 MB)"}`,
		words: [
			`Brings a program: ${name}.`,
			does,
			replaces
				? `The plugin comes with the PC version, so Framey fetches the one for this headset from its maker, ${host}, ${size}, and checks it.`
				: `Framey fetches it from ${host} ${size} and checks it.`,
			MAY,
		]
			.filter(Boolean)
			.join(" "),
		needs: { name, host, bytes, sha256: "c".repeat(64) },
	};
};
/* The longest that programs.py lets through: 136 letters in all. */
const MOST = [1, 2, 3].map(n => need({ name: `t${n}`, url: `https://h${n}.example.co/tool` }));
const ONE_LONG = need({
	name: "a-program-with-a-long-name-".padEnd(40, "x"),
	url: `https://${"host-".padEnd(41, "y")}.example.com/tool`,
});
const THREE_USUAL = ["ffmpeg", "yt-dlp", "deno"].map(name =>
	need({ name, url: "https://github.com/tool", bytes: 30e6 }),
);
for (const [width, height] of [
	[536, 414],
	[488, 493],
	[536, 496],
])
	for (const [name, all] of [
		["Decky Cloud Save", [need(PROGRAMS[0], true)]],
		["Game Theme Music", [need(PROGRAMS[1])]],
		["Three programs", MOST],
		["One long program", [ONE_LONG]],
		["Usual programs", THREE_USUAL],
	])
		test(`${name}: what is fetched is read whole before the yes at ${width} × ${height}`, async ({ page }) => {
			const real = name === "Decky Cloud Save" || name === "Game Theme Music",
				hash = hashOf(real ? name : "TunnelDeck").padEnd(64, "0");
			const errors = await open(page, { width, height }, true, {
				name: real ? name : LONG,
				versions: [{ name: "1", identity: "version-one", hash }],
			});
			const box = page.locator("#catalog-fixture"),
				picture = kind => shot(page, `programs-${kind}-${name.split(" ")[0]}-${width}-${height}`);
			const cut = () =>
				box
					.locator(".fys-about>*")
					.evaluateAll(parts =>
						parts
							.filter(part => part.scrollHeight > part.clientHeight + 1 || part.scrollWidth > part.clientWidth + 1)
							.map(part => part.textContent),
					);
			await box.locator("[data-catalog-result]").first().click();
			await pressInstall(page);
			await page.evaluate(reply => window.fixtureAnswer(reply), {
				error:
					"Nothing was changed yet. This plugin also needs programs from elsewhere. Press Install again to see which, before anything is fetched.",
				code: "programs_first",
				programs: { why: "", left: [], needs: all.map(each => each.needs), words: all.map(each => each.words) },
			});
			await expect(box).toContainText("Install this plugin?");
			await box.getByLabel("Cancel", { exact: true }).click();
			await expect(box).toContainText("Press Install again to see which, before anything is fetched.");
			await picture("told");
			expect(await cut()).toEqual([]);
			await fitsIn(page);
			await pressInstall(page);
			await expect(box).toContainText("Install this plugin?");
			await picture("question");
			const said = await box.locator(".fys-about").textContent();
			for (const each of all)
				expect(said.includes(each.short) || said.includes(each.words), each.short + " in: " + said).toBe(true);
			expect(said).toContain("This plugin can do anything you can do on this headset.");
			expect(await cut(), "nothing in the question is cut off").toEqual([]);
			await fitsIn(page);
			expect(errors).toEqual([]);
		});

/* The smallest window and the fullest questions, in both languages: an update by another maker, with a note, a long
   name, what stays allowed and programs. Nothing is cut or covered, and what decides the answer is always there. */
const LONGEST_NOTE = Object.entries(NOTED).reduce((most, one) =>
	one[1].note.length > most[1].note.length ? one : most,
);
const MAKERS = { author: "The New Made-Up Workshop Of Examples", maker_before: "Somebody With A Rather Long Name" };
for (const german of [null, GERMAN])
	for (const [name, needs, extra] of [
		["another maker", [], MAKERS],
		["another maker, what stays allowed", [], { ...MAKERS, still_allowed: STILL }],
		["a program", [need(PROGRAMS[0])], {}],
		["the longest program", [ONE_LONG], {}],
		["three programs", MOST, {}],
		["another maker, the longest program", [ONE_LONG], MAKERS],
		["another maker, three usual programs", THREE_USUAL, MAKERS],
		["everything", MOST, { ...MAKERS, still_allowed: STILL }],
	])
		test(`the question before an update fits in the smallest window, ${german ? "German" : "English"}: ${name}`, async ({
			page,
		}) => {
			const item = {
				name: LONG,
				installed: true,
				catalog_managed: true,
				installed_version: "12.10.3-beta",
				update_available: true,
				versions: [{ name: "12.11.0-beta", identity: "version-one", hash: LONGEST_NOTE[0] }],
				...extra,
			};
			const errors = await open(page, { width: 536, height: 414 }, true, item, null, german);
			const box = page.locator("#catalog-fixture"),
				about = box.locator(".fys-about"),
				say = words => page.evaluate(text => window.fixtureSay(text), words);
			const asked = await say("Update this plugin?"),
				update = await say("Update");
			if (german) expect(asked).not.toBe("Update this plugin?");
			const trust = await say("This plugin can do anything you can do on this headset.");
			/* This question shows these words whole, and nothing of it is cut or covered. */
			const reads = async (which, ...words) => {
				await expect(box).toContainText(asked);
				await expect(about).toContainText(words[0]);
				await page.waitForTimeout(300); // Its size arrives by itself, and then it is drawn again.
				await shot(page, `update-${german ? "de" : "en"}-${name.replace(/\W+/g, "-")}-${which}`);
				const said = await about.textContent();
				for (const each of [...words, trust]) expect(said).toContain(each);
				const cut = await about
					.locator(">*")
					.evaluateAll(all =>
						all
							.filter(node => node.scrollHeight > node.clientHeight + 1 || node.scrollWidth > node.clientWidth + 1)
							.map(node => node.textContent),
					);
				expect(cut, "nothing in the question is cut off").toEqual([]);
				await fitsIn(page);
			};
			await box.locator("[data-catalog-result]").first().click();
			await pressInstall(page, update);
			if (extra.author) {
				await reads("maker", extra.author, extra.maker_before);
				if (needs.length) await pressInstall(page, update);
			}
			if (needs.length) {
				await page.waitForFunction(() => window.fixtureAnswer);
				await page.evaluate(reply => window.fixtureAnswer(reply), {
					error:
						"Nothing was changed yet. This plugin also needs programs from elsewhere. Press Install again to see which, before anything is fetched.",
					code: "programs_first",
					programs: { why: "", left: [], needs: needs.map(each => each.needs), words: needs.map(each => each.words) },
				});
				await reads("programs", ...needs.flatMap(each => [each.needs.name, each.needs.host]));
			}
			expect(errors).toEqual([]);
		});

test("only one thing has the ring: what is pointed at, or what the keys last reached", async ({ page }) => {
	await open(page, { width: 536, height: 496 }, false);
	const rows = page.locator("#catalog-fixture [data-catalog-result]");
	await expect(rows).toHaveCount(4);
	const ringed = () =>
		page
			.locator("#catalog-fixture .fys-b")
			.evaluateAll(all =>
				all
					.filter(node => getComputedStyle(node).backgroundImage.includes("rgb(85, 133, 255)"))
					.map(node => node.getAttribute("aria-label")),
			);
	await rows.nth(0).hover();
	expect(await ringed()).toEqual(["Details: Catalog module"]);
	await rows.nth(0).focus();
	await page.keyboard.press("ArrowDown");
	expect(await ringed()).toEqual(["Details: Catalog module 1"]);
	await rows.nth(3).hover();
	expect(await ringed()).toEqual(["Details: Catalog module 3"]);
});

test("a running check says how far it is, is found again, can be stopped, and all of it fits", async ({ page }) => {
	const errors = await open(page, { width: 488, height: 493 }, true, { name: LONG }, null);
	const box = page.locator("#catalog-fixture"),
		stop = box.getByLabel("Stop the check", { exact: true });
	const step = (extra = {}) =>
		page.evaluate(
			more =>
				window.fixtureProgress({
					job: 1,
					id: "module-0",
					action: "check",
					version: "version-one",
					stage: "download",
					index: 2,
					total: 3,
					label: "Downloading",
					state: "running",
					measured: { done: 40e6, total: 1e8 },
					error: null,
					can_cancel: true,
					...more,
				}),
			extra,
		);
	await box.locator("[data-catalog-result]").first().click();
	/* The check is the first row under "All details" (design/easy-decky.md, section 2). */
	await box.getByLabel("All details", { exact: true }).click();
	await fitsIn(page);
	await box.getByLabel("See what it needs", { exact: true }).click();
	await expect(stop).toBeVisible();
	await expect(box).toContainText("Checking the package…");
	await fitsIn(page);
	await step();
	await expect(box).toContainText("Downloading, 40%");
	await expect(box).toContainText("You can close Framey. This will carry on.");
	await fitsIn(page);
	await box.getByLabel("Back", { exact: true }).click();
	await expect(stop).toHaveCount(0);
	await box.locator("[data-catalog-result]").first().click();
	await expect(box).toContainText("Downloading, 40%");
	await step({ stage: "read", index: 3, label: "Reading the package", measured: null });
	await expect(box).toContainText("Reading the package");
	await stop.click();
	await expect(box).toContainText("Stopping the check…");
	await expect(stop).toHaveCount(0);
	await fitsIn(page);
	expect(
		await page.evaluate(() => window.fixtureCalls.filter(c => c.method === "catalog_cancel").map(c => c.arg)),
	).toEqual([{ job: 1, action: "check" }]);
	expect(errors).toEqual([]);
});

/* Real names, because the words on a card belong to them. Everything else about these entries is made up. */
const READ = [
	...readFileSync(resolve(root, "decky_runtime/frontend/known.js"), "utf8").matchAll(
		/^([0-9a-f]{12}) \S+ ([^|\n]+?)(?: \||$)/gm,
	),
]
	.map(([, hash, name]) => ({
		id: "decky-" + hash,
		name,
		maker: "Example Maker",
		description: "A made-up description of this plugin.",
		hash: hash.padEnd(64, "0"),
		versions: [{ name: "1", identity: "v-" + hash, hash: hash.padEnd(64, "0") }],
	}))
	.sort((a, b) => a.name.localeCompare(b.name));
for (const dimensions of [
	{ width: 536, height: 561 },
	{ width: 488, height: 493 },
])
	test(`the Decky Store starts with what may work here, ${dimensions.width} × ${dimensions.height}`, async ({
		page,
	}) => {
		await page.addInitScript(rows => Object.assign(window, { fixtureRows: rows, fixtureSorted: true }), READ);
		/* Many that nobody has read, so that the page number is long too. */
		await page.addInitScript(() => {
			const rest = Array.from({ length: 80 }, (_, i) => ({ id: "decky-new-" + i, name: "Made-up plugin " + i }));
			window.fixtureRows = [...window.fixtureRows, ...rest];
		});
		const errors = await open(page, dimensions, true, {});
		const box = page.locator("#catalog-fixture"),
			rows = box.locator("[data-catalog-result]");
		const shot = name =>
			process.env.FRAMEY_SHOTS
				? page.screenshot({ path: resolve(process.env.FRAMEY_SHOTS, `${name}-${dimensions.width}.png`) })
				: null;
		await expect(rows).toHaveCount(4);
		await shot("4-decky-store");
		await fitsIn(page);
		for (const row of await rows.all()) await expect(row).not.toContainText(/Not yet|Won't work|Unlikely/);
		const more = box.getByRole("button", { name: /^Show \d+ hidden plugins$/ });
		await expect(more).toHaveText(/^\d+ hidden$/);
		expect(await more.evaluate(e => e.scrollWidth <= e.clientWidth), "all of its words are there").toBe(true);
		for (let turned = 0; turned < 10; turned++) await box.getByLabel("Next page", { exact: true }).click();
		await expect(box).toContainText(/11 of \d\d/);
		await fitsIn(page);
		await box.getByLabel("Filters", { exact: true }).click();
		await shot("4-decky-store-filters");
		await fitsIn(page);
		await box.getByLabel("Show", { exact: true }).click();
		await shot("4-decky-store-show");
		await fitsIn(page);
		await box.getByLabel("Back", { exact: true }).click();
		await box.getByLabel("Back", { exact: true }).click();
		await box.getByLabel("Search", { exact: true }).click();
		await box.locator("input").fill("Fantastic");
		await page.evaluate(() => (window.fixtureRows = window.fixtureRows.filter(row => row.name === "Fantastic")));
		await box.getByLabel("Search", { exact: true }).click();
		await expect(box).toContainText("1 plugin matches, but Framey does not expect it to work here.");
		await shot("4-decky-store-search");
		await fitsIn(page);
		await box.getByLabel("Show 1 hidden plugin", { exact: true }).click();
		await expect(rows).toHaveCount(1);
		await fitsIn(page);
		expect(errors).toEqual([]);
	});
