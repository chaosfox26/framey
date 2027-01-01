import { expect } from "@playwright/test";
import { mkdirSync, readFileSync, readdirSync } from "node:fs";
import { resolve } from "node:path";

/* For the browser tests of the controls: a plugin's page in a real window, what must fit on it, and pictures. */
const root = resolve(import.meta.dirname, "../.."),
	read = name => readFileSync(resolve(root, name), "utf8");
const bundle = [
	"inject.js",
	"fy-registry.js",
	"fy-shell.js",
	"fy-launcher.js",
	"fy-api.js",
	"fy-move.js",
	"fy-notes.js",
	"fy-ui.js",
	"fy-pages.js",
	"fy-page-kit.js",
]
	.map(read)
	.join("\n");
/* The same wrapper the service uses (FAMILY in fy_frontend.py). */
const families = Object.fromEntries(
	readdirSync(root)
		.filter(name => /^fy-ui-\w+\.js$/.test(name))
		.map(name => [
			name.slice(6, -3),
			"(function(){const core=this,__fyt='',__FY={_k:()=>core};\n" +
				read(name) +
				'\n}).call(window.Framey._k("controls-fixture"));',
		]),
);
export const SIZES = [
	["window", 800, 720],
	["window", 582, 542],
	["compact", 382, 320],
];
const shots = process.env.FRAMEY_SHOTS;

/* render(box, api) runs in the page, as a plugin's own. */
export const start = async (page, [layout, width, height], render, called = "Maker") => {
	page.problems = [];
	page.on("pageerror", error => page.problems.push(error.message));
	await page.setViewportSize({ width, height });
	await page.setContent('<body style="margin:0;background:#080c11"></body>');
	await page.evaluate(
		([layout, families]) => {
			window.FY_RUNTIME = { panel_navigation: "launcher", panel_layout: layout, trusted_input: "require" };
			window.told = [];
			window.fyCall = function (raw) {
				const req = JSON.parse(raw);
				queueMicrotask(() => {
					if (req.method === "asset" && families[req.arg.name]) (0, eval)(families[req.arg.name]);
					const reply = req.method === "state_get" ? { order: [], hidden: [] } : { ok: true };
					if (req.id) window.Framey._reply(req.gen, req.id, reply);
				});
			}.bind(null);
		},
		[layout, families],
	);
	await page.addScriptTag({ content: "(function(__fyt){" + bundle + '\n})("controls-fixture");' });
	await page.addScriptTag({
		content:
			'window.Framey._k("controls-fixture").bind("maker","maker-token",' +
			JSON.stringify({ name: called }) +
			").register({render:" +
			render +
			"});",
	});
	await page.evaluate(() => window.Framey.open("maker"));
	const panel = page.getByRole("region", { name: "Framey", exact: true });
	return { panel, content: panel.locator('> [role="tabpanel"]') };
};
/* Every target is large enough and inside the window, and no words are cut off without a mark. */
/* In the small layout a plugin's page may be longer than the window and scrolls; what a control opens never does. */
export const fits = async (box, scrolls = false) => {
	const wrong = await box.evaluate((node, scrolls) => {
		const seen = [
				...node.querySelectorAll(
					'[role="button"],[role="option"],[role="menuitem"],[role="tab"],[role="slider"],input,textarea',
				),
			].filter(e => !e.closest("[inert]") && getComputedStyle(e).visibility !== "hidden" && e.getClientRects().length),
			outer = (node.closest(".fy-panel") || node.closest("body>*")).getBoundingClientRect(),
			name = e => e.getAttribute("aria-label") || e.textContent;
		const r = e => e.getBoundingClientRect();
		return {
			none: !seen.length,
			/* Words that may take two lines show whole lines, never the top of one. */
			clipped: [
				...node.querySelectorAll(".fy-ly-title,.fy-od-l,.fy-op-v,.fy-o>div,.fy-mn .fy-c>div,.fy-sc-l .fy-c>div"),
			]
				.filter(e => {
					const line = parseFloat(getComputedStyle(e).lineHeight),
						part = (e.clientHeight / line) % 1;
					return !e.closest("[inert]") && part > 0.1 && part < 0.9;
				})
				.map(name),
			hidden: seen
				.filter(e => {
					const body = e.closest(".fy-ly-body");
					return body && (r(e).bottom > r(body).bottom + 1 || r(e).right > r(body).right + 1);
				})
				.map(name),
			tall: seen.filter(e => e.closest(".fy-ly-foot") && r(e).height > 72).map(name),
			/* No word goes on in the next line, as "Brightne-ss" did. */
			broken: (() => {
				const found = [],
					texts = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
				while (texts.nextNode()) {
					const text = texts.currentNode;
					if (text.parentElement.closest("[inert],style")) continue;
					for (const word of text.data.matchAll(/[^\s-]+/g)) {
						const range = document.createRange();
						range.setStart(text, word.index);
						range.setEnd(text, word.index + word[0].length);
						if (new Set([...range.getClientRects()].map(x => Math.round(x.top))).size > 1) found.push(word[0]);
					}
				}
				return found;
			})(),
			/* Nothing a control draws sticks out of its own row. */
			spills: seen
				.filter(e =>
					[...e.children].some(c => r(c).height && (r(c).bottom > r(e).bottom + 1 || r(c).right > r(e).right + 1)),
				)
				.map(name),
			small: seen.filter(e => r(e).height < 63.5 || r(e).width < 63.5).map(name),
			outside: seen
				.filter(
					e =>
						r(e).left < outer.left ||
						r(e).right > outer.right ||
						(!scrolls && (r(e).top < outer.top || r(e).bottom > outer.bottom)),
				)
				.map(name),
			over: seen
				.filter((e, i) =>
					seen.some(
						(f, j) =>
							j > i &&
							r(f).top < r(e).bottom - 1 &&
							r(f).bottom > r(e).top + 1 &&
							r(f).left < r(e).right - 1 &&
							r(f).right > r(e).left + 1,
					),
				)
				.map(name),
		};
	}, scrolls);
	expect(wrong).toEqual({
		none: false,
		clipped: [],
		hidden: [],
		tall: [],
		broken: [],
		spills: [],
		small: [],
		outside: [],
		over: [],
	});
};
export const picture = async (panel, name) => {
	if (!shots) return;
	mkdirSync(shots, { recursive: true });
	await panel.page().mouse.move(1, 1);
	await panel.screenshot({ path: resolve(shots, name + ".png") });
};
