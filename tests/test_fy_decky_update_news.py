"""The daily look also covers plugins from Decky's store, and only while Decky support is on."""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fy_catalog
from test_fy_update_news import News

OLD, NEW = "a" * 64, "b" * 64


class FromDeckysStore(News):
    def setUp(self):
        super().setUp()
        self.host.prefs(autocheck=True, notify_plugins=True)
        self.no_new_framey()
        self.asked, self.reply, self.offered, self.listed_as = [], None, True, "2.0.0"

        async def details(host, arg):
            self.asked.append(arg)
            if self.reply:
                return self.reply
            receipt = json.loads((host.PLUGINS / arg["id"] / ".catalog.json").read_text())
            newer = receipt["hash"] != NEW
            versions = [{"name": self.listed_as, "hash": NEW, "inspectable": self.offered}]
            return {"entry": {"id": arg["id"], "hash": NEW, "update_available": newer, "versions": versions}}

        patched = mock.patch.dict(fy_catalog.METHODS, {"catalog_details": details})
        patched.start()
        self.addCleanup(patched.stop)

    def decky(self, number, have=OLD, source="decky_stable"):
        pid = "decky-%d" % number
        self.host.add(pid, "1.0.0", sha="", source="")
        receipt = {"v": 1, "id": pid, "format": "decky", "source": {"id": source}, "hash": have}
        (self.host.PLUGINS / pid / ".catalog.json").write_text(json.dumps(receipt))

    async def test_a_newer_version_is_news_once(self):
        self.decky(31)
        await self.cycle()
        found = await self.news()
        self.assertEqual((found["n"], found["plugins"]), (1, ["decky-31"]))
        self.assertEqual((found["store"], found["decky"]), ([], {"decky-31": "decky_stable"}))
        self.assertEqual(len(self.host.notices), 1)
        await self.cycle()
        self.assertEqual(len(self.host.notices), 1)

    async def test_each_list_is_fetched_once(self):
        self.decky(31, have=NEW)
        self.decky(32, have=NEW)
        self.decky(33, have=NEW, source="decky_testing")
        await self.cycle()
        self.assertEqual(
            [(arg["id"], arg["source"], arg["refresh"]) for arg in self.asked],
            [("decky-31", "decky_stable", True), ("decky-32", "decky_stable", False), ("decky-33", "decky_testing", True)],
        )
        self.assertEqual((await self.news())["n"], 0)

    async def test_a_version_without_a_package_to_fetch_is_not_news(self):
        self.decky(31)
        self.offered = False
        await self.cycle()
        self.assertEqual(((await self.news())["n"], self.host.notices), (0, []))

    async def test_a_version_that_framey_refused_is_no_news_until_something_changes(self):
        self.decky(31)
        await self.cycle()
        self.assertEqual((await self.news())["n"], 1)
        self.up.record.refused("decky-31", NEW[:7], "2.0.0")
        self.assertEqual((await self.news())["n"], 0)
        await self.cycle()
        self.assertEqual((await self.news())["n"], 0, "the daily look does not bring it back")
        with mock.patch.object(self.host, "VERSION", "9.0.0"):
            await self.cycle()
            self.assertEqual((await self.news())["n"], 1, "a newer Framey may take it")
        self.up.record.refused("decky-31", "c" * 7, "2.0.0")
        await self.cycle()
        self.assertEqual((await self.news())["n"], 1, "another version was refused")

    async def test_a_refused_package_is_offered_again_once_the_store_corrects_its_version_number(self):
        self.decky(31)
        self.up.record.refused("decky-31", NEW[:7], "2.0")
        await self.cycle()
        self.assertEqual((await self.news())["n"], 1)
        self.up.record.refused("decky-31", NEW[:7], "2.0.0")
        await self.cycle()
        self.assertEqual((await self.news())["n"], 0)

    async def test_a_refused_version_with_a_strange_number_stays_refused(self):
        for name in ("9" * 80, "2.0 \u00df", ""):
            with self.subTest(name=name):
                self.listed_as = name
                self.decky(31)
                self.up.record.refused("decky-31", NEW[:7], name)
                await self.cycle()
                self.assertEqual((await self.news())["n"], 0)

    async def test_the_dot_goes_once_it_is_here(self):
        self.decky(31)
        await self.cycle()
        self.decky(31, have=NEW)
        self.assertEqual((await self.news())["n"], 0)

    async def test_without_decky_support_nothing_is_said_and_the_others_are_checked(self):
        self.decky(31)
        self.github("one")
        self.reply = {"error": "Enable Decky compatibility in Settings", "code": "runtime_unavailable"}
        await self.cycle()
        self.assertEqual((await self.news())["plugins"], ["one"])

    async def test_a_receipt_that_is_not_whole_is_left_out(self):
        self.decky(31)
        path = self.host.PLUGINS / "decky-31/.catalog.json"
        whole = json.loads(path.read_text())
        for wrong in ({"source": "decky_stable"}, {"source": {"id": "own"}}, {"hash": 5}, {"id": "decky-32"}):
            path.write_text(json.dumps({**whole, **wrong}))
            await self.cycle()
            self.assertEqual((self.asked, (await self.news())["decky"]), ([], {}), wrong)


if __name__ == "__main__":
    unittest.main()
