/* A plugin from a ZIP on the headset, and the news about updates: in the real window, with the real service. */
import { test, expect } from "@playwright/test";
import { backend, calls, close, fits, open, press, shot } from "./home-room.mjs";

test.afterEach(close);

const manifest = more =>
	JSON.stringify({
		id: "desklamp",
		name: "Desk Lamp",
		version: "1.2.0",
		source: "https://github.com/example-maker/lamp",
		platform: ["linux-aarch64"],
		...more,
	});
const zip = (name, files) => backend.call("fixture_zip", [name, files]);
const picker = page => page.getByRole("dialog");
const choose = async (page, name) => {
	await press(page, "File or link");
	await page.getByRole("button", { name: /^From a file/ }).click();
	await expect(picker(page)).toBeVisible();
	const file = picker(page).getByRole("option", { name: new RegExp("^" + name) });
	await expect(picker(page).getByRole("option").first()).toBeVisible();
	if (!(await file.count())) await picker(page).getByRole("button", { name: "Next" }).click();
	await file.click();
	await expect(picker(page)).toHaveCount(0);
	await expect(page.locator(".fyh")).not.toContainText("Looking inside");
	await fits(page);
};

test("a few presses put a plugin from Downloads on the headset, and nothing is asked afterwards", async ({ page }) => {
	await open(page);
	await zip("lamp.zip", {
		"plugin.json": manifest(),
		"main.js": "1",
		"backend.py": "async def call(m, a):\n    return 1\n",
	});
	await press(page, "Store");
	await shot(page, "store-from-a-file");
	expect(calls).not.toContain("file_places");
	await press(page, "File or link");
	await shot(page, "file-or-link");
	await page.getByRole("button", { name: /^From a file/ }).click();
	await expect(picker(page).getByRole("option", { name: /^lamp\.zip/ })).toBeVisible();
	await shot(page, "file-picker", picker(page));
	await picker(page)
		.getByRole("option", { name: /^lamp\.zip/ })
		.click();
	await expect(page.getByText("Version 1.2.0")).toBeVisible();
	await expect(page.getByText(/It says it is by "example-maker"/)).toBeVisible();
	await fits(page);
	await shot(page, "file-look");
	expect((await backend.call("list")).some(x => x.id === "desklamp")).toBe(false);
	await press(page, "Install");
	/* No question about updates follows any more (design/no-friction.md, 29 December), so an install ends on the list. */
	await expect(page.getByText("Desk Lamp is ready")).toBeVisible();
	await expect(page.getByRole("button", { name: /^Desk Lamp/ })).toBeVisible();
	await fits(page);
	expect((await backend.call("list")).some(x => x.id === "desklamp")).toBe(true);
	const { prefs } = await backend.call("state_get");
	expect([prefs.autocheck, prefs.notify_loader, prefs.notify_plugins]).toEqual([true, true, true]);

	await zip("lamp.zip", { "plugin.json": manifest({ version: "1.0.0" }), "main.js": "2" });
	await press(page, "Store");
	await choose(page, "lamp\\.zip");
	await expect(page.getByText(/Older than your 1\.2\.0/)).toBeVisible();
	await shot(page, "file-older");
	await press(page, /^Install( older)?$/); // Wide letters leave room for the short word only.
	await expect(page.getByText("Desk Lamp is ready")).toBeVisible();
	await press(page, /^Desk Lamp/);
	await press(page, "More for Desk Lamp");
	/* The newer one is the kept copy now. No list knows a plugin from a file, so it is the only other version. */
	await press(page, /^Versions/);
	await press(page, /^1\.2\.0/);
	await fits(page);
	await press(page, "Use this version");
	await expect(page.getByText("Version 1.2.0 is back")).toBeVisible();
	expect((await backend.call("list")).find(x => x.id === "desklamp").version).toBe("1.2.0");
});

const LONG = {
	name: "A Lamp With A Very Long Name That Never Seems To End At All",
	author: "W".repeat(60),
	version: "10.20.30-preview.4+a.very.long.build.name",
	companions: [{ name: "a" }, { name: "b" }],
};
const PROGRAM = { "main.js": "1", "backend.py": "async def call(m, a):\n    return 1\n" };
const sees = async (page, name, words, button) => {
	await choose(page, name);
	await expect(page.locator(".fyh")).toContainText(words);
	await expect(page.getByRole("button", { name: button, exact: true })).toBeVisible();
	await shot(page, "file-" + name);
};

test("a file that cannot go in says why in plain words", async ({ page }) => {
	await open(page);
	await zip("a-decky.zip", {
		"plugin.json": '{"name":"Made-up Deck"}',
		"package.json": '{"version":"4.5.6"}',
		"main.py": "x",
	});
	await zip("b-photos.zip", { "a.png": "x" });
	await zip("c-newer.zip", { "plugin.json": manifest({ framey: { min: "99.0.0" } }), "main.js": "1" });
	await zip("d-pc.zip", { "plugin.json": manifest({ platform: ["linux-x86_64"] }), "main.js": "1" });
	await press(page, "Store");
	for (const [name, words, button] of [
		["a-decky", "This is only the source of a Decky plugin", "Another file"],
		["b-photos", "There is no Framey plugin in this file", "Another file"],
		["c-newer", "Made for Framey 99.0.0 or newer", "Update Framey"],
		["d-pc", "Made for a different kind of device", "Another file"],
	]) {
		await sees(page, name, words, button);
		await press(page, "Back");
		await press(page, "Back");
	}
});

test("the longest words before an install fit, and none of them is lost", async ({ page }) => {
	await open(page);
	const known = { framey: { min: "1.0.2" }, api: 1 };
	await zip("a-new.zip", { "plugin.json": manifest({ ...LONG }), ...PROGRAM });
	await zip("b-fits.zip", { "plugin.json": manifest({ ...LONG, ...known }), ...PROGRAM });
	await zip("c-other.zip", { "plugin.json": manifest({ ...LONG, ...known, id: "notes" }), ...PROGRAM });
	await zip("d-addon.zip", { "plugin.json": manifest({ ...LONG, platform: null }), "provider.py": "x = 1" });
	await press(page, "Store");
	for (const [name, words, button] of [
		["a-new", "a page, a program and downloads", "Install"],
		["b-fits", "Should work on this headset", "Install"],
		["c-other", 'It replaces "Battery Notes" and gets its settings', "Replace"],
		["d-addon", "It has downloads, but no page of its own", "Install"],
	]) {
		await sees(page, name, words, button);
		await expect(page.locator(".fyh")).toContainText("Nobody has checked that.");
		await press(page, "Back");
		await press(page, "Back");
	}
});

test("a file that does not start leaves nothing behind", async ({ page }) => {
	await open(page);
	await zip("g-faulty.zip", { "plugin.json": manifest(), "backend.py": "raise RuntimeError('made-up fault')\n" });
	await press(page, "Store");
	await choose(page, "g-faulty");
	await page.getByRole("button", { name: "Install", exact: true }).click();
	await expect(page.getByRole("button", { name: "Try again" })).toBeVisible({ timeout: 15000 });
	await fits(page);
	await shot(page, "file-does-not-start");
	expect((await backend.call("list")).some(x => x.id === "desklamp")).toBe(false);
});

test("a hidden plugin with a long name still says that it is hidden", async ({ page }) => {
	await open(page);
	await backend.call("mod_hide", { id: "clock", hidden: true });
	const name = "A Lamp With A Very Long Name That Never Seems To End At All, Not Even Here";
	await zip("lamp.zip", {
		"plugin.json": manifest({ id: "clock", name, version: "10.20.30-preview.4" }),
		"main.js": "1",
	});
	await press(page, "Store");
	await choose(page, "lamp\\.zip");
	await press(page, "Replace");
	await expect(page.getByText("Ready to use")).toBeVisible();
	await expect(page.getByText("It is hidden from the launcher, as you chose.")).toBeVisible();
	await fits(page);
	await shot(page, "still-hidden-long");
});

test("what the daily look found shows in the list, in Settings and on Framey's tile", async ({ page }) => {
	await open(page);
	await backend.call("fixture_news", { clock: "abcdef0" });
	await press(page, "Settings");
	await expect(page.getByText("1 update ready")).toBeVisible();
	await shot(page, "news-settings");
	await press(page, /^Updates, /);
	await expect(page.getByText("1 ready, under Plugins")).toBeVisible();
	await press(page, "Back");
	await press(page, "Plugins");
	await expect(page.getByText("Update ready")).toBeVisible();
	await expect(page.getByRole("button", { name: "Update 1" })).toBeVisible();
	await shot(page, "news-plugins");
	await press(page, "Settings");
	await press(page, "Updates", "switch");
	await expect(page.getByText("1 update ready")).toHaveCount(0);
	await page.evaluate(() => window.Framey._k("test-token").openLauncher());
	const tile = page.locator('[data-fy-launch="#home"]');
	await expect(tile).toBeVisible();
	await expect(tile.locator(".fy-news-dot")).toHaveCount(0);
	await backend.call("fixture_news", { clock: "abcdef0" });
	await page.evaluate(() => {
		window.Framey._k("test-token").closePanel();
		window.Framey._k("test-token").openLauncher();
	});
	await expect(tile.locator(".fy-news-dot")).toBeVisible();
	await shot(page, "news-tile", page.locator(".fy-launcher"));
});

test("with a saved list the Store still offers a file, and everything fits", async ({ page }) => {
	await open(page);
	await backend.call("fixture_offline");
	await press(page, "Store");
	await expect(page.getByText("Saved list")).toBeVisible();
	await expect(page.getByRole("button", { name: "File or link" })).toBeVisible();
	await fits(page);
	await shot(page, "store-saved-list");
});

test("a link from a maker's page takes the same way, and the clipboard's link is offered", async ({
	page,
	context,
}) => {
	const link = "https://downloads.a-very-long-made-up-name.example.com/files/lamp.zip";
	await open(page);
	await backend.call("fixture_link", [
		link,
		{
			"plugin.json": manifest({ version: "10.20.30-preview.4" }),
			"main.js": "1",
			"backend.py": "async def call(m, a):\n    return 1\n",
		},
	]);
	await backend.call("fixture_link", [
		"https://github.com/example-maker/lamp/archive/HEAD.zip",
		{ "plugin.json": manifest(), "main.js": "1" },
	]);
	await press(page, "Store");
	await press(page, "File or link");
	await press(page, /^From a link/);
	const field = page.getByLabel("The plugin's link");
	await expect(field).toBeFocused();
	await expect(field).toHaveValue("");
	await shot(page, "link-empty");
	await field.fill("https://example.com/nothing.zip");
	await press(page, "Look inside");
	await expect(page.getByText("There is nothing at that address")).toBeVisible();
	await fits(page);
	await shot(page, "link-nothing-there");
	await field.fill("https://github.com/example-maker/lamp");
	await field.press("Enter");
	await expect(page.getByText("github.com/example-maker", { exact: true })).toBeVisible();
	await fits(page);
	await shot(page, "link-github");
	await press(page, "Back");
	await press(page, "Back");

	await context.grantPermissions(["clipboard-read", "clipboard-write"]);
	await page.evaluate(words => navigator.clipboard.writeText(words), link);
	await press(page, /^From a link/);
	await expect(page.getByText("This link is from your clipboard.")).toBeVisible();
	await expect(field).toHaveValue(link);
	await shot(page, "link-clipboard");
	await press(page, "Look inside");
	await expect(page.getByText("Desk Lamp", { exact: true })).toBeVisible();
	/* Of a long address the end must be seen: that part had to be registered, the rest anybody can write. */
	const title = page.locator(".fyh-title");
	await expect(title).toHaveText(/^….*example\.com$/);
	expect(await title.evaluate(e => e.scrollWidth <= e.clientWidth)).toBe(true);
	await shot(page, "link-look");
	expect((await backend.call("list")).some(x => x.id === "desklamp")).toBe(false);
	await press(page, "Install");
	await expect(page.getByText("Desk Lamp is ready")).toBeVisible();
	await expect(page.getByRole("button", { name: /^Desk Lamp/ })).toBeVisible();
	expect((await backend.call("list")).some(x => x.id === "desklamp")).toBe(true);
});
