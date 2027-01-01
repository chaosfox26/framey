"""Which page requests wait for a running change, and what the plugin list says."""

import asyncio
import importlib
import pathlib
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H


class CallTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy

    async def test_a_switch_pressed_while_the_window_settles_or_a_change_runs_waits_for_its_turn(self):
        self.loader.plugin("lamp")
        window = {"pending": True}
        self.fy.panel_controller = SimpleNamespace(status=lambda: window)
        self.addCleanup(setattr, self.fy, "panel_controller", None)
        self.fy.LOCK = asyncio.Lock()
        await self.fy.LOCK.acquire()
        press = asyncio.create_task(self.fy.core("disable", "lamp"))
        await asyncio.sleep(0.2)
        self.assertFalse(press.done())
        window["pending"] = False
        await asyncio.sleep(0.2)
        self.assertFalse(press.done())
        self.fy.LOCK.release()
        self.assertEqual(await asyncio.wait_for(press, 5), {"ok": True})
        self.assertIn("lamp", self.fy.settings()["disabled"])

    async def test_waiting_presses_take_their_turn_in_the_order_they_were_made(self):
        self.loader.plugin("lamp")
        self.fy.LOCK = asyncio.Lock()
        for wait in range(12):  # different moments, as a line that is not one goes wrong only sometimes
            await self.fy.LOCK.acquire()
            presses = []
            for method in ("disable", "enable", "disable", "enable"):
                presses.append(asyncio.create_task(self.fy.core(method, "lamp")))
                await asyncio.sleep(0.011 + wait * 0.004)
            self.fy.LOCK.release()
            await asyncio.gather(*presses)
            self.assertNotIn("lamp", self.fy.settings()["disabled"], "the last press was: on")

    async def test_nothing_begins_once_framey_is_about_to_restart(self):
        self.loader.plugin("lamp")
        begun, end = asyncio.Event(), asyncio.Event()

        async def back(arg):
            begun.set()
            await end.wait()
            return {"ok": "framey", "restart": True}

        with mock.patch.object(self.fy, "loader_roll", back):
            roll = asyncio.create_task(self.fy.core("loader_roll", None))
            await begun.wait()
            press = asyncio.create_task(self.fy.core("uninstall", "lamp"))
            await asyncio.sleep(0.1)
            end.set()
            self.assertTrue((await roll)["restart"])
        said = await asyncio.wait_for(press, 5)
        self.assertIn("restarting", said["error"])
        self.assertTrue((self.fy.PLUGINS / "lamp").is_dir())
        with self.assertRaisesRegex(Exception, "restarting"):
            async with sys.modules["fy_update_base"].changing(self.fy):
                pass
        self.assertIsInstance(await self.fy.core("list", None), list, "looking goes on")
        later = self.fy.mono() + 60
        with mock.patch.object(self.fy, "mono", lambda: later):  # the restart did not happen
            self.assertEqual(await self.fy.core("disable", "lamp"), {"ok": True})

    async def test_presses_work_again_once_the_repair_card_could_not_restart_framey(self):
        self.loader.plugin("lamp")
        fy, card = self.fy, importlib.import_module("fy_rescue")
        method, said = "loader_update", []

        async def done(arg):
            return {"ok": True, "restart": True}

        async def show(status=None):
            said.append(status)

        def fail():
            self.assertIsNotNone(fy.RESTART_AT)
            raise OSError("no such program")

        with (
            mock.patch.object(fy, method, done),
            mock.patch.object(fy, "restart", fail),
            mock.patch.object(fy, "draw_card", show),
            mock.patch.object(fy, "CARD", "a part is missing"),
            mock.patch.object(fy, "CARD_TOKEN", "key"),
            mock.patch.object(fy, "CARD", "A made-up part is damaged."),
        ):
            await card.answer(fy.host, {"method": method, "t": "key"})
        self.assertIn("no such program", said[-1])
        self.assertEqual(await fy.core("disable", "lamp"), {"ok": True})

    async def test_a_switch_works_while_framey_looks_for_updates(self):
        self.loader.plugin("lamp")
        asked, answer = asyncio.Event(), asyncio.Event()

        async def slow(arg):
            asked.set()
            await answer.wait()
            return {}

        with mock.patch.object(self.fy, "do_check", slow):
            check = asyncio.create_task(self.fy.core("check", None))
            await asked.wait()
            self.assertEqual(await asyncio.wait_for(self.fy.core("disable", "lamp"), 5), {"ok": True})
            self.assertTrue((await self.fy.core("check", None))["busy"])
            answer.set()
            await check

    async def test_what_never_ends_does_not_hold_a_press_for_ever(self):
        self.loader.plugin("lamp")
        self.fy.LOCK = asyncio.Lock()
        with mock.patch.object(sys.modules["fy_calls"], "TURN_WAIT", 0.2):
            async with self.fy.LOCK:
                self.assertEqual(await self.fy.core("disable", "lamp"), self.fy.BUSY)
        self.assertNotIn("lamp", self.fy.settings()["disabled"])

    async def test_reading_the_store_choice_never_waits_but_changing_it_does(self):
        async def sources(host, arg):
            return {"asked": arg}

        self.fy.LOCK = asyncio.Lock()
        with mock.patch.dict(self.fy.use("fy_catalog").METHODS, {"catalog_sources": sources}):
            async with self.fy.LOCK:
                for arg in (None, {}):
                    self.assertEqual(await self.fy.core("catalog_sources", arg), {"asked": arg})
                with mock.patch.object(sys.modules["fy_calls"], "TURN_WAIT", 0.1):
                    reply = await self.fy.core("catalog_sources", {"id": "stable"})
        self.assertTrue(reply["busy"])

    async def test_every_request_a_module_offers_can_be_reached_and_no_other_is_listed(self):
        owned = {}
        for method, module in self.fy.OWNER.items():
            owned.setdefault(module, set()).add(method)
        for module, listed in owned.items():
            with self.subTest(module=module):
                offers = self.fy.upd() if module == "fy_updates" else self.fy.use(module)
                self.assertEqual(listed, set(offers.METHODS))

    async def test_without_what_reads_packages_the_list_of_plugins_is_still_there(self):
        """fy_pkg says which plugin needs administrator rights. When that file is broken, Framey must still list them."""
        self.loader.plugin("lamp")
        whole = [row["id"] for row in await self.fy.core("list", None)]
        self.assertEqual(whole, ["lamp"])
        with mock.patch.dict(self.fy.MODS, {"fy_pkg": None, "fy_admin": None}):
            self.assertEqual([row["id"] for row in await self.fy.core("list", None)], whole)

    async def test_the_list_says_which_plugins_have_a_page(self):
        self.loader.plugin("window")
        (self.loader.plugin("quiet") / "main.js").unlink()
        rows = {row["id"]: row["has_page"] for row in await self.fy.core("list", None)}
        self.assertEqual(rows, {"window": True, "quiet": False})

    async def test_the_list_says_which_plugins_have_sent_a_message(self):
        for pid in ("lamp", "clock"):
            self.loader.plugin(pid)
        rows = {row["id"]: row["messages"] for row in await self.fy.core("list", None)}
        self.assertEqual(rows, {"lamp": False, "clock": False})
        messages = self.fy.use("fy_steam_messages")
        with mock.patch.object(messages, "ask", mock.AsyncMock(return_value={"ok": True})):
            await self.fy.core("steam_notify", {"pid": "lamp", "title": "Tea is ready"})
        rows = {row["id"]: row["messages"] for row in await self.fy.core("list", None)}
        self.assertEqual(rows, {"lamp": True, "clock": False})

    async def test_what_a_plugin_said_waits_for_steam_and_goes_with_the_plugin(self):
        """Steam's bar comes back when Steam does, also for a Framey that has restarted in the meantime."""
        for pid in ("lamp", "clock"):
            self.loader.plugin(pid)
            said = await self.fy.core("steam_notify", {"pid": pid, "title": "Tea is ready"})
            self.assertEqual(said["code"], "steam_unavailable")
        box, messages = self.fy.use("fy_message_box"), self.fy.use("fy_steam_messages")
        messages._states.clear()
        self.fy.message_box = None
        rows = {row["id"]: row["messages"] for row in await self.fy.core("list", None)}
        self.assertEqual(rows, {"lamp": True, "clock": True}, "so that its switch is there")
        self.assertIn("ok", await self.fy.core("uninstall", {"id": "lamp"}))
        self.assertFalse(box.has_any(self.fy, "lamp"))
        with mock.patch.object(messages, "ask", mock.AsyncMock(return_value={"ok": True})) as asked:
            self.fy.bar_code()
            await self.fy.message_box.returning
        (sent,) = asked.await_args.args[2]["again"]
        self.assertEqual((sent["plugin"], sent["popup"]), ("clock", False))


if __name__ == "__main__":
    unittest.main()
