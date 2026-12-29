"""Devices at home in the whole service: whose requests count, taking back with the plugin, missing parts, and 1.0."""

import asyncio
import json
import os
import pathlib
import shutil
import sys
import time
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE / "fixtures"), str(HERE / "fixtures/j")]

import fy_devices
import fy_home_search
import jharness as H
from made_up_home import LAMP, HomeNet

ASKS = {"api": 1, "home": {"lamp": {"label": "your lamp"}}}
FOR_THE_WINDOW = "home_ask home_search home_look home_answer home_list home_forget".split()


class ServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy, self.host = self.loader.fy, self.loader.fy.host
        self.loader.plugin("switch", ASKS)
        self.loader.plugin("other", ASKS)
        self.file = self.host.CONF.parent / "home-devices.json"
        self.net = HomeNet()
        self.host.home_devices = fy_devices.Devices(
            self.file, self.net, self.net.lookup, self.net.secure, self.host.log
        )

    async def allow(self, pid="switch"):
        seen = await self.loader.core("home_look", {"id": pid, "key": "lamp", "at": LAMP})
        said = await self.loader.core(
            "home_answer", {"id": pid, "key": "lamp", "ticket": seen["ticket"]}
        )
        self.assertTrue(said.get("ok"), said)

    async def state(self, pid="switch"):
        return (await self.loader.core("home_state", {"key": "lamp", "pid": pid}))["state"]

    def may(self, token, method, arg=None):
        return self.host.authorize({"method": method, "t": token, "arg": arg})

    async def test_a_plugin_learns_its_own_state_and_can_do_nothing_else(self):
        mine = self.host.new_tok("switch")
        for method in FOR_THE_WINDOW:
            self.assertFalse(self.may(mine, method)[0], method)
            self.assertTrue(self.may(self.host.CORE_TOK, method)[0], method)
        ok, arg = self.may(mine, "home_state", {"key": "lamp", "pid": "other", "id": "other"})
        self.assertTrue(ok)
        self.assertEqual((arg["pid"], arg["id"]), ("switch", "switch"))

    async def begin_a_search(self):
        """A search that would last a minute. Returns it once its program runs, and the program's number."""
        program, pid = self.loader.base / "browse", self.loader.base / "pid"
        pid.unlink(missing_ok=True)
        program.write_text("#!/bin/sh\necho $$ > '%s'\nexec sleep 60\n" % pid)
        program.chmod(0o755)
        for name, value in (("PROGRAM", str(program)), ("PATIENCE", 60)):
            patch = mock.patch.object(fy_home_search, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        ask = self.loader.core("home_search", {"id": "switch", "key": "lamp"})
        search = asyncio.create_task(ask)
        self.assertTrue(await H.settle(lambda: pid.exists() and pid.read_text().strip(), 5))
        return search, int(pid.read_text())

    async def test_a_search_ends_when_nobody_waits_for_it_any_more(self):
        async def stop():
            said = await self.loader.core(
                "home_search", {"id": "switch", "key": "lamp", "stop": True}
            )
            self.assertEqual(said, {"devices": [], "searched": False})

        async def look():
            await self.loader.core("home_look", {"id": "switch", "key": "lamp", "at": LAMP})

        for name, leave in (
            ("Not now", stop),
            ("an address was typed", look),
            ("Framey closed, or Steam's page is gone", lambda: self.host.panel(False)),
            ("another search", self.begin_a_search),
        ):
            with self.subTest(name):
                search, pid = await self.begin_a_search()
                more = await leave()
                done, _ = await asyncio.wait({search}, timeout=3)
                self.assertTrue(done, "it still runs")
                self.assertEqual(search.result()["code"], "home_old")
                with self.assertRaises(ProcessLookupError):
                    os.kill(pid, 0)
        await stop()
        await asyncio.wait({more[0]}, timeout=3)

    async def test_a_search_can_be_stopped_when_its_plugin_asks_for_no_device_any_more(self):
        search, _ = await self.begin_a_search()
        with mock.patch.object(self.host.use("fy_home_ask"), "asked", lambda *_: ("switch", None)):
            said = await self.loader.core(
                "home_search", {"id": "switch", "key": "lamp", "stop": True}
            )
        self.assertEqual(said["code"], "home_not_asked")
        done, _ = await asyncio.wait({search}, timeout=3)
        search.cancel()
        self.assertTrue(done, "it still runs")

    async def test_closing_framey_ends_a_look_too(self):
        def slow(*_):
            time.sleep(0.3)
            raise OSError

        self.net.dial = slow
        look = asyncio.create_task(
            self.loader.core("home_look", {"id": "switch", "key": "lamp", "at": LAMP})
        )
        await asyncio.sleep(0.1)
        await self.host.panel(False)
        self.assertEqual((await asyncio.wait_for(look, 5))["code"], "home_old")

    async def test_a_search_goes_on_when_framey_is_opened_or_asked_something_else(self):
        search, _ = await self.begin_a_search()
        await self.host.panel(True)
        await self.state()
        await asyncio.sleep(0.1)
        self.assertFalse(search.done())
        search.cancel()
        await asyncio.wait({search}, timeout=3)

    async def test_a_yes_is_for_one_plugin(self):
        await self.allow()
        self.assertEqual((await self.state(), await self.state("other")), ("ready", "not_allowed"))

    async def test_removing_a_plugin_takes_its_devices_back_also_when_its_settings_stay(self):
        await self.allow()
        await self.allow("other")
        said = await self.loader.core("uninstall", {"id": "switch", "purge": False})
        self.assertEqual(said, {"ok": True})
        self.assertNotIn("switch", self.file.read_text())
        self.loader.plugin("switch", ASKS)
        self.assertEqual((await self.state(), await self.state("other")), ("not_allowed", "ready"))

    async def test_a_plugin_is_removed_also_without_this_part_and_the_rest_is_told(self):
        await self.allow()
        use = self.host.use
        with mock.patch.object(
            self.fy, "use", lambda name: None if name == "fy_devices" else use(name)
        ):
            said = await self.loader.core("uninstall", {"id": "switch"})
        self.assertTrue(said["ok"])
        self.assertIn(
            "devices at home could not be: that part of Framey is missing", said["warning"]
        )
        self.assertFalse((self.loader.plugins / "switch").exists())

    def put(self, **meta):
        """As every way of installing does it: the new copy takes its place through stage_swap."""

        def fill(stage):
            stage.mkdir(exist_ok=True)
            about = {"id": "switch", "name": "Switch", "version": "2.0.0", **meta}
            (stage / "plugin.json").write_text(json.dumps(about))
            (stage / "main.js").write_text("1")

        self.host.stage_swap("switch", fill)

    async def test_an_update_keeps_what_it_still_asks_for(self):
        await self.allow()
        self.put(**ASKS)
        self.assertEqual(await self.state(), "ready")

    async def test_an_update_that_no_longer_asks_gives_the_device_back(self):
        await self.allow()
        self.put(api=1)
        self.assertNotIn("switch", self.file.read_text())
        self.put(**ASKS)
        self.assertEqual(await self.state(), "not_allowed")

    async def test_a_folder_deleted_by_hand_leaves_nothing_to_the_next_of_that_name(self):
        await self.allow()
        shutil.rmtree(self.loader.plugins / "switch")
        self.put(**ASKS)
        self.assertEqual(await self.state(), "not_allowed")

    async def test_ones_own_finished_plugin_starts_with_nothing(self):
        await self.allow()
        shutil.rmtree(self.loader.plugins / "switch")
        made = self.loader.plugins / "TEST" / "switch"
        made.mkdir(parents=True)
        about = {"id": "switch", "name": "Switch", "version": "1.0.0", **ASKS}
        made.joinpath("plugin.json").write_text(json.dumps(about))
        made.joinpath("main.js").write_text("Framey.register({render(){}})")
        said = await self.loader.core("own_ready", {"id": "switch"})
        self.assertEqual(said.get("id"), "switch", said)
        self.assertEqual(await self.state(), "not_allowed")

    async def test_a_plugin_goes_in_also_when_its_devices_cannot_be_looked_through(self):
        await self.allow()
        with mock.patch.object(fy_devices.Devices, "listed", side_effect=RuntimeError("made up")):
            self.put(api=1)
        self.assertEqual(self.host.manifest(self.loader.plugins / "switch")["version"], "2.0.0")

    async def test_without_devices_nothing_is_written(self):
        await self.loader.core("uninstall", {"id": "switch"})
        self.assertFalse(self.file.exists())

    async def test_a_plugin_made_for_1_0_stays_one(self):
        """1.0 ignored names it did not use, so `home` can hold anything there."""
        for home in ("https://example.com/old", {}, {"url": "https://example.com"}, ASKS["home"]):
            self.loader.plugin("old", {"home": home})
            meta = self.host.manifest(self.loader.plugins / "old")
            self.assertTrue(self.host.for_1_0(meta), home)
        self.loader.plugin("old", {"home": {"url": "https://example.com"}})
        self.assertFalse(self.host.for_1_0(self.host.manifest(self.loader.plugins / "switch")))
        said = await self.loader.core("home_ask", {"id": "old", "key": "lamp"})
        self.assertEqual(said["code"], "home_not_asked")
        self.loader.plugin("plain", {})
        rows = {x["id"]: x for x in await self.loader.core("list")}
        for same in ("compat", "enabled"):
            self.assertEqual(rows["old"][same], rows["plain"][same])


if __name__ == "__main__":
    unittest.main()
