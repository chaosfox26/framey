"""What the list of installed plugins tells the window about a plugin that is held back or that is not ready."""

import unittest
from unittest import mock

from test_decky_question import GAMES, Service

from inside_steam import ready


class Rows(Service):
    async def row(self, pid="clock"):
        with mock.patch.object(ready, "READY", False):
            return next(row for row in await self.fy.core("list", None) if row["id"] == pid)

    async def test_one_that_is_held_back_says_why_until_it_is_on_again(self):
        self.decky("1")
        way_out = self.fy.use("fy_way_out")
        await self.fy.core("disable", "clock")
        self.assertEqual((await self.row())["broke"], "")
        way_out.state(self.fy).held["clock"] = {"why": "froze", "with": ["clock"]}
        row = await self.row()
        self.assertEqual((row["broke"], row["held"]), (way_out.FROZE, False))
        await self.fy.core("enable", "clock")
        self.assertEqual((await self.row())["broke"], "")

    async def test_one_whose_work_is_inside_steam_is_not_ready(self):
        self.decky(GAMES)
        self.assertEqual((await self.row())["judged"], "later")

    async def test_removed_and_added_again_it_is_a_new_plugin(self):
        self.decky("1")
        way_out = self.fy.use("fy_way_out")
        way_out.state(self.fy).held["clock"] = {"why": "froze", "with": ["clock"]}
        way_out.forget(self.fy, "clock")
        self.assertEqual(way_out.state(self.fy).held, {})


if __name__ == "__main__":
    unittest.main()
