/* Framey's first screens: plugins, Store and Settings, in the real window with the real service. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { backend, build, calls, close, fits, instead, open, press, shot } from "./home-room.mjs";

test.afterEach(close);
/* Advanced has two pages, the others one. While a page loads, neither its buttons nor the ones for turning are there. */
const turnTo = async (page, name) => {
	const wanted = page.getByRole("button", { name });
	await expect(wanted.or(page.getByRole("button", { name: /^(Next|Previous) page$/ })).first()).toBeVisible();
	if (!(await wanted.count())) await press(page, "Next page");
};

test("plugins can be opened, turned off, repaired and removed", async ({ page }) => {
	await open(page);
	await fits(page);
	await shot(page, "plugins");
	await press(page, "Night Clock", "switch");
	await expect(page.getByText("Turned off")).toBeVisible();
	expect((await backend.call("list")).find(x => x.id === "clock").enabled).toBe(false);
	await press(page, "Night Clock", "switch");
	await expect(page.getByText("Turned on")).toBeVisible();

	await page.getByRole("button", { name: /^Night Clock/ }).click();
	await expect(page.getByText("The clock's own page")).toBeVisible();
	await shot(page, "plugin-page");
	await page.getByRole("button", { name: "More for Night Clock" }).click();
	await expect(page.getByRole("button", { name: /^Remove/ })).toBeVisible();
	await press(page, "Back");
	await expect(page.getByText("Running on this headset")).toBeVisible();
	await fits(page);
	await shot(page, "manage");
	await press(page, "Back");

	await press(page, /^Deck Only/);
	await expect(page.getByText("Won't work on this headset")).toBeVisible();
	await expect(page.getByText("No problems reported")).toHaveCount(0);
	await shot(page, "wont-work");
	await press(page, "Back");
	await press(page, "Next page");
	await press(page, "Previous page");

	await press(page, /^Pocket Timer/);
	await expect(page.getByText("Try again, or send a report.")).toBeVisible();
	await shot(page, "broken");
	await press(page, "Try again");
	await expect(page.getByText("Restarted")).toBeVisible();
	await press(page, "More for Pocket Timer");
	await shot(page, "options");
	await press(page, /^Remove/);
	await shot(page, "remove");
	await press(page, "Keep it");
	await press(page, /^Remove/);
	await press(page, "Delete its settings too", "switch");
	await expect(page.getByText("They cannot be brought back")).toBeVisible();
	await press(page, "Remove");
	await expect(page.getByText("Pocket Timer was removed")).toBeVisible();
	expect((await backend.call("list")).some(x => x.id === "timer")).toBe(false);
	await press(page, "Check for updates");
	await expect(page.getByText("All up to date")).toBeVisible();
});

const NOTES = Object.values(JSON.parse(readFileSync("decky_runtime/compat/reviewed.json", "utf8")).packages);
for (const height of [720, 600])
	test(`what a person must know about a reviewed plugin is read whole, ${height} high`, async ({ page }) => {
		await open(page);
		await page.setViewportSize({ width: 800, height });
		const { note } = NOTES.toSorted((a, b) => b.note.length - a.note.length)[0];
		const [row] = (await backend.call("list")).filter(x => x.id === "map");
		for (const state of [
			{},
			{ enabled: false },
			{ has_page: false },
			{ fail: { msg: "TypeError: made-up problem" } },
		]) {
			instead.list = async () => [{ ...row, decky_compat: { note }, ...state }];
			await press(page, "Settings");
			await press(page, "Plugins");
			await press(page, /^Wrist Map/);
			const words = page.getByText(note, { exact: true });
			await shot(page, "noted-" + height + "-" + Object.keys(state).join());
			await expect(words).toBeVisible();
			expect(await words.evaluate(e => e.scrollHeight <= e.clientHeight + 1), "no line of it is cut").toBe(true);
			await fits(page);
			await press(page, "Back");
		}
	});

test("a plugin copied in by hand can be started and opened", async ({ page }) => {
	await open(page);
	await expect(page.getByRole("button", { name: "Wrist Map, Needs starting" })).toHaveCount(0);
	await press(page, "Next page");
	await shot(page, "needs-starting");
	await press(page, "Wrist Map, Needs starting");
	await shot(page, "start");
	await press(page, "Start");
	await expect(page.getByText("Running on this headset")).toBeVisible();
	await press(page, "Back");
	await expect(page.getByText("Needs starting")).toHaveCount(0);
	await page.getByRole("button", { name: /^Wrist Map/ }).click();
	await expect(page.getByText("Its own page")).toBeVisible();
});

test("shared controls look like Framey, and a plugin's own styling is left alone", async ({ page }) => {
	await open(page);
	await page.evaluate(() => {
		window.saved = [];
		const api = window.Framey._k("test-token")
			.bind("notes", "notes-token", { name: "Battery Notes" })
			.register({
				render(box) {
					const { ui } = api;
					const own = window.Framey.button(
						"My own colours",
						"background:#0a5c36;border-radius:4px;padding:12px",
						() => {},
					);
					const stack = document.createElement("div");
					stack.style.cssText = "display:flex;flex-direction:column;gap:12px";
					stack.append(
						ui.toggle({ label: "Warn me when it is low", value: true }),
						ui.slider({
							label: "Warn at",
							min: 5,
							max: 50,
							step: 5,
							value: 20,
							format: v => v + "%",
							onchange: v => window.saved.push(v),
						}),
						ui.list({
							items: [
								{ id: "a", label: "Sound", sub: "A short chime" },
								{ id: "b", label: "Silent" },
							],
							selected: "a",
						}),
						ui.group(
							ui.button({ label: "Save", primary: true }),
							ui.button({ label: "Test it" }),
							ui.button({ label: "Not now", disabled: true }),
						),
						own,
					);
					const sheet = document.createElement("style");
					sheet.textContent = ".lamp{background:#fff;color:#000;border-radius:8px}";
					const styled = ui.button({ label: "Styled by a sheet" });
					styled.classList.add("lamp");
					stack.append(sheet, styled);
					box.append(stack);
				},
			});
	});
	await page.getByRole("button", { name: /^Battery Notes/ }).click();
	const slider = page.getByRole("slider", { name: "Warn at" });
	await expect(slider).toBeVisible();
	await page.mouse.move(2, 2);
	await shot(page, "shared-controls");
	await slider.locator(".fy-st").nth(1).click();
	await expect(slider).toHaveAttribute("aria-valuetext", "25%");
	expect(await page.evaluate(() => window.saved)).toEqual([25]);
	await shot(page, "shared-controls-pointed");
	const own = page.getByRole("button", { name: "My own colours" });
	await expect(own).toHaveCSS("background-color", "rgb(10, 92, 54)");
	await expect(own).toHaveCSS("border-radius", "4px");
	const styled = page.getByRole("button", { name: "Styled by a sheet" });
	await styled.hover();
	await expect(styled).toHaveCSS("background-color", "rgb(255, 255, 255)");
	await expect(styled).toHaveCSS("background-image", "none");
	expect(await styled.evaluate(e => getComputedStyle(e, "::after").backgroundImage)).toContain("linear-gradient");
	await shot(page, "own-colours-pointed");
	const wrong = await page.evaluate(() => {
		const content = document.querySelector('.fy-panel [role="tabpanel"]'),
			found = [];
		if (content.scrollWidth > content.clientWidth + 1 || content.scrollHeight > content.clientHeight + 1)
			found.push("scrolls");
		content.querySelectorAll(".fy-c").forEach(e => {
			const r = e.getBoundingClientRect();
			if (Math.min(r.width, r.height) < 63.5) found.push("small: " + e.getAttribute("aria-label"));
		});
		return found;
	});
	expect(wrong).toEqual([]);
});

const where = async (page, name) => {
	const box = await page
		.locator(".fy-panel")
		.getByRole("button", { name, exact: true })
		.locator("visible=true")
		.boundingBox();
	return [box.x + box.width / 2, box.y + box.height / 2].map(Math.round);
};
const size = page =>
	page.evaluate(() => {
		const r = document.querySelector(".fy-panel").getBoundingClientRect();
		return [r.width, r.height];
	});
const draws = (page, id, html, css = "") =>
	page.evaluate(
		([id, html, css]) =>
			window.Framey._k("test-token")
				.bind(id, id + "-token", { name: "Drawn " + id })
				.register({
					render(box) {
						/* Drawn after a moment, as a plugin does that asks its backend first. */
						setTimeout(() => {
							box.innerHTML = html;
							box.style.cssText = css;
						}, 30);
					},
				}),
		[id, html, css],
	);

test("Back and Close never move, and only a plugin that does not fit gets a wider window", async ({ page }) => {
	await open(page);
	await press(page, "Settings");
	await press(page, /^Advanced/);
	const back = await where(page, "Back"),
		close = await where(page, "Close");
	for (const name of [/^Plugin tools/, /^Memory/, /^Upkeep checks/, /^More settings/]) {
		await turnTo(page, name);
		await page.getByRole("button", { name }).click();
		await expect(page.locator(".fyh")).toHaveCount(0);
		expect([await where(page, "Back"), await where(page, "Close")]).toEqual([back, close]);
		expect((await size(page))[0]).toBe(560);
		await shot(page, "older-" + String(name).replace(/\W/g, "").toLowerCase());
		await page.locator(".fy-panel-header").getByRole("button", { name: "Back" }).click();
	}
	await draws(page, "small", "<p>Small</p>");
	await draws(page, "tall", '<div style="height:560px">Tall</div>');
	await draws(page, "broad", '<div style="width:700px;height:80px">Broad</div>');
	await draws(page, "huge", '<div style="height:1500px">Huge</div>');
	await draws(
		page,
		"filled",
		'<div style="height:100%"><div style="height:560px">Fills the window</div></div>',
		"height:100%",
	);
	const words = "Save goal,Check in,Reset count,Refresh".split(",").map(x => '<div class="fy-c fy-b">' + x + "</div>");
	await draws(page, "words", '<div class="fy-g">' + words.join("") + "</div>");
	for (const [id, width, height] of [
		["small", 560, 520],
		/* 560 for the page, and 112 around it: 24 for the edge, 72 for the header, 4 between them and 12 inside. */
		["tall", 560, 672],
		["broad", 778, 520],
		/* Wider would not help this one, so it stays where Back and Close always are. */
		["huge", 560, 698],
		/* What sticks out of a part with a height of its own does not count the 8 under the page. */
		["filled", 560, 664],
		["words", 560, 520],
		["small", 560, 520],
	]) {
		await page.evaluate(route => window.Framey.open(route), id);
		await expect.poll(async () => [id, ...(await size(page))]).toEqual([id, width, height]);
		if (width === 560) expect([await where(page, "Back"), await where(page, "Close")]).toEqual([back, close]);
	}
	await page.evaluate(() => window.Framey.open("words"));
	const lines = page.locator(".fy-g .fy-b");
	await expect(lines).toHaveCount(4);
	for (const box of await lines.all()) expect((await box.boundingBox()).height).toBe(64);
	/* The second time it is wide at once, instead of jumping. */
	await page.evaluate(() => window.Framey.open("broad"));
	expect(await size(page)).toEqual([778, 520]);
});

const findStarter = async page => {
	await press(page, "Search");
	await page.getByLabel("Search the Store").fill("starter");
	await press(page, /^Starter/);
};

/* Here the install goes on until the test ends it, so this does not wait for its answer as press does. */
const startInstall = async page => {
	await page.waitForTimeout(600);
	await page.getByRole("button", { name: "Install", exact: true }).click();
};

test("the Store says what fits this headset", async ({ page }) => {
	await open(page);
	await press(page, "Store");
	await shot(page, "store");
	await press(page, "Search");
	await page.getByLabel("Search the Store").fill("zzz");
	await expect(page.getByText("Nothing matches. Try a shorter word.")).toBeVisible();
	await fits(page);
	await page.getByRole("button", { name: "More filters" }).click();
	await expect(page.locator(".fyh")).toHaveCount(0);
	await shot(page, "older-store");
	/* The full Store has its own bar, and there is only one way back on the screen. */
	await expect(page.getByRole("button", { name: "Back", exact: true }).filter({ visible: true })).toHaveCount(1);
	await page.locator("[data-catalog-window]").getByRole("button", { name: "Back" }).click();
	await press(page, "Search");
	for (const [word, name, verdict] of [
		["desk", /^Desk Only/, "Won't work on this headset"],
		["future", /^Future Lamp/, "Needs a newer Framey"],
		["rain", /^Rain Window/, "Not checked on Frame"],
		["starter", /^Starter/, "Should work on this headset"],
	]) {
		await page.getByLabel("Search the Store").fill(word);
		await press(page, name);
		await expect(page.getByText(verdict)).toBeVisible();
		await shot(page, "store-" + word);
		const install = page.getByRole("button", { name: "Install", exact: true });
		if (verdict.startsWith("Won't")) await expect(install).toHaveCount(0);
		if (verdict.startsWith("Should")) await expect(install).toBeVisible();
		await press(page, "Back");
		await expect(page.getByLabel("Search the Store")).toHaveValue(word);
	}
});

test("the Store installs a plugin with one press, below what that press means", async ({ page }) => {
	await open(page);
	await press(page, "Store");
	await findStarter(page);
	await expect(page.getByText("It can do anything you can do on this headset.")).toBeVisible();
	await fits(page);
	await shot(page, "store-install");
	await press(page, "Install");
	await expect(page.getByText("Starter is ready")).toBeVisible();
	expect((await backend.call("list")).some(x => x.id === "starter")).toBe(true);
});

test("a hidden plugin that is installed again says so, and one press shows it", async ({ page }) => {
	await open(page);
	const install = async said => {
		await press(page, "Store");
		await findStarter(page);
		await press(page, "Install");
		await expect(page.getByText(said)).toBeVisible();
	};
	const hidden = async () => (await backend.call("state_get")).hidden;
	await install("Starter is ready");
	await backend.call("mod_hide", { id: "starter", hidden: true });
	await backend.call("uninstall", { id: "starter", purge: false });
	await install("Ready to use");
	expect(await hidden()).toEqual(["starter"]);
	await expect(page.getByText("It is hidden from the launcher, as you chose.")).toBeVisible();
	await shot(page, "still-hidden");
	await press(page, "Show it");
	await expect(page.getByText("It is no longer hidden")).toBeVisible();
	await expect(page.getByRole("button", { name: "Show it" })).toHaveCount(0);
	await shot(page, "shown-again");
	expect(await hidden()).toEqual([]);
});

test("an install says how far it is, and offers Cancel only while that can work", async ({ page }) => {
	await open(page);
	const job = more => ({
		job: 1,
		id: "starter",
		action: "install",
		stage: "download",
		index: 2,
		total: 5,
		label: "Downloading",
		state: "running",
		measured: { done: 400000, total: 1000000 },
		error: null,
		can_cancel: true,
		...more,
	});
	let finish;
	instead.catalog_install = () => new Promise(done => (finish = done));
	instead.catalog_job = async () => ({ job: job() });
	instead.catalog_cancel = async () => ({ ok: true, job: 1 });
	const start = async () => {
		await findStarter(page);
		await startInstall(page);
		await expect(page.getByText("Downloading, 40%")).toBeVisible();
		await fits(page);
	};
	await press(page, "Store");
	await start();
	await shot(page, "installing");
	await page.evaluate(
		x => window.Framey._k("test-token").event("_core", "catalog_progress", x),
		job({ stage: "install", index: 4, label: "Putting it in place", measured: null, can_cancel: false }),
	);
	await expect(page.getByText(/Too late to cancel/)).toBeVisible();
	await expect(page.getByRole("button", { name: "Cancel" })).toHaveCount(0);
	await fits(page);
	await shot(page, "installing-too-late");
	finish({ error: "The download was damaged", code: "bad_archive" });
	await expect(page.getByText(/The download was damaged/)).toBeVisible();
	await fits(page);
	await shot(page, "install-failed");
	while (!(await page.getByRole("button", { name: "Search", exact: true }).count())) await press(page, "Back");
	await start();
	await page.getByRole("button", { name: "Cancel" }).click();
	await expect(page.getByText("Cancelling…")).toBeVisible();
	finish({ error: "Installation cancelled. Nothing was changed.", code: "cancelled" });
	await expect(page.getByText("Cancelled. Nothing was changed.")).toBeVisible();
	await fits(page);
	await shot(page, "install-cancelled");
	expect(calls.filter(x => x === "catalog_job").length).toBe(2);
});

test("with the keys alone: Cancel keeps the focus, Escape goes back, and a failure is told after Close", async ({
	page,
}) => {
	await open(page);
	const job = more => ({
		job: 1,
		id: "starter",
		action: "install",
		stage: "download",
		index: 2,
		total: 5,
		label: "Downloading",
		state: "running",
		measured: { done: 400000, total: 1000000 },
		error: null,
		can_cancel: true,
		...more,
	});
	const progress = more =>
		page.evaluate(x => window.Framey._k("test-token").event("_core", "catalog_progress", x), job(more));
	let finish;
	instead.catalog_install = () => new Promise(done => (finish = done));
	instead.catalog_job = async () => ({ job: job() });
	await press(page, "Store");
	await findStarter(page);
	await startInstall(page);
	const cancel = page.getByRole("button", { name: "Cancel" });
	await cancel.focus();
	await progress({ measured: { done: 700000, total: 1000000 } });
	await expect(page.getByText("Downloading, 70%")).toBeVisible();
	await expect(cancel).toBeFocused();
	await progress({ stage: "install", index: 4, label: "Putting it in place", measured: null, can_cancel: false });
	await expect(cancel).toHaveCount(0);
	await expect(page.getByRole("button", { name: "Back" })).toBeFocused();
	const panel = page.locator(".fy-panel");
	await page.getByRole("button", { name: "Close" }).click();
	await expect(panel).toBeHidden();
	finish({ error: "The made-up disk is full" });
	await page.waitForTimeout(300);
	await expect(page.getByText(/was not installed/)).toHaveCount(0);
	await page.evaluate(() => window.Framey.open("#home"));
	await expect(page.getByText(/was not installed/)).toBeVisible();
	await expect(page.getByText(/The made-up disk is full/)).toBeVisible();
	await shot(page, "told-after-close", page);
	await expect(page.getByRole("button", { name: /^Night Clock/ })).toBeVisible();
	await press(page, "Settings");
	await press(page, /^Advanced/);
	for (const name of [/^Plugin tools/, /^Upkeep checks/]) {
		await turnTo(page, name);
		await page.getByRole("button", { name }).press("Enter");
		await expect(page.locator(".fyh")).toHaveCount(0);
		await page.keyboard.press("Escape");
		/* Back where it was opened from. */
		await expect(page.getByRole("button", { name })).toBeVisible();
		await expect(panel).toBeVisible();
		expect(await page.evaluate(() => document.querySelector(".fyh").contains(document.activeElement))).toBe(true);
	}
});

test("a check without a network says all of it", async ({ page }) => {
	await open(page);
	instead.loader_check = async () => ({ loader: { state: "error", msg: "network error: made-up" } });
	await press(page, "Settings");
	await press(page, "Check for updates");
	/* It fits beside the button, which now says "Check again", so it needs no screen of its own. */
	const said = page.locator(".fyh-said");
	await expect(said).toHaveText("Framey has no internet. Check your connection.");
	expect(await said.evaluate(e => e.scrollHeight - e.clientHeight)).toBeLessThanOrEqual(1);
	expect(await said.evaluate(e => e.scrollWidth - e.clientWidth)).toBeLessThanOrEqual(1);
	await expect(page.getByRole("button", { name: "Check again" })).toBeVisible();
	await fits(page);
	await shot(page, "check-no-network");
});

test("the button that updates Framey and its words fit, also with a long version name", async ({ page }) => {
	await open(page);
	const candidate = { tag: "v10.12.3-experimental.14", commit: "abc" };
	instead.loader = async () => ({ commit: "1234567", kept: true });
	instead.loader_check = async () => ({ loader: { state: "update", latest: candidate.tag.slice(1), candidate } });
	await press(page, "Settings");
	await press(page, "Check for updates");
	await expect(page.getByText(/Framey 10\.12\.3-experimental\.14 is ready/)).toBeVisible();
	await fits(page);
	await shot(page, "update-long-name");
	await press(page, /^Updates/);
	await expect(page.getByText(/Framey 10\.12\.3-experimental\.14 is ready/)).toBeVisible();
	await fits(page);
});

/* Two presses on one spot, as a shaky hand makes them. */
const twice = async (page, name, part) => {
	const box = await page.getByRole("button", { name }).first().boundingBox(),
		spot = [box.x + box.width * part, box.y + box.height / 2];
	await page.mouse.click(...spot);
	await page.waitForTimeout(150);
	await page.mouse.click(...spot, { clickCount: 2 });
	await page.waitForTimeout(150);
};
for (const [name, method] of [
	[/^Remove/, "uninstall"],
	[/^Go back a version/, "rollback"],
	[/^Use (the older one|older)$/, "loader_update"], // The short word is there when the line beside it needs the room.
])
	test("a double press does not answer the question it opens: " + method, async ({ page }) => {
		await open(page);
		const sent = [];
		for (const x of ["uninstall", "rollback"])
			instead[x] = async arg => {
				sent.push([x, arg]);
				return { error: "Made-up fault" };
			};
		instead.list = async arg => (await backend.call("list", arg)).map(x => ({ ...x, held: x.id === "clock" }));
		const candidate = { tag: "v0.9.0", commit: "abc" };
		instead.loader_check = async () => ({ loader: { state: "update", latest: "0.9.0", downgrade: true, candidate } });
		instead.loader_update = async arg => {
			if (arg.confirm) sent.push(["loader_update", arg]);
			return { confirm: "Version 0.9.0 is older than yours." };
		};
		for (const part of [0.1, 0.3, 0.5, 0.7, 0.9]) {
			await page.evaluate(() => window.localStorage.clear());
			await build(page);
			await page.evaluate(() => window.Framey.open("#home"));
			if (method === "loader_update") {
				await press(page, "Settings");
				await press(page, "Check for updates");
			} else {
				await page.getByRole("button", { name: /^Night Clock/ }).click();
				await page.getByRole("button", { name: "More for Night Clock" }).click();
			}
			await twice(page, name, part);
		}
		expect(sent).toEqual([]);
	});

/* The words are all there, and none of them is hidden behind "…". */
const whole = async (page, words) => {
	const text = page.locator(".fyh-why");
	await expect(text).toHaveText(words);
	expect(await text.evaluate(e => e.scrollHeight - e.clientHeight)).toBeLessThanOrEqual(1);
	await fits(page);
};

test("news that takes many words can be read to its end", async ({ page }) => {
	await open(page);
	const end = " The old version is back. Any other files it changed were not put back.",
		reason =
			"The made-up helper could not start because of a fault with many words. ".repeat(4).slice(0, 300 - end.length) +
			end;
	instead.catalog_install = async () => ({ error: reason, code: "restore_failed" });
	await press(page, "Store");
	await findStarter(page);
	await press(page, "Install");
	await whole(page, reason);
	await shot(page, "install-failed-long");
	await expect(page.getByRole("button", { name: "Read all" })).toHaveCount(0); // It is all there already.
	const longer = "A fault that takes more words than one screen holds. ".repeat(11).slice(0, 600 - end.length) + end;
	instead.catalog_install = async () => ({ error: longer, code: "restore_failed" });
	await press(page, "Back");
	await press(page, "Install");
	await press(page, "Read all");
	await press(page, "Next page");
	await expect(page.locator(".fyh")).toContainText("were not put back.");
	const gone = "This plugin was removed while its update was on the way, so the update was not installed.";
	instead.catalog_install = async () => ({ error: gone, code: "removed" });
	await press(page, "Back");
	await press(page, "Back");
	await press(page, "Install");
	await whole(page, gone);
	await expect(page.getByRole("button", { name: "Install", exact: true })).toBeVisible();
	await shot(page, "install-removed");
	instead.panel_status = async () => ({
		mode: "embedded",
		inside_steam: true,
		problems: [
			{ check: "shared_page", state: "missing", message: "Framey cannot find the part of Steam that opens windows." },
			{ check: "links", state: "missing", message: "SteamOS cannot open web links for Framey." },
		],
	});
	await page.evaluate(() => window.Framey._k("test-token").openHome({ tab: "settings" }));
	await expect(page.getByText("Something in Steam has changed")).toBeVisible();
	await fits(page);
	await shot(page, "settings-steam-changed");
	await press(page, /^Help/);
	await whole(page, /inside Steam.*opens windows\. And 1 more\./);
	await shot(page, "help-steam-changed");
	const left = "clock was removed, but its settings could not be: ";
	instead.uninstall = async () => ({ ok: true, warning: left + "[Errno 28] No space left on device" });
	await press(page, "Back");
	await press(page, "Plugins");
	await page.getByRole("button", { name: /^Night Clock/ }).click();
	await page.getByRole("button", { name: "More for Night Clock" }).click();
	await press(page, /^Remove/);
	await press(page, "Remove");
	await whole(page, left + "the disk is full");
	await shot(page, "removed-left-behind");
});

test("an offline Store offers a refresh and never installs from the saved list", async ({ page }) => {
	await open(page);
	await backend.call("fixture_offline");
	await press(page, "Store");
	await expect(page.getByText("Saved list")).toBeVisible();
	await turnTo(page, /^Starter/);
	await press(page, /^Starter/);
	await expect(page.getByText(/^This list came with Framey/)).toBeVisible();
	await shot(page, "store-offline");
	await expect(page.getByRole("button", { name: "Install", exact: true })).toHaveCount(0);
	await press(page, "Refresh first");
	/* The refresh is over when the list is back, and not before. */
	await expect(page.getByText("No connection. You can look, but not install.")).toBeVisible();
	await shot(page, "refresh-offline");
	expect(calls).not.toContain("catalog_install");
});

test("without a connection the line under the list is whole on every page, and the first offers Refresh again", async ({
	page,
}) => {
	await open(page);
	const list = await backend.call("catalog_list", { source: "stable" });
	const more = [...list.rows, ...list.rows.map(x => ({ ...x, id: x.id + "-2", name: x.name + " Two" }))];
	const line = "No connection. You can look, but not install.";
	const old = Object.assign({ reason: "old" }, { message: (await backend.call("fixture_holds")).old });
	for (const [name, rows] of [
		["one-page", list.rows.slice(0, 3)],
		["pages", more],
	])
		for (const hold of [null, old]) {
			instead.catalog_list = async () => ({ ...list, rows, stale: true, hold, no_connection: true });
			await press(page, "Store");
			for (const button of ["Search", "File or link"])
				await expect(page.getByRole("button", { name: button })).toBeVisible();
			await shot(page, "saved-" + name + (hold ? "-old" : ""));
			await press(page, "Refresh");
			await expect(page.getByText(line)).toBeVisible();
			await expect(page.getByRole("button", { name: "Refresh" })).toBeVisible();
			await shot(page, "offline-" + name + (hold ? "-old" : ""));
			if (name === "pages") {
				await press(page, "Next page");
				await expect(page.getByText("Saved list")).toBeVisible();
				await expect(page.getByRole("button", { name: "Previous page" })).toBeVisible();
				await expect(page.getByRole("button", { name: "Next page" })).toBeVisible();
				await shot(page, "saved-page-2" + (hold ? "-old" : ""));
				await press(page, "Refresh");
				await expect(page.getByText(line)).toBeVisible();
				await shot(page, "offline-page-2" + (hold ? "-old" : ""));
				/* Decky's list has the last row of the first page (design/easy-decky.md): one more page in the middle. */
				await press(page, "Next page");
				await expect(page.getByText("Saved list")).toBeVisible();
				await expect(page.getByRole("button", { name: "Refresh" })).toBeVisible();
				await press(page, "Next page");
				await expect(page.getByRole("button", { name: "Next page" })).toHaveCount(0);
				await expect(page.getByRole("button", { name: "Refresh" })).toBeVisible();
				await shot(page, "saved-last-page" + (hold ? "-old" : ""));
			}
			await press(page, "Plugins");
		}
});

test("each reason why a list cannot be installed from is whole, also beside a long name and maker", async ({
	page,
}) => {
	await open(page);
	const holds = Object.entries(await backend.call("fixture_holds"));
	expect(holds.length).toBeGreaterThan(3);
	const list = await backend.call("catalog_list", { source: "stable" });
	const long = list.rows.find(x => x.id === "starter");
	Object.assign(long, {
		name: "Starter With A Very Long Name That Goes On",
		maker: "Somebody With A Rather Long Name Too",
	});
	list.rows = [long];
	for (const [width, height] of [
		[800, 720],
		[582, 542],
	]) {
		await page.setViewportSize({ width, height });
		for (const [reason, message] of holds) {
			instead.catalog_list = async () => ({ ...list, stale: true, hold: { reason, message } });
			await press(page, "Store");
			await press(page, /^Starter/);
			await expect(page.getByText(message)).toBeVisible();
			await shot(page, "held-" + reason + "-" + width);
			await expect(
				page.getByRole("button", { name: reason === "newer_list" ? "Update Framey" : "Refresh first" }),
			).toBeVisible();
			await press(page, "Back");
			await press(page, "Plugins");
		}
	}
});

/* Opens an older page and comes back to the very screen it was opened from. */
const visit = async (page, name, picture) => {
	await turnTo(page, name);
	await page.getByRole("button", { name }).click();
	await expect(page.locator(".fyh")).toHaveCount(0);
	await expect(page.locator(".fy-panel")).not.toContainText("did not load");
	await expect(page.locator(".fy-panel")).not.toContainText("is not available");
	if (picture) await shot(page, picture);
	await page.locator(".fy-panel-header").getByRole("button", { name: "Back" }).click();
	await expect(page.getByRole("button", { name })).toBeVisible();
	await fits(page);
};

test("settings save, explain failures and reach every older page and back", async ({ page }) => {
	await open(page);
	await press(page, "Settings");
	await shot(page, "settings");
	await press(page, /^Updates/);
	const asks = page.getByText("Asks GitHub. No data about you");
	await expect(asks).toBeVisible();
	expect(await asks.evaluate(e => e.scrollWidth <= e.clientWidth)).toBe(true);
	await press(page, "Framey updates", "switch");
	expect((await backend.call("state_get")).prefs.notify_loader).toBe(false);
	await press(page, "Check for updates");
	await expect(page.getByText(/Could not check/)).toBeVisible();
	await fits(page);
	await shot(page, "updates");
	await press(page, "Next page");
	await press(page, "Test versions", "switch");
	await expect(page.getByText("Now check for updates")).toBeVisible();
	expect((await backend.call("state_get")).prefs.test_versions).toBe(true);
	await fits(page);
	await shot(page, "test-versions");
	await press(page, "Back");
	await visit(page, /^Versions and notes/, "older-updates");
	await press(page, "Back");
	await press(page, /^Decky plugins/);
	await shot(page, "decky");
	await visit(page, /^Decky support package/, "older-decky");
	await press(page, "Use Decky plugins", "switch");
	await expect(page.locator(".fyh-said.fyh-bad")).not.toBeEmpty();
	await press(page, "Back");
	await press(page, /^Help/);
	await press(page, "Back");
	await press(page, /^Advanced/);
	await shot(page, "advanced");
	await press(page, /^Add a plugin/);
	await expect(page.getByRole("button", { name: /^From a link/ })).toBeVisible();
	await press(page, "Back");
	for (const name of [/^Plugin tools/, /^Memory/, /^Upkeep checks/, /^More settings/]) await visit(page, name);
});

test("a plugin that shows messages in Steam has a switch for them, and all five choices fit", async ({ page }) => {
	await open(page);
	instead.list = async () => (await backend.call("list")).map(x => ({ ...x, messages: x.id === "timer" }));
	await press(page, "Store");
	await press(page, "Plugins");
	await press(page, /^Pocket Timer/);
	await press(page, "More for Pocket Timer");
	await shot(page, "messages");
	const toggle = page.getByRole("switch", { name: "Pocket Timer, messages in Steam" });
	await expect(toggle).toHaveAttribute("aria-checked", "true");
	await toggle.click();
	await expect(toggle).toHaveAttribute("aria-checked", "false");
	expect((await backend.call("state_get")).quiet).toEqual(["timer"]);
	await shot(page, "messages-off");
});

test("a real press on a plugin's page opens a place in Steam, and a script's click does not", async ({ page }) => {
	await open(page);
	const asked = [];
	instead.steam_open = async arg => (asked.push(arg), { opened: true });
	await page.evaluate(() => {
		const said = (window.said = []);
		window.Framey._k("test-token")
			.bind("lamp", "lamp-token", { name: "Lamp" })
			.register({
				render(box, api) {
					const go = document.createElement("button");
					go.textContent = "Show in library";
					go.onclick = () =>
						api.steam.open("game", { appId: 42 }).then(
							reply => said.push(reply.opened),
							error => said.push(error.code),
						);
					box.append(go);
				},
			});
		window.Framey.open("lamp");
	});
	const go = page.getByText("Show in library");
	await go.evaluate(e => e.click());
	await expect.poll(() => page.evaluate(() => window.said)).toEqual(["not_pressed"]);
	await go.click();
	await expect.poll(() => page.evaluate(() => window.said)).toEqual(["not_pressed", true]);
	expect(asked).toEqual([{ place: "game", appId: 42, pid: "lamp" }]);
});

test("everything can be reached with arrow keys", async ({ page }) => {
	await open(page);
	await page.getByRole("button", { name: "Plugins", exact: true }).focus();
	await page.keyboard.press("ArrowRight");
	await expect(page.getByRole("button", { name: "Store", exact: true })).toBeFocused();
	await page.keyboard.press("ArrowDown");
	await page.keyboard.press("ArrowRight");
	await expect(page.locator(".fyh-sw").first()).toBeFocused();
	await page.keyboard.press("ArrowDown");
	await expect(page.locator(".fyh-sw").nth(1)).toBeFocused();
	await page.getByRole("button", { name: "Settings", exact: true }).focus();
	await page.keyboard.press("Enter");
	await page.getByRole("button", { name: /^Help/ }).press("Enter");
	await expect(page.getByText("Framey writes the report for you.")).toBeVisible();
	await page.keyboard.press("Escape");
	await expect(page.getByRole("button", { name: /^Help/ })).toBeVisible();
});
