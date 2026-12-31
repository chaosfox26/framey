"""Framey's icon while no plugin can be chosen: the window opens at once.

On 30 December 2026 all plugins were off. The menu above the icon then held one tile, Framey itself. It
looks like the icon, so a press seemed to do nothing.
"""

import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

import fy_surface
import test_fy_panel as fakes


class NothingToChoose(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await fakes.PanelControllerTests.asyncSetUp(self)
        self.host.PANEL = False
        self.host.only_framey = lambda: self.alone
        self.alone = True

    calls = fakes.PanelControllerTests.calls

    async def test_a_press_opens_the_window_and_the_next_one_closes_it(self):
        result = await self.controller.toggle_launcher(0.5)
        self.assertEqual(result["mode"], "window")
        self.assertEqual(self.browsers[-1].layout, "window")
        self.assertEqual(self.calls("host", "switch")[-1][3]["tab"], "#home")
        self.assertEqual(self.calls("host", "route")[-1][2], "#home")
        self.assertTrue(self.host.PANEL)
        await self.controller.toggle_launcher(0.5)
        self.assertFalse(self.host.PANEL)
        await self.controller.toggle_launcher(0.5)
        self.assertTrue(self.host.PANEL)
        self.assertEqual(self.calls("host", "route")[-1][2], "#home")

    async def test_the_menu_is_back_as_soon_as_there_is_a_plugin(self):
        await self.controller.toggle_launcher(0.5)
        await self.controller.toggle_launcher(0.5)
        self.alone = False
        result = await self.controller.toggle_launcher(0.5)
        self.assertEqual(result["mode"], "compact")
        self.assertEqual(self.calls("host", "route")[-1][2], "#launcher")

    async def test_the_menu_opens_when_nobody_can_say_what_there_is(self):
        def broken():
            raise RuntimeError("made up")

        self.host.only_framey = broken
        self.assertEqual((await self.controller.toggle_launcher(0.5))["mode"], "compact")


class WhatThereIs(unittest.TestCase):
    def host(self, safe=False, on=("a",), waits=(), hidden=()):
        return types.SimpleNamespace(
            safe=lambda: safe,
            manifests=lambda: [{"id": "a"}, {"id": "b"}],
            enabled=lambda pid: pid in on,
            waits=lambda meta: meta["id"] in waits,
            settings=lambda: {"modules": {"hidden": list(hidden)}},
        )

    def test_only_framey_is_there_when_no_plugin_runs_or_shows(self):
        self.assertFalse(fy_surface.only_framey(self.host()))
        self.assertTrue(fy_surface.only_framey(self.host(safe=True)))
        self.assertTrue(fy_surface.only_framey(self.host(on=())))
        self.assertTrue(fy_surface.only_framey(self.host(waits=("a",))))
        self.assertTrue(fy_surface.only_framey(self.host(hidden=("a",))))
        self.assertFalse(fy_surface.only_framey(self.host(on=("a", "b"), hidden=("a",))))


if __name__ == "__main__":
    unittest.main()
