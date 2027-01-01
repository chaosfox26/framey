"""When Framey's button speaks: after a press that failed or an open window that was lost, and only then."""

import asyncio
import json
import re
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import test_fy_steamvr_returns as returns


class ButtonSaysTests(returns.SteamVRReturnsCase):
    def said(self):
        texts = [text for page in self.world.all("bar") for text in page.exprs()]
        found = [re.search(r"FYBar\.say\((\".*\")\)$", text) for text in texts]
        return [json.loads(match[1]) for match in found if match]

    async def quiet(self):
        await self.several_looks()
        await self.settled(lambda: not self.panel_busy(), "still busy")
        await self.several_looks()

    async def assert_silent(self):
        await self.quiet()
        self.assertFalse(self.fy.PANEL)
        self.assertEqual(self.said(), [], "nobody pressed the button")

    def lose_the_window(self):
        self.world.window = None
        self.world.close_page("panel")

    async def test_a_close_that_steamvr_is_slow_to_follow_says_nothing(self):
        self.comes_back()
        await self.press()
        with mock.patch.object(self.panel._window.native, "own_visible", lambda: True):
            self.person_closes()
            await self.loss_is_seen()
        await self.assert_silent()

    async def test_a_close_as_steamvr_quits_says_nothing(self):
        self.comes_back()
        await self.press()
        self.world.steamvr = None
        self.person_closes()
        await self.assert_silent()

    async def test_after_a_close_the_window_can_go_without_a_word(self):
        self.comes_back()
        await self.press()
        await self.press()
        self.lose_the_window()
        await self.assert_silent()

    async def test_after_a_close_steamvr_can_quit_without_a_word(self):
        self.comes_back()
        await self.press()
        await self.press()
        self.world.steamvr = None
        self.lose_the_window()
        await self.assert_silent()

    async def test_an_open_window_that_goes_comes_back_and_is_explained_once(self):
        self.comes_back()
        await self.press()
        self.lose_the_window()
        words = "Framey's window had closed by itself, so it opened again."
        told = lambda: [x for page in self.world.all("bar") for x in page.exprs() if words in x]
        await self.settled(told, "nobody was told why")
        await self.quiet()
        self.assertEqual((len(told()), self.said()), (1, []), "one line, and no other one")

    async def test_a_press_while_framey_starts_is_answered(self):
        config = self.fy.settings()
        config.setdefault("prefs", {})["panel_mode"] = "compact"
        self.fy.save(config)
        panel = self.fy.use("fy_panel")
        overlay = panel.fy_overlay.NativeOverlay
        real = overlay.probe

        def slow(this):
            time.sleep(0.5)
            return real(this)

        with mock.patch.object(overlay, "probe", slow):
            starting = asyncio.create_task(panel.get(self.fy.host).start())
            await asyncio.sleep(0.1)
            self.press_now()
            await asyncio.wait((starting,), timeout=8)
        await self.quiet()
        self.assertEqual(self.said(), ["Framey is still starting. Press again in a moment."])
        await self.press()
        self.assertTrue(self.fy.PANEL)

    async def test_a_press_while_a_slow_close_is_cleaned_up_is_answered(self):
        await self.press()
        switch, waiting, go_on = self.fy.host.switch_panel_surface, asyncio.Event(), asyncio.Event()

        async def slow(*args):
            waiting.set()
            await go_on.wait()
            return await switch(*args)

        # By hand, since the loader looks such names up when asked, and mock cannot put them back.
        self.fy.host.switch_panel_surface = slow
        self.addCleanup(setattr, self.fy.host, "switch_panel_surface", switch)
        with mock.patch.object(self.panel._window.native, "own_visible", lambda: True):
            self.person_closes()
            await asyncio.wait_for(waiting.wait(), 5)
            self.press_now()
            await asyncio.sleep(0.1)
            go_on.set()
            await self.quiet()
        self.assertEqual(self.said(), ["Framey is still closing. Press again in a moment."])

    async def test_a_press_before_the_loss_is_noticed_opens_framey_again(self):
        with mock.patch.object(self.fy.use("fy_panel"), "POLL_INTERVAL", 60):
            await self.press()
            self.world.window = None
            await self.press()
            await self.assert_one_window(made=2)
        self.assertEqual(self.said(), [])


if __name__ == "__main__":
    unittest.main()
