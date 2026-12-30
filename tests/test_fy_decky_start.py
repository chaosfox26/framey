"""Turning Decky support on must respect safe mode and survive one damaged plugin."""

import pathlib
import sys
import types
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H


class DeckyStartTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.fy.MODS["fy_decky_runtime"] = types.SimpleNamespace(
            allowed=lambda host, meta: True,
            waits=lambda host, meta: False,
            look_again=self.look_again,
            leave=self.look_again,
            follow=self.look_again,
            in_steam=lambda host: [],
            status=lambda host: {"enabled": True},
            invalidate=lambda host, pid=None: None,
        )
        self.loaded = []

        async def plugin(manifest, token, source, pid=None, redraw=True):
            self.loaded.append(manifest["id"])

        self.fy.LIVE["main"] = types.SimpleNamespace(
            ui=True, accepting=True, core=None, plugin=plugin
        )
        self.addCleanup(self.fy.LIVE.clear)

    async def look_again(self, host, pid=None):
        """Nothing waits for an answer here, and nothing runs inside Steam."""

    def decky(self, pid, main="1"):
        self.loader.plugin(pid, {"decky_compat": {"profile": 1}}, main=main)

    async def test_safe_mode_loads_no_decky_plugin_page(self):
        self.decky("one")
        self.loader.trust(safe=True)
        await self.fy.decky_runtime_start()
        self.assertEqual(self.loaded, [])

    async def test_unreadable_settings_load_no_decky_plugin_page(self):
        self.decky("one")
        self.fy.CONF.write_text('{"disabled": ["one"')
        await self.fy.decky_runtime_start()
        self.assertEqual(self.loaded, [])

    async def test_a_decky_plugin_without_its_page_file_does_not_stop_the_others(self):
        self.decky("aaa", main=None)
        self.decky("bbb")
        await self.fy.decky_runtime_start()
        self.assertEqual(self.loaded, ["bbb"])

    async def test_a_decky_plugin_with_an_unreadable_page_file_is_reported_and_skipped(self):
        self.decky("aaa", main=None)
        (self.loader.plugins / "aaa" / "main.js").write_bytes(b"\xff\xfe\xfa")
        self.decky("bbb")
        await self.fy.decky_runtime_start()
        self.assertEqual(self.loaded, ["bbb"])
        self.assertEqual(self.fy.FAILS["aaa"]["what"], "load")

    async def test_a_disabled_decky_plugin_stays_off(self):
        self.decky("one")
        self.assertEqual(await self.loader.core("disable", "one"), {"ok": True})
        await self.fy.decky_runtime_start()
        self.assertEqual(self.loaded, [])


if __name__ == "__main__":
    unittest.main()
