"""SteamVR ends and comes back: Framey's button and window must return, once and only once.

The real loader and the real SteamVR adapter run here. Steam's pages and SteamVR's library are
made up, so nothing in this file can reach the ones on this computer.
"""

import asyncio
import ctypes
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import fy_overlay
import jharness as H
import test_fy_overlay as made_up_steamvr
import test_fy_steam_changes as made_up_steam
from test_fy_panel_integration import SurfacePage
from test_fy_session_recovery import QuickProbe

# From Valve's openvr.h: only a background program "should not start SteamVR if it's not already
# running". It gets NoServerForBackgroundApp instead. An overlay's connection may start SteamVR.
OVERLAY, BACKGROUND, NO_SERVER = 2, 3, 121
REFUSED = 10


class Library(made_up_steamvr.Runtime):
    """SteamVR's library. A connection dies with the SteamVR it was made to, for good."""

    def __init__(self, world):
        super().__init__()
        self.world = world
        self.connected_to = None

    def initialize(self, err, app, info):
        token = super().initialize(err, app, info)
        if self.world.steamvr is None and app == OVERLAY:
            self.world.steamvr = self.world.starts = self.world.starts + 1
            self.world.started_by_framey += 1
        self.connected_to = self.world.steamvr
        if self.world.steamvr is None:
            ctypes.cast(err, ctypes.POINTER(ctypes.c_int32))[0] = NO_SERVER
            return 0
        return token

    @property
    def alive(self):
        return self.world.steamvr is not None and self.connected_to == self.world.steamvr

    def find(self, key, handle):
        self.handles[fy_overlay.OWN_KEY] = 201 if self.world.listed_window() else 0
        self.handles[fy_overlay.BAR_KEY], self.keys[301] = 301, fy_overlay.BAR_KEY
        return super().find(key, handle) if self.alive else REFUSED

    def is_visible(self, handle):
        return self.alive and self.world.window == "shown" and super().is_visible(handle)

    def dashboard(self):
        return self.alive and super().dashboard()


class LivePage(SurfacePage):
    """A page that keeps what is loaded into it, as a real one does, until it goes away."""

    def __init__(self, world, name):
        super().__init__()
        self.world, self.name = world, name
        self.loads = self.connections = 0
        self.loaded = set()

    async def send(self, obj):
        params = obj["params"]
        expression = params.get("expression", "")
        if obj["method"] == "Runtime.evaluate" and params.get("returnByValue"):
            found = expression.rpartition(".")[2] in self.loaded
            self.probe = "object" if found else "undefined"
        elif obj["method"] == "Runtime.evaluate":
            name = self.world.framey_part(self.name, expression)
            if name:
                self.loads += name != "__framey_targets"
                self.loaded.add(name)
            elif expression in self.world.fy.WIPES.values():
                self.loaded -= {"FYBar", "Framey"}
        await super().send(obj)
        known = ("function(){return {tab:this.tab()}}", "function(){this.dispose(null);return true}")
        if params.get("returnByValue") and params.get("functionDeclaration", known[0]) not in known:
            self.reply(obj, {"value": None})

    def close(self):
        super().close()
        self.q.put_nowait(None)


class World(made_up_steam.Steam):
    """Steam and SteamVR together. Every start gives Steam's pages new names."""

    def __init__(self, fy):
        super().__init__()
        self.fy = fy
        self.starts = 0
        self.steamvr = None
        self.window_of = None  # The SteamVR that Framey's window was made in.
        self.windows_made = 0
        self.started_by_framey = 0
        self.pages = {}
        self.history = []
        self.library = Library(self)
        self.start()

    def start(self):
        self.starts += 1
        self.running, self.steamvr = True, self.starts
        self.open_page("bar", "https://steam.example/?vrOverlayKey=valve.steam.gamepadui.bar")
        self.open_page("main", "https://steam.example/?vrOverlayKey=valve.steam.gamepadui.main")

    def end(self):
        """SteamVR stops and takes Steam's pages, and Framey's window, with it."""
        self.running, self.steamvr, self.window = False, None, None
        for name in list(self.pages):
            self.close_page(name)

    def restart_steamvr_only(self):
        """SteamVR stops and starts again; Steam and all its pages stay."""
        self.starts += 1
        self.steamvr = self.starts

    def listed_window(self):
        return self.window is not None and self.window_of == self.steamvr

    def open_page(self, name, url):
        page = LivePage(self, name)
        page.fy = self.fy
        page.tab = "#launcher"
        page.entry = {
            "id": "%s-%d" % (name, len(self.history)),
            "url": url,
            "webSocketDebuggerUrl": "ws://made-up/%d" % len(self.history),
        }
        self.pages[name] = page
        self.history.append(page)

    def close_page(self, name):
        page = self.pages.pop(name, None)
        if page:
            page.close()

    def all(self, name):
        return [page for page in self.history if page.name == name]

    async def tabs(self):
        if not self.running:
            raise ConnectionRefusedError("Steam is not running")
        return await super().tabs() + [page.entry for page in self.pages.values()]

    async def open(self, endpoint):
        for page in self.pages.values():
            if page.entry["webSocketDebuggerUrl"] == endpoint:
                page.connections += 1
                page.q = asyncio.Queue()  # A page can be connected to again after a goodbye.
                return page
        if not self.running:
            raise ConnectionRefusedError("Steam is not running")
        return made_up_steam.Socket(self)

    def answer(self, action):
        before = self.window
        value = super().answer(action)
        if before is None and self.window is not None:
            self.windows_made += 1
            self.window_of = self.steamvr
            self.open_page("panel", "about:blank?vrOverlayKey=framey.panel")
        elif self.window is None:
            self.close_page("panel")
        return value

    def framey_part(self, name, expression):
        """What of Framey this text puts into a page, by the name it gets there."""
        if name == "bar":
            return "FYBar" if self.fy.js("bar.js") in expression else None
        if expression.startswith("(function(__fyt){"):
            return "Framey"
        return "__framey_targets" if expression.startswith("window.__framey_targets=") else None


class SteamVRReturnsCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        # With nothing to choose from, the button opens the window and not the menu (test_fy_panel_one_tile).
        self.loader.plugin("a", {"api": 1}, main="")
        fy = self.fy = self.loader.fy
        self.world = World(fy)
        world = self.world

        async def open_page(cls, endpoint):
            return await world.open(endpoint)

        # The part that looks for Steam's pages is moving out of the loader into fy_session.
        looks = fy.use("fy_session") if (fy.ROOT / "fy_session.py").exists() else fy
        self.addCleanup(setattr, looks, "asyncio", looks.asyncio)
        looks.asyncio = QuickProbe()
        fy.tabs = world.tabs
        fy.WS.open = classmethod(open_page)
        fy.cdp_owner_ok = lambda: True
        panel = fy.use("fy_panel")
        for patch in (
            mock.patch.object(panel.fy_platform, "steamvr_started", lambda: world.steamvr),
            mock.patch("ctypes.CDLL", return_value=world.library),
            mock.patch.object(panel.fy_overlay, "LIBRARY", "/made-up/steamvr"),
            mock.patch.object(panel.fy_overlay.NativeOverlay, "supported", lambda: True),
            # In this process, so that the made-up library sees the calls.
            mock.patch.object(panel.fy_panel_window.fy_overlay_helper, "Helper", panel.fy_overlay.NativeOverlay),
            mock.patch.object(panel, "POLL_INTERVAL", 0.02),
            # A press is always faster than Framey coming back by itself, unless a test says `comes_back`.
            mock.patch.object(fy.use("fy_reopen"), "STEP", 3600),
            mock.patch.object(asyncio.get_running_loop(), "add_signal_handler"),
            mock.patch("urllib.request.urlopen", side_effect=AssertionError("no network here")),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.main = asyncio.create_task(fy.main())
        self.addAsyncCleanup(self.stop)
        await self.button_is_back()

    async def stop(self):
        self.main.cancel()
        await asyncio.wait((self.main,), timeout=8)

    async def settled(self, ready, why):
        self.assertTrue(await H.settle(ready, limit=8), why + "\n" + self.loader.errors.getvalue())

    async def several_looks(self):
        """Long enough for Framey to look for Steam's pages about ten times."""
        await asyncio.sleep(0.3)

    @property
    def panel(self):
        return self.fy.host.panel_controller

    async def button_is_back(self):
        bar = self.world.pages["bar"]
        await self.settled(lambda: bar.loads and "bar" in self.fy.LIVE, "the button did not return")

    def press_now(self):
        """Press Framey's button the way the bar does."""
        self.world.pages["bar"].bind(
            id=1, gen="bar", plugin="_core", method="toggle", arg={"anchor_x": 0.5}, t=None
        )

    async def press(self):
        """Press the button and wait for what it starts."""
        self.press_now()
        await asyncio.sleep(0.05)
        await self.settled(
            lambda: not self.fy.TASKS and not self.panel._changing(), "the press did not finish"
        )

    def light(self):
        lights = [e for e in self.world.pages["bar"].exprs() if e.startswith("window.FYBar&&FYBar.set(")]
        return lights[-1].endswith("set(true)")

    async def assert_one_button(self):
        await self.several_looks()
        bar = self.world.pages["bar"]
        self.assertEqual((bar.loads, bar.connections), (1, 1), "one button, over one connection")
        self.assertEqual(self.light(), self.fy.PANEL)

    async def assert_one_window(self, made):
        await self.several_looks()
        self.assertEqual(self.panel.mode, "compact", self.loader.errors.getvalue())
        self.assertEqual(self.world.windows_made, made)
        self.assertEqual(self.world.window, "shown")
        page = self.world.pages["panel"]
        self.assertEqual((page.loads, page.connections), (1, 1), "one window, over one connection")
        self.assertTrue(self.fy.PANEL)
        self.assertTrue(self.light())

    async def end_steamvr(self):
        self.world.end()
        await self.settled(
            lambda: not self.fy.LIVE and not self.panel_busy(), "Framey did not let the old pages go"
        )
        await self.several_looks()
        self.assertFalse(self.fy.PANEL, "nothing is open, so nothing may say it is")

    def panel_busy(self):
        controller = getattr(self.fy.host, "panel_controller", None)
        return bool(controller and controller._transition_busy())

    async def return_steamvr(self):
        self.world.start()
        await self.button_is_back()

    def comes_back(self):
        """From the next loss on, Framey opens again by itself as fast as it can."""
        self.fy.use("fy_reopen").STEP = 0.02

    async def loss_is_seen(self):
        await self.settled(
            lambda: self.panel.mode == "embedded" and not self.panel_busy(), "the loss was not seen"
        )

    def person_closes(self):
        self.world.pages["panel"].bind(
            id=2, gen="panel", plugin="_core", method="panel", arg={"open": False}
        )


class SteamVRReturnsTests(SteamVRReturnsCase):
    async def test_the_button_returns_once(self):
        await self.assert_one_button()
        await self.end_steamvr()
        await self.return_steamvr()
        await self.assert_one_button()
        self.assertEqual(len(self.world.all("bar")), 2)
        self.assertEqual(self.world.windows_made, 0, "no window opens by itself")

    async def test_an_open_window_returns_once_by_itself_when_steams_pages_went_too(self):
        self.comes_back()
        await self.press()
        await self.assert_one_window(made=1)
        await self.end_steamvr()
        self.assertEqual(self.world.windows_made, 1, "it waits for Steam's pages")
        await self.return_steamvr()
        # As in the test of SteamVR alone: PANEL and visible are true a moment before the window is made.
        await self.settled(lambda: self.world.windows_made == 2, "it did not return")
        await self.settled(lambda: self.panel.visible and not self.panel_busy(), "it is not there")
        await self.assert_one_window(made=2)
        await self.assert_one_button()
        await self.press()
        self.assertEqual(self.world.window, "hidden")
        self.assertFalse(self.light())
        await self.press()
        await self.assert_one_window(made=2)

    async def test_a_press_that_is_faster_returns_the_window_once(self):
        await self.press()
        await self.end_steamvr()
        await self.return_steamvr()
        await self.press()
        await self.assert_one_window(made=2)
        await self.assert_one_button()

    async def test_a_closed_window_returns_once_on_the_next_press(self):
        self.comes_back()
        await self.press()
        await self.press()
        self.assertEqual(self.world.window, "hidden")
        await self.end_steamvr()
        await self.return_steamvr()
        await self.press()
        await self.assert_one_window(made=2)
        await self.assert_one_button()

    async def test_steamvr_ending_alone_returns_the_window_once_by_itself(self):
        self.comes_back()
        await self.press()
        await self.assert_one_window(made=1)
        self.world.restart_steamvr_only()
        await self.settled(lambda: self.world.windows_made == 2, "it did not return")
        await self.settled(lambda: self.panel.visible and not self.panel_busy(), "it is not there")
        await self.assert_one_window(made=2)
        await self.assert_one_button()

    async def test_steamvr_ending_alone_leaves_the_button_and_returns_the_window_once(self):
        await self.press()
        await self.assert_one_window(made=1)
        self.world.restart_steamvr_only()
        await self.settled(
            lambda: self.panel.mode == "embedded" and not self.panel_busy(), "the loss was not seen"
        )
        await self.assert_one_button()
        self.assertFalse(self.light(), "the button goes dark with the window")
        self.assertIsNone(self.world.window, "the old window is not left behind")
        await self.press()
        await self.assert_one_window(made=2)
        await self.assert_one_button()

    async def test_a_press_while_steamvr_is_off_does_not_start_it(self):
        self.world.steamvr = None  # Steam's pages can be back before SteamVR is.
        await self.press()
        self.assertEqual(self.world.started_by_framey, 0)
        self.assertIsNone(self.world.window)
        self.assertFalse(self.light())
        self.world.restart_steamvr_only()
        await self.press()
        await self.assert_one_window(made=1)

    async def test_steamvr_restarting_again_and_again_is_not_held_against_the_window(self):
        for made in (1, 2, 3):
            await self.press()
            await self.assert_one_window(made)
            self.world.restart_steamvr_only()
            await self.settled(
                lambda: self.panel.mode == "embedded" and not self.panel_busy(),
                "the loss was not seen",
            )
            self.assertFalse(self.panel.status().get("inside_steam"))
            self.assertFalse(self.fy.PANEL)

    async def test_a_window_that_vanishes_while_steamvr_runs_ends_inside_steam(self):
        for number in range(2):
            await self.press()
            if number:
                self.comes_back()
            self.world.window = None
            self.world.close_page("panel")
            await self.settled(
                lambda: self.panel.mode == "embedded" and not self.panel_busy(),
                "the loss was not seen",
            )
        await self.settled(lambda: self.panel.status().get("inside_steam"), "not inside Steam")
        await self.several_looks()
        self.assertTrue(self.fy.PANEL)
        self.assertTrue(self.light())
        main = self.world.pages["main"]
        self.assertTrue(any('Framey.open("#home")' in text for text in main.exprs()))
        await self.assert_one_button()

    async def test_a_window_whose_page_goes_a_moment_earlier_ends_inside_steam_too(self):
        for number in range(2):
            await self.press()
            if number:
                self.comes_back()
            self.world.close_page("panel")
            await asyncio.sleep(0.1)  # Several regular looks, which still find the window.
            self.world.window = None
            await self.loss_is_seen()
        await self.settled(lambda: self.panel.status().get("inside_steam"), "not inside Steam")
        await self.several_looks()
        self.assertTrue(self.fy.PANEL)
        self.assertTrue(self.light())

    async def assert_stays_closed(self):
        await self.several_looks()
        self.assertFalse(self.fy.PANEL, "the person closed Framey, so it may not open by itself")
        self.assertFalse(self.light())
        self.assertFalse(self.panel.status().get("inside_steam"))

    async def test_closing_never_opens_framey_when_steamvr_is_slow_to_hide_the_window(self):
        self.comes_back()
        for _ in range(2):
            await self.press()
            await self.several_looks()
            with mock.patch.object(self.panel._window.native, "own_visible", lambda: True):
                self.person_closes()
                await self.loss_is_seen()
            await self.assert_stays_closed()

    async def test_closing_never_opens_framey_when_steamvr_quits_at_that_moment(self):
        await self.press()
        self.world.window = None
        self.world.close_page("panel")
        await self.loss_is_seen()
        await self.press()
        self.comes_back()
        self.world.steamvr = None
        self.person_closes()
        await self.loss_is_seen()
        await self.assert_stays_closed()

    async def test_a_press_as_the_window_vanishes_is_answered_and_the_next_one_opens_framey(self):
        self.comes_back()
        await self.press()
        self.world.window = None
        self.world.close_page("panel")
        await self.press()
        said = lambda: [
            e
            for e in self.world.pages["bar"].exprs()
            if "FYBar.say(" in e and "closed by itself" in e
        ]
        # Framey opens again by itself, or says that it closed.
        await self.settled(lambda: self.fy.PANEL or said(), "the press was not answered")
        await self.settled(lambda: not self.panel_busy(), "still busy")
        if not self.fy.PANEL:
            await self.press()
        await self.several_looks()
        opened = [self.world.window == "shown", bool(self.panel.status().get("inside_steam"))]
        self.assertEqual(sum(opened), 1, "Framey is open in one place")
        self.assertTrue(self.light())

    async def test_without_steams_main_page_the_button_still_opens_the_window(self):
        self.world.close_page("main")
        await self.settled(lambda: "main" not in self.fy.LIVE, "the main page is still there")
        await self.press()
        await self.assert_one_window(made=1)

    async def test_no_connection_to_the_old_steamvr_is_kept(self):
        await self.press()
        await self.end_steamvr()
        self.assertEqual(self.world.library.init, self.world.library.shut)
        await self.return_steamvr()
        await self.press()
        self.assertEqual(self.world.library.init - self.world.library.shut, 1)
        self.assertTrue(self.world.library.alive)

    async def test_with_the_window_closed_steamvr_can_end_without_waiting_for_framey(self):
        await self.press()
        await self.press()
        self.assertEqual(self.world.window, "hidden")
        self.assertEqual(self.world.library.init, self.world.library.shut)
        await self.press()
        await self.assert_one_window(made=1)

    async def test_ending_three_times_in_a_row_still_leaves_one_button_and_one_window(self):
        for _ in range(3):
            await self.press()
            await self.end_steamvr()
            await self.return_steamvr()
            await self.assert_one_button()
        await self.press()
        await self.several_looks()
        opened = [self.world.window == "shown", bool(self.panel.status().get("inside_steam"))]
        self.assertEqual(sum(opened), 1, "Framey is open in one place")
        self.assertTrue(self.fy.PANEL)


if __name__ == "__main__":
    unittest.main()
