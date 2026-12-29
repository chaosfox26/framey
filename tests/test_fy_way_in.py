"""Whatever Steam renames, Framey leaves one visible way in or says plainly what is wrong."""

import asyncio
import pathlib
import sys
import types
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H
from test_fy_panel import FakeBrowser, FakeNative

STEAM = "https://steamloopback.host/"
SHARED = {"title": "SharedJSContext", "url": STEAM + "routes/"}
MAIN = {"url": STEAM + "?vrOverlayKey=valve.steam.gamepadui.main"}


class WayInCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.clock, self.pages, self.found = 1000.0, [SHARED, MAIN], []
        self.fy.mono = lambda: self.clock
        record = types.SimpleNamespace(failed=lambda *words: self.found.append(words))
        self.fy.MODS["fy_platform"] = types.SimpleNamespace(get=lambda host: record)

        async def tabs():
            return self.pages

        self.fy.tabs = tabs
        session = self.fy.use("fy_session")
        real = session.asyncio

        class Quick:
            def __getattr__(self, name):
                return getattr(asyncio, name)

            async def sleep(self, seconds):
                await asyncio.sleep(0.01)

        session.asyncio = Quick()
        self.addCleanup(setattr, session, "asyncio", real)

    def own_window(self):
        """Framey is set to use its own window. Every page, and the window itself, are stand-ins."""
        fy, self.trace, self.natives, self.sent_to = self.fy, [], [], []
        config = fy.settings()
        config["prefs"]["panel_mode"] = "compact"
        fy.save(config)
        began = asyncio.get_running_loop().time()
        fy.mono = lambda: self.clock + asyncio.get_running_loop().time() - began
        own = {"url": "about:blank?vrOverlayKey=framey.panel"}
        self.pages = [
            dict(page, id=name, webSocketDebuggerUrl="ws://made-up/" + name)
            for name, page in (("shared", SHARED), ("main", MAIN), ("panel", own))
        ]
        case = self

        class Page(H.Page):
            async def send(self, message):
                await super().send(message)
                if message["params"].get("expression", "").startswith("(function(__fyt){"):
                    self.probe = "object"

            def close(self):
                self.closed = True
                self.q.put_nowait(None)

        async def connect(cls, url):
            page = Page()
            page.fy, page.name = fy, url.rsplit("/", 1)[1]
            case.sent_to.append(page)
            return page

        fy.WS.open = classmethod(connect)

        def native(enabled=True):
            self.natives.append(FakeNative(self.trace))
            return self.natives[-1]

        panel = fy.use("fy_panel")
        fy.panel_controller = panel.Controller(
            fy.host, native_factory=native, browser_factory=lambda host: FakeBrowser(self.trace)
        )
        self.addAsyncCleanup(fy.panel_controller.close)

    def look_for(self, name):
        key = "valve.steam.gamepadui." + name
        task = asyncio.ensure_future(
            self.fy.watch(name, lambda url: self.fy.overlay_key(url, key), list, "x")
        )
        self.addCleanup(task.cancel)

    async def main_page(self):
        page, task = await H.attach(self.loader, "main")
        self.addCleanup(task.cancel)
        await H.settle(lambda: self.fy.LIVE["main"].core)
        return page

    def opened(self, page):
        return sum('Framey.open("#home")' in text for text in page.exprs())

    def said(self, page):
        return [
            message["params"]["arguments"][2]["value"]
            for message in page.sent
            if message["method"] == "Runtime.callFunctionOn"
            and any(a.get("value") == "notice" for a in message["params"].get("arguments", []))
        ]


class MissingBarTests(WayInCase):
    async def test_framey_opens_inside_steam_once_and_says_why(self):
        page = await self.main_page()
        self.look_for("bar")
        await asyncio.sleep(0.05)
        self.clock += 59
        await asyncio.sleep(0.05)
        self.assertEqual((self.opened(page), self.found), (0, []))
        self.clock += 2
        self.assertTrue(await H.settle(lambda: self.said(page)))
        await asyncio.sleep(0.1)
        self.assertEqual((self.opened(page), len(self.said(page))), (1, 1))
        self.assertIn("button", self.said(page)[0]["body"])
        self.assertIn(("bar_page", "missing", "not_listed"), self.found)
        self.assertTrue(self.fy.PANEL)

    async def test_an_open_framey_window_is_not_taken_away(self):
        page, moved = await self.main_page(), []

        async def switch(*args):
            moved.append(args)

        self.fy.PANEL, self.fy.UI_SURFACE, self.fy.switch_panel_surface = True, "panel", switch
        self.look_for("bar")
        await asyncio.sleep(0.05)
        self.clock += 61
        self.assertTrue(await H.settle(lambda: self.found))
        await asyncio.sleep(0.05)
        self.assertEqual((moved, self.said(page)), ([], []))
        self.fy.PANEL = False
        self.assertTrue(await H.settle(lambda: moved))

    async def test_it_opens_again_when_steam_loads_its_page_again(self):
        first = await self.main_page()
        self.look_for("bar")
        await asyncio.sleep(0.05)
        self.clock += 61
        self.assertTrue(await H.settle(lambda: self.said(first)))
        self.fy.LIVE.pop("main")
        second = await self.main_page()
        self.assertTrue(await H.settle(lambda: self.said(second)))

    async def test_nothing_opens_while_steam_is_closed_or_the_bar_is_there(self):
        page = await self.main_page()
        self.pages = [{"url": "https://example.com/"}]
        self.look_for("bar")
        for _ in range(3):
            await asyncio.sleep(0.03)
            self.clock += 61
        self.assertEqual((self.opened(page), self.found), (0, []))


class NoPlaceTests(WayInCase):
    """Steam's bar is there, but its new shape has no place for Framey's button."""

    async def say(self, place, times=1):
        for _ in range(times):
            await self.fy.core("toggle", {"place": place})

    async def test_a_button_with_nowhere_to_go_opens_framey_once_as_soon_as_it_can(self):
        await self.say("missing", 3)
        page = await self.main_page()
        self.assertTrue(await H.settle(lambda: self.said(page)))
        await self.say("missing", 9)
        await asyncio.sleep(0.1)
        self.assertEqual((self.opened(page), len(self.said(page))), (1, 1))
        self.assertIn(("bar_place", "changed", "place_missing"), self.found)

    async def test_a_button_that_was_moved_is_only_recorded(self):
        page = await self.main_page()
        await self.say("moved")
        await self.say("nonsense")
        await self.say(["missing"])
        await asyncio.sleep(0.05)
        self.assertEqual((self.opened(page), self.said(page), self.fy.PANEL), (0, [], False))
        self.assertEqual(self.found, [("bar_place", "changed", "place_moved")])

    async def test_it_is_no_press_and_works_without_the_part_that_explains_it(self):
        await self.say("moved", 9)
        self.assertEqual(len(self.fy.TOGGLES), 0)
        self.fy.MODS["fy_way_in"] = None
        vars(self.fy).pop("no_place", None)
        self.assertIsNone(await self.fy.core("toggle", {"place": "missing"}))


class OwnWindowTests(WayInCase):
    """The bar is gone while Framey uses its own window, with the real window controller."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        fy = self.fy
        self.own_window()
        fy.start_surface_watches()
        await fy.panel_controller.start()
        self.assertEqual((fy.UI_SURFACE, fy.panel_controller.mode), ("panel", "compact"))

    def told(self):
        return [text for page in self.sent_to for text in self.said(page)]

    async def test_a_change_to_plugins_waits_for_the_window_and_never_holds_it_up(self):
        fy, panel, began = self.fy, self.fy.panel_controller, asyncio.Event()
        fy.use("fy_updates")

        async def change():
            async with sys.modules["fy_update_base"].changing(fy):
                began.set()

        self.assertTrue((await panel.request("window"))["pending"])
        update = asyncio.create_task(change())
        await asyncio.sleep(0.2)
        self.assertEqual((began.is_set(), fy.LOCK.locked()), (False, True))
        await asyncio.wait_for(panel.apply_pending(), 10)
        self.assertEqual(panel.mode, "window")
        await asyncio.wait_for(update, 2)
        self.assertTrue(began.is_set())

    async def test_it_opens_once_inside_steam_and_leaves_no_empty_window_behind(self):
        self.look_for("bar")
        await asyncio.sleep(0.05)
        self.clock += 61
        self.assertTrue(await H.settle(self.told, 6))
        settled = len(self.trace)
        await asyncio.sleep(1)
        self.assertEqual(len(self.told()), 1)
        self.assertEqual((self.fy.UI_SURFACE, self.fy.PANEL), ("main", True))
        self.assertEqual(self.fy.panel_controller.mode, "embedded")
        self.assertTrue(all(native.closed for native in self.natives))
        self.assertLessEqual(len(self.trace) - settled, 2, "nothing asks a window that is gone")


class MissingMainTests(WayInCase):
    async def test_a_missing_main_page_is_recorded(self):
        self.pages = [SHARED]
        self.look_for("main")
        await asyncio.sleep(0.05)
        self.clock += 61
        self.assertTrue(await H.settle(lambda: self.found))
        self.assertEqual(self.found[0], ("main_page", "missing", "not_listed"))

    async def test_the_search_goes_on_without_the_part_that_explains_it(self):
        self.fy.MODS["fy_way_in"] = None
        for name in ("page_absent", "open_inside"):
            vars(self.fy).pop(name, None)
        self.pages, attached = [SHARED], []

        async def session(name, *rest):
            attached.append(name)
            await asyncio.Event().wait()

        self.fy.session = session
        self.look_for("main")
        await asyncio.sleep(0.05)
        self.pages = [SHARED, MAIN]
        self.assertTrue(await H.settle(lambda: attached))


class MissingLauncherTests(WayInCase):
    async def test_the_button_opens_framey_inside_steam_when_its_window_part_is_broken(self):
        page = await self.main_page()
        self.fy.MODS["fy_panel"] = None
        await self.fy.core("toggle", {"anchor_x": 0.5})
        self.assertEqual((self.opened(page), len(self.said(page))), (1, 1))
        self.assertIn("fy_panel", self.said(page)[0]["body"])
        await self.fy.core("toggle", {"anchor_x": 0.5})
        self.assertFalse(self.fy.PANEL)
        self.assertTrue(any("closePanel" in str(message) for message in page.sent))

    async def test_an_unexpected_error_in_it_does_the_same(self):
        page = await self.main_page()

        class Controller:
            async def toggle_launcher(self, anchor_x):
                raise RuntimeError("fixture")

        self.fy.MODS["fy_panel"] = types.SimpleNamespace(get=lambda host: Controller())
        await self.fy.core("toggle", {"anchor_x": 0.5})
        self.assertEqual(self.opened(page), 1)
        self.assertIn("fixture", self.loader.errors.getvalue())


class QuietFailureTests(WayInCase):
    async def test_the_same_error_after_a_good_connection_is_logged_again(self):
        steps = [OSError("fixture"), OSError("fixture"), None, OSError("fixture")]

        async def session(*args):
            step = steps.pop(0) if steps else await asyncio.Event().wait()
            if step:
                raise step

        self.fy.session = session
        self.look_for("main")
        self.assertTrue(await H.settle(lambda: not steps))
        await asyncio.sleep(0.05)
        self.assertEqual(self.loader.errors.getvalue().count("fixture"), 2)

    async def test_two_framey_windows_are_mentioned_once(self):
        self.pages = [{"url": "a"}, {"url": "a"}]
        task = asyncio.ensure_future(
            self.fy.watch("panel", lambda url: url == "a", list, "typeof window.Framey")
        )
        self.addCleanup(task.cancel)
        await asyncio.sleep(0.1)
        self.assertEqual(self.loader.errors.getvalue().count("2 pages match"), 1)


if __name__ == "__main__":
    unittest.main()
