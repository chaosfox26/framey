import { expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import deckyFrontend from "../js/decky-frontend.cjs";

/* For the browser tests of the two Stores: a Store page in Framey's window with made-up answers, what must fit on it, and pictures. */
export const root = resolve(import.meta.dirname, "../..");
const files = [
	"inject.js",
	"fy-registry.js",
	"fy-shell.js",
	"fy-launcher.js",
	"fy-api.js",
	"fy-move.js",
	"fy-notes.js",
	"fy-ui.js",
	"fy-pages.js",
	"fy-strings-en.js",
	"fy-words-home.js",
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
export const NOTED = JSON.parse(readFileSync(resolve(root, "decky_runtime/compat/reviewed.json"), "utf8")).packages;
/* Framey's own German, as the service hands it to the window. Only a test that asks for it gets it. */
export const GERMAN = JSON.parse(readFileSync(resolve(root, "words/de.json"), "utf8"));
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
 const FRAMEY_DECKY_HELD = { "made-up plugin": "It changes the picture of the whole screen, to correct a fault of one Steam Deck screen. Nobody has tried that on this headset", ...window.fixtureHeld };
 const FRAMEY_DECKY_ROOMS = !!window.fixtureRooms;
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

/* The plainer look Framey's window gives its own pages (fy-shell.js). The Store has to keep its own look inside it. */
const INSIDE =
	'.fy-panel[data-fy-navigation="single"]:not([data-fy-home="true"]):not([data-fy-owner="plugin"])>[role="tabpanel"]';
const BUTTONS = INSIDE + ' :is([role="button"],[role="switch"])';
const PLAIN = `${BUTTONS}{border-radius:14px!important;border:2px solid transparent!important;background:#1d1d2b!important;font-size:16px!important;outline:0!important}
${BUTTONS}:is(:hover,:focus-visible){border-color:#9b6fe0!important}
${INSIDE} :is(input:not([type="range"]),select,textarea){box-sizing:border-box;min-width:0;background:#1d1d2b;color:#fff;border:2px solid #33334a;border-radius:12px}`;
export const open = async (page, dimensions, decky, extra, sources, german) => {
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
					r = {
						rows: some.slice(c.arg.offset, c.arg.offset + c.arg.limit),
						total: some.length,
						origin: "downloaded",
						empty: window.fixtureEmpty || "",
					};
				}
				if (c.method === "catalog_details") r = { entry: { ...entry, id: c.arg.id }, origin: "downloaded" };
				if (c.method === "catalog_details" && c.arg.measure) r.download = { bytes: 99_900_000, free: 123.4e9 };
				if (c.method === "catalog_assess") return;
				if (/catalog_(install|import)/.test(c.method)) {
					window.fixtureAnswer = value => window.Framey._reply(c.gen, c.id, value);
					return;
				}
				/* An answer of a test's own. To catalog_sources only when a list is chosen, not when the page asks which one is. */
				const own = (window.fixtureReplies || {})[c.method];
				if (own && (c.method !== "catalog_sources" || c.arg.source)) r = own;
				queueMicrotask(() => window.Framey._reply(c.gen, c.id, r));
			}).bind(null);
		},
		{ decky, extra, sources, german },
	);
	await page.addScriptTag({ content: script });
	return errors;
};
export const shot = (page, name) =>
	process.env.FRAMEY_SHOTS && page.screenshot({ path: resolve(process.env.FRAMEY_SHOTS, name + ".png") });
/* Nothing scrolls, nothing sticks out, every control is easy to hit and one button at most is filled. */
export const fitsIn = async page => {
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
