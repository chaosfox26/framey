"""Plugins made for Framey that work inside Steam with their steam.js: a place on the page of a game and a tab in the side
menu. On the stand-in for Steam, with the real React, in a real browser. Every plugin here is made up."""

import asyncio
import json
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
import fy_pkg  # noqa: E402
import rooms_case  # noqa: E402
import steam_standin  # noqa: E402

START = """
const page = parent.steam, said = page.said ||= [];
Framey.register({
    async start(steam, api) { %s },
    dispose() { said.push("bye " + %r); },
});
"""
BADGE = """
page.away_%(name)s = steam.game((box, game) => {
    const mark = document.createElement("u");
    mark.textContent = "[%(name)s" + (game.id - 700100) + "]";
    mark.addEventListener("click", () => said.push("pressed " + game.name));
    box.append(mark);
    return () => said.push("tidy %(name)s");
});
"""
TAB = """
let n = 0;
page.tab_%(name)s = steam.tab({ id: "main", title: "Title %(name)s", icon: "%(name)s", draw(box) {
    const more = box.ownerDocument.createElement("button");
    more.textContent = "pressed " + n;
    more.onclick = () => { more.textContent = "pressed " + ++n; };
    box.append(more);
    return () => said.push("tidy tab");
} });
"""


class OwnPlugins(rooms_case.GameCase):
    async def own(self, pid, start):
        return await self.on(pid, START % (start, pid), kind="framey")

    async def own_on(self, pid, start):
        self.assertEqual(await self.own(pid, start), {"on": True})

    async def has(self, what, value, seconds=8):
        end = asyncio.get_running_loop().time() + seconds
        while (now := await self.ask("steam.bar.%s ?? null" % what)) != value:
            self.assertLess(asyncio.get_running_loop().time(), end, "%s is %r" % (what, now))
            await asyncio.sleep(0.05)

    async def quiet(self):
        self.assertEqual(await self.ask("[steam.heard, steam.reports]"), [[], []])

    async def test_a_place_on_the_page_of_a_game_beside_a_decky_plugin(self):
        await self.own_on("a", BADGE % {"name": "a"})
        self.assertNotIn("decky", self.rooms._taught, "nothing of Decky came to the page")
        await self.ready()
        await self.open()
        await self.shows("Play [a1] Notes")
        self.assertEqual(await self.on("b", rooms_case.badge("b")), {"on": True})
        await self.open()  # A page that is open gets a second plugin when it is opened next.
        await self.shows("Play [b][a1] Notes")
        await self.open(700102)
        await self.shows("Play [b][a2] Notes")
        self.assertIn("tidy a", await self.ask("steam.said"))
        await self.ask("steam.said.length = 0")
        await self.ask("steam.away_a(); 1")  # The plugin takes it away by itself.
        await self.shows("Play [b] Notes")
        await self.rooms.turn_off("a")
        self.assertEqual(await self.ask("steam.said"), ["tidy a", "bye a"])
        await self.rooms.turn_off("b")
        await self.shows("Play  Notes")
        await self.quiet()

    async def test_it_goes_with_its_plugin_and_tidies_up_first(self):
        await self.own_on("a", BADGE % {"name": "a"})
        await self.ready()
        await self.open()
        await self.shows("Play [a1] Notes")
        await self.rooms.close()  # Framey ends.
        await self.shows("Play  Notes")
        self.assertEqual(await self.ask("steam.said"), ["tidy a", "bye a"])
        self.assertEqual(await self.ask("document.querySelectorAll('iframe').length"), 0)
        await self.quiet()

    async def test_a_tab_in_the_side_menu(self):
        await self.own_on("a", TAB % {"name": "a"})
        await self.ask("steam.bar.open(false)")
        await self.ask("steam.bar.open(true)")
        await self.has("buttons()", "S* H a")
        await self.ask("steam.bar.press('a')")
        await self.has("shows()", "Title apressed 0")
        await self.ask("steam.bar.press('pressed 0')")
        await self.has("shows()", "Title apressed 1")
        await self.ask("steam.tab_a(); 1")
        await self.has("buttons()", "S* H")
        self.assertEqual(await self.ask("steam.bar.strange()"), 0)
        await self.rooms.turn_off("a")
        self.assertEqual(await self.ask("steam.said"), ["tidy tab", "bye a"])
        await self.quiet()

    async def test_a_place_on_steams_home_page(self):
        await self.go("/settings")
        for name in "ab":
            await self.own_on(
                name,
                "page.home_%s = steam.home(box => { box.append('[%s]'); return () => said.push('tidy %s'); });"
                % (name, name, name),
            )
        await self.ready()
        await self.go("/library/home")
        await self.shows("home[b][a]")
        await self.ask("steam.redrawHome(); 1")
        await self.shows("home[b][a]")
        await self.ask("steam.home_a(); 1")
        await self.shows("home[b]")
        await self.rooms.turn_off("b")
        await self.shows("home")
        self.assertEqual(await self.ask("steam.said"), ["tidy a", "tidy b", "bye b"])
        await self.quiet()

    async def test_a_tab_in_steams_library(self):
        await self.go("/settings")
        tab = "page.lib_%s = steam.library({ id: 'my tab', title: '%s', draw(box) { box.append('mine %s'); return () => said.push('tidy %s'); } });"
        for name in "ab":
            await self.own_on(name, tab % (name, name.upper(), name, name))
        await self.ready()
        await self.go("/library/tab/AllGames")
        await self.shows("All* Here A B 3 games")
        await self.ask("steam.pressTab('B'); 1")
        await self.shows("All Here A B* mine b")
        await self.ask("steam.redrawLibrary(); 1")
        await self.shows("All Here A B* mine b")
        self.assertEqual(await self.ask("steam.way.location.pathname"), "/library/tab/framey-b-my_tab")
        await self.rooms.turn_off("b")  # Its tab is open meanwhile.
        await self.shows("All* Here A 3 games")
        self.assertEqual(await self.ask("steam.said"), ["tidy b", "bye b"])
        await self.go("/settings")
        await self.rooms.turn_off("a")
        await self.go("/library/tab/AllGames")
        await self.shows("All* Here 3 games")
        await self.quiet()

    async def test_places_that_steam_does_not_have_any_more(self):
        """The plugin goes on, and the report says what it does not get."""
        self.other = await asyncio.to_thread(steam_standin.StandIn("other pages").__enter__)
        self.addCleanup(self.other.__exit__)
        self.steam = self.other
        self.rooms = self.framey()
        await self.go("/settings")
        await self.own_on(
            "a",
            "steam.home(() => said.push('never')); steam.library({ id: 'x', title: 'X', draw() {} });"
            + BADGE % {"name": "a"},
        )
        await self.ready()
        await self.go("/library/home")
        await self.shows("another home")
        await self.go("/library/tab/AllGames")
        await self.shows("another library")
        await self.open()
        await self.shows("Play [a1] Notes")
        await self.look()
        self.assertEqual(
            sorted(self.note("a")["missing"]),
            ["the games on Steam's home page", "the tabs of Steam's library"],
        )
        await self.quiet()

    async def test_the_example(self):
        folder = Path(__file__).resolve().parents[1] / "examples/inside-steam"
        about = json.loads((folder / "plugin.json").read_text())
        self.assertTrue(fy_pkg.normalize_manifest(about)["ok"])
        code = (folder / about["steam"]).read_text()
        self.assertEqual(await self.on("inside-steam", code, kind="framey"), {"on": True})
        await self.ready()
        await self.open()
        await self.shows("Play Inside Steam says hello to Invented Game A Notes")
        await self.go("/library/home")
        await self.shows("homeInside Steam is on your home page")
        await self.go("/library/tab/framey-inside-steam-main")
        await self.shows("All Here Inside Steam* A tab of a plugin in your library")
        await self.ask("steam.bar.open(false)")
        await self.ask("steam.bar.open(true)")
        await self.has("buttons()", "S* H IS")
        await self.ask("steam.bar.press('IS')")
        await self.has("shows()", "Inside SteamPages of games opened: 1Say hello")
        await self.rooms.turn_off("inside-steam")
        await self.quiet()

    async def test_what_cannot_be_drawn_vanishes_alone(self):
        bad = (
            "steam.game(box => { box.append('half'); throw new Error('made up'); });"
            "steam.game(async box => { box.append('later'); throw new Error('made up'); });"
            "steam.game(() => () => { throw new Error('made up'); });"
        )
        await self.own_on("a", bad + BADGE % {"name": "a"})
        await self.ready()
        await self.open()
        await self.shows("Play [a1] Notes")
        await self.look()
        self.assertEqual(self.note("a")["failures"], {"part": 2})
        await self.open(700102)
        for _ in range(3):  # It goes on failing, so its changes are taken away, and it stays on.
            await self.open(700101)
        await self.shows("Play  Notes")
        await self.look()
        self.assertEqual(self.note("a")["why"], "kept failing")
        await self.rooms.turn_off("a")
        await self.quiet()

    async def test_a_box_that_takes_its_own_place_away_and_then_breaks(self):
        bad = "const off = steam.game(() => () => { said.push('tidy'); off(); throw new Error('made up'); });"
        await self.own_on("a", bad + BADGE % {"name": "a"})
        await self.ready()
        await self.open()
        await self.shows("Play [a1] Notes")
        await self.open(700102)
        await self.shows("Play [a2] Notes")
        self.assertEqual((await self.ask("steam.said")).count("tidy"), 1)
        await self.quiet()

    async def test_a_file_that_is_not_for_this_does_not_start(self):
        for code in ("1", "Framey.register({})", "nothing.like.that()", "a b c"):
            with self.subTest(code):
                said = await self.on("a", code, kind="framey")
                self.assertEqual((said["on"], said["code"]), (False, "did not start"))
        await self.quiet()

    async def test_one_that_freezes_steam_is_ended_and_runs_no_more(self):
        await self.own_on("a", BADGE % {"name": "a"} + "page.freeze = () => { for (;;); };")
        await self.ready()
        await self.open()
        await self.shows("Play [a1] Notes")
        await self.start_calling("setTimeout(() => steam.freeze(), 100)")
        await self.gone("a")
        self.assertEqual(self.off("a"), "froze")
        await self.shows("Play  Notes")
        self.assertEqual(await self.ask("steam.said ?? []"), [])


del rooms_case.GameCase, rooms_case.RoomsCase

if __name__ == "__main__":
    unittest.main()
