"""Framey's window comes back by itself, once, when Steam's pages went and nobody had closed it."""

import asyncio
import json
import pathlib
import re
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import fy_panel
import fy_panel_window
import fy_platform
import fy_reopen
import test_fy_steam_changes as world
import test_fy_way_in as way
from jharness import settle
from test_fy_panel import FakeBrowser

LOADED = types.SimpleNamespace  # Stands for one connection to a page.


class Steam(world.Steam):
    def __init__(self):
        super().__init__()
        self.front = "steam"  # "app": a game. None: Steam does not say.
        self.can_make = True  # False: the page that makes windows is still loading.

    def answer(self, action):
        if action == "probe":
            self.asked.append(action)
            return {"ok": True, "available": self.can_make}
        if action == "target" and self.front != "steam":
            self.asked.append(action)
            lost = "target_context_unavailable"
            return {"ok": False, "code": "app_target_unavailable" if self.front else lost}
        return super().answer(action)


class SteamVR(world.SteamVR):
    def dashboard_visible(self):
        self.last_error = None
        return self.steam.menu

    def own_visible(self):
        return super().own_visible() and self.steam.menu


class Host(world.Host):
    """Framey with a clock of its own. Which of Steam's pages are there is said by hand."""

    PLUGINS = pathlib.Path("made-up")

    def __init__(self, steam):
        super().__init__(steam)
        self.now, self.stopping, self.TASKS, self.BG = 1000.0, False, set(), set()
        self.bar, self.toasts, self.has_part = self.new_bar(1), [], True
        self.main = None
        self.steam.menu = True

    def new_bar(self, number):
        async def look(script):
            await self.send("bar", re.search(r"&&\((FYBar\.say\(.*\)),true\)$", script)[1])
            return True

        return LOADED(target_id="BAR%d" % number, look=look)

    @property
    def LIVE(self):
        pages = {"bar": self.bar} if self.bar else {}
        if self.main:
            pages["main"] = self.main
        if self.UI_SURFACE == "panel" and self.own_page:
            pages["panel"] = LOADED(target_id="OWN")
        return pages

    def use(self, name):
        return fy_reopen if self.has_part and name == "fy_reopen" else None

    def mono(self):
        return self.now

    def spawn(self, coro):
        task = asyncio.ensure_future(coro)
        self.BG.add(task)
        task.add_done_callback(self.BG.discard)
        return task

    def ui_name(self):
        return self.UI_SURFACE

    async def send(self, page, expression):
        if page == "bar" and not self.bar:
            return
        await super().send(page, expression)
        if found := re.search(r"Framey\.toast\((\".*?\"),", expression):
            self.toasts.append(json.loads(found[1]))

    async def ui_panel_visibility(self, on):  # As fy_surface does it, see WithTheRealConnections.
        await super().ui_panel_visibility(on)
        if on:
            await fy_reopen.shown(self)

    def ok_id(self, pid):
        return bool(re.fullmatch("[a-z]+", pid))

    def manifest(self, folder):
        return {"id": folder.name, "name": folder.name.title()}

    def panel_route_allowed(self, route):
        return True


class Case(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.steam = Steam()
        for patch in (
            mock.patch.object(fy_platform, "versions", return_value={}),
            mock.patch.object(fy_platform, "steamvr_started", lambda: self.steam.steamvr_starts),
            mock.patch.object(fy_panel_window, "FIND_TIMEOUT", 0.3),
            mock.patch.object(fy_panel, "VISIBILITY_INTERVAL", 0.001),
            mock.patch.object(fy_panel, "POLL_INTERVAL", 0.01),
            mock.patch.object(fy_reopen, "STEP", 0.005),
            mock.patch.object(fy_reopen, "steam_began", lambda: self.began),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.began = 1.0  # Long before anything here.
        self.host = Host(self.steam)

        async def run(fn, *args):
            return fn(*args)

        self.panel = self.host.panel_controller = fy_panel.Controller(
            self.host, native_factory=lambda enabled: SteamVR(self.steam), native_runner=run
        )
        self.addAsyncCleanup(self.end)
        # The window comes back within milliseconds here, in Framey after a second. So it waits until the test has seen
        # it gone, or a slow computer misses that moment.
        self.may_come, settled = False, self.panel.settled
        self.panel.settled = lambda: self.may_come and settled()

    async def end(self):
        self.host.stopping = True
        for task in list(self.host.BG):
            task.cancel()
        await asyncio.gather(*self.host.BG, return_exceptions=True)
        await self.panel.close()

    async def until(self, ready):
        async with asyncio.timeout(5):
            while not ready():
                await asyncio.sleep(0.002)

    async def open_on(self, page, stays=60):
        """A person opens Framey, goes to this page and stays there for so many seconds."""
        await self.panel.toggle_launcher(0.25)
        if page != "#launcher":
            await self.panel.launch(page)
            await self.panel.apply_pending()
        self.assertTrue(self.panel.visible)
        self.host.route = None
        self.host.now += stays

    def pages_go(self, steam_too=False):
        self.host.bar = None
        self.steam.restart()
        self.host.own_page = False
        if steam_too:
            self.began = None

    async def pages_come(self, number=2, steam_too=False):
        self.host.own_page, self.host.bar = True, self.host.new_bar(number)
        if steam_too:
            self.began = float("inf")

    async def gone(self):
        """Framey has seen that its window went."""
        await self.until(lambda: not self.host.PANEL and not self.panel._changing())
        self.may_come = True

    async def settled(self):
        """Framey has done what it wanted to do about it."""
        state, self.may_come = fy_reopen.state(self.host), True
        await self.until(lambda: state.task is not None and state.task.done())
        self.may_come = False

    async def lose(self, number=2, **how):
        self.pages_go(**how)
        await self.gone()
        await self.pages_come(number, **how)
        await self.settled()

    def told(self):
        return [line for line in self.host.lines if line.startswith("At ")]


class ComesBack(Case):
    async def test_all_pages_went_and_it_opens_on_the_page_of_the_same_plugin(self):
        await self.open_on("fan")
        await self.lose()
        self.assertTrue(self.host.PANEL and self.panel.visible)
        self.assertEqual((self.panel.mode, self.host.route), ("window", "fan"))
        self.assertEqual(self.host.toasts, ["Steam restarted its pages, so Framey opened again."])
        self.assertEqual(self.host.said, [], "no word at the button about a window that is there")
        self.assertEqual(len(self.told()), 1, self.host.lines)
        self.assertRegex(
            self.told()[0], r"^At \d\d:\d\d:\d\d .*Steam itself ran on.*again by itself.*fan"
        )

    async def test_only_frameys_page_went(self):
        await self.open_on("fan")
        self.steam.restart()
        self.host.own_page = False
        await self.gone()
        self.host.own_page = True
        await self.settled()
        self.assertEqual(self.host.route, "fan")
        self.assertEqual(
            self.host.toasts, ["Framey's window had closed by itself, so it opened again."]
        )
        self.assertIn("Steam's other pages stayed", self.told()[0])

    async def test_the_whole_of_steam_restarted(self):
        await self.open_on("fan")
        await self.lose(steam_too=True)
        self.assertEqual(self.host.route, "fan")
        self.assertEqual(self.host.toasts, ["Steam has restarted, so Framey opened again."])
        self.assertIn("the whole of Steam restarted", self.told()[0])

    async def test_the_strip_of_tiles_comes_back_as_the_strip_and_the_button_says_why(self):
        await self.open_on("#launcher")
        await self.lose()
        self.assertEqual((self.panel.mode, self.host.route), ("compact", "#launcher"))
        self.assertEqual(self.host.toasts, [], "it would cover the tiles")
        self.assertEqual(self.host.said, ["Steam restarted its pages, so Framey opened again."])

    async def test_a_page_opened_inside_the_window_is_the_one_that_comes_back(self):
        await self.open_on("#home")
        for said in ("clock:hands", "');alert(1)//", None, 7):
            await fy_reopen.METHODS["window_page"](self.host, said)
        self.host.now += 60
        await self.lose()
        self.assertEqual(self.host.route, "clock:hands")

    async def test_framey_inside_steams_own_page_comes_back_too(self):
        self.steam.break_with["ensure"] = "factory_unavailable"
        self.host.main = LOADED(target_id="MAIN1", ready=True)
        await self.panel.toggle_launcher(0.25)
        self.assertTrue(self.panel.status()["inside_steam"])
        self.host.bar = self.host.main = None
        await self.host.panel(False)  # What fy_session does when that page is gone.
        await self.until(lambda: not self.panel._changing())
        self.assertFalse(self.host.PANEL)
        await self.pages_come()
        self.host.main = LOADED(target_id="MAIN2", ready=True)
        await self.settled()
        self.assertTrue(self.host.PANEL)
        self.assertEqual(self.host.toasts, ["Steam restarted its pages, so Framey opened again."])

    async def test_steam_that_still_loads_is_waited_for(self):
        await self.open_on("fan")
        self.steam.can_make, self.steam.front = False, None
        self.pages_go()
        await self.gone()
        await self.pages_come()
        await self.until(lambda: self.steam.asked.count("target") > 2)
        self.steam.front = "steam"
        await self.until(lambda: self.steam.asked.count("probe") > 2)
        self.assertFalse(self.host.PANEL)
        self.steam.can_make = True
        await self.settled()
        self.assertTrue(self.host.PANEL)

    async def test_steamvr_that_still_starts_is_waited_for(self):
        """One try is all there is, so it may not be spent while SteamVR cannot show anything."""
        await self.open_on("fan")
        self.steam.steamvr_starts = None
        self.pages_go()
        await self.gone()
        await self.pages_come()
        looks = len(self.steam.asked)
        await self.until(lambda: self.steam.asked[looks:].count("target") > 2)
        self.assertFalse(self.host.PANEL)
        self.steam.steamvr_starts = 2
        await self.settled()
        self.assertEqual((self.host.PANEL, self.host.route), (True, "fan"))

    async def test_a_press_that_met_steam_as_it_went_ends_in_the_strip_it_asked_for(self):
        await self.open_on("fan")
        self.steam.running = False
        await self.panel.toggle_launcher(0.25)
        self.assertFalse(self.host.PANEL)
        self.assertEqual(
            self.host.said, [], "it does not say 'Press again' and then open by itself"
        )
        self.steam.running = True
        await self.settled()
        self.assertEqual((self.panel.mode, self.host.PANEL), ("compact", True))


class APageThatHadJustOpened(Case):
    """It may be what ended Steam's page, so it is not opened again. Nobody says that it was: nobody knows."""

    async def test_framey_comes_back_on_its_first_page_and_names_the_plugin(self):
        await self.open_on("fan", stays=9)
        await self.lose()
        self.assertEqual((self.host.PANEL, self.host.route), (True, "#home"))
        self.assertEqual(fy_reopen.state(self.host).page, "#home")
        words = "Steam's pages ended just after Fan opened. Back on the first page."
        self.assertEqual(self.host.toasts, [words])

    async def test_the_same_when_only_frameys_page_went(self):
        await self.open_on("fan", stays=9)
        self.steam.restart()
        await self.gone()
        await self.settled()
        words = "Framey's window closed just after Fan opened. Back on the first page."
        self.assertEqual((self.host.route, self.host.toasts), ("#home", [words]))

    async def test_one_of_frameys_own_pages_names_nobody(self):
        await self.open_on("#settings", stays=9)
        await self.lose()
        self.assertEqual((self.host.PANEL, self.host.route), (True, "#home"))
        self.assertEqual(self.host.toasts, ["Steam restarted its pages, so Framey opened again."])

    async def test_the_strip_of_tiles_stays_the_strip(self):
        await self.open_on("#launcher", stays=1)
        await self.lose()
        self.assertEqual(self.panel.mode, "compact")


class TheLineWaits(Case):
    async def test_until_somebody_can_see_it(self):
        await self.open_on("fan")
        self.steam.menu = False
        await self.until(lambda: not self.panel.visible)
        await self.lose()
        self.assertEqual((self.host.PANEL, self.panel.visible, self.host.toasts), (True, False, []))
        self.steam.menu = True
        await self.until(lambda: self.panel.visible and self.host.toasts)
        self.assertEqual(self.host.toasts, ["Steam restarted its pages, so Framey opened again."])
        self.steam.menu = False
        await self.until(lambda: not self.panel.visible)
        self.steam.menu = True
        await self.until(lambda: self.panel.visible)
        self.assertEqual(len(self.host.toasts), 1, "once")

    async def test_after_a_press_it_says_nothing_later(self):
        await self.open_on("fan")
        self.steam.menu = False
        await self.until(lambda: not self.panel.visible)
        await self.lose()
        self.steam.menu = True  # They press the button in the same moment.
        await self.panel.toggle_launcher(0.25)
        await self.until(lambda: self.panel.visible)
        self.assertEqual(self.host.toasts, [])


class StaysClosed(Case):
    def assert_closed(self, why):
        self.assertFalse(self.host.PANEL)
        self.assertEqual(self.host.toasts, [])
        self.assertEqual(len(self.told()), 1, self.host.lines)
        self.assertIn(why, self.told()[0])

    async def test_closed_by_the_person_before(self):
        await self.open_on("fan")
        await self.host.panel(False)
        self.pages_go()
        await self.host.panel(False)  # What fy_session does when the page is gone.
        self.assertIsNone(fy_reopen.state(self.host).task)

    async def test_closed_by_the_person_in_the_same_moment(self):
        """The page's own word is still being answered when its connection is already over."""
        await self.open_on("fan")
        self.pages_go()
        request = asyncio.ensure_future(self.host.panel(False))
        self.host.TASKS.add(request)
        await request
        await self.until(lambda: not self.panel._changing())
        self.assertIsNone(fy_reopen.state(self.host).task)
        self.assertEqual((self.host.PANEL, self.host.said), (False, []))

    async def test_a_game_started_meanwhile(self):
        await self.open_on("fan")
        self.steam.front = "app"
        await self.lose()
        self.assert_closed("a game")

    async def test_a_game_that_begins_while_framey_opens(self):
        await self.open_on("fan")
        real = self.steam.answer

        def answer(action):
            if action == "ensure":
                self.steam.front = "app"
            return real(action)

        self.steam.answer = answer
        await self.lose()
        self.assert_closed("a game")

    async def test_the_headset_slept_meanwhile(self):
        await self.open_on("fan")
        self.pages_go()
        await self.gone()
        clock, slept = time.clock_gettime, {time.CLOCK_BOOTTIME: 3 * 3600}
        with mock.patch.object(
            time, "clock_gettime", lambda which: clock(which) + slept.get(which, 0)
        ):
            await self.pages_come()
            await self.settled()
        self.assert_closed("60 seconds")

    async def test_a_window_that_was_there_only_for_a_plugins_question(self):
        await self.panel.toggle_launcher(whole=True)
        self.host.file_window = True  # Says fy_choose, which brought it.
        self.pages_go()
        await self.gone()
        self.assertIsNone(fy_reopen.state(self.host).task)

    async def test_it_goes_again_while_it_waits_unseen(self):
        await self.open_on("fan")
        self.pages_go()
        await self.gone()
        self.steam.menu = False
        await self.pages_come()
        await self.until(lambda: self.panel.mode == "window" and self.panel.settled())
        await self.lose(3)
        self.assert_closed("closed by now")

    async def test_steam_needs_longer_than_a_minute(self):
        await self.open_on("fan")
        self.pages_go()
        await self.gone()
        self.host.now += fy_reopen.WAIT + 1
        await self.settled()
        await self.pages_come()
        self.assert_closed("60 seconds")

    async def test_steam_is_there_and_makes_no_window_for_a_minute(self):
        await self.open_on("fan")
        self.steam.can_make = False
        self.steam.restart()
        await self.gone()
        self.assertEqual(self.host.said, [], "it still tries")
        self.host.now += fy_reopen.WAIT + 1
        await self.settled()
        self.assert_closed("60 seconds")
        self.assertEqual(self.host.said, ["Framey's window closed by itself. Press again."])

    async def test_a_press_was_faster(self):
        await self.open_on("fan")
        self.pages_go()
        await self.gone()
        await self.pages_come()
        await self.panel.toggle_launcher(0.25)
        await self.settled()
        self.assertEqual((self.panel.mode, self.host.PANEL), ("compact", True))
        self.assertEqual(self.host.toasts, [])
        self.assertIn("press", self.told()[0])

    async def test_steams_menu_was_closed_meanwhile(self):
        await self.open_on("fan")
        self.pages_go()
        await self.gone()
        self.steam.menu = False
        await self.pages_come()
        await self.until(lambda: self.panel.mode == "window" and self.panel.settled())
        self.assertEqual((self.host.PANEL, self.panel.visible), (True, False), "it waits unseen")
        self.host.now += fy_reopen.WAIT + 1
        await self.settled()
        self.assert_closed("menu")

    async def test_steamvr_went_and_not_steam(self):
        await self.open_on("fan")
        with mock.patch.object(
            self.panel, "_sync_pass", side_effect=fy_panel._Failure("steamvr_silent")
        ):
            await self.gone()
        self.assertIsNone(fy_reopen.state(self.host).task)
        self.assertIn("Press again", self.host.said[0])

    async def test_a_fault_in_this_part_stops_nothing(self):
        await self.open_on("fan")
        with mock.patch.object(fy_reopen, "Loss", side_effect=RuntimeError("made up")):
            self.steam.restart()
            await self.gone()
            await self.until(lambda: self.host.said)
        self.assertIn("closed by itself. Press again.", self.host.said[0])

    async def test_without_this_part_the_button_speaks_as_before(self):
        await self.open_on("fan")
        self.host.has_part = False
        self.steam.restart()
        await self.gone()
        self.assertIn("closed by itself. Press again.", self.host.said[0])


class NeverInCircles(Case):
    async def test_a_second_time_within_ten_minutes_it_stays_closed_and_names_the_plugin(self):
        await self.open_on("fan")
        await self.lose()
        self.host.now += fy_reopen.CALM - 1
        self.host.toasts.clear()
        made = self.steam.asked.count("ensure")
        await self.lose(3)
        self.assertFalse(self.host.PANEL)
        self.assertEqual(self.steam.asked.count("ensure"), made, "nothing was opened")
        self.assertEqual(
            self.host.said, ["Steam's pages ended twice with Fan open. Press to open."]
        )
        self.assertIn("does not open a second time", self.told()[1])
        await self.panel.toggle_launcher(0.25)
        self.assertTrue(self.host.PANEL, "a press opens it as always")

    async def test_another_page_names_nobody(self):
        await self.open_on("fan")
        await self.lose()
        fy_reopen.page(self.host, "clock")
        await self.lose(3)
        self.assertEqual(self.host.said, ["Steam's pages ended again. Press to open."])

    async def test_no_third_time_either_after_a_press(self):
        await self.open_on("fan")
        await self.lose()
        await self.lose(3)
        await self.panel.toggle_launcher(0.25)
        await self.lose(4)
        self.assertFalse(self.host.PANEL)
        self.assertEqual(len(self.host.said), 2)

    async def test_after_ten_quiet_minutes_it_may_again(self):
        await self.open_on("fan")
        await self.lose()
        self.host.now += fy_reopen.CALM + 1
        await self.lose(3)
        self.assertEqual((self.host.PANEL, self.host.said), (True, []))

    async def test_pages_that_go_while_it_opens_are_not_tried_again(self):
        await self.open_on("fan")
        self.steam.break_with["ensure"] = "creation_failed"
        made = self.steam.asked.count("ensure")
        await self.lose()
        self.assertEqual(self.steam.asked.count("ensure"), made + 1)
        self.assertFalse(self.host.PANEL)
        self.assertIn("Press again", self.host.said[0])
        self.steam.break_with.clear()
        await asyncio.sleep(0.05)
        self.assertFalse(self.host.PANEL)

    async def test_a_window_that_keeps_closing_opens_inside_steam_at_the_press_after_that(self):
        await self.open_on("fan")
        for _ in range(2):
            self.steam.restart()
            await self.gone()
            await self.settled()
        self.assertIn("Framey's window closed twice with Fan open.", self.host.said[0])
        await self.panel.toggle_launcher(0.25)
        self.assertTrue(self.panel.status()["inside_steam"])
        self.assertTrue(self.host.PANEL)

    async def test_an_hour_later_its_own_window_is_tried_again(self):
        await self.open_on("fan")
        for _ in range(2):
            self.steam.restart()
            await self.gone()
            await self.settled()
        now = self.panel._now
        with mock.patch.object(self.panel, "_now", lambda: now() + 3600):
            await self.panel.toggle_launcher(0.25)
        self.assertEqual((self.panel.mode, self.panel.visible), ("compact", True))

    async def test_nothing_runs_afterwards(self):
        await self.open_on("fan")
        await self.lose()
        await self.host.panel(False)
        await self.until(lambda: not self.host.BG)


class WithTheRealConnections(way.WayInCase):
    """The same through fy_session and fy_surface: what they do when a page's connection ends."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        fy = self.fy
        for name, value in {
            "STEP": 0.01,
            "steam_began": lambda: None,
            "ready": mock.AsyncMock(return_value=True),
        }.items():
            patch = mock.patch.object(fy_reopen, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.own_window()

        def browser(host):
            made = FakeBrowser(self.trace)
            made.target = {"ok": True, "target": "steam"}
            return made

        fy.panel_controller._window.browser_factory = browser
        address = way.STEAM + "?vrOverlayKey=valve.steam.gamepadui.bar"
        self.pages.append({"url": address, "id": "bar", "webSocketDebuggerUrl": "ws://made-up/bar"})
        fy.start_surface_watches()
        self.look_for("bar")
        self.assertTrue(await settle(lambda: "bar" in fy.LIVE))
        await fy.core("toggle", {"anchor_x": 0.25})
        await fy.panel_controller.launch("#settings")
        await fy.panel_controller.apply_pending()
        self.assertEqual((fy.PANEL, fy.panel_controller.mode), (True, "window"))

    def now(self, name):
        return [page for page in self.sent_to if page.name == name][-1]

    async def over(self):
        """It can be gone and back between two looks, so this waits for what stays: the task that saw to it."""
        state = fy_reopen.state(self.fy.host)
        self.assertTrue(await settle(lambda: state.task is not None and state.task.done()))

    async def test_the_window_is_back_on_its_page_when_only_its_connection_ended(self):
        old = self.now("panel")
        fy_reopen.state(self.fy.host).since -= fy_reopen.SOON  # The page was open for a while.
        old.q.put_nowait(None)
        await self.over()
        self.assertTrue(self.fy.PANEL)
        self.assertIsNot(self.now("panel"), old)
        self.assertIn('window.Framey&&Framey.open("#settings")', self.now("panel").exprs())
        self.assertEqual(sum("Framey.toast(" in x for x in self.now("panel").exprs()), 1)

    async def test_the_window_can_say_which_page_it_shows(self):
        await self.fy.core("window_page", "clock")
        self.assertEqual(fy_reopen.state(self.fy.host).page, "clock")

    async def test_a_line_that_waits_comes_when_the_window_is_seen(self):
        fy_reopen.state(self.fy.host).line = "Made up."
        for on in (False, True, True):
            await self.fy.ui_panel_visibility(on)
        lines = [x for x in self.now("panel").exprs() if "Framey.toast(" in x]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("Made up.", lines[0])

    async def test_when_all_connections_end_at_once_it_waits_for_the_bar(self):
        old = self.now("bar")
        for name in ("panel", "main", "bar"):
            self.now(name).q.put_nowait(None)
        await self.over()
        self.assertTrue(self.fy.PANEL)
        self.assertIsNot(self.now("bar"), old)
        self.assertTrue(any("restarted its pages" in x for x in self.now("panel").exprs()))

    async def test_a_long_function_of_a_plugin_goes_on_while_all_pages_are_away(self):
        release, works = asyncio.Event(), self.fy.use("fy_work").of(self.fy.host)

        async def run(*args):
            await release.wait()
            return 7

        with mock.patch.object(self.fy.use("fy_backends"), "run", run):
            job = (await works.asked({"do": "run", "pid": "clock", "name": "count"}))["job"]
            for name in ("panel", "main", "bar"):
                self.now(name).q.put_nowait(None)
            await self.over()
            found = (await works.asked({"do": "jobs", "pid": "clock"}))["jobs"]
            self.assertEqual(found, [{"job": job, "name": "count"}], "the new page finds it")
            release.set()
            question = {"do": "watch", "pid": "clock", "page": "new", "jobs": {job: 0}}
            answer = (await works.asked(question))["jobs"]
        self.assertEqual([it["result"] for it in answer], ["7"])

    async def test_a_window_closed_by_hand_as_its_connection_ends_stays_closed(self):
        page = self.now("panel")
        page.bind(plugin="_core", method="panel", arg=False, id=0)
        page.q.put_nowait(None)
        self.assertTrue(await settle(lambda: not self.fy.PANEL))
        self.assertTrue(await settle(self.fy.panel_controller.settled))
        self.assertIsNone(fy_reopen.state(self.fy.host).task)
        self.assertFalse(self.fy.PANEL)


class WhenSteamBegan(unittest.TestCase):
    def test_it_reads_the_program_of_steam_and_nobody_elses(self):
        with tempfile.TemporaryDirectory() as folder:
            for number, name, ticks in (
                (7, "steam", 500),
                (8, "steamwebhelper", 900),
                (9, "a) b", 950),
            ):
                place = pathlib.Path(folder, str(number))
                place.mkdir()
                (place / "comm").write_text(name + "\n")
                fields = ["S"] + ["0"] * 18 + [str(ticks), "0"]
                (place / "stat").write_text("%d (%s) %s\n" % (number, name, " ".join(fields)))
            pathlib.Path(folder, "self").mkdir()
            self.assertEqual(fy_reopen.steam_began(folder), 500 / fy_reopen.TICKS)
            self.assertIsNone(fy_reopen.steam_began(folder + "/self"))


if __name__ == "__main__":
    unittest.main()
