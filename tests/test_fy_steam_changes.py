"""The panel against a stand-in Steam that changes the way an update might change it."""

import asyncio
import json
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fy_overlay_browser
import fy_overlay_helper
import fy_panel
import fy_panel_trouble
import fy_platform


class Steam:
    """Just enough of Steam: a page list, a shared page that opens windows, and SteamVR."""

    def __init__(self):
        self.title = "SharedJSContext"
        self.running = True
        self.window = None  # None, "hidden" or "shown"
        self.break_with = {}  # action -> failure code from the page
        self.vr_problem = None
        self.listed = True  # False: SteamVR never lists the window Steam made.
        self.silent = False  # True: the shared page accepts a request and never answers.
        self.appears = True  # False: SteamVR lists the window but never shows it.
        self.asked = []
        self.starts = 1
        self.steamvr_starts = 1

    def restart(self):
        self.window = None

    def start_again(self):
        """Steam itself restarts: its pages get new ids."""
        self.restart()
        self.starts += 1

    async def tabs(self):
        if not self.running:
            return []
        return [
            {
                "id": "PAGE1",
                "type": "page",
                "title": self.title,
                "url": "https://steamloopback.host/routes/",
                "webSocketDebuggerUrl": "ws://127.0.0.1:8080/devtools/page/PAGE1",
            }
        ]

    def answer(self, action):
        self.asked.append(action)
        if action in self.break_with:
            return {"ok": False, "code": self.break_with[action]}
        if action == "target":
            return {"ok": True, "target": "steam"}
        if action == "show" and self.window is None:
            return {"ok": False, "code": "popup_missing"}
        if action == "close" or action == "hide" and self.window is None:
            self.window = None
            return {"ok": True, "absent": True}
        created = self.window is None
        self.window = "shown" if action == "show" else "hidden"
        return {"ok": True, "created": created, "requested": "hide" if action == "ensure" else action}


class Socket:
    def __init__(self, steam):
        self.steam = steam

    async def send(self, message):
        config = json.loads(re.search(r"const config = (\{.*?\});", message["params"]["expression"])[1])
        value = self.steam.answer(config["action"])
        self.reply = json.dumps({"id": message["id"], "result": {"result": {"value": value}}})

    async def recv(self):
        if self.steam.silent:
            await asyncio.Event().wait()
        return self.reply

    def close(self):
        pass


class SteamVR:
    """Stand-in for fy_overlay.NativeOverlay."""

    def __init__(self, steam):
        self.steam = steam
        self.last_error = None
        self.problem = None
        self.resting = True

    def rest(self):
        self.resting = True
        return {"ok": True}

    def missing(self):
        self.resting = False
        self.last_error = None if self.steam.window else "Framey panel is unavailable"
        self.problem = None if self.steam.window else "window_lost"

    def done(self, *_):
        self.missing()
        return {"ok": self.last_error is None, "error": self.last_error}

    position_above_bar = position_right = show_own = hide_own = interactive = done

    def probe(self):
        self.problem = self.steam.vr_problem
        return {"available": self.problem is None, "error": self.problem}

    def find_own(self):
        return 1 if self.steam.window and self.steam.listed else None

    def own_visible(self):
        self.missing()
        return self.steam.window == "shown" and self.steam.appears

    def dashboard_visible(self):
        self.last_error = None
        return True

    def close(self):
        pass


class Host:
    def __init__(self, steam):
        self.steam = steam
        self.PANEL = False
        self.UI_SURFACE = "main"
        self.main_page = True
        self.own_page = True  # False: Framey's page never loads in its own window.
        self.saves = True
        self.lines, self.notices, self.route = [], [], None
        self.shown_busy, self.said = [], []
        self.WS = types.SimpleNamespace(open=self.open)
        self.tabs = steam.tabs

    @property
    def LIVE(self):
        pages = {"bar": types.SimpleNamespace(target_id="BAR%d" % self.steam.starts)}
        if self.UI_SURFACE == "panel" and self.own_page:
            pages["panel"] = types.SimpleNamespace(target_id="OWN")
        return pages

    async def open(self, endpoint):
        return Socket(self.steam)

    async def send(self, page, expression):
        found = re.search(r"FYBar\.busy\((true|false)\)", expression)
        if page == "bar" and found:
            self.shown_busy.append(found[1] == "true")
        found = re.search(r"FYBar\.say\((\".*\")\)$", expression)
        if page == "bar" and found:
            self.said.append(json.loads(found[1]))

    def cdp_owner_ok(self):
        return True

    def log(self, *words):
        self.lines.append(" ".join(map(str, words)))

    def settings(self):
        return {"prefs": {}}

    def save(self, value):
        if not self.saves:
            raise OSError("disk full")

    async def capture_panel_state(self):
        return {"open": self.PANEL, "tab": None}

    async def switch_panel_surface(self, name, state):
        self.UI_SURFACE = name
        if name == "main" and not self.main_page or name == "panel" and not self.own_page:
            raise TimeoutError
        return {"ok": True}

    async def ui_panel_visibility(self, on):
        pass

    async def ui_panel_route(self, route):
        if self.UI_SURFACE == "none" or self.UI_SURFACE == "main" and not self.main_page:
            return False
        self.route = route
        return True

    def panel_route_allowed(self, route):
        return route.startswith("#")

    async def panel(self, on):
        self.PANEL = on
        await self.panel_controller.panel_changed(on)

    async def notify_page(self, plugin, name, payload):
        if name == "notice":
            self.notices.append(payload)


class SteamChangeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        for patch in (
            mock.patch.object(fy_platform, "versions", return_value={"steamos": "9.9.9"}),
            mock.patch.object(fy_platform, "steamvr_started", lambda: self.steam.steamvr_starts),
            mock.patch.object(fy_panel, "FIND_TIMEOUT", 0.3),
            mock.patch.object(fy_panel, "VISIBILITY_INTERVAL", 0.001),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.steam = Steam()
        self.host = Host(self.steam)

        async def run(fn, *args):
            return fn(*args)

        self.panel = fy_panel.Controller(
            self.host, native_factory=lambda enabled: SteamVR(self.steam), native_runner=run
        )
        self.host.panel_controller = self.panel
        self.addAsyncCleanup(self.panel.close)

    async def click(self):
        async with asyncio.timeout(5):
            while self.panel._transition_busy():
                await asyncio.sleep(0.005)
            return await self.press()

    async def press(self):
        """A press ends in an open Framey, or in a sentence at the button. Never in silence."""
        was_open, said = self.host.PANEL, len(self.host.said)
        result = await self.panel.toggle_launcher(0.5)
        if was_open and not result.get("error") or self.host.PANEL:
            self.assertEqual(self.host.said[said:], [], "nothing went wrong")
        else:
            self.assertEqual(len(self.host.said), said + 1, result.get("error"))
            self.assert_short_and_plain(self.host.said[-1])
        return result

    def assert_short_and_plain(self, words):
        self.assertRegex(words, r"(Press again|Press again in a moment|Restart Steam to try again)\.$")
        self.assertLessEqual(len(words), 62, words)
        self.assertEqual(words.count("again"), 1, "one thing to do")
        self.assertNotRegex(words.lower(), "helper|port|overlay|panel|debug|context|error|library")

    async def test_every_reason_the_button_can_give_is_short_and_plain(self):
        for problem in fy_platform.WINDOW_PROBLEMS.values():
            if not problem.lasting:  # Those open Framey inside Steam at the first press.
                self.assert_short_and_plain(fy_panel_trouble.at_button(problem.words + " " + fy_panel.ERROR))
        self.assert_short_and_plain(fy_panel_trouble.at_button(fy_panel.TARGET_ERROR))

    async def until(self, ready):
        async with asyncio.timeout(5):
            while not ready():
                await asyncio.sleep(0.005)

    def assert_inside_steam(self):
        self.assertEqual(self.host.UI_SURFACE, "main")
        self.assertTrue(self.host.PANEL)
        self.assertEqual(self.host.route, "#home")
        self.assertTrue(self.panel.status()["inside_steam"])

    async def test_unchanged_steam_opens_framey_in_its_own_window(self):
        result = await self.click()
        self.assertEqual(result["mode"], "compact")
        self.assertEqual(self.host.UI_SURFACE, "panel")
        self.assertEqual(self.host.notices, [])
        self.assertEqual(self.host.lines, [])
        self.assertNotIn("inside_steam", result)

    async def test_renamed_page_with_a_known_name_still_works(self):
        self.steam.title = "SP"
        self.assertEqual((await self.click())["mode"], "compact")

    async def test_renamed_page_with_a_new_name_opens_inside_steam_on_the_second_click(self):
        self.steam.title = "Brand new name"
        first = await self.click()
        self.assertTrue(first["error"])
        self.assertFalse(self.host.PANEL)
        await self.click()
        self.assert_inside_steam()

    async def test_missing_object_opens_inside_steam_at_once_and_says_why_once(self):
        self.steam.break_with["ensure"] = "factory_unavailable"
        await self.click()
        self.assert_inside_steam()
        await self.click()
        self.assertFalse(self.host.PANEL)
        self.assertIsNone(self.host.route)
        await self.click()
        self.assert_inside_steam()
        self.assertEqual(len(self.host.notices), 1)
        notice = self.host.notices[0]
        self.assertIn("Steam changed how it opens windows.", notice["body"])
        self.assertIn("inside Steam", notice["title"])
        self.assertEqual(len(self.host.lines), 1)
        self.assertIn("factory_unavailable", self.host.lines[0])

    async def test_while_inside_steam_a_chosen_page_opens_there(self):
        self.steam.break_with["ensure"] = "factory_unavailable"
        await self.click()
        result = await self.panel.launch("#settings")
        self.assertTrue(result.get("ok"), result)
        self.assertEqual(self.host.route, "#settings")

    async def test_changed_window_functions_open_inside_steam_after_the_handoff(self):
        self.steam.break_with["show"] = "window_api_unavailable"
        await self.click()
        self.assert_inside_steam()

    async def test_steamvr_changes_open_inside_steam(self):
        for problem in ("library_unavailable", "interface_unavailable"):
            with self.subTest(problem=problem):
                self.steam.vr_problem = problem
                await self.click()
                self.assert_inside_steam()
                self.panel._trouble._retry_at = 0
                await self.click()

    async def test_the_own_window_returns_once_steam_is_fixed(self):
        self.steam.break_with["ensure"] = "factory_unavailable"
        await self.click()
        await self.click()
        self.steam.break_with.clear()
        self.panel._trouble._retry_at = 0
        result = await self.click()
        self.assertEqual(result["mode"], "compact")
        self.assertEqual(self.host.UI_SURFACE, "panel")
        self.assertNotIn("inside_steam", self.panel.status())
        self.assertFalse(result.get("error"))

    async def test_late_page_works_on_the_next_click(self):
        self.steam.running = False
        self.assertTrue((await self.click())["error"])
        self.steam.running = True
        result = await self.click()
        self.assertEqual(result["mode"], "compact")
        self.assertFalse(result.get("error"))

    async def test_steam_restart_loses_the_window_and_a_click_brings_it_back(self):
        await self.click()
        self.steam.restart()
        await self.panel.panel_changed(True)
        self.assertEqual(self.panel.mode, "embedded")
        result = await self.click()
        self.assertEqual(result["mode"], "compact")
        self.assertEqual(self.steam.window, "shown")

    async def test_steamvr_that_never_answers_cannot_block_the_button(self):
        stuck = asyncio.Event()
        self.addCleanup(stuck.set)

        async def run(fn, *args):
            if fn.__name__ == "probe":
                await stuck.wait()
            return fn(*args)

        self.panel._runner = run
        with mock.patch.object(fy_panel, "NATIVE_TIMEOUT", 0.01):
            await self.panel.toggle_launcher(0.5)
            await self.panel.toggle_launcher(0.5)
            self.assert_inside_steam()
            await self.panel.toggle_launcher(0.5)
            self.assertFalse(self.host.PANEL)

    async def test_after_a_call_that_hung_the_window_comes_back_without_restarting_framey(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        fixture = str(Path(__file__).parent / "fixtures/overlay_helper.py")
        mood = ["hangs"]

        def factory(enabled):
            notes = folder.name + "/notes"
            return fy_overlay_helper.Helper(enabled, (sys.executable, "-B", fixture, notes, mood[0]))

        self.panel._native_factory, self.panel._runner = factory, asyncio.to_thread
        with mock.patch.object(fy_overlay_helper, "REPLY", 0.3):
            self.assertIn("SteamVR did not answer", (await self.click())["error"])
            await self.click()
            self.assert_inside_steam()
            mood[0] = ""
            self.panel._trouble._retry_at = 0  # As if the minute were over.
            await self.click()
            self.assertEqual((await self.click())["mode"], "compact")
            self.assertTrue(self.panel.visible)

    async def test_a_click_while_the_old_window_closes_waits_instead_of_being_refused(self):
        async def run(fn, *args):
            if fn.__name__ == "close":
                await asyncio.sleep(0.05)
            return fn(*args)

        self.panel._runner = run
        await self.click()
        self.steam.restart()
        await self.panel.panel_changed(True)
        self.assertTrue(self.panel._letting_go())
        result = await self.panel.toggle_launcher(0.5)
        self.assertFalse(result.get("error"), result)
        self.assertEqual(result["mode"], "compact")

    async def test_a_lost_record_of_the_app_in_front_is_noted(self):
        await self.click()
        self.steam.break_with["target"] = "target_context_unavailable"
        result = await self.panel.launch("#settings")
        self.assertEqual(result["code"], "target_unavailable")
        self.assertEqual(self.panel.mode, "compact")
        self.assertEqual(
            fy_platform.get(self.host).report()["checks"]["focus"],
            {"state": "missing", "code": "target_context_unavailable"},
        )

    async def test_every_way_the_window_can_fail_is_logged_and_explained(self):
        async def silent(fn, *args):
            await asyncio.Event().wait()

        cases = {
            "steamvr_silent": (self.panel, "_runner", silent, "SteamVR did not answer"),
            "window_not_listed": (self.steam, "listed", False, "SteamVR did not show Framey's window"),
            "window_not_shown": (self.steam, "appears", False, "did not appear"),
            "timeout": (self.steam, "silent", True, "Steam did not answer"),
            "page_not_loaded": (self.host, "own_page", False, "Framey's page did not load"),
            "settings_not_saved": (self.host, "saves", False, "could not save"),
        }
        for code, (owner, name, value, words) in cases.items():
            with self.subTest(code=code):
                await self.asyncSetUp()
                owner = {"Controller": self.panel, "Steam": self.steam, "Host": self.host}[
                    type(owner).__name__
                ]
                setattr(owner, name, value)
                with (
                    mock.patch.object(fy_panel, "NATIVE_TIMEOUT", 0.02),
                    mock.patch.object(fy_overlay_browser, "DEADLINE", 0.02),
                ):
                    await self.press()
                    self.assertIn(words, self.host.said[0])
                    await self.press()
                self.assert_inside_steam()
                self.assertEqual(len(self.host.lines), 1, self.host.lines)
                self.assertIn("steam check ", self.host.lines[0])
                self.assertIn("(%s)" % code, self.host.lines[0])
                self.assertEqual(len(self.host.notices), 1)
                self.assertIn(words, self.host.notices[0]["body"])

    async def test_a_window_that_keeps_vanishing_ends_inside_steam(self):
        with mock.patch.object(fy_panel, "POLL_INTERVAL", 0.01):
            await self.click()
            self.steam.restart()
            await self.until(lambda: self.panel.mode == "embedded" and not self.panel._changing())
            self.assertFalse(self.host.PANEL, "the button must not stay lit with nothing open")
            await self.click()
            self.steam.restart()
            await self.until(lambda: self.panel.status().get("inside_steam"))
        await self.until(lambda: not self.panel._changing())
        self.assert_inside_steam()
        self.assertIn("closed by itself", self.host.notices[0]["body"])
        self.assertEqual(len(self.host.notices), 1)
        self.assertIn("(window_lost)", self.host.lines[0])

    async def test_it_does_not_matter_who_misses_the_vanished_window_first(self):
        looking, answer = asyncio.Event(), asyncio.Event()
        slow = [False]

        async def run(fn, *args):
            if slow[0] and fn.__name__ == "dashboard_visible":
                looking.set()
                await answer.wait()
            return fn(*args)

        self.panel._runner = run
        with mock.patch.object(fy_panel, "POLL_INTERVAL", 0.01):
            await self.click()
            self.steam.restart()
            await self.until(lambda: self.panel.mode == "embedded" and not self.panel._changing())
            await self.click()
            slow[0] = True
            await looking.wait()  # The regular look is under way when the page is missed.
            self.steam.restart()
            self.host.own_page = False
            closing = asyncio.create_task(self.panel.panel_changed(False))
            await asyncio.sleep(0)
            answer.set()
            await closing
            await self.until(lambda: self.panel.status().get("inside_steam"))

    async def test_closing_framey_inside_steam_never_opens_it_again(self):
        for _ in range(2):
            await self.click()
            self.steam.restart()
            self.host.own_page = False
            await self.host.panel(False)
            self.host.own_page = True
        self.assert_inside_steam()
        with mock.patch.object(self.host, "ui_panel_visibility", side_effect=OSError("no reply")):
            await self.host.panel(False)
        self.assertFalse(self.host.PANEL)

    async def test_a_window_that_lasted_starts_the_count_again(self):
        now = [1000.0]
        with mock.patch.object(self.panel, "_now", lambda: now[0]):
            for _ in range(4):
                self.assertEqual((await self.click())["mode"], "compact")
                now[0] += fy_panel_trouble.STEADY
                self.steam.restart()
                await self.panel.panel_changed(True)
                self.assertEqual(self.panel.mode, "embedded")
                self.assertNotIn("inside_steam", self.panel.status())
        self.assertEqual(self.host.notices, [])

    async def test_a_window_lost_while_closed_comes_back_open_on_the_next_click(self):
        await self.click()
        await self.click()
        self.assertFalse(self.host.PANEL)
        self.steam.restart()
        result = await self.click()
        self.assertEqual(result["mode"], "compact")
        self.assertTrue(self.host.PANEL)
        self.assertEqual(self.steam.window, "shown")

    async def test_steamvr_is_only_connected_while_the_window_is_open(self):
        await self.click()
        self.assertFalse(self.panel._native.resting)
        await self.click()
        self.assertEqual(self.steam.window, "hidden")
        self.assertTrue(self.panel._native.resting)
        await self.click()
        self.assertFalse(self.panel._native.resting)

    async def test_the_window_uses_steamvr_through_the_helper(self):
        self.assertIs(fy_panel.Controller(self.host)._native_factory, fy_overlay_helper.Helper)
        self.assertGreater(
            fy_panel.NATIVE_TIMEOUT, fy_overlay_helper.START + fy_overlay_helper.REPLY,
            "the helper gives up first, so no call is left hanging in Framey",
        )

    async def test_nothing_keeps_running_to_see_whether_a_window_lasts(self):
        await self.click()
        await self.panel.toggle_launcher(0.5)
        self.assertFalse(self.host.PANEL)
        await asyncio.sleep(0.02)
        loop = asyncio.get_running_loop()
        self.assertEqual([timer for timer in loop._scheduled if not timer.cancelled()], [])

    async def test_steam_restarting_during_a_click_leaves_the_button_dark(self):
        self.steam.break_with["show"] = "popup_missing"
        result = await self.click()
        self.assertTrue(result["error"])
        self.assertFalse(self.host.PANEL)
        self.assertEqual(self.panel.mode, "embedded")

    async def test_each_failed_retry_waits_twice_as_long_for_the_next(self):
        now = [1000.0]
        self.host.own_page = False
        tries = []
        with mock.patch.object(self.panel, "_now", lambda: now[0]):
            await self.click()
            await self.click()
            before = self.steam.asked.count("ensure")
            for minute in range(1, 16):
                now[0] += 60
                await self.click()  # Close, then open.
                await self.click()
                if self.steam.asked.count("ensure") > before:
                    before = self.steam.asked.count("ensure")
                    tries.append(minute)
        self.assertEqual(tries, [1, 3, 7, 15])
        self.assertEqual(len(self.host.notices), 1)

    async def long_wait(self):
        """Inside Steam, with an hour to go before the window is tried again."""
        self.steam.break_with["ensure"] = "factory_unavailable"
        await self.click()
        self.panel._trouble._retry_at = self.panel._now() + fy_panel_trouble.RETRY_MAX
        await self.click()  # Closed.
        self.assertFalse(self.host.PANEL)

    async def test_a_restart_of_steam_or_steamvr_ends_the_wait(self):
        for restarted in ("Steam", "SteamVR", "SteamVR, which was off"):
            with self.subTest(restarted=restarted):
                await self.asyncSetUp()
                if restarted == "SteamVR, which was off":
                    self.steam.steamvr_starts = None
                await self.long_wait()
                self.steam.break_with.clear()
                await self.click()
                self.assert_inside_steam()  # Nothing restarted, so it goes on waiting.
                await self.click()
                if restarted == "Steam":
                    self.steam.start_again()
                else:
                    self.steam.steamvr_starts = 2
                self.assertEqual((await self.click())["mode"], "compact")
                self.assertNotIn("inside_steam", self.panel.status())

    async def test_steam_going_away_does_not_end_the_wait(self):
        await self.long_wait()
        self.steam.steamvr_starts = None
        self.steam.break_with.clear()
        await self.click()
        self.assert_inside_steam()

    async def test_a_failure_before_a_restart_does_not_count_after_it(self):
        self.steam.break_with["ensure"] = "creation_failed"
        await self.click()
        self.steam.start_again()
        await self.click()
        self.assertNotIn("inside_steam", self.panel.status(), "the first try since Steam started")
        await self.click()
        self.assert_inside_steam()

    async def test_the_button_shows_that_framey_is_opening_until_it_is_open_or_has_failed(self):
        self.host.own_page = False  # The slowest case: 12 seconds on a real headset.
        opening = asyncio.Event()
        switch = self.host.switch_panel_surface

        async def slow(name, state):
            opening.set()
            self.assertEqual(self.host.shown_busy, [True])
            return await switch(name, state)

        self.host.switch_panel_surface = slow
        await self.click()
        self.assertTrue(opening.is_set())
        self.assertEqual(self.host.shown_busy, [True, False])
        self.host.switch_panel_surface = switch
        self.host.own_page = True
        await self.click()
        self.assertEqual(self.host.shown_busy, [True, False] * 2)
        await self.click()
        self.assertEqual(self.host.shown_busy, [True, False] * 2, "closing is not opening")

    async def test_a_window_that_vanishes_is_explained_at_the_button(self):
        with mock.patch.object(fy_panel, "POLL_INTERVAL", 0.01):
            await self.click()
            self.steam.restart()
            await self.until(lambda: self.panel.mode == "embedded" and not self.panel._changing())
        self.assertEqual(len(self.host.said), 1)
        self.assertIn("closed by itself", self.host.said[0])
        self.assertEqual((await self.click())["mode"], "compact", "the next press opens Framey")

    async def test_a_press_while_the_last_window_is_closing_is_answered(self):
        with mock.patch.object(self.panel, "_let_go"):
            with mock.patch.object(self.panel, "_letting_go", return_value=True):
                result = await self.press()
        self.assertEqual(result["code"], "busy")
        self.assertIn("still closing", self.host.said[0])

    async def test_a_bar_that_cannot_show_it_does_not_stop_the_opening(self):
        async def broken(page, expression):
            raise ConnectionError

        self.host.send = broken
        self.assertEqual((await self.click())["mode"], "compact")

    async def test_the_person_is_told_that_framey_tries_again(self):
        await self.long_wait()
        self.assertIn("tries its own window again", self.host.notices[0]["body"])

    async def test_a_game_in_front_is_not_a_broken_window(self):
        for _ in range(3):
            await self.click()
            await self.panel.launch("#settings")
            await self.panel.apply_pending()
            self.steam.break_with["target"] = "app_target_unavailable"
            self.panel._shown = None
            await self.panel.panel_changed(True)
            self.assertNotIn("inside_steam", self.panel.status())
            self.steam.break_with.clear()
        self.assertEqual(self.host.lines, [])
        self.assertEqual((await self.click())["mode"], "compact")

    async def test_a_page_still_loading_at_startup_is_not_changed_for_good(self):
        self.steam.break_with["ensure"] = "page_loading"
        self.host.settings = lambda: {"prefs": {"panel_mode": "compact"}}
        result = await self.panel.start()
        self.assertIn("still starting", result["error"])
        self.assertEqual(self.host.lines, [])
        self.steam.break_with["ensure"] = "creation_failed"
        await self.click()
        self.assertNotIn("inside_steam", self.panel.status(), "one passing failure is not enough")
        self.steam.break_with.clear()
        self.assertEqual((await self.click())["mode"], "compact")

    async def test_failures_at_startup_are_neither_logged_nor_counted(self):
        self.steam.running = False
        self.host.settings = lambda: {"prefs": {"panel_mode": "compact"}}
        self.assertTrue((await self.panel.start())["error"])
        self.assertEqual(self.host.lines, [])
        await self.click()
        self.assertNotIn("inside_steam", self.panel.status())
        self.assertEqual(len(self.host.lines), 1)

    async def test_a_page_reload_does_not_replace_the_reason(self):
        self.steam.break_with["ensure"] = "factory_unavailable"
        await self.click()
        await self.click()
        self.host.main_page = False
        self.assertIn("Steam's main window", (await self.click())["error"])
        self.host.main_page = True
        self.assertIn("Steam changed how it opens windows.", (await self.click())["error"])
        self.assertEqual(len(self.host.notices), 1)

    async def test_when_steams_main_page_is_gone_too_the_click_ends_with_a_reason(self):
        self.steam.break_with["ensure"] = "factory_unavailable"
        self.host.main_page = False
        result = await self.click()
        self.assertFalse(self.host.PANEL)
        self.assertIn("Steam's main window", result["error"])
        self.assertFalse(self.panel._transition_busy() and self.panel._launcher_task)

    async def test_a_saved_window_that_cannot_open_at_startup_explains_itself(self):
        self.steam.break_with["ensure"] = "factory_unavailable"
        self.host.settings = lambda: {"prefs": {"panel_mode": "compact"}}
        result = await self.panel.start()
        self.assertEqual(result["mode"], "embedded")
        self.assertIn("Steam changed how it opens windows.", result["error"])


if __name__ == "__main__":
    unittest.main()
