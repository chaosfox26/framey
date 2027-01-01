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
    def host(self, safe=False, on=("a",), waits=(), hidden=(), card=None, doubt=None):
        return types.SimpleNamespace(
            CARD=card,
            DOUBT=doubt,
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

    def test_a_card_opens_the_whole_window_too(self):
        """Seen in the headset: over the small menu, the card's title and its main button stood outside the window."""
        self.assertTrue(fy_surface.only_framey(self.host(card="A file of Framey is damaged.")))
        self.assertTrue(fy_surface.only_framey(self.host(doubt="Steam ran into an error")))


class ACardOverTheMenu(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await fakes.PanelControllerTests.asyncSetUp(self)
        self.host.only_framey = lambda: False
        self.host.panel_route_allowed = lambda route: route == "#home"
        panel = types.SimpleNamespace(get=lambda host: self.controller)
        self.host.use = lambda name: panel if name == "fy_panel" else None
        self.said = []
        self.host.log = lambda *words: self.said.append(words)

    calls = fakes.PanelControllerTests.calls

    async def test_the_open_menu_becomes_the_window(self):
        await self.controller.toggle_launcher(0.5)
        self.assertEqual(self.controller.status()["mode"], "compact")
        await fy_surface.room_for_card(self.host)
        self.assertEqual(self.controller.status()["mode"], "window")
        self.assertEqual(self.calls("host", "switch")[-1][3]["tab"], "#home")
        before = len(self.calls("host", "switch"))
        await fy_surface.room_for_card(self.host)
        self.assertEqual(len(self.calls("host", "switch")), before, "once is enough")

    async def test_a_closed_framey_stays_closed(self):
        self.host.PANEL = False
        await fy_surface.room_for_card(self.host)
        self.assertEqual(self.calls("host", "route"), [])

    async def test_a_window_that_cannot_grow_keeps_its_card(self):
        await self.controller.toggle_launcher(0.5)

        async def broken(route):
            raise RuntimeError("made up")

        self.controller.launch = broken
        await fy_surface.room_for_card(self.host)
        self.assertEqual(self.said, [("room for the card:", "made up")])


if __name__ == "__main__":
    unittest.main()
