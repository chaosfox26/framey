"""A plugin inside Steam takes Steam's page away, and Framey's card names it and turns it off: Framey's real service, real
rooms, and the stand-in for Steam in a real browser. Every plugin here is made up.

Framey's guards catch a plugin's mistakes, so these plugins break Steam where no guard can help: they make a function of
Steam's give back something else, and then Steam's own drawing fails."""

import asyncio
import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import fy_rooms
import rooms_case
import steam_standin
import test_fy_steam_error as error_card
from decky_runtime.steam import decky_plugins
from inside_steam import framey_plugins, ready, rooms

GAME, HOME = "/library/app/700101", "/library/home"
START = "const steam = parent.steam, SP = parent.SteamClient;\n"
# A place on the page of every game.
OWN = START + "Framey.register({ start(page) { page.game(box => box.append('[%s]')); } });"
OWN_HOME = START + "Framey.register({ start(page) { page.home(box => box.append('[%s]')); } });"
# The same, and what a function of Steam's gives back can no longer be drawn.
OWN_BAD = (
    START
    + "Framey.register({ start(page) { page.game(box => box.append('[%s]')); (steam.bad ||= new parent.Set()).add('%s'); "
    + "steam.draw = () => steam.bad.size ? { no: 'drawing' } : null; }, dispose() { steam.bad.delete('%s'); } });"
)
DECKY_BAD = (
    rooms_case.PAGES_HEAD
    + """
const patch = D.afterPatch(steam, "draw", () => ({ no: "drawing" }));
const page = routerHook.addPatch("/library/app/:appid", tree => { tree.children; return tree; });
export default () => ({ onDismount() { patch.unpatch(); routerHook.removePatch("/library/app/:appid", page); } });
"""
)

# It changes nothing but a function of Steam's, on every page, in the way of Decky plugins.
DECKY_EVERYWHERE = (
    rooms_case.PAGES_HEAD
    + """
const patch = D.afterPatch(steam, "draw", () => ({ no: "drawing" }));
export default () => ({ onDismount() { patch.unpatch(); } });
"""
)
# It puts its own function in the place of Steam's, by hand. Framey sees nothing of that.
UNSEEN = (
    START
    + "const was = steam.draw; Framey.register({ start() { steam.draw = () => ({ no: 'drawing' }); }, dispose() { steam.draw = was; } });"
)
# The same, and it leaves that behind when it goes.
LEFT_BEHIND = (
    START
    + "Framey.register({ start() { steam.draw = () => ({ no: 'drawing' }); }, dispose() {} });"
)
# Its own part of the page fails, and Framey catches that.
CLUMSY = (
    START
    + "Framey.register({ start(page) { page.game(box => { throw new Error('made up'); }); } });"
)
# It takes the page away only a while after the page was drawn.
LATE = (
    START
    + "steam.bad ||= new parent.Set(); steam.draw = () => steam.bad.size ? { no: 'drawing' } : null; let on = true;"
    + "Framey.register({ start(page) { page.game(box => { setTimeout(() => { if (on) { steam.bad.add('%s'); steam.redraw(); } }, 1200); }); }, "
    + "dispose() { on = false; steam.bad.delete('%s'); } });"
)


class Page(error_card.SteamPage):
    """Steam's main page as Framey's own line sees it. Its error box is the one of the stand-in."""

    steam, case = None, None

    async def send(self, obj):
        text = obj["params"].get("expression", "")
        if self.steam and "ErrorBoundary" in text:
            self.box = await self.steam.asked("steam.text().includes('REPLACED BY AN ERROR')")
            if ".click()" in text and self.box:
                self.heals = False  # What becomes of it, the next look says.
                await self.steam.asked("steam.anewWindow(); 1")
        await super().send(obj)


@unittest.skipIf(steam_standin.missing(), "NOT RUN: " + steam_standin.missing())
class CardCase(error_card.Case):
    async def asyncSetUp(self):
        self.steam = await asyncio.to_thread(steam_standin.StandIn().__enter__)
        self.addCleanup(self.steam.__exit__)
        await super().asyncSetUp()
        self.part.STEAM_DRAWS = 0.4
        self.main = await self.attach("main", Page())
        self.main.probe = "object"
        self.main.steam = self.steam
        self.rooms = self.framey()
        for change in (
            mock.patch.object(ready, "READY", True),
            mock.patch.object(fy_rooms, "_kind", self.kind),
        ):
            change.start()
            self.addCleanup(change.stop)
        await self.ask("steam.lists = []; 1")
        await self.look()

    @property
    def host(self):
        return self.fy.host

    @staticmethod
    def kind(host, name):
        return {"decky": decky_plugins, "framey": framey_plugins}[name]

    def framey(self):
        """The rooms of this Framey, on the stand-in's page."""
        fy = self.host

        class Host(steam_standin.Host):
            __getattr__ = staticmethod(lambda name: getattr(fy, name))

        host = Host(**vars(self.steam.host()))
        made = rooms.Rooms(
            host,
            kinds=lambda name: self.kind(host, name),
            ready=True,
            times=rooms_case.QUICK,
            page=lambda all: next(
                (p for p in all if self.steam.is_page(p) and p["title"] == "SharedJSContext"), None
            ),
        )
        self.addAsyncCleanup(made.close)
        change = mock.patch.dict(fy_rooms._ROOMS, {fy: made})
        change.start()
        self.addCleanup(change.stop)
        return made

    async def look(self, times=1, page="main"):
        for _ in range(times):
            await self.part.look(self.host, page)

    async def ask(self, code):
        return await self.steam.asked(code)

    async def on(self, pid, code):
        """A plugin made for Framey, installed and turned on by a person who says yes."""
        code = code.replace("%s", pid)
        self.loader.plugin(
            pid, {"name": pid.title(), "steam": "steam.js"}, extra={"steam.js": code}
        )
        ask = (await self.fy.core("enable", pid))["ask"]
        self.assertEqual(
            await self.fy.core("enable", {"id": pid, "yes": ask["answer"]}), {"ok": True}
        )
        await fy_rooms.settled(self.host)
        self.assertIn(pid, self.rooms.state()["open"])

    async def decky(self, pid, code):
        """A Decky plugin, as its room gets it."""
        self.loader.plugin(pid, {"name": pid.title()})

        async def opening():
            return {
                "url": self.steam.serve(
                    pid + ".js", code % {"name": pid} if "%(name)s" in code else code
                )
            }

        self.host.use("fy_rooms")  # As whoever turns a plugin on does it.
        plugin = rooms.Plugin(pid, pid.title(), ("Your games",), False, opening)
        self.rooms.agree(plugin)
        self.assertEqual(await self.rooms.turn_on(plugin), {"on": True})

    async def goes(self, place):
        await self.ask("steam.way.push(%s); 1" % json.dumps(place))

    async def until(self, code, true=True):
        for _ in range(400):
            if (now := await self.ask(code)) == true:
                return
            await asyncio.sleep(0.05)
        self.fail("%s is %r. Steam shows %r" % (code, now, await self.ask("steam.text()")))

    async def fails(self):
        await self.until("steam.text().includes('REPLACED BY AN ERROR')")
        await self.look(2)


class RealPage(CardCase):
    async def test_a_plugin_made_for_framey_that_takes_the_page_of_a_game_away(self):
        await self.on("lamp", OWN_BAD)
        await self.goes(GAME)
        await self.fails()
        self.assertEqual(self.card()["steam"]["name"], "Lamp")
        await self.pressed("suspect_off")
        self.assertEqual(self.card()["problem"], "Lamp is off now.")
        self.assertEqual(await self.ask("steam.text().trim()"), "Play  Notes")
        self.assertEqual((self.off(), self.rooms.state()["open"]), (["lamp"], []))

    async def test_one_that_fails_on_one_page_only(self):
        await self.on("lamp", OWN_BAD)
        await self.goes("/search")
        await self.until("steam.text().includes('found')")
        await self.look(3)
        self.assertFalse(self.shows())
        await self.goes(GAME)
        await self.fails()
        self.assertEqual(self.card()["steam"]["name"], "Lamp")

    async def test_it_stays_off_in_the_next_framey(self):
        await self.on("lamp", OWN_BAD)
        await self.on("sun", OWN)
        self.fy.use("fy_way_out").state(self.host).changed = ["lamp"]
        await self.goes(GAME)
        await self.fails()
        await self.pressed("suspect_off")
        self.assertEqual(self.off(), ["lamp"])
        await self.rooms.close()
        self.rooms = self.framey()
        await fy_rooms.follow(self.host)
        await fy_rooms.settled(self.host)
        self.assertEqual(self.rooms.state()["open"], ["sun"])
        await self.goes(HOME)
        await self.goes(GAME)
        await self.until("steam.text().includes('[sun]')")
        self.assertFalse(await self.ask("steam.text().includes('[lamp]')"))

    async def test_a_decky_plugin(self):
        await self.decky("clock", DECKY_BAD)
        await self.goes(GAME)
        await self.fails()
        self.assertEqual(self.card()["steam"]["name"], "Clock")
        await self.pressed("suspect_off")
        self.assertEqual(self.card()["problem"], "Clock is off now.")
        self.assertEqual(await self.ask("steam.text().trim()"), "Play  Notes")

    async def test_of_two_the_one_that_changes_the_page_shown(self):
        await self.on("sun", OWN_HOME)
        await self.on("lamp", OWN_BAD)
        await self.goes(GAME)
        await self.fails()
        self.assertEqual(
            await self.rooms.signs(), {"lamp": {"here": True, "failed": False, "touches": False}}
        )
        self.assertEqual(self.card()["steam"]["name"], "Lamp")

    async def test_an_error_of_steam_s_own_with_an_innocent_plugin_open(self):
        await self.on("lamp", OWN)
        await self.goes(GAME)
        await self.until("steam.text().includes('[lamp]')")
        await self.goes(HOME)
        await self.until("steam.text()", "home")
        await self.look()
        await self.ask("steam.badDays = 9; steam.way.push('/settings'); 1")
        await self.fails()
        self.assertFalse(self.shows())
        self.assertEqual(self.off(), [])

    async def test_beside_one_that_changes_all_pages_the_innocent_one_is_not_named(self):
        await self.on("lamp", OWN)
        await self.decky("clock", DECKY_EVERYWHERE)
        await self.goes(GAME)
        await self.fails()
        self.assertEqual(self.card()["steam"]["name"], "")

    async def test_a_mistake_that_framey_caught_does_not_name_the_one_that_made_it(self):
        await self.on("lamp", CLUMSY)
        await self.goes(GAME)
        await self.until("steam.text().includes('Play')")
        await self.goes(HOME)
        await self.on("sun", OWN_BAD)
        await self.goes(GAME)
        await self.fails()
        signs = await self.rooms.signs()
        self.assertTrue(signs["lamp"]["failed"] and not signs["sun"]["failed"], signs)
        self.assertEqual(self.card()["steam"]["name"], "")

    async def test_a_page_that_steam_leaves_by_itself_was_not_drawn_anew(self):
        """If Steam has another answer to an empty address one day, the search must not take that for its proof."""
        await self.on("lamp", OWN)
        await self.goes(GAME)
        await self.ask(
            "steam.way.listen(at => at.pathname.startsWith('/framey') && steam.way.replace('/library/home')); 1"
        )
        self.assertFalse(await self.rooms.draw_anew())

    async def test_signs_stay_right_while_steam_has_no_list_of_pages(self):
        await self.on("lamp", OWN)
        await self.goes(GAME)
        await self.until("steam.text().includes('[lamp]')")
        await self.ask("steam.breakDown(); 1")
        await self.until("steam.text()", "Something went wrong")
        self.assertTrue((await self.rooms.signs())["lamp"]["here"])

    async def test_a_page_that_does_not_answer_leaves_what_is_known(self):
        await self.on("lamp", OWN)
        await self.goes(GAME)
        for _ in range(400):
            if self.rooms.changes("lamp"):
                break
            await asyncio.sleep(0.05)
        with mock.patch.object(self.rooms._line, "run", side_effect=asyncio.TimeoutError):
            self.assertEqual(
                await self.rooms.signs(),
                {"lamp": {"here": False, "failed": False, "touches": True}},
            )


class Search(CardCase):
    """Nobody can be named, and one press finds out: on the real page, which has to be drawn anew for that."""

    async def searched(self, *pids):
        await self.goes(GAME)
        await self.fails()
        self.assertEqual(self.card()["steam"]["name"], "")
        await self.pressed("suspect_search")
        for _ in range(1200):
            if not self.part.state(self.host).acting:
                break
            await asyncio.sleep(0.05)
        self.assertEqual(self.off(), sorted(pids))
        await fy_rooms.settled(self.host)

    async def test_the_plugin_at_fault_stays_off_and_the_innocent_one_works_again(self):
        await self.on("ant", OWN)
        await self.on("bee", OWN_BAD)
        await self.on("cat", OWN)
        await self.searched("bee")
        self.assertEqual(
            self.card()["problem"], "Bee was the cause and is off now."
        )
        self.assertEqual(self.rooms.state()["open"], ["ant", "cat"])
        await self.goes(HOME)
        await self.goes(GAME)
        await self.until("steam.text().includes('[ant]') && steam.text().includes('[cat]')")
        self.assertEqual(await self.ask("steam.way.location.pathname"), GAME)

    async def test_two_at_once(self):
        await self.on("ant", OWN_BAD)
        await self.on("bee", OWN)
        await self.on("cat", OWN_BAD)
        await self.searched("ant", "cat")
        self.assertIn("were the cause and are off now", self.card()["problem"])
        await self.until(
            "steam.text().trim().startsWith('Play') && !steam.text().includes('ERROR')"
        )

    async def test_one_whose_change_framey_does_not_see_is_found_after_the_named_one(self):
        await self.on("ant", OWN)
        await self.on("bee", UNSEEN)
        await self.goes(GAME)
        await self.fails()
        self.assertEqual(self.card()["steam"]["name"], "Ant")
        await self.pressed("suspect_off")
        self.assertIn("still there", self.card()["problem"])
        self.assertTrue(self.card()["steam"].get("search"), "Ant stays off for nothing")
        await self.pressed("suspect_search")
        for _ in range(1200):
            if not self.part.state(self.host).acting:
                break
            await asyncio.sleep(0.05)
        self.assertEqual((self.off(), self.card()["steam"]["name"]), (["bee"], "Bee"))

    async def test_an_error_that_comes_late_is_put_on_the_right_one(self):
        """While Bee's error was still on its way, Ant was turned on again."""
        await self.on("ant", OWN)
        await self.on("bee", LATE)
        await self.searched("bee")

    async def test_the_line_to_the_rooms_breaks_in_the_middle(self):
        """Then Framey cannot close the rooms for a moment, so Bee may not be found. But the search ends, no other one stays
        off, and all that are on work again."""
        await self.on("ant", OWN)
        await self.on("bee", OWN_BAD)
        await self.on("cat", OWN)
        real, broke = self.rooms.turn_off, []

        async def turn_off(pid):
            await real(pid)
            if not broke:
                broke.append(pid)
                await self.rooms._line.close()

        with mock.patch.object(self.rooms, "turn_off", turn_off):
            await self.goes(GAME)
            await self.fails()
            await self.pressed("suspect_search")
            for _ in range(1200):
                if not self.part.state(self.host).acting:
                    break
                await asyncio.sleep(0.05)
        self.assertFalse(self.part.state(self.host).acting)
        self.assertEqual(broke, ["ant"])
        self.assertIn(self.off(), ([], ["bee"]), self.card())
        on = [pid for pid in ("ant", "bee", "cat") if pid not in self.off()]
        for _ in range(400):
            if self.rooms.state()["open"] == on:
                break
            await asyncio.sleep(0.05)
        self.assertEqual(self.rooms.state()["open"], on, self.card())
        print("SAID", self.card()["problem"], self.off())

    async def test_one_that_leaves_its_damage_behind_is_not_called_innocent(self):
        await self.on("ant", OWN)
        await self.on("bee", LEFT_BEHIND)
        await self.on("cat", OWN)
        await self.searched()
        self.assertNotIn("not the cause", self.card()["problem"])
        self.assertIn("also without the plugins", self.card()["problem"])

    async def test_an_error_of_steam_s_own(self):
        """It is there without the plugins as well, so they come back."""
        await self.on("ant", OWN)
        await self.on("bee", OWN)
        await self.ask("steam.draw = () => ({ no: 'drawing' }); 1")
        await self.searched()
        self.assertIn("in this part of Steam. All of them are on again.", self.card()["problem"])
        self.assertEqual(self.rooms.state()["open"], ["ant", "bee"])


if __name__ == "__main__":
    unittest.main()
