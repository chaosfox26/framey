"""A plugin is turned on or off by somebody who is not Framey's window: the card in Steam, or its search. A window that is open
hears of it, whoever it was, and the plugin's page in it comes and goes with the plugin."""

import asyncio
import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import jharness as H
from test_fy_page_state import MAIN, Window


class FollowsTests(unittest.IsolatedAsyncioTestCase):
    async def start(self, **plugins):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        for pid, manifest in plugins.items():
            self.loader.plugin(pid, manifest, main=MAIN)
        self.page, task = await H.attach(self.loader, page=Window())
        self.addCleanup(task.cancel)
        self.assertTrue(await H.settle(lambda: "Framey.restore()" in self.page.exprs()))
        self.page.sent.clear()
        self.page.runs.clear()

    def told(self, name="switched"):
        calls = [o["params"] for o in self.page.sent if o["method"] == "Runtime.callFunctionOn"]
        said = [[a.get("value") for a in c.get("arguments", [])] for c in calls]
        return [a[2] for a in said if a[:2] == ["_core", name]]

    def taken_out(self):
        return [
            o["params"]["arguments"][0].get("value")
            for o in self.page.sent
            if o["params"].get("functionDeclaration") == self.loader.fy.DISPOSE
            and o["params"]["arguments"][0].get("value")  # Not the whole window.
        ]

    async def hears(self):
        self.assertTrue(await H.settle(lambda: self.told(), 1), "within a second")

    async def test_an_open_window_hears_that_somebody_turned_a_plugin_off(self):
        await self.start(lamp={"api": 1}, sun={"api": 1})
        self.assertEqual(await self.loader.core("disable", "lamp"), {"ok": True})
        await self.hears()
        self.assertEqual(self.taken_out(), ["lamp"], "its page has no key any more")
        self.assertNotIn("Framey.restore()", self.page.exprs(), "the window itself stays")

    async def test_and_that_it_is_on_again_with_a_page_that_has_a_key(self):
        await self.start(lamp={"api": 1})
        await self.loader.core("disable", "lamp")
        await self.hears()
        self.page.sent.clear()
        await self.loader.core("enable", "lamp")
        await self.hears()
        self.assertTrue(await H.settle(lambda: self.page.runs), "its page runs again")
        self.assertIn("lamp", self.loader.fy.TOKS.values())
        self.assertTrue(await H.settle(lambda: self.told("page")))

    async def test_several_in_a_row_are_said_once(self):
        await self.start(lamp={"api": 1}, sun={"api": 1})
        await asyncio.gather(
            self.loader.core("disable", "lamp"), self.loader.core("disable", "sun")
        )
        await self.hears()
        await asyncio.sleep(0.3)
        self.assertEqual(len(self.told()), 1)
        self.assertEqual(sorted(self.taken_out()), ["lamp", "sun"])

    async def test_a_window_that_loads_anew_after_its_own_press_needs_no_news(self):
        await self.start(lamp={"api": 1})
        await self.loader.core("disable", "lamp")
        await self.loader.fy.refresh()
        await asyncio.sleep(0.3)
        self.assertEqual((self.told(), self.taken_out()), ([], []))

    async def test_a_plugin_that_was_removed_goes_from_the_window_too(self):
        await self.start(lamp={"api": 1})
        self.assertIn("ok", await self.loader.core("uninstall", "lamp"))
        await self.hears()
        self.assertEqual(self.taken_out(), ["lamp"])

    async def test_a_plugin_for_1_0_makes_the_window_load_anew_as_it_always_did(self):
        await self.start(old={})
        count = self.page.exprs().count("Framey.restore()")
        await self.loader.core("disable", "old")
        self.assertTrue(
            await H.settle(lambda: self.page.exprs().count("Framey.restore()") == count + 1)
        )

    async def test_without_a_window_nobody_is_told_and_nothing_fails(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.loader.plugin("lamp", {"api": 1}, main=MAIN)
        said = []
        with mock.patch.object(self.loader.fy, "log", lambda *words: said.append(words)):
            self.assertEqual(await self.loader.core("disable", "lamp"), {"ok": True})
            await asyncio.sleep(0.3)
        self.assertEqual(said, [])

    async def test_a_page_that_cannot_follow_does_not_keep_the_news_from_the_list(self):
        """Framey's part for 1.0 is missing here."""
        await self.start(lamp={"api": 1}, sun={"api": 1})
        fy, real = self.loader.fy, self.loader.fy.for_1_0

        def for_1_0(meta):
            return meta["id"] == "lamp" or real(meta)

        with (
            mock.patch.object(fy, "for_1_0", for_1_0),
            mock.patch.dict(fy.MODS, {"fy_old_plugins": None}),
        ):
            await asyncio.gather(
                self.loader.core("disable", "lamp"), self.loader.core("disable", "sun")
            )
            await self.hears()
        self.assertEqual(self.taken_out(), ["sun"])

    async def test_whoever_is_on_the_page_of_one_that_is_turned_off_comes_to_the_list(self):
        await self.start(lamp={"api": 1}, sun={"api": 1})

        async def lamp():
            return "lamp"

        with mock.patch.object(self.loader.fy, "open_plugin", lamp):
            await self.loader.core("disable", "lamp")
            await self.hears()
        self.assertIn("window.Framey&&Framey.open('#home')", self.page.exprs())

    async def test_a_damaged_part_for_the_window_does_not_make_turning_off_fail(self):
        """The card and its search turn plugins off with this, and they are the last help."""
        await self.start(lamp={"api": 1})
        fy = self.loader.fy
        with mock.patch.object(fy, "switched", mock.Mock(side_effect=RuntimeError("made up"))):
            self.assertEqual(await self.loader.core("disable", "lamp"), {"ok": True})
        self.assertIn("lamp", fy.settings()["disabled"])

    async def test_it_is_told_again_once_the_plugin_really_runs_inside_steam(self):
        """Its room there opens a while after it was turned on, and only then does the list say that it runs."""
        await self.start(lamp={"api": 1})
        open_now, opened = [], asyncio.Event()

        async def settled(host):
            await opened.wait()

        rooms = self.loader.fy.use("fy_rooms")
        with (
            mock.patch.object(rooms, "settled", settled),
            mock.patch.object(rooms, "hearing", lambda host: list(open_now)),
        ):
            await self.loader.core("disable", "lamp")
            await self.loader.core("enable", "lamp")
            await self.hears()
            await asyncio.sleep(0.2)
            self.assertEqual(len(self.told()), 1)
            open_now.append("lamp")
            opened.set()
            self.assertTrue(await H.settle(lambda: len(self.told()) == 2, 1))


if __name__ == "__main__":
    unittest.main()
