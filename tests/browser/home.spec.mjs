/* The real Framey window, talking to the real service in a throwaway home. */
import { test, expect } from "@playwright/test";
import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { createInterface } from "node:readline";

const root = resolve(import.meta.dirname, "../..");
const loader = readFileSync(resolve(root, "framey.py"), "utf8");
const files = [...loader.match(/\nPANEL_JS = \(([^)]*)\)/)[1].matchAll(/"([^"]+)"/g)].map(m => m[1]);
const source =
	"(function(__fyt){" + files.map(f => readFileSync(resolve(root, f), "utf8")).join("\n") + "\n})('test-token')";
const icon = "data:image/svg+xml," + encodeURIComponent(readFileSync(resolve(root, "icon.svg"), "utf8"));

const service = async () => {
	const child = spawn(process.env.FRAMEY_PYTHON || "python3", [resolve(root, "tests/fixtures/home_service.py")], {
		stdio: ["pipe", "pipe", "ignore"],
		env: { ...process.env, PYTHONDONTWRITEBYTECODE: "1" },
	});
	const waiting = new Map();
	let id = 0,
		ready;
	const started = new Promise((yes, no) => {
		ready = yes;
		child.once("exit", code => no(new Error("the service stopped: " + code)));
	});
	createInterface({ input: child.stdout }).on("line", line => {
		const message = JSON.parse(line);
		if (message.ready) return ready();
		waiting.get(message.id)(message.reply);
		waiting.delete(message.id);
	});
	await started;
	return {
		call: (method, arg) =>
			new Promise(done => {
				waiting.set(++id, done);
				child.stdin.write(JSON.stringify({ id, method, arg }) + "\n");
			}),
		stop: () =>
			new Promise(done => {
				child.removeAllListeners("exit");
				child.once("exit", done);
				child.stdin.end();
			}),
	};
};

/* As in framey.py: after these the service takes the whole window away and loads it again. */
const RELOAD = ["enable", "disable", "uninstall", "settings_repair", "catalog_install"];
const build = async page => {
	const pages = { clock: "Night Clock", notes: "Battery Notes" };
	const on = (await backend.call("list")).filter(x => x.enabled && pages[x.id]).map(x => [x.id, pages[x.id]]);
	await page.evaluate(() => {
		if (window.Framey) window.Framey._k("test-token").dispose();
		document.querySelectorAll("[data-fy]").forEach(e => e.remove());
		delete window.Framey;
	});
	await page.addScriptTag({ content: source });
	await page.evaluate(plugins => {
		const core = window.Framey._k("test-token");
		window.loadPage = (id, name) =>
			core
				.bind(id, id + "-token", { name })
				.register({ render: box => (box.textContent = id === "clock" ? "The clock's own page" : "Its own page") });
		plugins.forEach(([id, name]) => window.loadPage(id, name));
		window.Framey.restore();
	}, on);
};
/* rebuilt: when the last request that can load the window again is over, and the new window is there. */
let backend, calls, instead, rebuilt;
const open = async page => {
	backend = await service();
	calls = [];
	instead = {};
	rebuilt = Promise.resolve();
	page.on("pageerror", error => calls.push("PAGE ERROR " + error.message));
	await page.setViewportSize({ width: 800, height: 720 });
	await page.route("**/*", route =>
		route.request().url() === "https://framey.test/"
			? route.fulfill({
					contentType: "text/html",
					body: "<!doctype html><html><body style='margin:0;background:#000'></body></html>",
				})
			: route.abort(),
	);
	await page.exposeFunction("toService", async raw => {
		const request = JSON.parse(raw);
		if (request.method !== "panel") calls.push(request.method);
		if (!request.id) return;
		let over = () => {};
		if (RELOAD.includes(request.method)) rebuilt = new Promise(done => (over = done));
		const reply = await (instead[request.method] || (arg => backend.call(request.method, arg)))(request.arg);
		/* Framey loads the plugin's page into the window before it answers. */
		if (request.method === "reload_one" && reply.ok) await page.evaluate(id => window.loadPage(id, id), request.arg);
		await page
			.evaluate(([gen, id, value]) => window.Framey._reply(gen, id, value), [request.gen, request.id, reply])
			.catch(() => {});
		if (RELOAD.includes(request.method) && !reply.error) await build(page);
		over();
	});
	await page.goto("https://framey.test/");
	await page.evaluate(iconUrl => {
		window.FY_ICON_URL = iconUrl;
		window.FY_RUNTIME = {
			version: "1.1.0",
			api: 1,
			lang: "en",
			platform: "linux-aarch64",
			trusted_input: "require",
			panel_navigation: "launcher",
			panel_layout: "window",
		};
		window.fyCall = function (raw) {
			window.toService(raw);
		}.bind(null);
	}, icon);
	await build(page);
	await page.evaluate(() => window.Framey.open("#home"));
	await expect(page.getByRole("button", { name: /^Night Clock/ })).toBeVisible();
};
test.afterEach(async () => {
	if (backend) await backend.stop();
	backend = null;
	expect(calls.filter(x => x.startsWith("PAGE ERROR"))).toEqual([]);
});

/* Nothing cut off, nothing overlapping, and every target big enough for a shaky pointer. */
const fits = async page => {
	const wrong = await page.evaluate(() => {
		const panel = document.querySelector(".fy-panel"),
			box = panel.querySelector(".fyh"),
			frame = panel.getBoundingClientRect(),
			found = [];
		if (frame.width !== 560 || frame.height !== 520) found.push("window is " + frame.width + "x" + frame.height);
		if (box.scrollHeight > box.clientHeight + 1) found.push("content is taller than the window");
		const visible = [...box.querySelectorAll(".fyh-b")].filter(e => !e.hidden);
		visible.forEach(e => {
			const r = e.getBoundingClientRect();
			const name = e.getAttribute("aria-label");
			if (Math.min(r.width, r.height) < 63.5) found.push("small: " + name);
			if (r.left < frame.left || r.right > frame.right || r.top < frame.top || r.bottom > frame.bottom)
				found.push("outside: " + name);
			visible.forEach(o => {
				const s = o.getBoundingClientRect();
				if (o !== e && r.left < s.right - 1 && s.left < r.right - 1 && r.top < s.bottom - 1 && s.top < r.bottom - 1)
					found.push("overlap: " + name + " / " + o.getAttribute("aria-label"));
			});
		});
		const about = box.querySelector(".fyh-about"),
			last = about && about.lastElementChild;
		if (last && last.getBoundingClientRect().bottom > about.getBoundingClientRect().bottom + 1)
			found.push("text cut off: " + last.textContent.slice(0, 40));
		box.querySelectorAll(".fyh-act,.fyh-tab,.fyh-tag,.fyh-pages").forEach(e => {
			if (e.scrollWidth > e.clientWidth + 1) found.push("label cut: " + e.textContent);
		});
		box.querySelectorAll(".fyh-said").forEach(e => {
			if (e.scrollHeight > e.clientHeight + 1) found.push("message cut: " + e.textContent);
		});
		return found;
	});
	expect(wrong).toEqual([]);
};
const press = async (page, name, role = "button") => {
	await page.getByRole(role, { name, exact: typeof name === "string" }).click();
	/* Some presses make the service load the whole window again, so wait until the pressed control has finished. */
	await expect(page.locator(".fyh [data-busy]")).toHaveCount(0);
	await rebuilt;
	await expect(page.locator(".fyh")).not.toContainText("Loading…");
	await fits(page);
};
const shot = (page, name, part = page.locator(".fy-panel")) =>
	process.env.FRAMEY_SHOTS ? part.screenshot({ path: resolve(process.env.FRAMEY_SHOTS, name + ".png") }) : null;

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

test("the Store says what fits this headset and installs a plugin", async ({ page }) => {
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
	await page.locator(".fy-panel-header").getByRole("button", { name: "Back" }).click();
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
		if (word !== "starter") await press(page, "Back");
		if (word !== "starter") await expect(page.getByLabel("Search the Store")).toHaveValue(word);
	}
	await press(page, "Install");
	await expect(page.getByText("Plugins can do anything you can do on this headset.")).toBeVisible();
	await shot(page, "review");
	await press(page, "Install");
	await expect(page.getByText("Starter is ready")).toBeVisible();
	expect((await backend.call("list")).some(x => x.id === "starter")).toBe(true);
});

const findStarter = async page => {
	await press(page, "Search");
	await page.getByLabel("Search the Store").fill("starter");
	await press(page, /^Starter/);
};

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
		await press(page, "Install");
		await page.getByRole("button", { name: "Install", exact: true }).click();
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
	await press(page, "Install");
	await page.getByRole("button", { name: "Install", exact: true }).click();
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
	await whole(page, "Framey could not reach the internet. Check your connection.");
	await shot(page, "check-no-network");
});

test("the question before an update that replaces the older Framey fits, also with a long version name", async ({
	page,
}) => {
	await open(page);
	const candidate = { tag: "v10.12.3-experimental.14", commit: "abc" };
	instead.loader = async () => ({ commit: "1234567", kept: true });
	instead.loader_check = async () => ({ loader: { state: "update", latest: candidate.tag.slice(1), candidate } });
	await press(page, "Settings");
	await press(page, "Check for updates");
	await press(page, "Update Framey");
	await expect(page.locator(".fyh-long")).toContainText(
		"10.12.3-experimental.14 cannot be installed, nothing changes.",
	);
	await fits(page);
	await shot(page, "update-question");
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
	await press(page, "Install");
	await whole(page, reason);
	await shot(page, "install-failed-long");
	await press(page, "Read all");
	await expect(page.locator(".fyh")).toContainText("were not put back.");
	const gone = "This plugin was removed while its update was on the way, so the update was not installed.";
	instead.catalog_install = async () => ({ error: gone, code: "removed" });
	await press(page, "Back");
	await press(page, "Back");
	await press(page, "Install");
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
	await expect(page.getByText("Running on this headset")).toBeVisible();
	await press(page, "More for Night Clock");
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
	await press(page, /^Starter/);
	await expect(page.getByRole("button", { name: "Install", exact: true })).toHaveCount(0);
	await press(page, "Refresh first");
	expect(calls).not.toContain("catalog_install");
});

/* Opens an older page and comes back to the very screen it was opened from. */
const visit = async (page, name, picture) => {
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
	await press(page, "Check every day", "switch");
	await press(page, "Framey updates", "switch");
	expect((await backend.call("state_get")).prefs.notify_loader).toBe(true);
	await press(page, "Check for updates");
	await expect(page.getByText(/Could not check/)).toBeVisible();
	await shot(page, "updates");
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
	for (const name of [/^Plugin tools/, /^Memory/, /^Upkeep checks/, /^More settings/]) await visit(page, name);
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
