"""A plugin can send the person to a few named places in Steam, and to nothing else."""

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import fy_calls
import fy_platform
import fy_steam_page
import fy_steam_places as places
from fy_access import SCOPED
from home_fixture import own_home
from steam_page_fixture import NODE, Host

# Steam as its installed files describe it: it knows game 42, and shows the page it was asked for.
STEAM = """
const pages = {'steam://open/library': '/library/home', 'steam://open/downloads': '/library/downloads',
  'steam://open/settings': '/settings/system', 'steam://open/library/details/42': '/library/app/42',
  'steam://store/42': '/steamweb'};
const at = {pathname: START};
window.appStore = {GetAppOverviewByAppID: id => id === 42 ? {appid: 42} : null};
window.SteamUIStore = {WindowStore: {VRGamepadUIMainWindowInstance: {m_history: {location: at}}}};
window.SteamClient = {URL: {ExecuteSteamURL(url) { done.push(url); setTimeout(() => { at.pathname = pages[url]; }, 20); }}};
"""


def steam(start="/library/app/7", extra=""):
    return STEAM.replace("START", repr(start)) + extra


@unittest.skipUnless(NODE, "Node is required to run the page script")
class Places(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        own_home(self)
        wait = mock.patch.object(places, "WAIT_MS", 200)
        wait.start()
        self.addCleanup(wait.stop)
        self.host = Host(steam())

    async def open(self, place, pid="lamp", **more):
        return await places.open_place(self.host, {"pid": pid, "place": place, **more})

    async def test_each_place_opens(self):
        expected = {
            "game": "steam://open/library/details/42",
            "store": "steam://store/42",
            "library": "steam://open/library",
            "downloads": "steam://open/downloads",
            "settings": "steam://open/settings",
        }
        self.assertEqual(set(expected), set(fy_platform.PLACES))
        for number, (place, address) in enumerate(expected.items()):
            with self.subTest(place=place):
                self.host = Host(steam())
                self.assertEqual(await self.open(place, appId=42), {"opened": True})
                self.assertEqual(self.host.done, [address])
                self.assertTrue(self.host.links[0].closed)

    async def test_a_place_that_is_already_there_counts_as_opened(self):
        self.host.world = steam("/settings/system")
        self.assertEqual(await self.open("settings"), {"opened": True})

    async def test_only_named_places_and_never_an_address(self):
        for place in (
            "steam://open/console",
            "steam://run/42",
            "console",
            "",
            None,
            5,
            ["game"],
            {},
        ):
            with self.subTest(place=place):
                self.assertEqual((await self.open(place))["code"], "bad_place")
        self.assertEqual(self.host.sent, [])

    async def test_a_game_needs_its_number(self):
        for app in (None, 0, -1, 4294967296, 1.5, "42", True, "42/../../run/7"):
            with self.subTest(app=app):
                self.assertEqual((await self.open("game", appId=app))["code"], "invalid_arguments")
        self.assertEqual(self.host.sent, [])

    async def test_a_game_that_is_not_in_the_library_is_said_and_steam_stays_put(self):
        answer = await self.open("game", appId=9)
        self.assertEqual(answer["code"], "not_in_library")
        self.assertEqual(self.host.done, [])

    async def test_the_store_page_does_not_need_the_game(self):
        self.host.world = steam(extra="pages['steam://store/9'] = '/steamweb';")
        self.assertEqual(await self.open("store", appId=9), {"opened": True})

    async def test_steam_was_asked_but_nothing_changed(self):
        self.host.world = steam(
            extra="SteamClient.URL.ExecuteSteamURL = url => { done.push(url); };"
        )
        self.assertEqual(await self.open("downloads"), {"opened": False})

    async def test_without_a_page_to_look_at_the_answer_is_open(self):
        self.host.world = steam(extra="delete window.SteamUIStore;")
        self.assertEqual(await self.open("downloads"), {"opened": None})

    async def test_a_steam_without_the_way_in_gives_a_plain_answer_and_a_record(self):
        for change in ("delete SteamClient.URL;", "delete window.SteamClient;"):
            self.host = Host(steam(extra=change))
            answer = await self.open("library")
            self.assertEqual(answer["code"], "place_gone")
            self.assertTrue(answer["error"].endswith("open its places"))
            self.assertEqual(
                [p["check"] for p in fy_platform.get(self.host).problems()], ["places"]
            )

    async def test_nothing_is_opened_unless_the_page_is_steams_own(self):
        self.host.cdp_owner_ok = lambda: False
        self.assertEqual((await self.open("library"))["code"], "steam_unavailable")
        self.assertEqual((self.host.sent, self.host.links), ([], []))
        self.host = Host(steam(extra="location.origin = 'https://example.invalid';"))
        self.assertEqual((await self.open("library"))["code"], "steam_unavailable")
        self.assertEqual(len(self.host.sent), 1)
        self.assertEqual(self.host.done, [])

    async def test_steam_away_silent_or_broken(self):
        self.host.pages = []
        self.assertEqual((await self.open("library"))["code"], "steam_unavailable")
        self.host = Host(
            steam(extra="Object.defineProperty(window, 'SteamClient', {get() { throw 1; }});")
        )
        self.assertEqual((await self.open("library"))["code"], "steam_unavailable")
        self.host = Host(steam())
        self.host.silent = True
        with mock.patch.object(fy_steam_page, "DEADLINE", 0.05):
            self.assertEqual((await self.open("library"))["code"], "timeout")
        self.assertTrue(self.host.links[0].closed)

    async def test_a_plugin_that_is_off_or_unknown_is_refused(self):
        self.host.disabled.add("lamp")
        self.assertEqual((await self.open("library"))["code"], "not_allowed")
        self.assertEqual((await self.open("library", pid="nobody"))["code"], "not_allowed")
        self.assertEqual((await self.open("library", pid=None))["code"], "not_allowed")
        self.assertEqual((await places.open_place(self.host, "library"))["code"], "not_allowed")

    async def test_twelve_in_ten_seconds_for_all_plugins_together(self):
        pids = ["one", "two", "three", "four"]
        self.host = Host(steam(), plugins=pids)
        with (
            mock.patch.object(fy_steam_page, "monotonic", lambda: 100.0),
            mock.patch.object(
                places, "ask", mock.AsyncMock(return_value={"ok": True, "opened": True})
            ) as asked,
        ):
            got = [(await self.open("library", pid=p)).get("code") for p in pids * 4]
        self.assertEqual(asked.await_count, 12)
        self.assertEqual(got, [None] * 12 + ["rate_limited"] * 4)

    async def test_a_flood_is_refused_and_ends_by_itself(self):
        now = [100.0]
        with (
            mock.patch.object(fy_steam_page, "monotonic", lambda: now[0]),
            mock.patch.object(
                places, "ask", mock.AsyncMock(return_value={"ok": True, "opened": True})
            ),
        ):
            got = [(await self.open("library")).get("code") for _ in range(6)]
            self.assertEqual(got, [None] * 4 + ["rate_limited"] * 2)
            self.assertEqual(await self.open("library", pid="clock"), {"opened": True})
            now[0] += 11
            self.assertEqual(await self.open("library"), {"opened": True})


class Wiring(unittest.TestCase):
    def test_a_plugin_may_call_it_and_framey_knows_who_answers(self):
        self.assertIn("steam_open", SCOPED)
        self.assertEqual(fy_calls.OWNER["steam_open"], "fy_steam_places")
        self.assertEqual(set(places.METHODS), {"steam_open"})

    def test_steam_addresses_are_written_in_one_place(self):
        """An update of Steam then means one fix."""
        for path in [*ROOT.glob("fy_*.py"), *ROOT.glob("fy-*.js"), ROOT / "framey.py"]:
            if path.name != "fy_platform.py":
                self.assertNotIn("steam://", path.read_text(encoding="utf-8"), path.name)


if __name__ == "__main__":
    unittest.main()
