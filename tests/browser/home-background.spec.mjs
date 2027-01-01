/* The switch "Works in the background" on a plugin's own screen, in the real window: it fits beside all else that can
   stand there, with whole sentences. */
import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { backend, close, fits, instead, open, rebuilt, shot } from "./home-room.mjs";

test.afterEach(close);
const file = name => JSON.parse(readFileSync(resolve(import.meta.dirname, "../..", name), "utf8"));
const german = file("words/de.json");
const battery = file("catalog/index.json").plugins.find(x => x.id === "battery");
const NOTE = Object.values(file("decky_runtime/compat/reviewed.json").packages)
	.map(x => x.note)
	.toSorted((a, b) => b.length - a.length)[0];
const LATE = "Its helper waits for room. It starts by itself. A Made-up Plugin With A… and 4 more use the room.";
const works = { on: true, mb: 14 };
/* Which of Steam's pages it changes: the line that such a plugin adds. */
const in_steam = { changes: ["home", "library", "game", "menu"], lacks: ["/news"] };
const rights = {
	right: "service",
	does: battery.administrator.does,
	on: true,
	has: true,
	waits: "",
	wrong: "",
	own: false,
};
/* All pages that have a name here, and addresses that no Steam has. */
const many = {
	changes: ["home", "library", "search", "settings", "game", "menu", "achievements", "controls"],
	lacks: ["/library/downloads/made-up", "/news", "/friends/chat"],
};
const scripts = {
	state: "asked",
	text: "It wants to run its own code in Steam's windows. It waits for your answer.",
};
const yes = {
	state: "yes",
	text: "It may run its own code in Steam's windows. What that changed there stays until the headset restarts.",
};
const note = { decky_compat: { note: NOTE } };
const pages = (changes, lacks = []) => ({ background: true, in_steam: { changes, lacks } });
const KINDS = {
	on: { works },
	off: { works: { on: false } },
	waits: { works: { on: true }, late: LATE },
	decky: { works, background: true, decky_compat: { note: NOTE } },
	decky_waits: { works: { on: true }, late: LATE, decky_compat: { note: NOTE } },
	steam: { works, in_steam },
	decky_steam: { works, background: true, in_steam, decky_compat: { note: NOTE } },
	steam_waits: { works: { on: true }, late: LATE, in_steam },
	decky_steam_waits: { works: { on: true }, late: LATE, in_steam, decky_compat: { note: NOTE } },
	rights_steam: { works, administrator: rights, supported: true, in_steam },
	rights: { works, administrator: rights, supported: true },
	/* Without the switch: a Decky plugin that has no program of its own. */
	game: pages(["game"]),
	game_menu: pages(["game", "menu"]),
	home_library_menu: pages(["home", "library", "menu"]),
	game_lacks: pages(["game"], ["/news"]),
	note_game: { ...pages(["game"]), ...note },
	note_home: { ...pages(["home", "library", "menu"]), ...note },
	many: { ...pages(), in_steam: many },
	goes_on: { ...pages(), in_steam: { ...many, goes_on: true } },
	goes_on_note: { ...pages(), in_steam: { ...many, goes_on: true }, ...note },
	goes_on_switch: { works, in_steam: { ...in_steam, goes_on: true } },
	goes_on_asks: { works, in_steam: { ...many, goes_on: true }, scripts },
	goes_on_rights: { works, in_steam: { ...many, goes_on: true }, administrator: rights, supported: true },
	note_many: { ...pages(), in_steam: many, ...note },
	switch_many: { works, in_steam: many },
	asks_game: { works, ...pages(["game"]), scripts },
	allowed_many: { works, in_steam: many, scripts: yes },
	allowed_note: { works, in_steam: many, scripts: yes, ...note },
	asks_many: { works, in_steam: many, scripts },
	asks_note_many: { works, in_steam: many, scripts, ...note },
	asks_rights: { works, in_steam: many, scripts, administrator: rights, supported: true },
	asks_waits: { works: { on: true }, late: LATE, in_steam: many, scripts, ...note },
	/* The note goes only where a switch would be cut in half beside it. */
	rights_note: { background: true, administrator: rights, supported: true, ...note },
	rights_note_switch: { works, administrator: rights, supported: true, ...note },
	asks_rights_waits: { works: { on: true }, late: LATE, scripts, administrator: rights, supported: true, ...note },
	late_many: { ...pages(), late: LATE, in_steam: many },
	late_note: { ...pages(), late: LATE, in_steam: many, scripts, ...note },
};
/* Here it has room in both languages and sizes. */
const ALWAYS = new Set(
	"steam decky_steam steam_waits game game_menu home_library_menu game_lacks note_game note_home many note_many switch_many asks_game asks_many".split(
		" ",
	),
);
/* By hand: every combination of all that can stand there, or those whose name fits. FRAMEY_EVERY_CARD=. takes half an
   hour. */
if (process.env.FRAMEY_EVERY_CARD) {
	const sets = [
		{ none: {}, switch: { works }, background: { background: true } },
		{ "": {}, late: { late: LATE } },
		{ "": {}, note },
		{ "": {}, asks: { scripts }, allowed: { scripts: yes } },
		{ "": {}, rights: { administrator: rights, supported: true } },
		{ none: {}, game: pages(["game"]), home: pages(["home", "library", "menu"], ["/news"]), many: { in_steam: many } },
	];
	let all = { every: {} };
	for (const set of sets) {
		const next = {};
		for (const [a, one] of Object.entries(all))
			for (const [b, more] of Object.entries(set)) next[a + "_" + b] = { ...one, ...more };
		all = next;
	}
	const wanted = new RegExp(process.env.FRAMEY_EVERY_CARD);
	for (const [name, one] of Object.entries(all)) if (wanted.test(name)) KINDS[name] = one;
}

for (const code of ["en", "de"])
	for (const [width, height] of [
		[536, 561],
		[488, 493],
	])
		test(`in ${code} at ${width} x ${height}, it fits with whatever else is there`, async ({ page }) => {
			/* It only catches a hang: each card is opened by hand, and a busy computer takes 2 seconds for one. */
			test.setTimeout(10_000 + 5000 * Object.keys(KINDS).length);
			await open(page);
			if (code === "de") {
				await backend.call("fixture_language", [code, JSON.stringify(german)]);
				await page.evaluate(code => window.Framey._k("test-token").call("language_set", { code }), code);
				await rebuilt;
				await page.evaluate(() => window.Framey.open("#home"));
			}
			await page.setViewportSize({ width: width + 46, height: height + 46 });
			const tabs = page.locator(".fyh-tab"),
				wrong = {};
			for (const [kind, more] of Object.entries(KINDS)) {
				instead.list = async () => (await backend.call("list")).map(x => (x.id === "clock" ? { ...x, ...more } : x));
				await tabs.nth(1).click();
				await tabs.nth(0).click();
				await page.locator(".fyh-row .fyh-open").filter({ hasText: "Night Clock" }).click();
				/* A press on the row opens the page of a plugin that runs, and its card is behind that. */
				await page.locator(".fy-panel .fy-hd").nth(1).click();
				await page.locator(".fyh-back").click();
				if (more.works)
					await expect(page.locator(".fyh-goes [role=switch]")).toHaveAttribute("aria-checked", String(more.works.on));
				await shot(page, ["background", code, width, kind].join("-"));
				/* No text ends in the middle: what has no room is not there at all. The line about Steam's pages says fewer of
				   them then, and its end is what this Steam does not have. */
				const cut = await page.evaluate(() =>
					[...document.querySelectorAll(".fyh-about .fyh-text, .fyh-about .fyh-line, .fyh-about b")]
						.filter(e => {
							const room = e.closest(".fyh-about").getBoundingClientRect();
							return e.scrollHeight > e.clientHeight + 1 || e.getBoundingClientRect().bottom > room.bottom + 1;
						})
						.map(e => [e.textContent.slice(0, 60), e.scrollHeight, e.clientHeight].join(" ")),
				);
				if (kind === "rights_note") await expect(page.locator(".fyh-about > .fyh-ask")).toHaveCount(1);
				const line = page.locator(".fyh-about > .fyh-soft").filter({ hasText: /in Steam:/ });
				if (ALWAYS.has(kind)) await expect(line, kind).toHaveCount(1);
				if (/^goes_on(_note|_switch|_asks)?$/.test(kind))
					await expect(
						page.locator(".fyh-about > .fyh-soft").filter({ hasText: /did not end|endete nicht/ }),
						kind,
					).toHaveCount(1);
				if (ALWAYS.has(kind) && more.in_steam.lacks.length)
					await expect(line).toContainText(more.in_steam.lacks[0].slice(0, 10));
				const found = await fits(page).then(
					() => "",
					error => error.message.slice(0, 300),
				);
				if (found || cut.length) wrong[kind] = [found, ...cut];
				await page.locator(".fyh-back").click();
			}
			expect(wrong).toEqual({});
		});
