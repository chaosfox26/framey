"""Steam's error card and plugins that run inside Steam: whom it names, whom it never names, and what its button does.

The whole way through Framey's real service. What Steam's page says of its rooms is made up here; test_rooms_error_card.py
asks a real page."""

import asyncio
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import fy_rooms
import test_fy_steam_error as error_card
from inside_steam import ready
from test_decky_rooms_in_step import Kept

PART = "Framey.register({ start(steam) { steam.game(box => box.append('made up')); } });"
HERE_NOW = {"here": True, "failed": False, "touches": False}
FAILED = {"here": False, "failed": True, "touches": False}
TOUCHES = {"here": False, "failed": False, "touches": True}


class Said(Kept):
    """Rooms without a page, and what the page would say of each."""

    said, asked = {}, 0

    async def signs(self):
        self.asked += 1
        if isinstance(self.said, Exception):
            raise self.said
        return {pid: it for pid, it in self.said.items() if pid in self._open}

    async def turn_off(self, pid):
        await super().turn_off(pid)
        self._open.discard(pid)


class RoomCase(error_card.Case):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.rooms = Said(self.host, lambda pid: None)
        for change in (
            mock.patch.dict(fy_rooms._ROOMS, {self.host: self.rooms}),
            mock.patch.object(ready, "READY", True),
        ):
            change.start()
            self.addCleanup(change.stop)

    @property
    def host(self):
        return self.fy.host

    async def look(self, times=1, page="main"):
        """As fy_session does it, with the host. The rooms are kept under that."""
        for _ in range(times):
            await self.part.look(self.host, page)

    async def jobs(self):
        self.assertTrue(await error_card.H.settle(lambda: not fy_rooms._JOBS.get(self.host)))

    async def in_steam(self, **signs):
        """These plugins have a room, and the page would say this of each."""
        for pid in signs:
            self.loader.plugin(
                pid, {"name": pid.title(), "steam": "steam.js"}, extra={"steam.js": PART}
            )
            ask = (await self.fy.core("enable", pid))["ask"]
            await self.fy.core("enable", {"id": pid, "yes": ask["answer"]})
        await self.jobs()
        self.assertEqual(sorted(self.rooms.on()), sorted(signs))
        self.rooms.said = signs

    async def breaks(self):
        await self.look()
        self.main.box = True
        await self.look(2)


class Names(RoomCase):
    async def test_the_one_that_changes_this_page_of_steam_is_named_and_turned_off(self):
        await self.in_steam(clock=HERE_NOW)
        await self.breaks()
        self.assertEqual(self.card()["steam"]["name"], "Clock")
        self.assertIn("Only Clock puts something into this part of Steam.", self.card()["problem"])
        await self.pressed("suspect_off")
        self.assertEqual((self.off(), self.rooms.on()), (["clock"], []))
        self.assertEqual(self.card()["problem"], "Clock is off now.")

    async def test_an_innocent_plugin_that_is_only_open_is_named_nowhere(self):
        """A sign is needed. Its room alone is none."""
        await self.in_steam(clock={"here": False, "failed": False, "touches": False})
        self.rooms.said = {}
        await self.breaks()
        self.assertFalse(self.shows())
        self.assertEqual(self.rooms.asked, 1)

    async def test_of_two_the_one_that_changes_the_page_now_shown_comes_first(self):
        await self.in_steam(clock=TOUCHES, sun=HERE_NOW)
        await self.breaks()
        self.assertEqual(self.card()["steam"]["name"], "")
        self.assertIn("cannot tell which one: Sun, Clock.", self.card()["problem"])

    async def test_also_beside_a_script_and_beside_one_that_changed_lately(self):
        await self.in_steam(sun=HERE_NOW)
        self.fy.use("fy_way_out").state(self.fy).changed = ["clock"]
        await self.error("clock")
        self.assertEqual(self.card()["steam"]["name"], "Clock")
        self.assertIn("Only Clock has changed lately.", self.card()["problem"])

    async def test_of_two_that_change_it_the_one_that_has_failed_comes_first(self):
        """One that has only failed is not in the list: Framey caught that, so Steam's page did not go by it."""
        await self.in_steam(clock=HERE_NOW, sun={**HERE_NOW, "failed": True}, tea=FAILED)
        await self.breaks()
        self.assertEqual(self.card()["steam"]["name"], "")
        self.assertIn("cannot tell which one: Sun, Clock.", self.card()["problem"])

    async def test_of_two_that_change_it_the_only_one_that_changed_lately(self):
        await self.in_steam(clock=HERE_NOW, sun=HERE_NOW)
        self.fy.use("fy_way_out").state(self.fy).changed = ["sun"]
        await self.breaks()
        self.assertEqual(self.card()["steam"]["name"], "Sun")
        self.assertIn("Only Sun has changed lately.", self.card()["problem"])

    async def test_without_a_difference_nobody_is_named_and_the_likely_ones_are_first(self):
        await self.in_steam(apple=TOUCHES, clock=HERE_NOW, sun=HERE_NOW)
        await self.breaks()
        self.assertEqual(self.card()["steam"]["name"], "")
        self.assertIn("cannot tell which one: Clock, Sun, Apple.", self.card()["problem"])

    async def test_the_rooms_are_asked_once_for_an_error_and_not_while_steam_is_well(self):
        await self.in_steam(clock=HERE_NOW)
        await self.look(5)
        self.assertEqual(self.rooms.asked, 0)
        self.main.box = True
        await self.look(5)
        self.assertEqual(self.rooms.asked, 1)

    async def test_an_error_in_the_bar_is_not_held_against_them(self):
        await self.in_steam(clock=HERE_NOW)
        await self.look(page="bar")
        self.bar.box = True
        await self.look(3, "bar")
        self.assertFalse(self.shows())

    async def test_a_damaged_part_leaves_the_scripts_as_suspects(self):
        await self.in_steam(sun=HERE_NOW)
        for lost in (AttributeError("made up"), None):
            with self.subTest(lost=lost):
                self.main.box = False
                await self.look()
                if lost:
                    self.rooms.said = lost
                else:
                    self.fy.MODS["fy_rooms"] = None
                await self.error("clock")
                self.assertEqual(self.card()["steam"]["name"], "Clock")

    async def test_a_page_that_was_exchanged_while_the_rooms_were_asked_gets_no_card(self):
        await self.in_steam(clock=HERE_NOW)
        await self.look()
        gate = asyncio.get_running_loop().create_future()

        async def late():
            return await gate

        self.rooms.signs = late
        self.main.box = True
        asking = asyncio.ensure_future(self.look())
        await error_card.H.settle(lambda: self.main.looks > 1)
        self.main = await self.attach("main", error_card.SteamPage())
        gate.set_result({"clock": HERE_NOW})
        await asking
        await self.look()
        self.assertFalse(self.shows())

    async def test_it_stays_off_after_a_restart_of_framey(self):
        await self.in_steam(clock=HERE_NOW)
        await self.breaks()
        await self.pressed("suspect_off")
        self.rooms._wanted.clear()
        self.rooms.did.clear()
        await fy_rooms.follow(self.host)
        await self.jobs()
        self.assertEqual((self.off(), self.rooms.did), (["clock"], []))


class Door(RoomCase):
    async def test_it_loads_nothing_when_no_room_was_ever_opened(self):
        del fy_rooms._ROOMS[self.host]
        with mock.patch.object(fy_rooms, "_inside", side_effect=AssertionError("loaded")):
            self.assertEqual(await fy_rooms.in_page(self.host, "main"), {})

    async def test_settled_waits_until_every_room_is_decided(self):
        gate = asyncio.get_running_loop().create_future()
        fy_rooms._job(self.host, gate)
        waiting = asyncio.ensure_future(fy_rooms.settled(self.host))
        await asyncio.sleep(0)
        self.assertFalse(waiting.done())
        gate.set_result(None)
        await asyncio.wait_for(waiting, 5)


if __name__ == "__main__":
    unittest.main()
