"""Steam's error card never points at one plugin alone while another could have done it just as well, and its search ends
whatever happens, with everybody on again who was on before.

Steam's page is made up here, as in test_fy_card_search.py. The same on a real page: test_rooms_error_card.py."""

import asyncio
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import fy_rooms
import jharness as H
from test_fy_card_search import SearchCase
from test_fy_error_card_rooms import HERE_NOW, TOUCHES, RoomCase

NO_SIGN = {}


class Named(RoomCase):
    def names(self):
        return self.card()["steam"]["name"]

    async def test_a_script_in_that_page_may_have_done_it_too(self):
        """Framey cannot see what a script changes there."""
        await self.in_steam(sun=HERE_NOW)
        await self.error("clock")
        self.assertEqual(self.names(), "")
        self.assertIn("cannot tell which one", self.card()["problem"])
        self.assertTrue(self.card()["steam"]["search"])

    async def test_so_may_one_that_keeps_something_changed_on_every_page(self):
        await self.in_steam(clock=TOUCHES, sun=HERE_NOW)
        await self.breaks()
        self.assertEqual(self.names(), "")

    async def test_one_mistake_long_ago_speaks_against_nobody(self):
        """Framey caught that one, so it took nothing of Steam's away."""
        await self.in_steam(clock=HERE_NOW, sun={**HERE_NOW, "failed": True})
        await self.breaks()
        self.assertEqual(self.names(), "")

    async def test_with_another_one_open_the_card_says_that_it_cannot_tell(self):
        """That one may have changed Steam in a way that Framey does not see."""
        await self.in_steam(clock=HERE_NOW, sun=NO_SIGN)
        self.rooms.said = {"clock": HERE_NOW}
        await self.breaks()
        self.assertEqual(self.names(), "Clock")
        self.assertIn("Framey cannot tell which one.", self.card()["problem"])

    async def left(self, leaves):
        await self.in_steam(clock=HERE_NOW, sun=HERE_NOW)
        await self.look()
        self.main.box = True
        await leaves()
        await self.look(2)

    async def test_of_two_one_is_turned_off_just_after_the_error(self):
        """Steam's box stays, so this look says nothing about the one that is left."""
        await self.left(lambda: self.fy.core("disable", "clock"))
        self.assertFalse(self.shows())

    async def test_of_two_one_is_removed_just_after_the_error(self):
        await self.left(lambda: self.fy.core("uninstall", "clock"))
        self.assertFalse(self.shows())

    async def test_of_two_one_is_being_updated_or_was_stopped_just_after_the_error(self):
        """It has no room at this moment, but it is on."""
        await self.left(lambda: self.rooms.turn_off("clock"))
        self.assertEqual(self.names(), "")
        self.assertTrue(self.card()["steam"]["search"])


class Ends(SearchCase):
    async def test_and_after_it_was_turned_off_in_vain_the_other_one_is_found(self):
        await self.in_steam(clock=HERE_NOW, sun=NO_SIGN)
        self.rooms.said = {"clock": HERE_NOW}
        self.main.box = True
        await self.look(2)
        self.main.bad = lambda: "sun" not in self.off()
        await self.pressed("suspect_off")
        self.assertIn("still there", self.card()["problem"])
        self.assertTrue(self.card()["steam"].get("search"), "Clock would stay off for nothing")
        await self.pressed("suspect_search")
        self.assertTrue(await H.settle(lambda: not self.part.state(self.host).acting, 60))
        self.assertEqual(self.off(), ["sun"])

    async def test_a_room_that_never_comes_to_an_end_does_not_hold_it_up(self):
        await self.open("ant", "bee", bad=lambda on: "bee" in on)
        fy_rooms._job(self.host, asyncio.get_running_loop().create_future())
        with mock.patch.object(self.search, "ROOM", 0.05, create=True):
            await self.searched()
        self.assertEqual(self.off(), ["bee"])

    async def test_a_page_that_stops_answering_ends_it(self):
        """The headset sleeps, or Steam is stuck."""
        await self.open("ant", "bee", bad=lambda on: "bee" in on)
        real = self.part.ask

        async def ask(host, page, script):
            return None if self.did else await real(host, page, script)

        with mock.patch.object(self.part, "ask", ask):
            await self.searched()
        self.assertEqual((self.off(), self.did), ([], [("disable", "ant"), ("enable", "ant")]))
        self.assertEqual(self.card()["problem"], "Framey could not find out which plugin it is.")

    async def test_two_that_fail_only_together(self):
        await self.open("ant", "bee", "cat", bad=lambda on: {"ant", "bee"} <= on)
        await self.searched()
        self.assertEqual(len(self.off()), 1)
        self.assertIn(self.off()[0], ("ant", "bee"))

    async def test_wherever_framey_ends_the_next_one_has_them_on(self):
        """Before each step, one after another, until a search came through."""
        step, last = 0, False
        await self.open("ant", "bee", "cat", bad=lambda on: "bee" in on)
        await self.pressed("card_later")
        while not last:
            case = self.part.new_case(
                self.host, "main", {p: HERE_NOW for p in ("ant", "bee", "cat")}
            )
            state = self.part.state(self.host)
            state.case, self.main.box, state.acting = case, True, False
            state.pages["main"] = self.part.Page(
                id=self.part.target(self.host, "main"), watched=True
            )
            count, real_core, real_look = 0, self.fy.core, self.part.refreshed

            def here():
                nonlocal count
                count += 1
                if count > step:
                    raise asyncio.CancelledError

            async def core(method, arg=None):
                here()
                out = await real_core(method, arg)
                here()
                return out

            async def look(*arg):
                here()
                return await real_look(*arg)

            self.fy.core = core
            last = True
            with mock.patch.object(self.part, "refreshed", look):
                try:
                    await self.part.sought(self.host, state, case)
                except asyncio.CancelledError:
                    last = False
            self.fy.core = real_core
            if not last:
                self.fy.STEAM_ERROR = None
                await self.part.settle(self.host)
                await self.jobs()
            with self.subTest(step=step):
                self.assertIn(self.off(), ([], ["bee"]))
                self.assertIsNone(self.file())
            for pid in self.off():
                await self.fy.core("enable", pid)
            await self.jobs()
            step += 1
        self.assertGreater(step, 12)

    async def test_an_error_that_is_there_without_the_one_it_came_back_with_blames_nobody(self):
        """It came late, from one that is on. Whoever was just turned on has nothing to do with it."""
        await self.open("ant", "bee", bad=lambda on: True)
        drawn = iter([True, False])  # It stays at first, and goes when Ant is off.
        self.main.bad = lambda: next(drawn, True)
        await self.searched()
        self.assertEqual(self.did[:3], [("disable", "ant"), ("enable", "ant"), ("disable", "ant")])
        self.assertEqual(self.off(), [])
        self.assertEqual(self.card()["problem"], "Framey could not find out which plugin it is.")


if __name__ == "__main__":
    unittest.main()
