"""Framey's window comes back by itself after a restart that somebody asked for in it."""

import asyncio
import json
import pathlib
import sys
import types
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

WISH = "sessionStorage.fyReopen"


class ReopenCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.fy = self.loader.fy
        self.addAsyncCleanup(self.loader.close)
        self.controller = types.SimpleNamespace(
            toggle_launcher=mock.AsyncMock(return_value={"mode": "compact"}),
            status=mock.Mock(return_value={"pending": False}),
            panel_changed=mock.AsyncMock(),
            close=mock.AsyncMock(),
        )
        self.fy.panel_controller = self.controller

    def opened(self):
        return [call.args for call in self.controller.toggle_launcher.await_args_list]


class WishTests(ReopenCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.bar, task = await H.attach(self.loader, "bar")
        self.addCleanup(task.cancel)

    def wishes(self):
        return [x for x in self.bar.exprs() if x.startswith(WISH)]

    async def test_an_open_window_is_wished_back(self):
        self.fy.PANEL = True
        await self.fy.before_restart()
        self.assertEqual(len(self.wishes()), 1, "in Steam's page, which outlives the restart")

    async def test_a_window_that_was_closed_meanwhile_stays_closed(self):
        self.fy.PANEL = False
        await self.fy.before_restart()
        self.assertEqual(self.wishes(), [])

    async def test_starting_without_plugins_always_leads_back_to_framey(self):
        reply = await self.loader.core("start_plain", True)
        self.assertTrue(reply["restart"])
        self.assertEqual(
            len(self.wishes()), 1, "also from the card over a window that did not open"
        )

    async def test_the_page_where_the_person_was_waits_with_the_wish(self):
        reopen = self.fy.use("fy_reopen")
        self.fy.PANEL = True
        for shown, kept in (("#home", "#home"), ("lamp:timers", "lamp:timers"), ("#launcher", "")):
            reopen.page(self.fy, shown)
            await self.fy.before_restart()
            self.assertTrue(self.wishes()[-1].endswith("fyReopenPage=%s" % json.dumps(kept)))

    async def test_starting_with_or_without_plugins_leads_to_the_window_never_to_the_strip(self):
        reopen = self.fy.use("fy_reopen")
        for on, shown, kept in (
            (True, "#home", "#home"),
            (False, "#launcher", "#home"),
            (True, "lamp", "#home"),
            (False, "#modules", "#modules"),
        ):
            reopen.page(self.fy, shown)
            await self.fy.use("fy_switches").start_plain(self.fy, on)
            self.fy.PANEL = True
            await self.fy.before_restart()  # It wishes for an open window once more.
            self.assertTrue(self.wishes()[-1].endswith("fyReopenPage=%s" % json.dumps(kept)), shown)

    async def test_a_page_that_hangs_holds_no_restart_up(self):
        async def never(*args):
            await asyncio.Event().wait()

        self.fy.PANEL = True
        with mock.patch.object(self.fy, "send", never):
            await asyncio.wait_for(self.fy.before_restart(), 10)

    async def test_the_restart_happens_without_this_part(self):
        self.fy.PANEL = True
        self.fy.MODS["fy_reopen"] = None
        await self.fy.before_restart()
        self.assertEqual(self.wishes(), [])


class AgainTests(ReopenCase):
    async def again(self, **more):
        return await asyncio.wait_for(
            self.fy.core("toggle", {"again": True, "anchor_x": 0.25, **more}), 10
        )

    async def test_it_opens_the_window_on_the_page_where_the_person_was(self):
        self.fy.STARTED = True
        routes = []

        async def route(page):
            routes.append(page)
            return True

        async def opens(*args, **how):
            self.fy.PANEL = True
            return {"mode": "expanded"}

        self.controller.toggle_launcher.side_effect = opens
        with mock.patch.object(self.fy, "ui_panel_route", route):
            for page, whole, asked in (
                ("#home", True, []),  # The page itself knows which of its tabs was open.
                ("lamp", True, ["lamp"]),
                ("", False, []),
                ("#launcher", False, []),
                ("alert('x')", False, []),
                (7, False, []),
            ):
                self.fy.PANEL = False
                routes.clear()
                await self.again(page=page)
                called = self.controller.toggle_launcher.await_args
                self.assertEqual(called.kwargs.get("whole", False), whole, page)
                self.assertEqual(routes, asked, page)

    async def test_a_window_that_did_not_open_is_led_nowhere(self):
        self.fy.STARTED = True
        with mock.patch.object(self.fy, "ui_panel_route", mock.AsyncMock()) as route:
            await self.again(page="lamp")
        route.assert_not_called()

    async def test_it_opens_where_the_button_is(self):
        self.fy.STARTED = True
        await self.again()
        self.assertEqual(self.opened(), [(0.25,)])

    async def test_it_waits_until_framey_has_started(self):
        self.fy.STARTED = False
        waiting = asyncio.ensure_future(self.again())
        await asyncio.sleep(0.6)
        self.assertEqual(self.opened(), [])
        self.fy.STARTED = True
        await waiting
        self.assertEqual(self.opened(), [(0.25,)])

    async def test_a_press_that_was_faster_is_not_undone(self):
        self.fy.STARTED = True
        self.fy.PANEL = True
        await self.again()
        self.assertEqual(self.opened(), [], "a second one would close it")

    async def test_it_is_no_press_of_a_person(self):
        self.fy.STARTED = True
        with mock.patch.object(self.fy.use("fy_doubt"), "pressed") as counted:
            await self.again()
        counted.assert_not_called()

    async def test_a_start_that_takes_too_long_is_tried_all_the_same(self):
        self.fy.STARTED = False
        with mock.patch.object(self.fy.use("fy_reopen"), "PATIENCE", 0.3):
            await self.again()
        self.assertEqual(self.opened(), [(0.25,)], "the button then says why it did not open")

    async def test_the_start_says_when_it_is_done(self):
        self.controller.start = mock.AsyncMock()
        self.assertFalse(self.fy.STARTED)
        await self.fy.start_parts()
        self.assertTrue(self.fy.STARTED)


if __name__ == "__main__":
    unittest.main()
