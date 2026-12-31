"""A plugin inside Steam asks for a file while its page is not in Framey's window: when the window comes up for it, when
it does not, and that it goes away again. The window itself is made up here; test_fy_panel.py has the real one."""

import asyncio
import unittest
from unittest import mock

from test_fy_picked import WINDOW, Room


class Panel:
    """As fy_panel's Controller answers. `works`: does the window come up?"""

    def __init__(self, host):
        self.host, self.did, self.works, self.mode = host, [], True, "embedded"
        self.front = {"ok": True, "target": "steam"}
        self.hold = None

    def status(self):
        return {"mode": self.mode, "visible": self.host.PANEL and self.works, "pending": False}

    async def target(self):
        return self.front

    async def toggle_launcher(self, whole=False):
        self.did.append("up" if whole else "strip")
        if self.hold:
            await self.hold.wait()
        self.host.PANEL, self.mode = True, "window"
        return self.status()

    async def launch(self, route):
        self.did.append(route)
        self.mode = "window"
        return self.status()

    async def panel_changed(self, on):
        pass


class Inside(Room):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        host = self.host
        host.PANEL = False
        self.panel = host.panel_controller = Panel(host)
        host.ui_sender = lambda: WINDOW if host.PANEL else None
        part = host.use("fy_choose")

        async def closed(on):
            self.panel.did.append("down")
            host.PANEL = on

        async def routed(route):
            pass

        host.panel, host.ui_panel_route = closed, routed
        self.rooms = ["viewer", "other"]
        for patch in (
            mock.patch.object(host.use("fy_rooms"), "hearing", lambda host: self.rooms),
            mock.patch.object(part, "APPEAR", 0.3),
            mock.patch.object(part, "LOOK", 0.05),
            mock.patch.object(part, "LINGER", 0.05),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        host.enabled = lambda pid: True

    async def asks(self, pid="viewer", **what):
        waiting, asked = await super().asks(pid, inside=True, **what)
        if asked and not waiting.done():
            await self.window("look", asked, aside=True)  # The page is there.
        return waiting, asked

    async def refused(self, code="not_shown", pid="viewer", **what):
        waiting, asked = await self.asks(pid, **what)
        self.assertEqual((await asyncio.wait_for(waiting, 5)).get("code"), code)

    async def gone(self):
        await asyncio.sleep(0.2)
        self.assertEqual((self.host.PANEL, self.panel.did[-1]), (False, "down"))

    async def test_the_window_comes_up_the_person_picks_and_it_is_gone_again(self):
        waiting, asked = await self.asks(pressed=True)
        self.assertEqual((self.panel.did, asked["aside"]), (["up"], True))
        await self.window("take", asked, at=str(self.home / "Pictures"), names=["cat.png"])
        self.assertEqual((await waiting)["picked"][0]["name"], "cat.png")
        await self.gone()

    async def test_a_window_that_was_open_stays_open(self):
        self.host.PANEL, self.panel.mode = True, "window"
        waiting, asked = await self.asks(pressed=True)
        await self.window("leave", asked)
        self.assertEqual(await waiting, {"picked": None})
        await asyncio.sleep(0.2)
        self.assertEqual((self.host.PANEL, self.panel.did), (True, []))

    async def test_the_strip_of_tiles_has_no_room_for_it(self):
        self.host.PANEL, self.panel.mode = True, "compact"
        waiting, asked = await self.asks(pressed=True)
        self.assertEqual(self.panel.did, ["#home"])
        await self.window("leave", asked)
        await waiting
        await self.gone()

    async def test_only_a_plugin_that_runs_inside_steam(self):
        self.rooms = ["other"]
        await self.refused(pressed=True)
        self.assertEqual(self.panel.did, [])

    async def test_without_a_press_it_comes_up_once(self):
        now = [100.0]
        self.host.mono = lambda: now[0]
        waiting, asked = await self.asks()
        await self.window("leave", asked)
        await waiting
        await self.gone()
        for _ in range(3):
            now[0] += 60
            await self.refused()
        self.assertEqual(self.panel.did, ["up", "down"])
        now[0] += 60
        waiting, asked = await self.asks(pressed=True)
        await self.window("take", asked, at=str(self.home / "Pictures"), names=["cat.png"])
        await waiting
        await self.gone()
        waiting, asked = await self.asks()
        self.assertIsNotNone(asked, "The person has done something since")

    async def test_the_once_counts_also_over_an_open_window(self):
        now = [100.0]
        self.host.mono = lambda: now[0]
        self.host.PANEL, self.panel.mode = True, "window"
        waiting, asked = await self.asks()
        await self.window("leave", asked)
        await waiting
        now[0] += 60
        _, asked = await self.asks()
        self.assertFalse(asked["aside"], "Then only on its own page")

    async def test_over_a_game_only_after_a_press(self):
        for front in (
            {"ok": False, "code": "app_target_unavailable"},
            {"ok": False, "code": "target_context_unavailable"},
        ):
            self.panel.front = front
            await self.refused()
        self.assertEqual(self.panel.did, [])
        _, asked = await self.asks(pressed=True)
        self.assertIsNotNone(asked)

    async def test_one_question_at_a_time(self):
        first, asked = await self.asks(pressed=True)
        await self.refused("busy", "other", pressed=True)
        self.assertFalse(first.done())
        await self.window("leave", asked)
        await first

    async def test_a_window_that_cannot_be_shown(self):
        self.panel.works = False
        await self.refused(pressed=True)
        await self.gone()

    async def test_a_window_that_takes_too_long_goes_away_when_it_comes(self):
        self.panel.hold = asyncio.Event()
        with mock.patch.object(self.host.use("fy_choose"), "BRING", 0.1):
            await self.refused(pressed=True)
        self.panel.hold.set()
        await self.gone()

    async def test_a_second_press_while_the_window_is_coming(self):
        self.panel.hold = asyncio.Event()
        first = asyncio.ensure_future(self.loader.core("files_choose", self.pressed()))
        while not self.panel.did:
            await asyncio.sleep(0)
        second = asyncio.ensure_future(self.loader.core("files_choose", self.pressed()))
        self.addCleanup(second.cancel)
        await asyncio.sleep(0.05)
        self.panel.hold.set()
        self.assertEqual((await asyncio.wait_for(first, 5))["code"], "replaced")
        self.assertFalse(second.done())
        self.assertEqual((len(self.said), self.panel.did), (1, ["up"]), "One question, one window")
        await self.window("look", self.said[-1][2], aside=True)
        await self.window("leave", self.said[-1][2])
        self.assertEqual(await asyncio.wait_for(second, 5), {"picked": None})
        await self.gone()

    def pressed(self):
        return {"pid": "viewer", "inside": True, "pressed": True}

    async def test_a_plugin_that_is_turned_off_meanwhile_leaves_nothing_behind(self):
        waiting, _ = await self.asks(pressed=True)
        self.host.enabled = lambda pid: pid != "viewer"
        self.assertEqual((await asyncio.wait_for(waiting, 5))["code"], "not_shown")
        await self.gone()
        await self.refused(pressed=True)  # And while it is off it may not ask.
        self.assertEqual(self.panel.did, ["up", "down"])

    async def test_a_window_that_is_drawn_anew_has_lost_the_question(self):
        waiting, _ = await self.asks(pressed=True)
        window = mock.AsyncMock()
        with mock.patch.object(self.host.use("fy_surface"), "ui_sender", lambda host: window):
            await self.host.use("fy_surface").refresh(self.host)
        self.assertEqual((await asyncio.wait_for(waiting, 5))["code"], "not_shown")
        _, asked = await self.asks("other", pressed=True)
        self.assertIsNotNone(asked, "Nobody else is held up")

    async def test_a_page_that_never_shows_it(self):
        waiting, asked = await Room.asks(self, inside=True, pressed=True)
        self.assertIsNotNone(asked)
        self.assertEqual((await asyncio.wait_for(waiting, 5))["code"], "not_shown")

    async def test_a_window_that_goes_meanwhile(self):
        waiting, _ = await self.asks(pressed=True)
        self.host.PANEL = False
        self.assertEqual((await asyncio.wait_for(waiting, 5))["code"], "not_shown")

    async def test_asking_again_at_once_keeps_the_window(self):
        # A Decky plugin's own filter did not like the first one.
        waiting, asked = await self.asks(pressed=True)
        await self.window("take", asked, at=str(self.home / "Pictures"), names=["cat.png"])
        await waiting
        waiting, asked = await self.asks(again=True)
        await asyncio.sleep(0.2)
        self.assertEqual(self.panel.did, ["up"])
        await self.window("leave", asked)
        await waiting
        await self.gone()


if __name__ == "__main__":
    unittest.main()
