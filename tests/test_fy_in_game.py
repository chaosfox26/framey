"""Framey with an app in front: its launcher and pages open over Steam's menu and stay open.

These use a stand-in Steam and SteamVR. What the real ones answer during a game is not known here.
"""

import asyncio
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]

import fy_panel
import fy_panel_window
import fy_platform
import test_fy_steam_changes as stand_in


class SteamVR(stand_in.SteamVR):
    def missing_target(self):
        self.last_error, self.problem = "Steam panel is unavailable", "steam_window_unavailable"
        return {"ok": False, "error": self.last_error}

    def place(self, name, found):
        if not found:
            return self.missing_target()
        self.steam.places.append(name)
        return self.done()

    def position_right(self, key=None):
        return self.place("beside Steam", self.steam.has_window)

    def window_above_bar(self):
        return self.place("window above the bar", self.steam.has_bar)

    def position_above_bar(self, *_):
        return self.place("launcher above the bar", self.steam.has_bar)

    def show_own(self):
        self.steam.taken_away = False
        return self.done()

    def hide_own(self):
        self.steam.taken_away = True
        return self.done()

    def own_visible(self):
        return super().own_visible() and not self.steam.taken_away

    def dashboard_visible(self):
        self.last_error = None
        return self.steam.menu_open


class InGameTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        for patch in (
            mock.patch.object(fy_platform, "versions", return_value={}),
            mock.patch.object(fy_platform, "steamvr_started", lambda: 1),
            mock.patch.object(fy_panel_window, "FIND_TIMEOUT", 0.3),
            mock.patch.object(fy_panel, "POLL_INTERVAL", 0.01),
            mock.patch.object(fy_panel, "ALIGN_INTERVAL", 0),
            mock.patch.object(fy_panel, "VISIBILITY_INTERVAL", 0.001),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.steam = stand_in.Steam()
        self.steam.menu_open = self.steam.has_window = self.steam.has_bar = True
        self.steam.taken_away = False  # By SteamVR, whatever Steam's page does.
        self.steam.places = []
        self.host = stand_in.Host(self.steam)

        async def run(fn, *args):
            return fn(*args)

        self.panel = fy_panel.Controller(
            self.host, native_factory=lambda enabled: SteamVR(self.steam), native_runner=run
        )
        self.host.panel_controller = self.panel
        self.addAsyncCleanup(self.panel.close)
        self.app_in_front()

    def app_in_front(self):
        self.steam.break_with["target"] = "app_target_unavailable"

    async def open_page(self):
        """Press the icon, then a tile, the way fy_session carries it out."""
        self.assertEqual((await self.panel.toggle_launcher(0.5))["mode"], "compact")
        reply = await self.panel.launch("#settings")
        if reply.get("pending"):
            await self.panel.apply_pending()
        return reply

    async def looks(self):
        """Several of the regular looks that Framey takes while its window is open."""
        before = len(self.steam.places)
        async with asyncio.timeout(5):
            while len(self.steam.places) < before + 3:
                await asyncio.sleep(0.005)

    async def until(self, ready):
        async with asyncio.timeout(5):
            while not ready():
                await asyncio.sleep(0.005)

    def assert_page_open(self, place):
        self.assertEqual((self.panel.mode, self.steam.window), ("window", "shown"))
        self.assertTrue(self.host.PANEL and self.panel.visible)
        self.assertEqual(self.steam.places[-1], place)
        self.assertEqual((self.host.said, self.host.lines), ([], []))

    async def test_a_page_opens_beside_steam_and_stays_open(self):
        reply = await self.open_page()
        self.assertFalse(reply.get("error"), reply)
        await self.looks()
        self.assert_page_open("beside Steam")

    async def test_an_app_that_comes_to_the_front_does_not_close_an_open_page(self):
        self.steam.break_with.clear()
        await self.open_page()
        self.app_in_front()
        await self.looks()
        self.assert_page_open("beside Steam")

    async def test_without_steams_window_the_page_stands_above_the_bar(self):
        self.steam.has_window = False
        await self.open_page()
        await self.looks()
        self.assert_page_open("window above the bar")
        self.steam.has_window = True
        await self.looks()
        self.assert_page_open("beside Steam")

    async def test_the_window_hides_with_the_menu_and_comes_back_with_it(self):
        await self.open_page()
        self.steam.menu_open = False
        await self.until(lambda: self.steam.window == "hidden")
        self.assertTrue(self.host.PANEL)
        self.steam.menu_open = True
        await self.until(lambda: self.panel.visible)
        await self.looks()
        self.assert_page_open("beside Steam")

    async def test_a_slow_steam_page_does_not_keep_the_window_over_the_game(self):
        await self.open_page()
        self.steam.silent = True
        self.steam.menu_open = False
        async with asyncio.timeout(1):
            while not self.steam.taken_away:
                await asyncio.sleep(0.005)

    async def test_an_open_page_moves_only_after_three_looks_without_steams_window(self):
        await self.open_page()
        await self.until(lambda: self.panel._monitor)
        self.panel._monitor.cancel()  # The looks below are the only ones.
        for has_window, place in (
            (False, "beside Steam"),
            (False, "beside Steam"),
            (True, "beside Steam"),
            (False, "beside Steam"),
            (False, "beside Steam"),
            (False, "window above the bar"),
            (False, "window above the bar"),
            (True, "beside Steam"),
        ):
            self.steam.has_window = has_window
            await self.panel._sync_native()
            self.assertEqual(self.steam.places[-1], place)

    async def test_failures_while_the_menu_is_closed_never_open_framey_inside_steam(self):
        for _ in range(3):
            await self.open_page()
            self.steam.menu_open = False
            await self.until(lambda: self.steam.taken_away and not self.panel.visible)
            self.steam.restart()  # The window is gone, and nobody pressed anything.
            await self.until(lambda: self.panel.mode == "embedded" and not self.panel._transition_busy())
            self.assertFalse(self.host.PANEL)
            self.assertNotIn("inside_steam", self.panel.status())
            self.steam.menu_open = True

    async def test_a_page_that_cannot_be_placed_says_so_at_the_button(self):
        await self.panel.toggle_launcher(0.5)
        self.steam.has_window = self.steam.has_bar = False
        await self.panel.launch("#settings")
        await self.panel.apply_pending()
        self.assertFalse(self.host.PANEL)
        self.assertEqual(self.host.said, ["Framey cannot find Steam's window. Press again."])

    async def test_a_menu_that_steamvr_calls_closed_is_not_a_silent_press(self):
        self.steam.menu_open = False
        words = "SteamVR says that Steam's menu is closed. Press again."
        await self.panel.toggle_launcher(0.5)
        self.assertEqual((self.host.said, self.steam.window), ([words], "hidden"))
        self.assertIn("(menu_closed)", self.host.lines[0])
        await self.panel.toggle_launcher(0.5)
        self.assertTrue(self.host.PANEL, "nothing was on screen, so this press was meant to open")
        self.assertEqual(self.host.said, [words] * 2)
        self.steam.menu_open = True
        await self.until(lambda: self.panel.visible)
        self.assertEqual(fy_platform.get(self.host).problems(), [])
        await self.panel.toggle_launcher(0.5)
        self.assertFalse(self.host.PANEL, "it is on screen, so this press closes it")

    async def test_inside_steam_it_says_that_the_app_may_hide_it(self):
        self.steam.break_with["ensure"] = "factory_unavailable"
        await self.panel.toggle_launcher(0.5)
        self.assertTrue(self.panel.status()["inside_steam"])
        self.assertEqual(self.host.said, [fy_panel.BEHIND_APP])
        self.assertLessEqual(len(fy_panel.BEHIND_APP), 62)
        self.assertEqual(self.host.shown_busy, [True, False], "the words come after 'Opening'")

    async def test_inside_steam_without_an_app_needs_no_words(self):
        self.steam.break_with.clear()
        self.steam.break_with["ensure"] = "factory_unavailable"
        await self.panel.toggle_launcher(0.5)
        self.assertEqual(self.host.said, [])


if __name__ == "__main__":
    unittest.main()
