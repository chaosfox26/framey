"""One truth about a Decky plugin: what the Store says about its package, the card of the installed one says too."""

import json
import unittest
from unittest import mock

from test_decky_question import GAMES, Service

from decky_runtime.steam import decky_plugins
import fy_rooms
from inside_steam import home, ready

ROOMS, GONE, TRIED, OK = "b566280ad38f", "fd5a090c2e2c", "1afa1a6f129c", "f07f7b74f31d"  # In the Store's table


class Judged(Service):
    ready = False

    async def judged(self, pid="clock"):
        with mock.patch.object(ready, "READY", self.ready):
            return await fy_rooms.judged(self.fy, self.fy.manifest(self.fy.PLUGINS / pid))

    def from_the_store(self, start, code="1", source="decky_stable"):
        note = {"v": 1, "format": "decky", "id": "clock", "source": {"id": source}, "hash": start + "0" * 52}
        (self.decky(code) / ".catalog.json").write_text(json.dumps(note))

    async def test_it_says_what_the_store_says(self):
        for start, said in {ROOMS: "later", GONE: "later", TRIED: "tried", OK: ""}.items():
            self.from_the_store(start, GAMES)
            self.assertEqual(await self.judged(), said, start)

    async def test_with_rooms_one_that_only_waited_for_them_is_not_judged_yet(self):
        self.ready = True
        for start, said in {ROOMS: "", GONE: "later", TRIED: "tried"}.items():
            self.from_the_store(start, GAMES)
            self.assertEqual(await self.judged(), said, start)

    async def test_a_package_that_nobody_judged_waits_when_its_work_is_inside_steam(self):
        self.from_the_store("0" * 12, GAMES)
        self.assertEqual(await self.judged(), "later")
        self.from_the_store("0" * 12)
        self.assertEqual(await self.judged(), "")

    async def test_another_list_has_its_own_packages(self):
        self.from_the_store(TRIED, source="decky_testing")
        self.assertEqual(await self.judged(), "")

    async def test_one_made_for_framey_is_none_of_this(self):
        self.loader.plugin("sun", {"name": "Sun"})
        self.assertEqual(await self.judged("sun"), "")

    async def test_its_code_is_read_once(self):
        self.decky(GAMES + ";1")
        with mock.patch.object(home, "look", side_effect=home.look) as look:
            for _ in range(3):
                self.assertEqual(await self.judged(), "later")
        self.assertEqual(look.call_count, 1)

    def test_only_what_somebody_judged_has_a_word(self):
        self.assertEqual([decky_plugins.judged(it, False) for it in ("", "b566", "zz" * 32)], [""] * 3)


if __name__ == "__main__":
    unittest.main()
