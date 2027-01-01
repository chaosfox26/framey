"""What Framey's own service makes of fy_early: who asks it, what the window is told, and that Framey works without it."""

import json
import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import fy_early
import fy_pkg
from inside_steam import ready
from test_decky_question import Service

WISH = {"backend": {"start_with_framey": True}}


class InTheService(Service):
    def plugin(self, pid, manifest):
        folder = self.loader.plugin(pid, manifest)
        (folder / "backend.py").write_text("def call(method, arg):\n    return arg\n")
        return folder

    async def row(self, pid):
        return next(it for it in await self.fy.core("list", None) if it["id"] == pid)

    async def test_the_window_hears_who_works_in_the_background_and_why_one_does_not(self):
        self.plugin("asks", WISH)
        self.plugin("plain", {})
        self.assertEqual((await self.row("asks"))["works"], {"on": True})
        self.assertNotIn("works", await self.row("plain"))
        with mock.patch.object(fy_early, "why", lambda host, meta: "Made-up reason"):
            self.assertEqual((await self.row("asks"))["late"], "Made-up reason")
        self.assertEqual(await self.fy.core("mod_background", {"id": "asks", "on": False}), {"ok": True})
        row = await self.row("asks")
        self.assertEqual((row["works"], row.get("late")), ({"on": False}, None))
        self.assertIn("asks", json.loads(self.fy.host.CONF.read_text())["modules"]["by_hand"])
        await self.fy.core("disable", "asks")
        self.assertNotIn("works", await self.row("asks"), "it is off, so there is nothing to choose")

    async def test_helpers_of_decky_plugins_only_once_that_is_ready_for_people(self):
        folder = self.decky()
        (folder / "vendor/decky/main.py").write_text("class Plugin: pass\n")
        meta = self.fy.host.manifest(folder)
        self.assertIs(fy_early.asks(self.fy.host, meta), True)
        with mock.patch.object(ready, "READY", False):
            self.assertIs(fy_early.asks(self.fy.host, meta), False)

    async def test_no_plugin_may_choose_that_for_itself(self):
        self.plugin("asks", WISH)
        request = {"method": "mod_background", "t": self.fy.new_tok("asks"), "arg": {"id": "asks", "on": True}}
        self.assertFalse(self.fy.authorize(request)[0])

    async def test_it_is_asked_when_plugins_are_loaded_or_changed(self):
        self.plugin("asks", WISH)
        with mock.patch.object(fy_early, "want") as want:
            await self.fy.reload("asks")
            await self.fy.reload()
        self.assertEqual([it.args[1] for it in want.call_args_list], ["asks", None])

    async def test_without_it_the_list_is_there_and_plugins_load(self):
        self.plugin("asks", WISH)
        self.fy.MODS["fy_early"] = None
        self.assertEqual((await self.row("asks"))["enabled"], True)
        await self.fy.reload("asks")
        self.assertIn("error", await self.fy.core("mod_background", {"id": "asks", "on": False}))

    async def test_who_waits_hears_that_more_plugins_may_run_at_once(self):
        supervisor = self.fy.host.supervisor = mock.Mock()
        self.addCleanup(setattr, self.fy.host, "supervisor", None)
        for prefs, heard in (({"autocheck": False}, 0), ({"workers_max": 9}, 0), ({"workers_max": 2}, 1)):
            await self.fy.core("prefs_set", prefs)
            self.assertEqual(supervisor.room_changed.call_count, heard, prefs)


class TheWish(unittest.TestCase):
    def test_the_window_knows_the_sentence(self):
        window = (HERE.parent / "fy-home-plugins.js").read_text(encoding="utf-8")
        self.assertIn('"%s"' % fy_early.WAITS, window)

    def test_the_wish_is_checked_with_the_rest_of_plugin_json(self):
        for wish, ok, kept in ((True, True, True), (False, True, None), ("yes", False, None), (1, False, None)):
            with self.subTest(wish):
                read = fy_pkg.normalize_manifest({"id": "asks", "backend": {"start_with_framey": wish}})
                self.assertEqual((read["ok"], read["value"]["backend"].get("start_with_framey")), (ok, kept))
                self.assertEqual(ok, "start_with_framey" not in str(read["errors"]))


if __name__ == "__main__":
    unittest.main()
