/* The built-in Plugins and Settings pages in the real Framey window: nothing cut off, nothing scrolls, easy to hit. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
const root = resolve(import.meta.dirname, "../..");
const loader = readFileSync(resolve(root, "fy_frontend.py"), "utf8");
const files = [...loader.match(/\nPANEL_JS = \(([^)]*)\)/)[1].matchAll(/"([^"]+)"/g)].map(m => m[1]);
const german = JSON.parse(readFileSync(resolve(root, "words/de.json"), "utf8"));
const ENGLISH = Object.fromEntries(
	[...readFileSync(resolve(root, "fy-strings-en.js"), "utf8").matchAll(/"(d\.look\w*)":\s*"([^"]+)"/g)].map(m =>
		m.slice(1),
	),
);
/* As the service sends them: right after the English ones comes the file that reads sentences, then the words. */
const spoken =
	readFileSync(resolve(root, "fy-said.js"), "utf8") +
	`\n__FY._k(__fyt).str("de",${JSON.stringify(german.words)});__FY._k(__fyt).saying?.(${JSON.stringify(german.said)});`;
const source = (lang = "en") =>
	"(function(__fyt){" +
	[...files, "fy-picker.js", "fy-try-build.js", "fy-dev-window.js", "fy-dev.js"]
		.filter((f, i, all) => all.indexOf(f) === i)
		.map(f => readFileSync(resolve(root, f), "utf8") + (lang === "de" && f === "fy-strings-en.js" ? "\n" + spoken : ""))
		.join("\n") +
	"\n})('test-token')";
const LONG = "Release notes with several words. ".repeat(160) + "END-OF-NOTES";

const open = async (page, route, size, lang = "en") => {
	page.on("pageerror", error => {
		throw error;
	});
	await page.setViewportSize(size);
	await page.route("**/*", request =>
		request.request().url() === "https://framey.test/"
			? request.fulfill({ contentType: "text/html", body: "<!doctype html><html><body></body></html>" })
			: request.abort(),
	);
	await page.goto("https://framey.test/");
	await page.evaluate(notes => {
		window.FY_RUNTIME = {
			version: "1.2.0",
			api: 1,
			lang: "en",
			platform: "linux-aarch64",
			trusted_input: "require",
			panel_navigation: "launcher",
			panel_layout: "window",
			report_repository: "https://github.com/example/framey",
		};
		window.calls = [];
		window.replies = {
			list: Array.from({ length: 30 }, (_, i) => ({
				id: "p" + i,
				name: i === 1 ? "A plugin with a very long name that cannot fit on one line of the window" : "Plugin " + i,
				version: "1.0",
				enabled: i !== 2,
				commit: "a".repeat(40),
				compat: { badge: i === 3 ? "newer" : "ok" },
				pending: i === 29,
				fail: i === 28 ? { what: "backend", msg: "The backend stopped. ".repeat(60) } : null,
				companions: Array.from({ length: 4 }, (_, j) => ({ name: "Helper " + j })),
			})),
			store: Array.from({ length: 12 }, (_, i) => ({ id: "s" + i, name: "Local " + i })),
			state_get: {
				sort: "custom",
				order: [],
				hidden: [],
				frozen: {},
				safe: true,
				prefs: { autocheck: false, notify_loader: true, notify_plugins: false, workers_max: 2, dev: { enabled: true } },
			},
			status: { settings_state: "corrupt" },
			loader: { commit: "1234567", kept: true },
			loader_done: { ok: true },
			autocheck_status: { enabled: false, last: 0 },
			maint_prefs: { "maint.enabled_background": false, "maint.window_days": 365 },
			maint_get: { records: { p0: { label: "recent", reason: "Evidence ".repeat(80) } } },
			check: { checked: { p0: { state: "update", latest: "2.0", notes } } },
			ver_list: {
				versions: Array.from({ length: 20 }, (_, i) => ({ tag: "v" + i, version: "2.0." + i, eligible: true })),
				more: true,
			},
			notes: { notes },
			ver_install: { error: "The download stopped. ".repeat(30), stage: "download" },
			inside_look: { valve: true, react: false, tools: false },
			inspect_look: { on: false },
			inspect_set: {
				on: true,
				address: "192.168.178.123:7070",
				key: "wxyz-w9m8",
				left: 3600,
				pages: 2,
				seen: true,
				wrong: false,
			},
			build_look: {
				number: 1234567,
				commit: "c".repeat(40),
				title: "A change with a title that is as long as Framey shows, which is ninety letters and no more",
				by: "a-maker-with-a-rather-long-name-of-forty",
				warning:
					"Nobody has read or accepted this build yet. It runs as Framey itself, so it can read and change all that you can. Go on only if you trust its maker.",
				kept: "The Framey from before build 1234567 is still kept. To go back, choose Roll back in Settings > Updates > Versions and notes. If Framey does not open any more, press Install / Update in the Framey App on your computer.",
			},
			dev_status: {
				enabled: true,
				exposure: { state: "exposed", addresses: ["192.0.2.1:8080"] },
				hot: [{ id: "p4", mode: "watch", remaining_s: 3600 }],
			},
			diag: { log: "A line of the log. ".repeat(300) },
			devtools_info: {
				available: true,
				targets: Array.from({ length: 9 }, (_, i) => ({
					name: "page " + i,
					title: "A title that is rather long for one line of the window",
					inspector: "http://127.0.0.1:8080/" + i,
				})),
			},
			report_draft: {
				repository: "https://github.com/example/framey",
				title: "Framey: Example problem",
				body: "## Steps to reproduce\n1. Open Example.\n\n" + "What happened, in several words. ".repeat(6),
				diagnostics: "core.storage_failed: 2",
				notice:
					"Review and remove private details before sharing. No full logs are collected. Submit on GitHub only when you are ready. Some text was left out because it may be private.",
			},
			files_list: {
				root: "data",
				path: "",
				parent: null,
				roots: [
					{ id: "data", label: "data" },
					{ id: "media", label: "media" },
				],
				entries: Array.from({ length: 14 }, (_, i) => ({
					name: i ? "Folder " + i : "A folder with a very long name ".repeat(8).trim(),
					type: "dir",
				})),
			},
			panel_status: { mode: "window", layout: "window", available: true, active: true },
			decky_runtime_status: { installed: true, enabled: true, version: "1.0.0", phase: "enabled" },
			loader_check: {
				loader: { state: "update", latest: "2.0.0", notes },
				candidate: { tag: "v2.0.0", commit: "b".repeat(40), published: "2026-10-01" },
			},
		};
		window.fyCall = function (raw) {
			const c = JSON.parse(raw);
			window.calls.push(c);
			if (c.id) queueMicrotask(() => window.Framey._reply(c.gen, c.id, window.replies[c.method] || {}));
		}.bind(null);
	}, LONG);
	await page.evaluate(chosen => (window.FY_RUNTIME.lang = chosen), lang);
	await page.addScriptTag({ content: source(lang) });
	await page.evaluate(to => window.Framey.open(to), route);
	await expect(page.locator(".fyp-foot")).toBeVisible();
	await expect(page.locator(".fyp-body")).not.toContainText("Loading...");
	await fits(page);
};
/* 30 plugins make 15 pages or more in the smallest window. */
const MOST_PAGES = 40;
/* Every page of the screen is measured, then the first page is shown again. A screen that was measured before and shows
   the same words is not measured twice: the long plugin list is passed many times. */
const measured = new WeakMap();
const fits = async page => {
	if (!measured.has(page)) measured.set(page, new Set());
	const seen = await page.locator(".fy-panel").innerText();
	if (measured.get(page).has(seen)) return;
	measured.get(page).add(seen);
	const look = () =>
		page.evaluate(() => {
			const panel = document.querySelector(".fy-panel"),
				box = panel.querySelector(".fyp"),
				body = box.querySelector(".fyp-body"),
				frame = panel.getBoundingClientRect(),
				inner = body.getBoundingClientRect(),
				found = [];
			if (getComputedStyle(panel).backgroundColor !== "rgb(16, 16, 24)") found.push("wrong surface");
			for (const e of [panel, box, body])
				if (e.scrollHeight > e.clientHeight + 1)
					found.push("cut off: " + e.className + " " + e.scrollHeight + ">" + e.clientHeight);
			/* The words are measured, not the element: the ring around a pointed row is drawn outside it on purpose. */
			for (const e of body.children) {
				const inside = document.createRange();
				inside.selectNodeContents(e);
				const text = inside.getBoundingClientRect(),
					row = e.getBoundingClientRect();
				if (text.height && (text.top < row.top - 1 || text.bottom > row.bottom + 1))
					found.push("spills out of its row: " + (e.getAttribute("aria-label") || e.textContent.slice(0, 30)));
			}
			const shown = [...panel.querySelectorAll('[role="button"],[role="switch"],[role="slider"],input')].filter(e => {
				const r = e.getBoundingClientRect();
				return r.width && r.height && getComputedStyle(e).visibility !== "hidden";
			});
			shown.forEach(e => {
				const r = e.getBoundingClientRect(),
					name = e.getAttribute("aria-label");
				if (Math.min(r.width, r.height) < 63.5) found.push("small: " + name + " " + r.width + "x" + r.height);
				if (r.left < frame.left || r.right > frame.right || r.top < frame.top || r.bottom > frame.bottom)
					found.push("outside: " + name);
				if (body.contains(e) && r.bottom > inner.bottom + 1) found.push("below the page: " + name);
				const words = document.createRange();
				words.selectNodeContents(e);
				if (e.matches(".fyp-act") && words.getBoundingClientRect().width > r.width - 40)
					found.push("label cut: " + name);
				shown.forEach(o => {
					const s = o.getBoundingClientRect();
					if (o !== e && r.left < s.right - 1 && s.left < r.right - 1 && r.top < s.bottom - 1 && s.top < r.bottom - 1)
						found.push("overlap: " + name + " / " + o.getAttribute("aria-label"));
				});
			});
			if (box.querySelectorAll(".fyp-go,.fyp-stop").length > 1) found.push("more than one filled button");
			return found;
		});
	const next = page.getByRole("button", { name: "Next page", exact: true }),
		before = page.getByRole("button", { name: "Previous page", exact: true });
	expect(await look()).toEqual([]);
	let turned = 0;
	while (turned < MOST_PAGES && (await next.count()) && (await next.isEnabled())) {
		await next.click();
		turned++;
		expect(await look()).toEqual([]);
	}
	while (turned-- > 0) await before.click();
};
const press = async (page, name, role = "button") => {
	const target = page.getByRole(role, { name, exact: typeof name === "string" }).first();
	/* Back returns to the page you left, so what you look for can also be on a page before this one. */
	for (const way of ["Next page", "Previous page"]) {
		const arrow = page.getByRole("button", { name: way, exact: true });
		for (let at = 0; at < MOST_PAGES && !(await target.count()); at++) {
			if (!(await arrow.count()) || !(await arrow.isEnabled())) break;
			await arrow.click();
		}
	}
	await target.click();
	await expect(page.locator(".fyp-body")).not.toContainText("Loading...");
	await fits(page);
};
const shot = (page, name) =>
	process.env.FRAMEY_SHOTS
		? page.locator(".fy-panel").screenshot({ path: resolve(process.env.FRAMEY_SHOTS, name + ".png") })
		: null;

for (const size of [
	{ width: 800, height: 720 },
	{ width: 582, height: 542 },
	{ width: 520, height: 560 },
]) {
	const at = " " + size.width + "x" + size.height;
	test("plugin pages fit" + at, async ({ page }) => {
		test.slow(); /* A tour of every page: well over a hundred presses, on two slow cores. */
		await open(page, "#modules", size);
		await shot(page, "plugins-" + size.width);
		await press(page, "Check for updates");
		await expect(page.locator(".fyp-foot")).toContainText("1 update available");
		await press(page, /^Plugin 0,/);
		await shot(page, "plugin-" + size.width);
		await press(page, "Update");
		await expect(page.locator(".fyp-body")).toContainText("1.0 to");
		await shot(page, "update-" + size.width);
		await press(page, "Cancel");
		await press(page, /^Versions/);
		await press(page, /^2\.0\.19/);
		await press(page, "Release notes");
		await shot(page, "notes-" + size.width);
		const next = page.getByRole("button", { name: "Next page", exact: true });
		let presses = 0;
		while ((await next.count()) && (await next.isEnabled())) {
			await next.click();
			presses++;
		}
		await expect(page.locator(".fyp-body")).toContainText("END-OF-NOTES");
		const { width } = await page.locator(".fy-panel").boundingBox();
		expect(presses).toBeLessThan(width > 700 ? 6 : 18);
		await press(page, "Back");
		await press(page, "Install this version");
		await expect(page.locator(".fyp-body")).toContainText("The download stopped.");
		await press(page, "Back");
		await press(page, /^More options/);
		await press(page, /^Technical details/);
		await press(page, "Back");
		await press(page, "Back");
		await press(page, /^Remove/);
		await shot(page, "remove-" + size.width);
		await press(page, "Remove and delete data");
		expect(await page.evaluate(() => window.calls.filter(c => c.method === "uninstall").length)).toBe(0);
		await press(page, "Cancel");
	});
	test("the end of a long plugin list and its other tools fit" + at, async ({ page }) => {
		test.slow();
		await open(page, "#modules", size);
		for (const name of [/^Plugin 28,/, /^Plugin 29,/]) {
			await press(page, name);
			await press(page, "Back");
		}
		await press(page, "More");
		await press(page, /^Install from a link/);
		await press(page, "Back");
		await press(page, /^Local store folder/);
	});
	test("settings pages fit" + at, async ({ page }) => {
		test.slow();
		await open(page, "#settings:updates", size);
		await shot(page, "updates-" + size.width);
		await press(page, "Check for updates");
		await shot(page, "updates-found-" + size.width);
		await press(page, "Update");
		await expect(page.locator(".fyp-foot")).toContainText("Update now");
		await shot(page, "update-kept-" + size.width);
		await press(page, "Cancel");
		await press(page, /^Go back a version/);
		await press(page, "Cancel");
		await press(page, /^Update channel/);
		await press(page, "Back");
		await press(page, /^History/);
		await press(page, /^2\.0\.3/);
		await press(page, "Install this version");
		await expect(page.locator(".fyp-body")).toContainText("that is the Framey you use now");
		await press(page, "Cancel");
		await press(page, "Back");
		await press(page, "Back");
		await press(page, /^Keep this version/);
		/* A question takes no press by pointer in its first half second. */
		await page.waitForTimeout(600);
		await press(page, /^Keep this version/);
		await press(page, "Back");
		await page.evaluate(() => window.Framey.open("#settings:decky"));
		await expect(page.locator(".fyp-body")).toContainText("1.0.0");
		/* This button is red too, and the page has only just opened. */
		await page.waitForTimeout(600);
		await press(page, "Remove support package");
		await shot(page, "decky-remove-" + size.width);
		await press(page, "Cancel");
		for (const group of ["preferences", "decky", "maintenance", "worker", "support"]) {
			await page.evaluate(to => window.Framey.open(to), "#settings:" + group);
			await expect(page.locator(".fyp-foot")).toBeVisible();
			await expect(page.locator(".fyp-body")).not.toContainText("Loading...");
			await fits(page);
			await shot(page, group + "-" + size.width);
		}
		await press(page, /^Panel status/);
		await press(page, "Back");
		await expect(page.getByRole("button", { name: /^Panel status/ })).toBeVisible();
	});
}

test("the search field keeps its place and focus while typing", async ({ page }) => {
	await open(page, "#modules", { width: 800, height: 720 });
	const field = page.getByRole("textbox", { name: "Search your plugins" });
	await field.pressSequentially("p29");
	await expect(field).toBeFocused();
	await expect(field).toHaveValue("p29");
	await expect(page.locator(".fyp-row")).toHaveCount(1);
	await fits(page);
});

/* How often this field was taken out of the page or lost the focus. */
const watch = field =>
	field.evaluate(e => {
		window.lost = 0;
		e.addEventListener("blur", () => window.lost++);
	});
/* Writes 日本 the way an input method does: に, にほ, にほん, and then the choice. */
const compose = async page => {
	const browser = await page.context().newCDPSession(page);
	for (const text of ["に", "にほ", "にほん"]) {
		await browser.send("Input.imeSetComposition", { text, selectionStart: text.length, selectionEnd: text.length });
		await page.waitForTimeout(80);
	}
	await browser.send("Input.insertText", { text: "日本" });
};
test("the search field takes words from an input method and never loses the focus", async ({ page }) => {
	await open(page, "#modules", { width: 800, height: 720 });
	const field = page.getByRole("textbox", { name: "Search your plugins" });
	await field.click();
	await watch(field);
	await field.pressSequentially("plug");
	expect(await page.evaluate(() => window.lost)).toBe(0);
	await field.fill("");
	await compose(page);
	await expect(field).toHaveValue("日本");
	expect(await page.evaluate(() => window.lost)).toBe(0);
});

test("a double press does not delete a plugin or the Decky package", async ({ page }) => {
	await open(page, "#modules", { width: 800, height: 720 });
	const seek = async name => {
		for (let i = 0; i < 20 && !(await page.getByRole("button", { name }).count()); i++)
			await page.getByRole("button", { name: "Next page", exact: true }).click();
		return page.getByRole("button", { name }).first();
	};
	const sent = method => page.evaluate(m => window.calls.filter(c => c.method === m).length, method);
	await (await seek(/^Plugin 0,/)).click();
	await (await seek(/^Remove/)).click();
	await page.waitForTimeout(600);
	await (await seek("Remove and delete data")).dblclick();
	await expect(page.getByRole("button", { name: "Delete everything" })).toBeVisible();
	expect(await sent("uninstall")).toBe(0);
	await page.waitForTimeout(600);
	await page.getByRole("button", { name: "Delete everything" }).click();
	await expect.poll(() => sent("uninstall")).toBe(1);
	await page.evaluate(() => window.Framey.open("#settings:decky"));
	await page.waitForTimeout(600);
	await (await seek("Remove support package")).dblclick();
	await expect(page.getByRole("button", { name: "Cancel" })).toBeVisible();
	expect(await sent("decky_runtime_remove")).toBe(0);
});

/* A dialog over the window: whole targets, nothing past its edge, no scrolling. */
const dialogFits = async (page, selector) => {
	const wrong = await page.evaluate(sel => {
		const dialog = document.querySelector(sel),
			frame = dialog.getBoundingClientRect(),
			found = [];
		if (frame.right > innerWidth || frame.bottom > innerHeight) found.push("dialog outside the window");
		for (const e of [
			dialog,
			...dialog.querySelectorAll('[role="listbox"],textarea,[data-picker-details],[aria-live="polite"]'),
		])
			if (e.clientHeight && e.scrollHeight > e.clientHeight + 1)
				found.push(
					"cut off: " + (e.getAttribute("aria-label") || e.tagName) + " " + e.scrollHeight + ">" + e.clientHeight,
				);
		const shown = [...dialog.querySelectorAll('button,input,textarea,[role="button"],[role="option"]')].filter(
			e => e.getBoundingClientRect().height,
		);
		shown.forEach(e => {
			const r = e.getBoundingClientRect(),
				name = e.getAttribute("aria-label") || e.textContent.slice(0, 30);
			const target = e.type === "checkbox" ? e.closest("label").getBoundingClientRect() : r;
			if (Math.min(target.width, target.height) < 63.5) found.push("small: " + name + " " + r.width + "x" + r.height);
			if (r.left < frame.left || r.right > frame.right || r.top < frame.top || r.bottom > frame.bottom)
				found.push("outside: " + name);
			shown.forEach(o => {
				const t = o.getBoundingClientRect();
				if (o !== e && r.left < t.right - 1 && t.left < r.right - 1 && r.top < t.bottom - 1 && t.top < r.bottom - 1)
					found.push("overlap: " + name + " / " + (o.getAttribute("aria-label") || o.textContent.slice(0, 30)));
			});
		});
		const filled = shown.filter(e => getComputedStyle(e).backgroundColor === "rgb(65, 104, 216)");
		if (filled.length > 1) found.push("more than one filled button");
		return found;
	}, selector);
	expect(wrong).toEqual([]);
};
const dialogShot = (page, name) =>
	process.env.FRAMEY_SHOTS ? page.screenshot({ path: resolve(process.env.FRAMEY_SHOTS, name + ".png") }) : null;
const seekReport = async page => {
	const button = page.getByRole("button", { name: "Report to Framey" });
	for (let i = 0; i < 20 && !(await button.count()); i++)
		await page.getByRole("button", { name: "Next page", exact: true }).click();
	return button.first();
};
for (const size of [
	{ width: 536, height: 561 },
	{ width: 488, height: 493 },
])
	for (const lang of ["en", "de"])
		test(`the address for a computer is large, whole and on one screen with its warning, ${lang} ${size.width}x${size.height}`, async ({
			page,
		}) => {
			await open(page, "#developer", size, lang);
			const words = key => (lang === "de" ? german.words[key] : ENGLISH[key]);
			await shot(page, `look-home-${lang}-${size.width}`);
			const row = page.getByRole("button", { name: new RegExp("^" + words("d.look") + ",") }),
				next = page.getByRole("button", { name: lang === "de" ? "Nächste Seite" : "Next page", exact: true });
			for (let i = 0; i < 8 && !(await row.count()); i++) await next.click();
			await row.click();
			for (const key of ["d.look_warn", "d.look_text", "d.look_ssh"])
				await expect(page.getByText(words(key))).toBeVisible();
			await fits(page);
			await shot(page, `look-off-${lang}-${size.width}`);
			await page.getByRole("switch", { name: words("d.look_switch") }).click();
			const large = page.getByText("192.168.178.123:7070");
			await expect(large).toBeVisible();
			for (const text of ["/wxyz-w9m8", words("d.look_type"), words("d.look_done")])
				await expect(page.getByText(text)).toBeVisible();
			await expect(page.getByText(words("d.look_now_other").replace("{count}", "2"))).toBeVisible();
			/* Its last figure too: a 0 without its right half reads as a C. */
			const room = await large.evaluate(e => {
				const letters = document.createRange();
				letters.selectNodeContents(e);
				return e.closest(".fyp-body").getBoundingClientRect().right - letters.getBoundingClientRect().right;
			});
			expect(room).toBeGreaterThanOrEqual(0);
			expect(await large.evaluate(e => parseFloat(getComputedStyle(e).fontSize))).toBeGreaterThanOrEqual(30);
			const cut = await page
				.locator(".fyp-name")
				.evaluateAll(all => all.filter(e => e.scrollWidth > e.clientWidth).length);
			expect(cut).toBe(0);
			await fits(page);
			await shot(page, `look-on-${lang}-${size.width}`);
		});
for (const size of [
	{ width: 800, height: 720 },
	{ width: 582, height: 542 },
	{ width: 520, height: 560 },
]) {
	const at = " " + size.width + "x" + size.height;
	test("developer tools fit" + at, async ({ page }) => {
		test.slow();
		await open(page, "#developer", size);
		await shot(page, "developer-" + size.width);
		for (const name of ["Debug port is open", "Reload while you code", "Run diagnostics"]) {
			await press(page, new RegExp("^" + name));
			await shot(page, "developer-" + name.split(" ")[0] + "-" + size.width);
			await press(page, "Back");
		}
		await press(page, /^Inspect from a computer/);
		await press(page, "With SSH instead");
		await shot(page, "developer-Steam-" + size.width);
		await press(page, "Back");
		await press(page, "Back");
		await press(page, /^Inside Steam/);
		await shot(page, "developer-inside-" + size.width);
		await press(page, /^React's own tools/);
		await shot(page, "developer-tools-" + size.width);
		/* What it does to Steam is on the same screen as the button that says yes. */
		await expect(page.getByText(/runs inside Steam with all its rights/)).toBeVisible();
		await expect(page.getByRole("button", { name: "Load Steam's page again", exact: true })).toBeVisible();
		await press(page, "Back");
		await press(page, "Back");
		await press(page, /^Try a build/);
		await shot(page, "developer-try-" + size.width);
		await press(page, "Look");
		await shot(page, "developer-try-found-" + size.width);
		/* Who made it, which commit, and the warning are on the same screen as the button that says yes. */
		await expect(page.getByText(/By a-maker-with-a-rather-long-name-of-forty, commit ccccccc/)).toBeVisible();
		await expect(page.getByText(/Nobody has read or accepted/)).toBeVisible();
		await press(page, "Try this build");
	});
	for (const lang of ["en", "de"])
		test("one plugin at a time is a switch without a number, " + lang + at, async ({ page }) => {
			await open(page, "#settings:worker", size, lang);
			const one = page.getByRole("switch", {
				name: lang === "de" ? german.words["s.workers"] : "One plugin at a time",
			});
			/* The 2 that is stored here comes from the time when this was a number up to 3. */
			await expect(one).toHaveAttribute("aria-checked", "false");
			await expect(page.locator(".fyp-body")).not.toContainText(/\d/);
			await shot(page, "memory-" + lang + "-" + size.width);
		});
	test("developer tools fit in German" + at, async ({ page }) => {
		await open(page, "#developer", size, "de");
		const say = id => german.words[id];
		await shot(page, "developer-de-" + size.width);
		/* "Next page" and "Back" have their German names here, so press() cannot turn the page: every row is asked for by name. */
		const next = page.getByRole("button", { name: "Nächste Seite", exact: true });
		const row = async id => {
			const target = page.getByRole("button", { name: new RegExp("^" + say(id)) }).first();
			while (!(await target.count())) await next.click();
			await target.click();
			await expect(page.locator(".fyp-body")).not.toContainText(german.said["Loading..."] || "Loading...");
			await fits(page);
			await shot(page, "developer-de-" + id + "-" + size.width);
		};
		/* What another file hands to this page is German too, and no line of Framey's own is cut off. */
		await expect(page.getByText(german.said["Debug port is open to other devices"], { exact: true })).toBeVisible();
		await expect(page.getByRole("button", { name: german.said["Report to Framey"], exact: true })).toBeVisible();
		const cut = await page
			.locator(".fyp-name, .fyp-sub")
			.evaluateAll(all => all.filter(e => e.scrollWidth > e.clientWidth).map(e => e.textContent));
		expect(cut).toEqual([]);
		const back = () => page.getByRole("button", { name: german.words["c.back"], exact: true }).click();
		for (const id of ["d.hot", "d.run"]) {
			await row(id);
			await back();
		}
		await row("d.look");
		await row("d.look_ssh");
		await back();
		await back();
		await row("d.inside");
		await row("d.tools");
		await expect(page.getByText(say("d.tools_warn"))).toBeVisible();
		await expect(page.getByRole("button", { name: say("d.tools_go"), exact: true })).toBeVisible();
		await back();
		await back();
		await row("d.try");
		await row("d.try_look");
		await expect(page.getByRole("button", { name: say("d.try_go"), exact: true })).toBeVisible();
	});
	test("a report can be read, edited and sent from big pages" + at, async ({ page }) => {
		await open(page, "#settings:support", size);
		const report = page.getByRole("button", { name: "Report to Framey", exact: true });
		if (!(await report.count())) await page.getByRole("button", { name: "Next page", exact: true }).click();
		await report.click();
		const dialog = page.getByRole("dialog");
		await expect(dialog.getByText("Review before sharing").first()).toBeVisible();
		const next = dialog.getByRole("button", { name: "Next", exact: true });
		/* The report stands where the Framey window stands, so Close does not jump sideways. */
		const place = await dialog.boundingBox(),
			wide = Math.min(560, size.width - 22);
		expect([place.x, place.y, place.width]).toEqual([(size.width - wide) / 2, 11, wide]);
		expect(place.height).toBeLessThanOrEqual(520);
		for (let i = 0; i < 12; i++) {
			await dialogFits(page, ".fy-report-window");
			await dialogShot(page, "report-" + i + "-" + size.width);
			if (!(await next.isEnabled())) break;
			await next.click();
		}
		await expect(dialog.getByRole("button", { name: "Open GitHub draft" })).toBeVisible();
		/* The service hides more words than the person has read: nothing opens, and the final text comes up. */
		await page.evaluate(() => {
			window.replies.report_link = {
				repository: "https://github.com/example/framey",
				title: "Framey: Example problem",
				body: "What [name removed] saw",
				url: "https://github.com/example/framey/issues/new?title=a&body=b",
				code: "",
			};
		});
		await dialog.getByRole("button", { name: "Open GitHub draft" }).click();
		await expect(dialog.getByText("Framey left out more text that may be private.").first()).toBeVisible();
		await dialogFits(page, ".fy-report-window");
		await dialogShot(page, "report-reread-" + size.width);
		await next.click();
		await dialogFits(page, ".fy-report-window");
		expect(await page.evaluate(() => window.calls.filter(c => c.method === "report_open").length)).toBe(0);
		await dialog.getByRole("button", { name: "Close report" }).click();
		await expect(dialog).toHaveCount(0);
	});
	test("a report shows every word in any language" + at, async ({ page }) => {
		test.slow();
		await open(page, "#settings:support", size);
		for (const body of [
			"読み込みに失敗しました。もう一度お試しください。".repeat(50),
			"불러오지 못했습니다. 다시 시도해 주세요. ".repeat(50),
			"Не удалось загрузить данные игры. ".repeat(30),
			"internationalisation-failure/of-some-component ".repeat(26),
			"a\tb\tc\td\te\tf\n".repeat(60),
			"😀".repeat(600),
			"𠮷".repeat(600),
		]) {
			await page.evaluate(text => {
				/* The service sends a title in one line. */
				const title = text.slice(0, 160).replace(/\s+/g, " ").trim();
				Object.assign(window.replies.report_draft, {
					body: text,
					title,
					notice: text.slice(0, 500),
				});
				window.replies.report_link = {
					repository: "https://github.com/example/framey",
					title,
					body: text + "\n\n## Optional diagnostics\n" + window.replies.report_draft.diagnostics,
					code: "too_long",
				};
			}, body);
			await (await seekReport(page)).click();
			const dialog = page.getByRole("dialog"),
				next = dialog.getByRole("button", { name: "Next", exact: true });
			await expect(dialog).toBeVisible();
			const read = async key => {
				let text = "";
				for (let i = 0; i < 80; i++) {
					await dialogFits(page, ".fy-report-window");
					text += await dialog
						.locator('[data-report-page="' + key + '"] textarea')
						.evaluateAll(all => all.map(e => (e.offsetHeight ? e.value : "")).join(""));
					if (await next.isDisabled()) break;
					await next.click();
				}
				return text;
			};
			expect(await read("details")).toBe(body);
			await dialog.getByRole("button", { name: "Open GitHub draft" }).click();
			await expect(dialog.getByText("This report is too long for a GitHub link.").first()).toBeVisible();
			expect(await read("fallback")).toContain(body);
			await dialog.getByRole("button", { name: "Close report" }).click();
		}
	});
	test("a report takes words from an input method" + at, async ({ page }) => {
		await open(page, "#settings:support", size);
		await (await seekReport(page)).click();
		const dialog = page.getByRole("dialog");
		await dialog.getByRole("button", { name: "Next", exact: true }).click();
		const box = dialog.locator('[data-report-page="details"] textarea').first();
		await box.click();
		await box.press("Control+End");
		await watch(box);
		const before = await box.inputValue();
		await compose(page);
		await page.keyboard.type("ab");
		await expect(box).toHaveValue(before + "日本ab");
		expect(await page.evaluate(() => window.lost)).toBe(0);
	});
	test("the folder picker fits" + at, async ({ page }) => {
		await open(page, "#modules", size);
		await page.evaluate(() => {
			const core = window.Framey._k("test-token");
			core.bind("demo", "demo-token", { name: "Demo" }).register({ render() {} });
			const api = core.apiOf(window.Framey.plugins.find(plugin => plugin.id === "demo"));
			api.pickFolder({ title: "Choose a folder" });
		});
		const dialog = page.getByRole("dialog");
		await expect(dialog.getByRole("option").first()).toBeVisible();
		await dialogFits(page, ".fy-pick-window");
		await dialogShot(page, "picker-" + size.width);
		await dialog.getByRole("button", { name: "Next", exact: true }).click();
		await dialogFits(page, ".fy-pick-window");
		await dialog.getByRole("button", { name: "Previous", exact: true }).click();
		await dialog.getByRole("option").first().click();
		await dialogFits(page, ".fy-pick-window");
		await dialogShot(page, "picker-name-" + size.width);
		await dialog.getByRole("button", { name: "Cancel", exact: true }).click();
		await expect(dialog).toHaveCount(0);
	});
}
