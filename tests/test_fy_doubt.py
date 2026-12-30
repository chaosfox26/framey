"""When Framey does not react, a plugin may be in the way: the card in Steam offers to start without."""

import asyncio
import json
import pathlib
import sys
import time
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import jharness as H
from test_fy_card_in_use import CardCase, cards
from test_fy_way_in import STEAM, WayInCase

DAMAGE = "The made-up part is damaged."


class DoubtCase(CardCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.skip, self.presses = 0, 0
        self.fy.mono = lambda: time.monotonic() + self.skip
        self.fy.launcher = self.opened
        self.loader.plugin("lamp")
        self.main = await self.attach()
        await self.healthy("main")

    async def opened(self, _):
        self.presses += 1

    async def icon(self, times=5, apart=0):
        for _ in range(times):
            await self.loader.core("toggle", {"anchor_x": 0.5})
            self.skip += apart
        await asyncio.sleep(0.05)

    def card(self):
        return (cards(self.main) or [{}])[-1]

    @property
    def safe(self):
        return self.fy.CONF.parent / "safe"


class ComesTests(DoubtCase):
    async def test_five_quick_presses_bring_it_and_open_framey_all_the_same(self):
        await self.icon(4)
        self.assertNotIn("token", self.card())
        await self.icon(1)
        self.assertTrue(self.card()["doubt"])
        self.assertTrue(self.card()["plain"])
        self.assertEqual(self.presses, 5)

    async def test_five_slow_presses_do_not(self):
        await self.icon(8, apart=3)
        self.assertNotIn("token", self.card())

    async def test_it_does_not_wait_for_an_opening_that_never_ends(self):
        async def never(_):
            await asyncio.Event().wait()

        self.fy.launcher = never
        for _ in range(5):
            self.addCleanup(asyncio.create_task(self.icon(1)).cancel)
        self.assertTrue(await H.settle(lambda: self.card().get("doubt")))

    async def test_it_does_not_come_when_no_plugin_runs(self):
        await self.loader.core("disable", "lamp")
        await self.icon()
        self.assertNotIn("token", self.card())
        await self.loader.core("enable", "lamp")
        self.safe.touch()
        await self.icon()
        self.assertNotIn("token", self.card())

    async def test_it_comes_back_after_later_and_goes_by_itself(self):
        with mock.patch.object(self.fy.use("fy_doubt"), "KEEP", 0.3):
            await self.icon()
            self.assertIn("delete window.FYRescueLater", self.main.exprs())
            self.assertTrue(await H.settle(lambda: self.card() == {"close": 1}))
        self.press(self.main, "start_plain")
        await asyncio.sleep(0.2)
        self.assertFalse(self.safe.exists(), "its key ends with it")


    async def test_later_ends_the_offer_in_every_window(self):
        await self.icon()
        self.press(self.main, "card_later")
        self.assertTrue(await H.settle(lambda: self.card() == {"close": 1}))
        self.assertIsNone(self.fy.DOUBT)
        self.skip += 2  # More than five presses in one second do not count.
        await self.icon()
        self.assertTrue(self.card().get("doubt"), "five more presses ask for it again")


class StuckWindowTests(WayInCase):
    """The case the offer is for, with the real window controller: Framey's own page stops answering."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.fy.use("fy_session").asyncio = asyncio  # Its real waits: they are what is tested here.
        self.loader.plugin("lamp", {"api": 1})
        self.stuck, self.loads = False, True
        self.own_window()
        self.answering()
        self.fy.start_surface_watches()

    def answering(self):
        """The stand-in for Framey's own page answers all it is asked, until it is stuck."""
        connect = self.fy.WS.open.__func__

        async def opened(cls, url):
            page = await connect(cls, url)
            send = page.send

            async def answer(message):
                if page.name != "panel":
                    return await send(message)
                page.sent.append(message)
                text = message["params"].get("expression", "")
                if self.stuck or (not self.loads and "(function(Framey){" in text):
                    self.stuck = True
                    return
                value = page.probe if text.startswith("typeof") else 462
                if text.startswith("(function(__fyt){"):
                    page.probe = "object"
                reply = {"result": {"value": value, "objectId": "made-up"}}
                page.q.put_nowait(json.dumps({"id": message["id"], "result": reply}))

            page.send = answer
            return page

        self.fy.WS.open = classmethod(opened)

    async def open_and_stuck(self):
        await self.fy.panel_controller.start()
        self.assertEqual((self.fy.UI_SURFACE, self.fy.panel_controller.mode), ("panel", "compact"))
        await self.fy.core("toggle", {"anchor_x": 0.5})
        self.assertTrue(self.fy.PANEL, "it opens as always")
        self.stuck = True
        self.fy.host.PRESSES = None  # The press that opened it is not one of the five.

    def offers(self):
        return [c for page in self.sent_to if page.name == "main" for c in cards(page) if c.get("doubt")]

    async def presses_until_the_card(self, apart, most):
        """Each press as Steam's bar sends it: on its own, whatever the one before is still doing."""
        for count in range(1, most + 1):
            press = asyncio.create_task(self.fy.core("toggle", {"anchor_x": 0.5}))
            self.addCleanup(press.cancel)
            await asyncio.sleep(0.2)
            if self.offers():
                return count
            await asyncio.sleep(apart - 0.2)
        return None

    async def test_the_fifth_press_brings_it_once_a_second(self):
        await self.open_and_stuck()
        self.assertEqual(await self.presses_until_the_card(1, 8), 5)

    async def test_the_fifth_press_brings_it_twice_a_second(self):
        await self.open_and_stuck()
        self.assertEqual(await self.presses_until_the_card(0.5, 13), 5)

    async def test_the_fifth_press_brings_it_every_two_seconds(self):
        await self.open_and_stuck()
        self.assertEqual(await self.presses_until_the_card(2, 8), 5)

    async def test_a_plugin_that_hangs_while_the_window_loads_is_no_different(self):
        self.loads = False
        starting = asyncio.create_task(self.fy.panel_controller.start())
        self.addCleanup(starting.cancel)
        self.assertTrue(await H.settle(lambda: self.stuck, 10))
        self.assertEqual(await self.presses_until_the_card(2, 8), 5)


class OverAnErrorTests(WayInCase):
    """As seen on the headset on 30 December 2026: Steam shows an error, somebody said Later, and presses the icon five
    times. The presses come from Steam's bar as real ones do, and each opens or closes Framey's own window."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.fy.MODS.pop("fy_platform", None)
        self.fy.use("fy_session").asyncio = asyncio
        self.loader.plugin("clock", {"name": "Clock"})
        self.own_window()
        bar = {"url": STEAM + "?vrOverlayKey=valve.steam.gamepadui.bar"}
        self.pages.append(dict(bar, id="bar", webSocketDebuggerUrl="ws://made-up/bar"))
        self.box = False
        connect = self.fy.WS.open.__func__

        async def opened(cls, url):
            page = await connect(cls, url)
            send = page.send

            async def answer(message):
                if "ErrorBoundary" not in message["params"].get("expression", ""):
                    return await send(message)
                page.sent.append(message)
                reply = {"result": {"value": page.name == "main" and self.box}}
                page.q.put_nowait(json.dumps({"id": message["id"], "result": reply}))

            page.send = answer
            return page

        self.fy.WS.open = classmethod(opened)
        self.fy.use("fy_targets").get(self.fy)
        self.look_for("bar")
        self.fy.start_surface_watches()
        await self.fy.panel_controller.start()
        self.assertTrue(await H.settle(lambda: {"main", "bar", "panel"} <= set(self.fy.LIVE)))
        await self.fy.targets.add("clock", "main", "js", "one", "1")
        self.part = self.fy.use("fy_steam_error")
        await self.look()

    def page(self, name):
        return [page for page in self.sent_to if page.name == name][-1]

    def card(self):
        return (cards(self.page("main")) or [{}])[-1]

    async def look(self, times=1):
        for _ in range(times):
            await self.part.look(self.fy, "main")

    async def error_and_later(self):
        self.box = True
        await self.look(2)
        call = {"id": 1, "gen": "rescue", "plugin": "_core", "method": "card_later", "arg": None}
        self.page("main").bind(**call, t=self.card()["token"])
        self.assertTrue(await H.settle(lambda: self.card() == {"close": 1}))

    async def presses(self, times=5, apart=0.25, made=None):
        """made: when each was made, by the clock of the bar's page."""
        for n in range(times):
            arg = {"anchor_x": 0.5, **({"made": made[n]} if made else {})}
            self.page("bar").bind(id=0, plugin="_core", method="toggle", arg=arg, t=None)
            await asyncio.sleep(apart)

    async def test_five_presses_bring_the_same_card_back(self):
        await self.error_and_later()
        await self.presses(1)
        self.assertEqual(self.card(), {"close": 1})
        await self.presses(4)
        self.assertIn("steam", self.card())
        self.assertIn("pressed 5 times", self.loader.errors.getvalue(), "the log can tell it from a lost press")

    async def test_a_fault_on_the_way_to_the_card_is_logged(self):
        with mock.patch.object(self.part, "asked_for", side_effect=RuntimeError("made-up")):
            await self.presses()
        self.assertIn("could not offer help: made-up", self.loader.errors.getvalue())

    async def test_also_when_the_plugin_s_code_went_and_came_back_meanwhile(self):
        await self.error_and_later()
        self.box = False  # Framey's window loads, and takes the plugin's code out of Steam's page and puts it back.
        await self.look()
        self.box = True
        await self.look(3)
        self.assertEqual(self.card(), {"close": 1}, "the same words, within the ten minutes")
        await self.presses()
        self.assertIn("steam", self.card())
        await self.look(2)
        self.assertIn("steam", self.card(), "and it stays")

    async def test_later_ends_after_ten_minutes_for_a_case_made_anew(self):
        await self.error_and_later()
        self.box = False
        await self.look()
        self.box = True
        await self.look(2)
        self.assertEqual(self.card(), {"close": 1})
        self.clock += self.part.QUIET + 1
        await self.look()
        self.assertIn("steam", self.card())

    async def test_presses_that_steam_hands_over_late_count_by_when_they_were_made(self):
        """A page that Steam does not draw gave Framey five quick presses about six seconds apart."""
        await self.error_and_later()
        for n in range(5):
            self.assertEqual(self.card(), {"close": 1})
            await self.presses(1, made=[1000 + 700 * n])
            self.clock += 6
        self.assertIn("steam", self.card())

    async def test_slow_presses_do_not_count_and_a_page_that_says_nonsense_harms_nothing(self):
        await self.error_and_later()
        for made in ([1000 + 6000 * n for n in range(5)], [None, "5", True, {}, float("nan")]):
            for n in range(5):
                await self.presses(1, made=[made[n]])
                self.clock += 6
            self.assertEqual(self.card(), {"close": 1})
        self.assertNotIn("presses are not counted", self.loader.errors.getvalue())


class DamageFirstTests(DoubtCase):
    async def test_damage_that_is_known_is_named_and_not_the_plugins(self):
        await self.fy.show_card(DAMAGE)
        await self.icon()
        self.assertEqual(self.card()["problem"], DAMAGE)
        self.assertFalse(self.card()["doubt"])
        self.assertTrue(self.card()["plain"], "the offer is there all the same")

    async def test_damage_found_afterwards_takes_the_place(self):
        await self.icon()
        await self.fy.show_card(DAMAGE)
        self.assertEqual((self.card()["problem"], self.card()["doubt"]), (DAMAGE, False))
        await self.fy.show_card(None)
        self.assertTrue(self.card()["doubt"])


class ButtonTests(DoubtCase):
    async def test_it_starts_without_plugins_from_either_card(self):
        for damage in (None, DAMAGE):
            with self.subTest(damage=damage):
                self.safe.unlink(missing_ok=True)
                self.restarts.clear()
                await self.fy.show_card(damage)
                await self.icon()
                self.press(self.main, "start_plain", arg=False)
                self.assertTrue(await H.settle(lambda: self.restarts), cards(self.main))
                self.assertTrue(self.safe.is_file())
                self.fy.RESTART_AT = None  # The next round is a Framey that has started again.

    async def test_the_card_of_a_framey_that_cannot_run_opens_only_the_two_repairs(self):
        rescue = self.fy.use("fy_rescue")

        def pressed(method):
            call = json.dumps({"method": method, "t": "made-up"})
            event = {"method": "Runtime.bindingCalled", "params": {"payload": call}}
            return rescue.pressed(json.dumps(event), "made-up")

        self.assertEqual(pressed("loader_update"), "loader_update")
        self.assertIsNone(pressed("start_plain"))

    async def test_a_fault_in_this_part_never_keeps_framey_from_opening(self):
        broken = mock.Mock(side_effect=RuntimeError("made-up"))
        with mock.patch.object(self.fy.use("fy_doubt"), "pressed", broken):
            await self.icon(1)
        self.assertTrue(broken.called)
        self.assertEqual(self.presses, 1)

    async def test_without_this_part_the_icon_and_the_card_work_as_before(self):
        self.fy.MODS["fy_doubt"] = None
        await self.icon()
        self.assertEqual(self.presses, 5)
        await self.fy.show_card(DAMAGE)
        self.assertEqual((self.card()["problem"], self.card()["plain"]), (DAMAGE, False))


if __name__ == "__main__":
    unittest.main()
