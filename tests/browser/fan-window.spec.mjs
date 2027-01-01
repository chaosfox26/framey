import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
const root = resolve(import.meta.dirname, "../..");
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
]
	.map(f => readFileSync(resolve(root, f), "utf8"))
	.join("\n");
const fanSource = readFileSync(resolve(root, "modules/fan/main.js"), "utf8");
const german = JSON.parse(readFileSync(resolve(root, "modules/fan/locales/de.json"), "utf8"));
const COOL = [
	[40, 32],
	[50, 38],
	[60, 47],
	[70, 58],
	[80, 78],
	[90, 98],
];
const custom = n => ({ name: "Custom " + n, floor: 40, ceil: 98, t0: 30, t1: 75, s: 0, custom: true });
const well = {
	applied: { stock: true },
	profiles: [
		{ name: "Stock", stock: true },
		{ name: "Cool", points: COOL },
		{ name: "Cooler", points: COOL.map(([t, v]) => [t, Math.min(98, v + 4)]) },
		{ name: "100%", floor: 98, ceil: 98, t0: 30, t1: 75, s: 0 },
		custom(1),
		custom(2),
	],
	temp: 54.5,
	rpm: 4310,
	pwm: 49,
	zone: "cpu7_middle_thermal",
	control: "valve",
	settling: false,
	notices: [],
};

/* Opens the real Fan Control page in Framey's window, against a pretend headset. */
async function openFan(
	page,
	change = {},
	{ layout = "window", navigation = "launcher", size = [800, 720], lang = "" } = {},
) {
	page.problems = [];
	page.on("pageerror", error => page.problems.push(error.message));
	await page.setViewportSize({ width: size[0], height: size[1] });
	await page.setContent('<body style="margin:0;background:#080c11"></body>');
	await page.evaluate(
		([state, runtime, strings]) => {
			window.FY_RUNTIME = { ...runtime, trusted_input: "require" };
			window.fan = { state, sent: [], reply: null, obey: true };
			window.fyCall = function (raw) {
				const req = JSON.parse(raw);
				const fan = window.fan;
				if (["set", "save", "delete"].includes(req.method)) fan.sent.push([req.method, req.arg]);
				if (req.method === "set" && fan.obey) {
					fan.state = { ...fan.state, applied: req.arg };
				}
				const reply =
					req.method === "state_get"
						? { order: [], hidden: [] }
						: ["get", "set", "save", "delete"].includes(req.method)
							? fan.reply || fan.state
							: req.method === "locale"
								? { strings }
								: {};
				if (req.id) queueMicrotask(() => window.Framey._reply(req.gen, req.id, reply));
			}.bind(null);
		},
		[{ ...well, ...change }, { panel_navigation: navigation, panel_layout: layout, lang }, german],
	);
	await page.addScriptTag({ content: "(function(__fyt){" + bundle + '\n})("fan-window-fixture");' });
	await page.addScriptTag({
		content:
			"(function(Framey){" +
			fanSource +
			'\n})(window.Framey._k("fan-window-fixture").bind("fan","fixture-fan",{name:"Fan Control"}));',
	});
	await page.evaluate(() => window.Framey.open("fan"));
	const panel = page.getByRole("region", { name: "Framey", exact: true });
	const content = panel.getByRole("tabpanel");
	await expect(content.getByRole("button", { name: /^Stock,/ })).toBeVisible();
	return { panel, content };
}

const fits = async content => {
	const report = await content.evaluate(node => {
		const b = node.getBoundingClientRect();
		const shown = [...node.querySelectorAll('[role="button"],input,svg')].filter(el => {
			const r = el.getBoundingClientRect();
			return r.width && r.height && getComputedStyle(el).visibility !== "hidden";
		});
		const name = el => el.getAttribute("aria-label") || el.textContent || el.tagName;
		return {
			horizontal: node.scrollWidth > node.clientWidth + 1,
			vertical: node.scrollHeight > node.clientHeight + 1,
			outside: shown
				.filter(el => {
					const r = el.getBoundingClientRect();
					return r.left < b.left - 1 || r.right > b.right + 1 || r.top < b.top - 1 || r.bottom > b.bottom + 1;
				})
				.map(name),
			small: shown
				.filter(el => el.matches('[role="button"]'))
				.filter(el => {
					const r = el.getBoundingClientRect();
					return r.width < 64 || r.height < 60;
				})
				.map(name),
		};
	});
	expect(report).toEqual({ horizontal: false, vertical: false, outside: [], small: [] });
};
const sent = page => page.evaluate(() => window.fan.sent);
const edit = async (content, kind) => {
	await content.getByRole("button", { name: "Make your own", exact: true }).click();
	await content.getByRole("button", { name: kind, exact: true }).click();
};
const drag = async (page, from, to) => {
	await page.mouse.move(...from);
	await page.mouse.down();
	await page.mouse.move((from[0] + to[0]) / 2, (from[1] + to[1]) / 2);
	await page.mouse.move(...to);
	await page.mouse.up();
};

test("Fan Control fills one enlarged real window with no scrolling or sibling navigation", async ({ page }) => {
	const { panel, content } = await openFan(page);
	await expect(panel.getByRole("tablist")).toBeHidden();
	await expect(panel.getByRole("button", { name: "Back", exact: true })).toBeHidden();
	await fits(content);
	await panel.screenshot({ path: test.info().outputPath("fan-profiles.png") });
	await content.getByRole("button", { name: "Next page", exact: true }).click();
	await expect(content.getByRole("button", { name: /^Custom 2,/ })).toBeVisible();
	await fits(content);
	await content.getByRole("button", { name: "Make your own", exact: true }).click();
	for (const kind of ["One speed", "Rising", "Curve"]) {
		await content.getByRole("button", { name: kind, exact: true }).click();
		await fits(content);
		await panel.screenshot({ path: test.info().outputPath("fan-" + kind.replace(" ", "-") + ".png") });
	}
	expect(await sent(page)).toEqual([]);
	expect(page.problems).toEqual([]);
});

test("the older, narrower panel shows every screen without sideways scrolling", async ({ page }) => {
	const { content } = await openFan(page, { notices: ["old"] }, { navigation: "tabs", size: [560, 640] });
	const wide = () => content.evaluate(node => node.scrollWidth > node.clientWidth + 1);
	expect(await wide()).toBe(false);
	await content.getByRole("button", { name: "Make your own", exact: true }).click();
	for (const kind of ["One speed", "Rising", "Curve"]) {
		await content.getByRole("button", { name: kind, exact: true }).click();
		expect(await wide(), kind).toBe(false);
	}
});

test("temperature and fan speed are in plain words", async ({ page }) => {
	const { content } = await openFan(page);
	const card = content.getByRole("group", { name: "Right now", exact: true });
	await expect(card).toContainText("55 °C");
	await expect(card).toContainText("Normal");
	await expect(card).toContainText("Fan at 50%");
	await expect(card).toContainText("4,310 turns a minute");
	await expect(content.getByRole("alert")).toHaveCount(0);
});

test("a warning says what is wrong and what to do, and the worst comes first", async ({ page }) => {
	const { panel, content } = await openFan(page, { temp: 96.2, control: "none", notices: ["lost", "hot", "removed"] });
	const alert = content.getByRole("alert");
	await expect(alert).toContainText("Nothing is controlling the fan");
	await expect(alert).toContainText("let the headset cool down");
	await expect(alert).toContainText("Also: Too hot. The cooling part is not installed.");
	await expect(content.getByRole("button", { name: /, On$/ })).toHaveCount(0);
	await fits(content);
	await panel.screenshot({ path: test.info().outputPath("fan-warning.png") });
	await content.getByRole("button", { name: "Make your own", exact: true }).click();
	await expect(content.getByRole("status")).toContainText("Nothing is controlling the fan");
});

test("with a warning, every profile can still be reached, and the page does not jump", async ({ page }) => {
	await page.clock.install();
	const { content } = await openFan(page);
	const shown = () => content.getByRole("button", { name: /^(Stock|Cool|Cooler|100%|Custom \d),/ });
	const names = async () =>
		(await shown().evaluateAll(all => all.map(e => e.getAttribute("aria-label")))).map(n => n.split(",")[0]);
	const next = content.getByRole("button", { name: "Next page", exact: true });
	const tell = async notices => {
		await page.evaluate(n => (window.fan.state = { ...window.fan.state, notices: n }), notices);
		await page.clock.runFor(2100);
	};
	expect(await names()).toEqual(["Stock", "Cool", "Cooler", "100%"]);
	await next.click();
	expect(await names()).toEqual(["Custom 1", "Custom 2"]);
	await tell(["hot"]);
	expect(await names()).toEqual(["100%", "Custom 1", "Custom 2"]);
	await fits(content);
	for (let i = 0; i < 3; i++) {
		await tell([]);
		expect(await names()).toEqual(["Custom 1", "Custom 2"]);
		await tell(["hot"]);
		expect(await names()).toEqual(["100%", "Custom 1", "Custom 2"]);
	}
	await content.getByRole("button", { name: "Previous page", exact: true }).click();
	expect(await names()).toEqual(["Stock", "Cool", "Cooler"]);
	await tell([]);
	expect(await names()).toEqual(["Stock", "Cool", "Cooler", "100%"]);
});

test("a warning that comes or goes keeps the selected button", async ({ page }) => {
	await page.clock.install();
	const { content } = await openFan(page);
	const profile = name => content.getByRole("button", { name: new RegExp("^" + name + ",") });
	const tell = async change => {
		await page.evaluate(c => (window.fan.state = { ...window.fan.state, ...c }), change);
		await page.clock.runFor(2100);
	};
	await content.getByRole("button", { name: "Next page", exact: true }).click();
	await profile("Custom 1").focus();
	/* The words on the button change at the same moment. */
	await tell({ notices: ["hot"], applied: custom(1) });
	await expect(profile("Custom 1")).toBeFocused();
	await tell({ notices: [], applied: { stock: true } });
	await expect(profile("Custom 1")).toBeFocused();
	await content.getByRole("button", { name: "Remove Custom 2", exact: true }).focus();
	await tell({ notices: ["hot"] });
	await expect(content.getByRole("button", { name: "Remove Custom 2", exact: true })).toBeFocused();
	await tell({ notices: [] });
	/* A profile that moved to the next page leaves the selection on a button that cannot change the fan. */
	await content.getByRole("button", { name: "Previous page", exact: true }).click();
	await profile("100%").focus();
	await tell({ notices: ["hot"] });
	await expect(content.getByRole("button", { name: "Make your own", exact: true })).toBeFocused();
	expect(await sent(page)).toEqual([]);
});

test("a slow custom profile says that the headset may get warmer, and a faster one does not", async ({ page }) => {
	const { content } = await openFan(page, { applied: { points: COOL } });
	await content.getByRole("button", { name: "Make your own", exact: true }).click();
	const said = content.getByRole("status");
	const warmer = "Quiet, but the headset may get warmer.";
	await expect(said).not.toContainText(warmer);
	for (let i = 0; i < 3; i++) await content.getByRole("button", { name: "Next point", exact: true }).click();
	for (let i = 0; i < 10; i++) await content.getByRole("button", { name: "Point speed, less", exact: true }).click();
	await expect(said).toContainText(warmer);
	await expect(said).toContainText("From 80 °C the fan always runs at 80% or more.");
	await fits(content);
	await content.getByRole("button", { name: "One speed", exact: true }).click();
	await expect(said).not.toContainText(warmer);
	const slider = content.getByRole("slider", { name: "Speed", exact: true });
	await slider.fill("40");
	await expect(said).toContainText(warmer);
	await fits(content);
	await content.getByRole("button", { name: "Use this", exact: true }).click();
	await expect(said).toContainText(warmer);
	await fits(content);
});

test("every warning from the backend has words that fit", async ({ page }) => {
	const backend = readFileSync(resolve(root, "modules/fan/backend.py"), "utf8");
	const block = backend.slice(backend.indexOf("    found = {"), backend.indexOf("return [name for name"));
	const codes = [...block.matchAll(/^ {8}"([a-z_]+)":/gm)].map(m => m[1]);
	expect(codes.length).toBeGreaterThan(8);
	await page.clock.install();
	const { content } = await openFan(page);
	for (const code of codes) {
		await page.evaluate(c => (window.fan.state = { ...window.fan.state, notices: [c] }), code);
		await page.clock.runFor(2100);
		const alert = content.getByRole("alert");
		await expect(alert).toHaveAttribute("data-notice", code);
		const cut = await alert.evaluate(
			node =>
				[...node.children].filter(x => x.scrollHeight > x.clientHeight + 2 || x.scrollWidth > x.clientWidth + 1).length,
		);
		expect(cut, code).toBe(0);
	}
});

test("in German every page and every warning is whole", async ({ page }) => {
	await page.clock.install();
	const { panel, content } = await openFan(page, {}, { lang: "de" });
	const press = name => content.getByRole("button", { name, exact: true }).click();
	const alert = content.getByRole("alert");
	const whole = async what => {
		await fits(content);
		const cut = await content.evaluate(node =>
			[...node.querySelectorAll(".fan-words>div,.fan-label *,.fan-said,.fan-notice,.fan-notice *,.fan-turns,.fan-b")]
				.filter(e => e.scrollHeight > e.clientHeight + 2 || e.scrollWidth > e.clientWidth + 1)
				.map(e => [e.textContent, e.scrollWidth, e.clientWidth, e.scrollHeight, e.clientHeight].join(" ")),
		);
		expect(cut, what).toEqual([]);
	};
	const shot = name =>
		process.env.FRAMEY_SHOTS &&
		panel.screenshot({ path: resolve(process.env.FRAMEY_SHOTS, "fan-de-" + name + ".png") });
	await expect(content).toContainText("Lüfter bei 50%");
	await whole("the profiles");
	await shot("profiles");
	await press("Eigenes Profil");
	for (const kind of ["Fest", "Anstieg", "Kurve"]) {
		await press(kind);
		await whole(kind);
		await shot(kind);
	}
	await press("Zurück zu den Profilen");
	const say = async (what, change) => {
		await page.evaluate(c => (window.fan.state = { ...window.fan.state, ...c }), change);
		await page.clock.runFor(2100);
		await expect(alert).toContainText(what);
		await whole(what);
	};
	for (const key of Object.keys(german).filter(key => german[key + ".do"] && !key.startsWith("why.")))
		if (key !== "silent") await say(german[key], { notices: [key] });
	for (const key of Object.keys(german).filter(key => /^why\.(?!do$)\w+$/.test(key)))
		await say(german[key], {
			notices: ["fallback", "max"],
			applied: { stock: true, fallback: true, reason: key.slice(4) },
		});
	await shot("warning");
	expect(page.problems).toEqual([]);
});

test("choosing a profile shows it as switching until the fan really changed", async ({ page }) => {
	const { content } = await openFan(page);
	await page.evaluate(() => (window.fan.obey = false));
	await content.getByRole("button", { name: /^Cool,/ }).click();
	await expect(content.getByRole("button", { name: /^Cool,.*Switching/ })).toBeVisible();
	expect(await sent(page)).toEqual([["set", { points: COOL }]]);
	await page.evaluate(points => (window.fan.state = { ...window.fan.state, applied: { points } }), COOL);
	await expect(content.getByRole("button", { name: /^Cool,.*, On$/ })).toBeVisible({ timeout: 6000 });
	await expect(content.getByRole("button", { name: /^Stock,.*, On$/ })).toHaveCount(0);
});

test("a switch that fails says who controls the fan now", async ({ page }) => {
	await page.clock.install();
	const { content } = await openFan(page);
	await page.evaluate(() => (window.fan.obey = false));
	await content.getByRole("button", { name: /^Cool,/ }).click();
	await page.clock.runFor(16500);
	const said = page.getByText("The fan did not switch");
	await expect(said).toContainText("Valve's own control is running.");
	await expect(page.getByText("as before")).toHaveCount(0);
});

test("a fallback ends the switch at once and says so", async ({ page }) => {
	const { content } = await openFan(page);
	await page.evaluate(() => (window.fan.obey = false));
	await content.getByRole("button", { name: /^Cool,/ }).click();
	await page.evaluate(
		() => (window.fan.state = { ...window.fan.state, applied: { stock: true, fallback: true }, notices: ["fallback"] }),
	);
	await expect(content.getByRole("alert")).toContainText("Valve's own control is running", { timeout: 6000 });
	await expect(content.getByRole("button", { name: /Switching/ })).toHaveCount(0);
	await expect(content.getByRole("button", { name: /^Stock,.*, On$/ })).toBeVisible();
});

test("every reason for going back to Valve's control is told in words that fit", async ({ page }) => {
	const codes = [...fanSource.matchAll(/^\t"why\.(\w+)":/gm)].map(m => m[1]).filter(code => code !== "do");
	expect(codes.length).toBeGreaterThan(5);
	await page.clock.install();
	const { content } = await openFan(page);
	const told = new Set();
	const alert = content.getByRole("alert");
	for (const reason of codes) {
		await page.evaluate(
			r =>
				(window.fan.state = {
					...window.fan.state,
					applied: { stock: true, fallback: true, reason: r },
					notices: ["fallback", "max"],
				}),
			reason,
		);
		await page.clock.runFor(2100);
		await expect(alert).toContainText("Valve's own control is running.");
		told.add(await alert.textContent());
		await fits(content);
	}
	expect(told.size).toBe(codes.length);
	await page.evaluate(() => (window.fan.state.applied = { stock: true, fallback: true }));
	await page.clock.runFor(2100);
	await expect(alert).toContainText("Choose a profile to try again.");
});

test("a change that was interrupted does not just look like Stock", async ({ page }) => {
	const { content } = await openFan(page, { applied: { stock: true }, control: "valve", notices: ["changed"] });
	const alert = content.getByRole("alert");
	await expect(alert).toContainText("Your profile is not running");
	await expect(alert).toContainText("a change was interrupted");
	await fits(content);
});

test("a profile that no longer fits this SteamOS says what happened and that nothing is needed", async ({ page }) => {
	const { content } = await openFan(page, {
		applied: { stock: true, fallback: true, reason: "valve" },
		notices: ["fallback"],
	});
	const alert = content.getByRole("alert");
	await expect(alert).toContainText("This SteamOS has a new fan controller");
	await expect(alert).toContainText("Valve's own control is running.");
	await expect(alert).toContainText("Your profile comes back by itself");
	await expect(alert).not.toContainText(/choose/i);
	await fits(content);
	const note = page.getByRole("status").filter({ hasText: "This SteamOS has a new fan controller" });
	await expect(note).toHaveCount(1, { timeout: 9000 });
});

test("a new fan program of SteamOS is no alarm, and says that nothing is needed", async ({ page }) => {
	const { content } = await openFan(page, { control: "unsure", notices: ["unproven", "fallback"] });
	const alert = content.getByRole("alert");
	await expect(alert).toContainText("SteamOS has a new fan program");
	await expect(alert).toContainText("still checking that the fan follows the heat");
	await expect(alert).toContainText("There is nothing to do.");
	await expect(alert).not.toContainText("Nothing is controlling the fan");
	await expect(alert).not.toContainText("control is running");
	await expect(alert.locator(".fan-bad")).toHaveCount(0);
	await fits(content);
});

test("another profile than the last choice is said, with one thing to do", async ({ page }) => {
	const { content } = await openFan(page, { applied: { points: COOL }, control: "ours", notices: ["differs"] });
	await expect(content.getByRole("alert")).toContainText("Your last choice is not in use. Choose it again.");
	await fits(content);
});

test("a profile that cannot be told is not shown as Stock", async ({ page }) => {
	const { content } = await openFan(page, { applied: {}, control: "ours", notices: ["unclear"] });
	await expect(content.getByRole("alert")).toContainText("which profile is running");
	await expect(content.getByRole("button", { name: /, On$/ })).toHaveCount(0);
});

test("nothing can be chosen while the cooling part is missing", async ({ page }) => {
	const { content } = await openFan(page, { notices: ["removed"] });
	await expect(content.getByRole("alert")).toContainText("Install / Update in the Framey App");
	await content.getByRole("button", { name: /^Cool,/ }).click({ force: true });
	expect(await sent(page)).toEqual([]);
});

test("plus and minus change a value, dragging does too, and only Use this sends it", async ({ page }) => {
	const { content } = await openFan(page);
	await edit(content, "One speed");
	const slider = content.getByRole("slider", { name: "Speed", exact: true });
	await expect(slider).toHaveValue("98");
	await content.getByRole("button", { name: "Speed, less", exact: true }).click();
	await content.getByRole("button", { name: "Speed, less", exact: true }).click();
	await expect(slider).toHaveValue("96");
	await content.getByRole("button", { name: "Speed, more", exact: true }).click();
	await expect(slider).toHaveValue("97");
	const box = await slider.boundingBox();
	const y = box.y + box.height / 2;
	await drag(page, [box.x + box.width - 24, y], [box.x + box.width / 2, y]);
	const value = +(await slider.inputValue());
	expect(value).toBeGreaterThan(58);
	expect(value).toBeLessThan(70);
	expect(await sent(page)).toEqual([]);
	await content.getByRole("button", { name: "Use this", exact: true }).click();
	expect(await sent(page)).toEqual([["set", { floor: value, ceil: value, t0: 30, t1: 75, s: 0 }]]);
	await expect(content.getByRole("status")).toContainText("On");
});

test("values stop at the safe limits", async ({ page }) => {
	const { content } = await openFan(page, { applied: { floor: 30, ceil: 31, t0: 25, t1: 30, s: 0 } });
	await edit(content, "Rising");
	for (const name of ["Slowest, less", "Speeds up from, less", "Fastest by, less"])
		await content.getByRole("button", { name, exact: true }).click();
	for (let i = 0; i < 3; i++) await content.getByRole("button", { name: "Slowest, more", exact: true }).click();
	await content.getByRole("button", { name: "Use this", exact: true }).click();
	expect(await sent(page)).toEqual([["set", { floor: 33, ceil: 33, t0: 25, t1: 30, s: 0 }]]);
});

test("a curve point can be dragged or stepped, and never below 80% from 80 °C", async ({ page }) => {
	const { content } = await openFan(page, { applied: { points: COOL } });
	await content.getByRole("button", { name: "Make your own", exact: true }).click();
	const dot = n => content.locator("circle").nth(n);
	const middle = async n => {
		const b = await dot(n).boundingBox();
		return [b.x + b.width / 2, b.y + b.height / 2];
	};
	const [x, y] = await middle(4);
	await drag(page, [x, y], [x, y + 200]);
	await expect(content.getByText("Point 5 of 6", { exact: true })).toBeVisible();
	await content.getByRole("button", { name: "Point speed, less", exact: true }).click();
	await content.getByRole("button", { name: "Previous point", exact: true }).click();
	await expect(content.getByText("Point 4 of 6", { exact: true })).toBeVisible();
	await content.getByRole("button", { name: "Point speed, more", exact: true }).click();
	await content.getByRole("button", { name: "Point temperature, less", exact: true }).click();
	const third = await middle(2);
	await drag(page, third, [third[0], third[1] - 6]);
	await content.getByRole("button", { name: "Use this", exact: true }).click();
	const [[, request]] = await sent(page);
	expect(request.points[4]).toEqual([80, 78]);
	expect(request.points[3]).toEqual([69, 59]);
	expect(request.points[2][1]).toBeGreaterThan(47);
	expect(request.points.length).toBe(6);
});

test("moving a point past 80 °C keeps the whole curve allowed", async ({ page }) => {
	const { content } = await openFan(page, { applied: { points: COOL } });
	await content.getByRole("button", { name: "Make your own", exact: true }).click();
	for (let i = 0; i < 4; i++) await content.getByRole("button", { name: "Next point", exact: true }).click();
	for (let i = 0; i < 4; i++)
		await content.getByRole("button", { name: "Point temperature, more", exact: true }).click();
	const use = content.getByRole("button", { name: "Use this", exact: true });
	await expect(content.getByRole("status")).toContainText("at least 80% by 80 °C");
	await expect(use).toHaveAttribute("aria-disabled", "true");
	await use.click({ force: true });
	expect(await sent(page)).toEqual([]);
});

test("a saved profile is removed only after asking", async ({ page }) => {
	const { content } = await openFan(page);
	await content.getByRole("button", { name: "Next page", exact: true }).click();
	await content.getByRole("button", { name: "Remove Custom 1", exact: true }).click();
	expect(await sent(page)).toEqual([]);
	await fits(content);
	await content.getByRole("button", { name: "Keep it", exact: true }).click();
	await content.getByRole("button", { name: "Remove Custom 1", exact: true }).click();
	await content.getByRole("button", { name: "Remove", exact: true }).click();
	expect(await sent(page)).toEqual([["delete", "Custom 1"]]);
});

test("a lost backend is said plainly and does not blank the page", async ({ page }) => {
	const { content } = await openFan(page);
	await page.evaluate(() => (window.fan.reply = { error: "module crashed; try again in 5 s" }));
	await expect(content.getByRole("alert")).toContainText("Fan Control is not answering", { timeout: 6000 });
	await expect(content.getByRole("button", { name: /^Stock,/ })).toBeVisible();
	await page.evaluate(() => (window.fan.reply = null));
	await expect(content.getByRole("alert")).toHaveCount(0, { timeout: 6000 });
});

test("a serious fault is announced without opening the page, once", async ({ page }) => {
	await openFan(page, { control: "none", notices: ["lost", "removed"] });
	const note = page.getByRole("status").filter({ hasText: "Nothing is controlling the fan" });
	await expect(note).toHaveCount(1, { timeout: 9000 });
	await page.evaluate(() => (window.Framey.toggle ? (window.Framey.toggle(), window.Framey.toggle()) : 0));
	await page.waitForTimeout(500);
	await expect(note).toHaveCount(1);
});
