"""The name of a removed plugin leaves the two small files in which Framey notes how plugins start."""

import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests"), str(ROOT / "tests/fixtures/j")]
import jharness


class RemovedNames(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = jharness.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        for pid in ("lamp", "clock"):
            self.loader.plugin(pid)
        self.folder = self.fy.CONF.parent

    def write(self, name, what):
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / name).write_text(json.dumps(what))

    def read(self, name):
        return json.loads((self.folder / name).read_text())

    async def remove(self, **more):
        reply = await self.loader.core("uninstall", {"id": "lamp", **more})
        self.assertEqual(reply, {"ok": True})

    async def test_its_name_is_gone_and_the_others_stay(self):
        for purge, tried in ((False, {}), (True, {"lamp": 2})):
            self.loader.plugin("lamp")
            tried["clock"] = 1
            self.write("early.json", {"recent": ["lamp", "clock"], "tried": tried})
            good = {"lamp": "made-up-mark", "clock": "made-up-mark"}
            self.write("steam-page.json", {"bad": 1, "good": good, "changed": ["lamp", "clock"]})
            self.fy.host.early_starts = self.fy.host.WAY_OUT = None  # As after a start of Framey.
            await self.remove(purge=purge)
            self.assertEqual(self.read("early.json"), {"recent": ["clock"], "tried": {"clock": 1}})
            kept = self.read("steam-page.json")
            self.assertEqual((kept["good"], kept["changed"]), ({"clock": "made-up-mark"}, ["clock"]))
            self.assertEqual(kept["bad"], 1, "the count is about Steam's page")

    async def test_without_those_files_none_is_made(self):
        await self.remove()
        self.assertFalse(os.path.lexists(self.folder / "early.json"))

    async def test_a_missing_part_or_a_full_disk_holds_no_removal_up(self):
        self.write("early.json", {"recent": ["lamp"], "tried": {}})
        self.write("steam-page.json", {"good": {"lamp": "made-up-mark"}})
        self.fy.MODS["fy_early"] = self.fy.MODS["fy_way_out"] = None
        await self.remove()


if __name__ == "__main__":
    unittest.main()
