/* Framey's window with the stick and the buttons: every control of every screen is reached, and nobody gets stuck. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, close, open, rebuilt, shot } from "./home-room.mjs";

test.afterEach(close);
const GERMAN = readFileSync(resolve(import.meta.dirname, "../../words/de.json"), "utf8");
/* The window these leave inside Framey's edge: 536 x 561 and 488 x 493. */
const ROOMY = { width: 800, height: 720 },
	SMALL = { width: 534, height: 539 };
const start = async (page, size, lang) => {
	await open(page);
	await page.setViewportSize(size);
	if (lang === "de") {
		await backend.call("fixture_language", ["de", GERMAN]);
		await page.evaluate(() => window.Framey._k("test-token").call("language_set", { code: "de" }));
		await rebuilt;
		await page.evaluate(() => window.Framey.open("#home"));
	}
	await expect(page.locator(".fyh-row").first()).toBeVisible();
};
/* A text lets go at its edge, so its cursor is put there first. That it does so is held by tests/js/move.test.js. */
const toEdge = page =>
	page.evaluate(() => {
		window.toEdge = (e, key) => {
			if (!e.matches("textarea,input") || e.selectionStart === null) return;
			const at = key === "ArrowDown" || key === "ArrowRight" ? e.value.length : 0;
			e.setSelectionRange(at, at);
			e.scrollTop = at ? e.scrollHeight : 0;
		};
	});
/* What is on the screen, and where each arrow leads from each control. -1: nowhere, or the control keeps that arrow. */
const look = page =>
	page.evaluate(() => {
		const { move } = window.Framey._k("test-token"),
			all = move.controls(),
			name = e => e.getAttribute("aria-label") || e.textContent.slice(0, 60) || e.tagName;
		return {
			names: all.map(name),
			ways: all.map(e =>
				["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"].map(key => {
					window.toEdge(e, key);
					return move.keeps(e, key) ? -1 : all.indexOf(move.next(e, key));
				}),
			),
		};
	});
const KEYS = ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"];
/* The presses from one control to every other: {place: [[place before, key], ...]}. */
const paths = (ways, from) => {
	const found = new Map([[from, []]]),
		open = [from];
	while (open.length) {
		const at = open.shift();
		ways[at].forEach((to, key) => {
			if (to < 0 || found.has(to)) return;
			found.set(to, [...found.get(at), [at, KEYS[key], to]]);
			open.push(to);
		});
	}
	return found;
};
const focused = page =>
	page.evaluate(() => window.Framey._k("test-token").move.controls().indexOf(document.activeElement));
/* FRAMEY_TREMBLES=1: the same walk with a pointer that rests on the window and trembles 4 to 8 points at every step. */
const TREMBLES = !!process.env.FRAMEY_TREMBLES,
	RESTS = [300, 260];
const walk = async (page, where) => {
	await toEdge(page);
	const { names, ways } = await look(page);
	expect(names.length, where).toBeGreaterThan(0);
	for (let from = 0; from < names.length; from++) {
		const found = paths(ways, from);
		expect(
			names.filter((_, at) => !found.has(at)),
			`${where}: never reached from "${names[from]}"`,
		).toEqual([]);
	}
	/* The same with real keys: along the longest way through this screen. */
	const longest = [...paths(ways, 0).values()].sort((a, b) => b.length - a.length)[0];
	/* Whoever points goes on from there, so the pointer moves first and the walk begins after that. */
	await page.mouse.move(...(TREMBLES ? RESTS : [2, 2]));
	await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
	await page.evaluate(() => {
		document.activeElement.blur();
		window.Framey._k("test-token").move.controls()[0].focus();
	});
	let step = 0;
	for (const [at, key, to] of longest) {
		await page.evaluate(k => window.toEdge(document.activeElement, k), key);
		await page.keyboard.press(key);
		if (TREMBLES) {
			const far = 4 + (step++ % 5);
			await page.mouse.move(RESTS[0] + far, RESTS[1] - far / 2);
			await page.mouse.move(RESTS[0], RESTS[1] + (step % 2) * 4);
		}
		expect(await focused(page), `${where}: ${key} from "${names[at]}" to "${names[to]}"`).toBe(to);
	}
};
/* Every screen two presses deep. Only what leads somewhere is pressed: no switch, no blue and no red button. */
const LEADS = ".fyh-b:not(.fyh-sw,.fyh-go,.fyh-stop,.fyh-hand,[aria-label=''],[aria-disabled='true'],[hidden])";
/* Framey opens where it was left. Here every way begins at the first screen. */
const forget = page => page.evaluate(() => localStorage.clear());
const visit = async (page, path) => {
	await forget(page);
	await page.evaluate(() => window.Framey.open("#home"));
	await expect(page.locator(".fyh-row").first()).toBeVisible();
	for (const at of path) {
		await page.locator(LEADS).nth(at).click({ timeout: 1500 });
		await expect(page.locator(".fyh [data-busy],.fyh[aria-busy]")).toHaveCount(0);
		await rebuilt;
		await page.waitForTimeout(60);
	}
};
for (const [size, lang, name] of [
	[ROOMY, "en", "the usual size, English"],
	[SMALL, "de", "the small size, German"],
])
	test(`every control is reached with the arrow keys, on every screen up to two presses deep: ${name}`, async ({
		context,
	}) => {
		test.setTimeout(600_000);
		let page = null;
		const fresh = async () => {
			if (page) {
				await forget(page);
				await close();
				await page.close();
			}
			page = await context.newPage();
			await start(page, size, lang);
		};
		await fresh();
		const seen = new Map(),
			missed = [],
			open = [[]],
			until = Date.now() + 400_000;
		while (open.length && seen.size < 45 && Date.now() < until) {
			const path = open.shift();
			/* An earlier press may have changed what the made-up service has, so a way that is gone is tried once more. */
			try {
				await visit(page, path);
			} catch {
				await fresh();
				try {
					await visit(page, path);
				} catch {
					missed.push(path.join("-"));
					continue;
				}
			}
			if (!(await page.evaluate(() => window.Framey.panelOpen))) continue; // That was Close.
			await toEdge(page);
			const { names } = await look(page),
				screen = names.join("|");
			if (seen.has(screen)) continue;
			seen.set(screen, path);
			await walk(page, `way ${path.join("-") || "none"}, ${names.slice(0, 6).join(" / ")}`);
			if (path.length < 2) for (let n = await page.locator(LEADS).count(); n--;) open.push([...path, n]);
		}
		console.log(
			`${name}: ${seen.size} screens walked, ${open.length} left, ways that were gone: ${missed.join(" ") || "none"}`,
		);
		expect(seen.size).toBeGreaterThan(20);
	});

test("a long list turns its page at the edge, and the ring lands in the new rows", async ({ page }) => {
	await start(page, SMALL, "en");
	const rows = page.locator(".fyh-rows .fyh-row");
	const first = await rows.first().innerText();
	await rows.nth(1).locator(".fyh-open").focus();
	for (let n = 0; n < 3 && (await rows.first().innerText()) === first; n++) await page.keyboard.press("ArrowRight");
	expect(await rows.first().innerText()).not.toBe(first);
	await expect(page.locator(".fyh-rows :focus")).toHaveCount(1);
	for (let n = 0; n < 3 && (await rows.first().innerText()) !== first; n++) await page.keyboard.press("ArrowLeft");
	expect(await rows.first().innerText()).toBe(first);
	await expect(page.locator(".fyh-rows :focus")).toHaveCount(1);
	/* A held key stops at the edge instead of running through the pages. */
	await page.locator(".fyh-sw").first().focus();
	await page.evaluate(() =>
		document.activeElement.dispatchEvent(
			new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true, cancelable: true, repeat: true }),
		),
	);
	expect(await rows.first().innerText()).toBe(first);
	await page.keyboard.press("PageDown");
	expect(await rows.first().innerText()).not.toBe(first);
});

test("after a page was drawn anew the ring is where it was, never on a red button by itself", async ({ page }) => {
	await start(page, ROOMY, "en");
	await page.keyboard.press("ArrowDown");
	/* What brings the ring back is fetched at the first arrow key. */
	await expect.poll(() => page.evaluate(() => !!window.Framey._k("test-token").stick)).toBe(true);
	const result = await page.evaluate(async () => {
		const box = document.querySelector(".fy-panel [role=tabpanel]>*"),
			make = (name, red) => {
				const b = document.createElement("button");
				b.textContent = name;
				b.style.cssText = "display:block;height:64px";
				if (red) b.className = "fyh-stop";
				return b;
			};
		box.replaceChildren(make("Keep"), make("Go on"), make("Remove", true));
		box.children[1].focus();
		box.replaceChildren(make("Remove", true), make("Keep"), make("Go on"));
		await new Promise(done => setTimeout(done, 50));
		const same = document.activeElement.textContent;
		box.replaceChildren(make("Remove", true), make("Another"));
		await new Promise(done => setTimeout(done, 50));
		return [same, document.activeElement.textContent];
	});
	expect(result).toEqual(["Go on", "Another"]);
});

test("one press back leads one step back, also when the page has lost the focus", async ({ page }) => {
	await start(page, ROOMY, "en");
	await page.getByRole("button", { name: "Settings", exact: true }).click();
	await page.getByRole("button", { name: /^Help/ }).click();
	await expect(page.getByText("Framey writes the report for you.")).toBeVisible();
	await page.evaluate(() => document.activeElement.blur());
	await page.keyboard.press("Escape");
	await expect(page.getByRole("button", { name: /^Help/ })).toBeVisible();
	expect(await page.evaluate(() => window.Framey.panelOpen)).toBe(true);
});

for (const [size, lang, name] of [
	[ROOMY, "en", "roomy"],
	[SMALL, "en", "small"],
	[SMALL, "de", "small-de"],
])
	test(`the hints are there only for the stick, and cover nothing: ${name}`, async ({ page }) => {
		await start(page, size, lang);
		const line = page.locator(".fy-hints");
		await expect(line).toHaveCount(0);
		const before = await page.locator(".fy-panel").boundingBox();
		await page.keyboard.press("ArrowDown");
		await expect(line).toBeVisible();
		await shot(page, "hints-" + name, page);
		expect(await page.locator(".fy-panel").boundingBox()).toEqual(before);
		const wrong = await page.evaluate(() => {
			const line = document.querySelector(".fy-hints"),
				h = line.getBoundingClientRect(),
				covers = [...document.querySelectorAll(".fy-panel *")].filter(e => {
					if (!e.checkVisibility() || (e.childElementCount && !e.matches("[tabindex]"))) return false;
					const r = e.getBoundingClientRect();
					return r.width && r.bottom > h.top + 1 && r.top < h.bottom - 1 && r.right > h.left && r.left < h.right;
				});
			return {
				covers: covers.map(e => e.textContent.slice(0, 40)),
				cut: line.scrollWidth > line.clientWidth + 1,
				outside: h.left < 0 || h.right > innerWidth || h.bottom > innerHeight,
				press: getComputedStyle(line).pointerEvents,
			};
		});
		expect(wrong).toEqual({ covers: [], cut: false, outside: false, press: "none" });
		/* A shaking hand keeps it; pointing at something takes it away. */
		await page.mouse.move(300, 300);
		await page.keyboard.press("ArrowDown");
		await page.mouse.move(304, 303);
		await expect(line).toBeVisible();
		await page.mouse.move(200, 200);
		await expect(line).toHaveCount(0);
	});

test("a plugin's own page is used the same way, also one drawn in a frame, and back leads out of it", async ({
	page,
}) => {
	await start(page, ROOMY, "en");
	await page.evaluate(() => {
		window.Framey._k("test-token")
			.bind("framed", "framed-token", { name: "Framed" })
			.register({
				render(box) {
					const above = document.createElement("button"),
						frame = document.createElement("iframe");
					above.textContent = "Above";
					above.style.cssText = "display:block;height:64px;width:200px";
					frame.style.cssText = "display:block;width:100%;height:220px;border:0";
					box.append(above, frame);
					const doc = frame.contentDocument;
					doc.open();
					doc.write(
						"<!doctype html><button style='display:block;height:64px'>First</button><div style='height:500px'>A long text</div>" +
							"<button style='display:block;height:64px'>Last</button><select style='height:64px'><option>one<option>two</select>",
					);
					doc.close();
				},
			});
		window.Framey.open("framed");
	});
	await expect(page.getByRole("button", { name: "Above" })).toBeVisible();
	const now = () =>
		page.evaluate(() => {
			const e = window.Framey._k("test-token").move.active();
			return e.getAttribute("aria-label") || (e.localName === "select" ? "choice " + e.value : e.textContent);
		});
	await page.getByRole("button", { name: "Above" }).focus();
	await page.keyboard.press("ArrowDown");
	expect(await now()).toBe("First");
	let presses = 0;
	while ((await now()) !== "Last" && presses++ < 8) await page.keyboard.press("ArrowDown");
	expect(presses, "the long text is read on the way, not jumped over").toBeGreaterThan(1);
	expect(await now()).toBe("Last");
	await page.keyboard.press("ArrowDown");
	expect(await now()).toBe("choice one");
	await page.keyboard.press("ArrowDown");
	expect(await now(), "up and down change it, as in Framey 1.0").toBe("choice two");
	await page.keyboard.press("Shift+Tab");
	expect(await now()).toBe("Last");
	for (presses = 0; (await now()) !== "Above" && presses < 12; presses++) await page.keyboard.press("ArrowUp");
	expect(await now()).toBe("Above");
	await page.keyboard.press("ArrowDown");
	await page.keyboard.press("Escape");
	await expect(page.locator(".fyh-row").first()).toBeVisible();
});

for (const lang of ["en", "de"])
	test("the hints on the page for a report say that it leads back: " + lang, async ({ page }) => {
		await start(page, ROOMY, lang);
		const words = {
			en: ["Settings", "Help", "Report a problem", "Back"],
			de: ["Optionen", "Hilfe", "Problem melden", "Zurück"],
		};
		const [settings, help, report, back] = words[lang];
		await page.getByRole("button", { name: settings, exact: true }).click();
		await page.getByRole("button", { name: new RegExp("^" + help) }).click();
		await page.getByRole("button", { name: report, exact: true }).click();
		await expect(page.locator("textarea").first()).toBeVisible();
		await page.keyboard.press("ArrowDown");
		await expect(page.locator(".fy-hints")).toContainText(back);
	});
