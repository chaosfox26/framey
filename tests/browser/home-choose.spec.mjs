/* A plugin asks for a file or folder, in the real window with the real service and made-up files. */
import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, build, calls, close, instead, open, rebuilt, shot } from "./home-room.mjs";

test.afterEach(close);

const speakGerman = async page => {
	const words = readFileSync(resolve(import.meta.dirname, "../../words/de.json"), "utf8");
	await backend.call("fixture_language", ["de", words]);
	await page.evaluate(() => window.Framey._k("test-token").call("language_set", { code: "de" }));
	await rebuilt;
};
const QUIET = 1100; // After a no the same plugin gets no page for a second: QUIET in fy_choose.py.
/* The plugin's page asks with window.ask(what), and window.heard is what came back. */
let home = "";
const begin = async (page, { name = "Picture Viewer", german = false, size = [536, 561], more = {} } = {}) => {
	await open(page);
	await page.setViewportSize({ width: size[0] + 46, height: size[1] + 46 });
	({ home } = await backend.call("fixture_folders", { name, ...more }));
	await backend.call("enable", "viewer");
	await build(page);
	if (german) await speakGerman(page);
	for (const method of ["files_choose", "files_own", "files_read", "files_write", "files_list"])
		instead[method] = arg => backend.call(method, { ...arg, pid: "viewer", id: "viewer" });
	await page.evaluate(shown => {
		window.Framey._k("test-token")
			.bind("viewer", "viewer-token", { name: shown })
			.register({
				render(box, api) {
					const mark = document.createElement("button");
					mark.textContent = "The plugin's own page";
					box.append(mark);
					window.api = api;
				},
			});
		window.Framey.open("viewer");
		window.ask = what => {
			window.heard = "waiting";
			window.api.files.choose(what).then(
				got => (window.heard = got),
				error => (window.heard = error.code),
			);
		};
	}, name);
};
const box = page => page.getByRole("dialog");
const ask = async (page, what) => {
	await page.evaluate(x => window.ask(x), what);
	await expect(box(page).locator(".fyh-chips")).toBeVisible();
	await fits(page);
};
const heard = async page => {
	await expect.poll(() => page.evaluate(() => window.heard)).not.toBe("waiting");
	return page.evaluate(() => window.heard);
};
/* Nothing cut off or overlapping, no row under the buttons, and every target big enough. */
const fits = async page =>
	expect(
		await page.evaluate(() => {
			const all = document.querySelector(".fyh-choose"),
				frame = all.getBoundingClientRect(),
				wrong = [];
			const targets = [...all.querySelectorAll(".fyh-b,.fyh-field")].filter(e => !e.hidden);
			targets.forEach(e => {
				const r = e.getBoundingClientRect(),
					name = e.getAttribute("aria-label");
				if (Math.min(r.width, r.height) < 63.5) wrong.push("small: " + name);
				if (r.left < frame.left || r.right > frame.right || r.bottom > frame.bottom) wrong.push("outside: " + name);
				targets.forEach(o => {
					const s = o.getBoundingClientRect();
					if (o !== e && r.left < s.right - 1 && s.left < r.right - 1 && r.top < s.bottom - 1 && s.top < r.bottom - 1)
						wrong.push("overlap: " + name + " / " + o.getAttribute("aria-label"));
				});
			});
			all.querySelectorAll(".fyh-who,.fyh-none,.fyh-act,.fyh-chips .fyh-b>div,.fyh-pages,.fyh-set>div").forEach(e => {
				if (e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1)
					wrong.push("cut: " + e.textContent);
			});
			return wrong;
		}),
	).toEqual([]);
const press = async (page, name) => {
	await page.waitForTimeout(550); // As a person does: the second half of a double press counts for nothing.
	await box(page)
		.getByRole("button", { name, exact: typeof name === "string" })
		.click();
	await expect(page.locator(".fyh-choose[aria-busy]")).toHaveCount(0);
};
/* Turns the pages until this folder or file is there, and presses it. */
const into = async (page, name) => {
	const there = box(page).getByRole("button", { name, exact: typeof name === "string" });
	while (!(await there.count())) await press(page, /^(Next page|Nächste Seite)$/);
	await press(page, name);
};

test("a folder: from the question to reading in it, and taking it back", async ({ page }) => {
	await begin(page);
	expect(calls).not.toContain("asset");
	await ask(page, { folder: true });
	await expect(box(page)).toContainText("Picture Viewer may read what you choose");
	await press(page, "Home");
	await fits(page);
	await shot(page, "choose-1-folder");
	await into(page, "Folder Pictures");
	await fits(page);
	await press(page, "Use this folder");
	const [got] = await heard(page);
	expect(got.name).toBe("Pictures");
	await expect(box(page)).toHaveCount(0);
	await expect(page.getByText("The plugin's own page")).toBeVisible();
	const seen = await page.evaluate(root => window.api.files.list(root, ""), got.root);
	expect(seen.entries.map(x => x.name)).toContain("notes.txt");
	expect((await page.evaluate(root => window.api.files.read(root, "notes.txt"), got.root)).text).toBe("notes");
	expect(await page.evaluate(root => window.api.files.write(root, "a.txt", "x").catch(e => e.code), got.root)).toBe(
		"only_read",
	);

	await page.evaluate(() => {
		window.Framey._k("test-token").homePlugin = "viewer";
		window.Framey.open("#home");
	});
	await page.getByRole("button", { name: "Files and folders" }).click();
	await expect(page.getByText("Only to read · ~/Pictures")).toBeVisible();
	await shot(page, "choose-2-taking-back");
	await page.getByRole("button", { name: "Remove Pictures" }).click();
	await expect(page.getByText("may use nothing you chose")).toBeVisible();
	expect((await backend.call("files_kept", { id: "viewer" })).picked).toEqual([]);
});

test("one file: one press takes it, and the start is where the last one was", async ({ page }) => {
	await begin(page);
	await ask(page, { types: ["png"] });
	await press(page, "Home");
	await into(page, "Folder Pictures");
	await expect(box(page).getByRole("button", { name: /^Picture 2\.png/ })).toBeVisible();
	await expect(box(page)).not.toContainText("notes.txt");
	await fits(page);
	await shot(page, "choose-3-files");
	await press(page, /^Picture 1\.png/);
	expect((await heard(page))[0].path).toBe("Picture 1.png");
	await ask(page, {});
	await expect(box(page).getByRole("button", { name: "Last used" })).toHaveAttribute("aria-pressed", "true");
	await expect(box(page).locator(".fyh-title")).toContainText("Pictures");
});

test("several files are marked first, and then taken together", async ({ page }) => {
	await begin(page);
	await ask(page, { several: true, types: ["png"], write: true });
	await expect(box(page)).toContainText("may read and change what you choose");
	await press(page, "Home");
	await into(page, "Folder Pictures");
	await press(page, /^Picture 1\.png/);
	await press(page, /^Picture 2\.png/);
	await fits(page);
	await shot(page, "choose-4-several");
	await press(page, "Choose 2");
	expect((await heard(page)).map(x => x.name)).toEqual(["Picture 1.png", "Picture 2.png"]);
});

test("the view: newest, largest, hidden files, every kind, and a part of a name", async ({ page }) => {
	await begin(page);
	await ask(page, { types: ["png"] });
	await press(page, "Home");
	await into(page, "Folder Pictures");
	await press(page, "View");
	await fits(page);
	await shot(page, "choose-5-view");
	await press(page, "Largest");
	await box(page).getByRole("switch", { name: "Hidden files" }).click();
	await box(page).getByRole("switch", { name: "Every kind of file" }).click();
	await press(page, "Show");
	await expect(box(page).locator(".fyh-rows .fyh-b").nth(1)).toContainText("Picture 12.png");
	await press(page, "View");
	await box(page).getByRole("textbox").fill("secret");
	await press(page, "Show");
	await expect(box(page).getByRole("button", { name: /^\.secret\.png/ })).toBeVisible();
	await press(page, "View");
	await box(page).getByRole("textbox").fill("not here");
	await press(page, "Show");
	await expect(box(page)).toContainText("Nothing here has “not here” in its name.");
});

test("a clear word instead of a blank list", async ({ page }) => {
	await begin(page);
	await ask(page, { folder: true });
	await press(page, "Home");
	await into(page, "Folder Empty");
	await expect(box(page)).toContainText("This folder is empty.");
	await fits(page);
	for (const [at, words] of [
		["/usr", "This belongs to the system. It can only be read."],
		["/", "Open a folder in here and choose that."],
	]) {
		while ((await box(page).locator(".fyh-title").textContent()) !== "/") await press(page, "Up one folder");
		if (at !== "/") {
			await press(page, "View");
			await box(page).getByRole("textbox").fill(at.slice(1));
			await press(page, "Show");
			await into(page, "Folder " + at.slice(1));
		}
		await expect(box(page)).toContainText(words);
		await fits(page);
		await shot(page, "choose-6-system" + at.replace("/", "-"));
	}
	await expect(box(page).getByRole("button", { name: "Use this folder" })).toHaveAttribute("aria-disabled", "true");
});

test("a plugin's own pattern hides, and the page says that something is there", async ({ page }) => {
	await begin(page);
	await ask(page, { pattern: ["\\.gif$", ""] });
	await press(page, "Home");
	await into(page, "Folder Pictures");
	await into(page, "Folder Holiday by the sea");
	await expect(box(page)).toContainText("This folder is empty.");
	await press(page, "View");
	await box(page).getByRole("textbox").fill("Picture");
	await press(page, "Cancel");
	expect(await heard(page)).toBeNull();
	await page.waitForTimeout(QUIET);
	await ask(page, { pattern: ["\\.gif$", ""], several: true });
	await press(page, "Home");
	await into(page, "Folder Documents");
	await expect(box(page)).toContainText("Nothing here fits. View shows more kinds and hidden files.");
});

test("a game of Steam is three presses away, and what cannot be changed says so first", async ({ page }) => {
	await begin(page);
	await backend.call("fixture_games");
	await ask(page, { folder: true, write: true });
	await press(page, "Home");
	await into(page, "Folder Music");
	await expect(box(page)).toContainText("This can only be read, and the plugin wants to change it.");
	await expect(box(page).getByRole("button", { name: "Use this folder" })).toHaveAttribute("aria-disabled", "true");
	await fits(page);
	await press(page, "Cancel");
	await page.waitForTimeout(QUIET);
	await ask(page, {});
	await press(page, "Steam games");
	await press(page, "Folder Made Up Game");
	await fits(page);
	await shot(page, "choose-8-games");
	await press(page, /^settings\.ini/);
	expect((await heard(page))[0].name).toBe("settings.ini");
});

test("a plugin that asks again at every no cannot keep anybody", async ({ page }) => {
	await begin(page);
	await page.evaluate(() => {
		window.asked = 0;
		const again = () => ++window.asked && window.api.files.choose({}).then(again, () => {});
		again();
	});
	await expect(box(page).locator(".fyh-chips")).toBeVisible();
	await press(page, "Cancel");
	await page.waitForTimeout(3000);
	await expect(box(page)).toHaveCount(0);
	expect(await page.evaluate(() => window.asked)).toBeGreaterThan(3);
	expect(await page.evaluate(() => window.asked)).toBeLessThan(40);
	await page.getByRole("button", { name: "Close" }).first().click();
	await expect(page.getByText("The plugin's own page")).not.toBeVisible();
});

test("a plugin inside Steam asks over Framey's own page, which is there again afterwards", async ({ page }) => {
	await begin(page);
	await page.evaluate(() => window.Framey.open("#home"));
	const own = page.locator(".fyh:not(.fyh-choose) .fyh-top");
	await expect(own).toBeVisible();
	const before = await own.textContent();
	const answer = backend.call("files_choose", { pid: "viewer", id: "viewer", inside: true, pressed: true });
	await expect(box(page).locator(".fyh-chips")).toBeVisible();
	await expect(box(page)).toContainText("Picture Viewer may read what you choose");
	await fits(page);
	await press(page, "Home");
	await into(page, "Folder Pictures");
	await press(page, /^Picture 1\.png/);
	expect((await answer).picked[0].name).toBe("Picture 1.png");
	await expect(box(page)).toHaveCount(0);
	await expect(own).toHaveText(before);
	expect(await page.evaluate(() => document.querySelectorAll(".fy-panel [inert]").length)).toBe(0);
	await page.waitForTimeout(QUIET);
	const over = await backend.call("files_choose", { pid: "viewer", id: "viewer" });
	expect(over.code).toBe("not_shown");
});

test("with keys alone, a page drawn anew keeps the place", async ({ page }) => {
	await begin(page);
	await ask(page, {});
	await press(page, "Home");
	const on = () => page.evaluate(() => document.activeElement.getAttribute("aria-label"));
	const enter = async name => {
		await box(page).getByRole("button", { name, exact: true }).focus();
		await page.waitForTimeout(550);
		await page.keyboard.press("Enter");
		await expect(page.locator(".fyh-choose[aria-busy]")).toHaveCount(0);
	};
	await enter("Next page");
	expect(await on()).toMatch(/^(Next|Previous) page$|^Folder /);
	while (!(await box(page).getByRole("button", { name: "Folder Pictures" }).count())) await enter("Next page");
	await enter("Folder Pictures");
	expect(await on()).toBe("Folder Holiday by the sea");
	await enter("Next page");
	expect(await on()).toBe("Next page");
	await enter("Next page");
	expect(await on()).toBe("Next page");
	await enter("Up one folder");
	expect(await on()).toBe("Up one folder");
});

test("ten thousand files: turned page by page, and quickly there", async ({ page }) => {
	await begin(page);
	await backend.call("fixture_many", 10000);
	await ask(page, {});
	await press(page, "Home");
	while (!(await box(page).getByRole("button", { name: "Folder Many" }).count())) await press(page, "Next page");
	await page.waitForTimeout(550);
	const since = Date.now();
	await box(page).getByRole("button", { name: "Folder Many" }).click();
	await expect(box(page).getByRole("button", { name: /^file 00000\.txt/ })).toBeVisible();
	console.log("10,000 files on the screen after", Date.now() - since, "ms");
	expect(await box(page).locator(".fyh-rows .fyh-b").count()).toBeLessThan(6);
	await fits(page);
	await shot(page, "choose-7-many");
});

test("leaving, another page and a closed window all mean no", async ({ page }) => {
	await begin(page);
	const ways = [
		() => press(page, "Cancel"),
		() => page.keyboard.press("Escape"),
		() => page.evaluate(() => window.Framey.open("#home")),
		() => page.evaluate(() => window.Framey._k("test-token").closePanel()),
	];
	for (const way of ways) {
		await page.waitForTimeout(QUIET);
		await page.evaluate(() => window.Framey.open("viewer"));
		await ask(page, {});
		await way();
		expect(await heard(page)).toBeNull();
		await expect(box(page)).toHaveCount(0);
	}
	expect(await page.evaluate(() => document.querySelectorAll(".fy-panel [inert]").length)).toBe(0);
	await page.evaluate(() => window.Framey.open("#home"));
	await page.waitForTimeout(QUIET);
	await page.evaluate(() => window.ask({}));
	expect(await heard(page)).toBe("not_shown");
});

test("a script's press chooses nothing, and neither does a double press on a folder", async ({ page }) => {
	await begin(page);
	await ask(page, {});
	await press(page, "Home");
	await into(page, "Folder Pictures");
	await page.waitForTimeout(550);
	await page.evaluate(() => document.querySelector('.fyh-choose [aria-label^="Picture 1.png"]').click());
	await page.waitForTimeout(100);
	expect(calls).not.toContain("choose_take");
	await press(page, "Home");
	await page.waitForTimeout(550);
	const at = await box(page).getByRole("button", { name: "Folder Documents" }).boundingBox();
	await page.mouse.dblclick(at.x + 100, at.y + 30);
	await page.waitForTimeout(200);
	expect(calls).not.toContain("choose_take");
});

for (const german of [false, true])
	for (const size of [
		[536, 561],
		[488, 493],
	])
		test(`it fits ${size.join(" x ")}${german ? " in German" : ""}, with the longest names`, async ({ page }) => {
			const mark = `choose-${german ? "de" : "en"}-${size[0]}-`;
			await begin(page, { german, size, name: "The Wonderful Picture Viewer And Light Show For Rooms" });
			const word = (en, de) => (german ? de : en);
			await backend.call("fixture_games");
			await ask(page, { several: true, write: true, types: ["png", "jpeg"] });
			await press(page, word("Home", "Zuhause"));
			await into(page, word("Folder Pictures", "Ordner Pictures"));
			await fits(page);
			expect(await box(page).locator(".fyh-rows .fyh-b").count()).toBeGreaterThan(size[1] > 500 ? 2 : 1);
			await shot(page, mark + "files");
			await press(page, word("View", "Ansicht"));
			await fits(page);
			await shot(page, mark + "view");
			await press(page, word("Cancel", "Abbrechen"));
			await page.waitForTimeout(QUIET);
			await ask(page, { folder: true, write: true });
			await press(page, word("Home", "Zuhause"));
			await fits(page);
			await shot(page, mark + "home");
		});
