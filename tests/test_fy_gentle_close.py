"""Framey's window goes in one certain order, whatever the reason: SteamVR says that it does not show it any more, Steam
hides it, and only then Steam closes it.

On 31 December 2026 Steam's graphics process ended twice soon after such a closing. Both times the window was closed
while Steam had just drawn it: assessment/round1/INTEGRATION.md. These tests write down who was asked what, and when.
"""

import asyncio
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

import fy_panel
import fy_panel_window
import fy_startup
import test_fy_panel as fakes

STOP = 2.5  # Seconds. With the 2 that fy_startup.down gives Steam's pages, a stop stays under 5.


class SteamVR(fakes.FakeNative):
    """It goes on showing the window for a few looks after it was told to hide it, as the real one may."""

    slow = 2

    def hide_own(self):
        self.trace.append(("native", "hide_own"))
        self.left = self.slow
        return {"ok": True, "error": None}

    def show_own(self):
        self.left = None
        return super().show_own()

    left = None

    def own_visible(self):
        if self.left is not None:
            self.own_visible_value = self.left > 0
            self.left = max(0, self.left - 1)
        self.trace.append(("native", "own_visible", self.own_visible_value))
        return self.own_visible_value


class Steam(fakes.FakeBrowser):
    silent = False

    async def operation(self, name):
        if self.silent:
            self.trace.append(("browser", name))
            await asyncio.Event().wait()
        return await super().operation(name)


class Case(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.host = fakes.FakeHost()
        self.natives, self.browsers = [], []
        self.silent = asyncio.Event()  # Set: SteamVR answers nothing any more.

        def native(enabled):
            self.natives.append(SteamVR(self.host.trace))
            return self.natives[-1]

        def browser(host):
            self.browsers.append(Steam(self.host.trace))
            return self.browsers[-1]

        async def run(fn, *args):
            if self.silent.is_set():
                await asyncio.Event().wait()
            return fn(*args)

        self.panel = self.host.panel_controller = fy_panel.Controller(self.host, native, browser, run)
        self.addAsyncCleanup(self.panel.close)

    async def open(self, mode="window"):
        self.assertFalse((await self.panel.request(mode)).get("error"))
        self.assertFalse((await self.panel.apply_pending()).get("error"))
        self.assertTrue(self.panel.visible)
        self.host.trace.clear()

    async def gone(self):
        async with asyncio.timeout(5):
            while self.panel._window.letting_go():
                await asyncio.sleep(0.005)

    def assert_in_order(self, last):
        """SteamVR was told to hide it and has said that it is not visible, before Steam's half is touched for good."""
        trace = [entry for entry in self.host.trace if entry[0] in ("native", "browser")]
        end = trace.index(("browser", last))
        before = trace[:end]
        self.assertIn(("native", "hide_own"), before, trace)
        hidden = len(before) - before[::-1].index(("native", "hide_own"))
        looks = [entry[2] for entry in before[hidden:] if entry[1] == "own_visible"]
        self.assertEqual(looks[-1:], [False], trace)
        self.assertNotIn(("native", "show_own"), before[hidden:])
        self.assertLess(end, trace.index(("native", "close")) if last == "leave" else len(trace))


class TheOrder(Case):
    async def test_when_framey_ends(self):
        await self.open()
        await self.panel.close()
        self.assert_in_order("leave")
        self.assertNotIn(("browser", "close"), self.host.trace, "the next Framey may want it")

    async def test_from_the_small_window_to_the_large_one_and_back(self):
        await self.open("compact")
        for mode in ("window", "compact"):
            await self.panel.request(mode)
            self.assertFalse((await self.panel.apply_pending()).get("error"))
            self.assert_in_order("close")
            trace = self.host.trace
            self.assertLess(trace.index(("browser", "close")), trace.index(("browser", "ensure")))
            self.host.trace.clear()

    async def test_into_steams_own_page(self):
        await self.open()
        await self.panel.request("embedded")
        await self.panel.apply_pending()
        await self.gone()
        self.assert_in_order("close")

    async def test_after_a_failure(self):
        await self.open()
        await self.panel._fallback({"open": True}, fy_panel_window.Failure("timeout"))
        await self.gone()
        self.assert_in_order("close")

    async def test_when_opening_was_broken_off(self):
        self.host.saved = None  # So that the last step fails, when the window is there already.
        await self.panel.request("window")
        await self.panel.apply_pending()
        await self.gone()
        self.assert_in_order("close")

    async def test_a_window_that_steamvr_has_hidden_already_is_not_asked_about_again(self):
        await self.open()
        self.host.PANEL = False
        await self.panel.panel_changed(False)
        self.assertFalse(self.panel.visible)
        self.host.trace.clear()
        await self.panel.close()
        self.assertEqual(
            self.host.trace, [("browser", "leave"), ("native", "close")], "it would start the helper"
        )


class WhatPluginsLeftInIt(Case):
    """A window that stays keeps every timer a plugin forgot, and whatever it drew by itself."""

    async def end(self, safe, pages):
        self.host.safe = lambda: safe
        self.host.TOKS = dict.fromkeys(map(str, range(pages)), "sample")
        await self.open()
        await self.panel.close()
        return [name for half, name, *_ in self.host.trace if half == "browser"]

    async def test_start_without_plugins_begins_with_a_new_window(self):
        self.assertEqual(await self.end(True, 1), ["close"])
        self.assert_in_order("close")

    async def test_every_other_restart_keeps_it(self):
        self.assertEqual(await self.end(False, 1), ["leave"])

    async def test_one_without_plugins_that_starts_so_again_keeps_it(self):
        self.assertEqual(await self.end(True, 0), ["leave"])


class Silence(Case):
    async def stop(self):
        loop = asyncio.get_running_loop()
        since = loop.time()
        async with asyncio.timeout(6):
            await self.panel.close()
        return loop.time() - since

    async def test_a_silent_steamvr_does_not_hold_up_the_end(self):
        await self.open()
        self.silent.set()
        self.assertLess(await self.stop(), STOP)
        self.assertIn(("browser", "leave"), self.host.trace)

    async def test_a_silent_steam_does_not_hold_up_the_end(self):
        await self.open()
        self.browsers[-1].silent = True
        self.assertLess(await self.stop(), STOP)

    async def test_when_both_are_silent_it_ends_all_the_same(self):
        await self.open()
        self.silent.set()
        self.browsers[-1].silent = True
        self.assertLess(await self.stop(), STOP)

    async def test_the_whole_end_of_framey_stays_under_five_seconds(self):
        """`systemctl stop`, when nothing answers any more: not Steam's pages, not SteamVR and not Steam's windows."""
        await self.open()
        self.silent.set()
        self.browsers[-1].silent = True

        async def silent_page(*_, **__):
            await asyncio.Event().wait()

        host = types.SimpleNamespace(
            MODS={}, LIVE={"main": silent_page, "bar": silent_page}, WIPES={"main": "", "bar": ""},
            updates=None, supervisor=None, panel_controller=self.panel,
        )
        since = asyncio.get_running_loop().time()
        await fy_startup.down(host)
        self.assertLess(asyncio.get_running_loop().time() - since, 5)
        self.assertIn(("browser", "leave"), self.host.trace)

    async def test_an_end_in_the_middle_of_a_change_of_size(self):
        await self.open("compact")
        self.silent.set()
        await self.panel.request("window")
        change = asyncio.create_task(self.panel.apply_pending())
        async with asyncio.timeout(2):
            while not self.panel._window.letting_go():
                await asyncio.sleep(0.005)
        self.assertLess(await self.stop(), STOP)
        self.assertIn(("browser", "close"), self.host.trace, "it was on its way out, so it goes")
        await change

    async def test_a_steamvr_that_never_hides_it_does_not_keep_the_window(self):
        await self.open()
        self.natives[-1].slow = 10**6
        await self.panel._fallback({"open": True}, fy_panel_window.Failure("timeout"))
        await self.gone()
        self.assertIn(("browser", "close"), self.host.trace)


if __name__ == "__main__":
    unittest.main()
