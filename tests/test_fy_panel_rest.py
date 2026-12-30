"""Framey's window is open and Steam's menu closes: Framey sleeps until SteamVR says something new.

On 30 December 2026 Framey asked SteamVR twice a second for as long as it waited, which cost 0.25%
of a core. Each question woke Framey and one of its threads. These tests count how often Framey is
woken, with the real helper and a made-up SteamVR behind it.
"""

import asyncio
import os
import signal
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

import fy_overlay_helper
import fy_panel
import test_fy_panel as fakes

HOLDS_STILL = 2.0  # Seconds in which a Framey that asks twice a second is woken 8 times or more.
WAKES = 1  # The end of the sleep that does the counting.


class Counted(fy_overlay_helper.Helper):
    """The real helper's front, which notes each question that Framey asks."""

    def __init__(self, *args):
        self.asked = []
        super().__init__(*args)

    def _exchange(self, name, args):
        self.asked.append(name)
        return super()._exchange(name, args)


class Rest(unittest.IsolatedAsyncioTestCase):
    mood = ""

    async def asyncSetUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.notes = Path(folder.name) / "notes"
        self.now = self.notes.with_name("now")
        self.wakes = 0
        await self.fresh()

    async def fresh(self):
        self.now.write_text("")
        self.host = fakes.FakeHost()
        self.natives = []

        def native(enabled):
            fixture = str(ROOT / "tests/fixtures/overlay_helper.py")
            command = (sys.executable, "-B", fixture, str(self.notes), self.mood)
            self.natives.append(Counted(enabled, command))
            return self.natives[-1]

        self.panel = self.host.panel_controller = fy_panel.Controller(
            self.host, native_factory=native, browser_factory=lambda _: fakes.FakeBrowser([])
        )
        self.addAsyncCleanup(self.panel.close)

    def steamvr(self, *words):
        """Change the made-up SteamVR in one step, so that nobody reads half of it."""
        new = self.now.with_name("new")
        new.write_text(" ".join(words))
        new.replace(self.now)

    async def until(self, ready, seconds=10):
        async with asyncio.timeout(seconds):
            while not ready():
                await asyncio.sleep(0.01)

    async def open(self, mode):
        self.assertFalse((await self.panel.request(mode)).get("error"))
        self.assertFalse((await self.panel.apply_pending()).get("error"))
        self.assertTrue(self.panel.visible)

    async def menu_closes(self, mode="window"):
        """Open Framey, close Steam's menu, and leave Framey until it has seen that."""
        await self.open(mode)
        self.steamvr("closed")
        await self.until(lambda: not self.panel._menu_open and self.panel._shown is not None)
        await asyncio.sleep(0.2)  # So that it has finished what follows from that.

    async def woken(self, seconds):
        """How often this program woke, and what it asked, in a time without anything new."""
        selector = asyncio.get_running_loop()._selector
        wakes, asked = 0, len(self.natives[-1].asked)
        select = selector.select

        def counted(timeout=None):
            nonlocal wakes
            found = select(timeout)
            wakes += timeout is None or timeout > 0
            return found

        with mock.patch.object(selector, "select", counted):
            await asyncio.sleep(seconds)
        return wakes, self.natives[-1].asked[asked:]


class WaitingTests(Rest):
    async def test_framey_sleeps_while_its_window_waits_for_the_menu(self):
        for mode in ("window", "compact", "dashboard", "floating"):
            with self.subTest(mode):
                await self.fresh()
                await self.menu_closes(mode)
                self.assertEqual(self.panel.visible, mode == "floating")
                wakes, asked = await self.woken(HOLDS_STILL)
                self.assertEqual(asked, [], "nothing is new, so nothing is asked")
                self.assertLessEqual(wakes, WAKES)

    async def test_the_window_is_back_as_soon_as_with_the_questions(self):
        await self.menu_closes()
        slowest = 0
        for pause in (0, 0.17, 0.31):
            await asyncio.sleep(0.6 + pause)
            self.steamvr()
            began = time.monotonic()
            await self.until(lambda: self.panel.visible)
            slowest = max(slowest, time.monotonic() - began)
            self.steamvr("closed")
            await self.until(lambda: not self.panel.visible)
        # Half a second between two looks, and some time for a slow computer.
        self.assertLess(slowest, fy_panel.POLL_INTERVAL + 0.25)

    async def test_a_floating_panel_gives_the_pointers_back_when_the_menu_opens(self):
        await self.menu_closes("floating")
        self.assertTrue(self.panel._interactive)
        self.steamvr()
        await self.until(lambda: self.panel._interactive is False, 3)
        self.assertTrue(self.panel.visible)

    async def test_closing_framey_while_it_waits_ends_the_helper(self):
        await self.menu_closes()
        self.host.PANEL = False
        await self.panel.panel_changed(False)
        self.assertIsNone(self.natives[-1]._process)
        self.assertEqual(self.panel.mode, "window")
        self.assertEqual((await self.woken(1))[1], [])
        self.host.PANEL = True
        self.steamvr()
        await self.panel.panel_changed(True)
        self.assertTrue(self.panel.visible)

    async def test_another_question_does_not_end_the_waiting(self):
        await self.menu_closes()
        self.assertIs(await self.panel._native_call("own_visible"), False)
        await asyncio.sleep(0.7)
        self.assertEqual((await self.woken(1))[1], [], "it sleeps again")
        self.steamvr()
        await self.until(lambda: self.panel.visible, 3)


class TroubleTests(Rest):
    async def notices(self, code, seconds):
        failed = mock.Mock(side_effect=self.panel._trouble.failed)
        with mock.patch.object(self.panel._trouble, "failed", failed):
            began = time.monotonic()
            await self.until(lambda: self.panel.mode == "embedded", seconds)
            self.assertLess(time.monotonic() - began, seconds)
        self.assertEqual(failed.call_args.args[0], code)
        self.assertTrue(self.panel.error)
        self.steamvr()
        await self.until(lambda: not self.panel._transition_busy())
        await self.open("window")  # The next opening works again.

    async def test_a_helper_that_ends_is_noticed(self):
        await self.menu_closes()
        os.kill(self.natives[-1]._process.pid, signal.SIGKILL)
        await self.notices("steamvr_unavailable", 1.5)

    async def test_a_steamvr_that_hangs_is_noticed(self):
        await self.menu_closes()
        self.steamvr("closed", "hangs")
        await self.notices("steamvr_silent", 2.5)

    async def test_a_window_that_vanishes_is_noticed(self):
        await self.menu_closes()
        self.steamvr("closed", "lost")
        await self.notices("window_lost", 1.5)

    async def test_a_helper_that_stands_still_is_noticed_by_the_rare_look(self):
        with mock.patch.object(fy_panel, "RARE_LOOK", 1.0, create=True):
            await self.menu_closes()
            process = self.natives[-1]._process
            os.kill(process.pid, signal.SIGSTOP)
            await self.notices("steamvr_silent", 4)
            self.assertIsNotNone(process.poll())


class OlderHelperTests(Rest):
    mood = "older"

    async def test_an_older_helper_is_asked_as_before(self):
        await self.menu_closes()
        _, asked = await self.woken(HOLDS_STILL)
        self.assertEqual(set(asked), {"dashboard_visible", "own_visible"})
        self.assertEqual(len(self.natives), 1)
        self.steamvr()
        await self.until(lambda: self.panel.visible, 3)
        self.assertEqual(self.notes.read_text().count("started"), 1, "the same one all the time")


if __name__ == "__main__":
    unittest.main()
