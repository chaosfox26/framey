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
  'steam://open/settings/network': '/settings/internet', 'steam://open/settings/storage': '/settings/storage',
  'steam://store/42': '/steamweb', 'steam://open/storefront': '/steamweb',
  'steam://url/SteamIDFriendsList': '/steamweb'};
let visits = 0;
const at = {pathname: START, key: 'first'};
const go = path => { at.pathname = path; at.key = 'visit' + ++visits; };
const card = {open: false, openPopup() { done.push('card'); this.open = true; }, focusPopup() {}, BPopupOpen() { return this.open; },
  closePopup() { done.push('closed'); }};
const button = {memoizedProps: {refBarPopupHandle: {current: {openPopup() { done.push('another card'); }}}, popupContents: {props: {}}},
  sibling: {memoizedProps: {refBarPopupHandle: {current: card}, popupContents: {props: {vr: true, showHeaderAndFooter: false}}}}};
const top_ = {memoizedProps: null, child: button};
window.appStore = {GetAppOverviewByAppID: id => id === 42 ? {appid: 42} : null};
window.collectionStore = {GetCollection: id => id === 'uc-a+b/c=' ? {id} : undefined};
const here = {
  m_history: {location: at},
  Navigate(path) { done.push(path); go(path); },
  NavigateBack() { done.push('back'); go('/before'); },
  VRDashboardBarPopups: new Set([card]),
  VRDashboardBarWindow: {document: {querySelectorAll: () => [{}, {'__reactFiber$ab1': {return: top_}}]}},
  BrowserWindow: {document: {documentElement: 'its page'}},
  MenuStore: {OpenMainMenu() { done.push('menu'); }, OpenQuickAccessMenu(tab) { done.push('tab ' + tab); }},
};
window.SteamUIStore = {WindowStore: {VRGamepadUIMainWindowInstance: here}, OpenPowerMenu(on) { done.push('power on ' + on); }};
window.SteamClient = {URL: {ExecuteSteamURL(url) { done.push(url); setTimeout(() => go(pages[url] ?? at.pathname), 20); }}};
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
        search = "https://store.steampowered.com/search/?term=red%20%26%20blue"
        expected = {
            "game": "steam://open/library/details/42",
            "store": "steam://store/42",
            "library": "steam://open/library",
            "downloads": "steam://open/downloads",
            "settings": "steam://open/settings",
            "properties": "/app/42/properties",
            "achievements": "/library/app/42/achievements/my/individual",
            "controller": "/app/42/controllerconfigurator/main",
            "collection": "/library/collection/uc-a%2Bb%2Fc%3D",
            "collections": "/library/collections",
            "screenshots": "/media/grid",
            "friends": "steam://url/SteamIDFriendsList",
            "invites": "/invites",
            "search": "steam://openurl/" + search,
            "quick": "card",
            "menu": "menu",
            "power": "power on its page",
            "back": "back",
        }
        self.assertEqual({*expected, "plugin"}, set(fy_platform.PLACES))
        web = "pages['steam://openurl/%s'] = '/steamweb';" % search
        given = {"appId": 42, "id": "uc-a+b/c=", "text": "red & blue", "anywhere": True}
        for place, address in expected.items():
            with self.subTest(place=place):
                self.host = Host(steam(extra=web))
                opened = None if place in ("menu", "power") else True
                self.assertEqual(await self.open(place, **given), {"opened": opened})
                self.assertEqual([it for it in self.host.done if it != "closed"], [address])
                self.assertTrue(self.host.links[0].closed)

    async def test_the_plugins_own_page_in_framey(self):
        """A plugin inside Steam brings up Framey's window, also while it is closed."""
        for open_before, problem in ((False, None), (True, None), (True, "A panel change is already pending.")):
            with self.subTest(open_before=open_before, problem=problem):
                did = []
                panel = mock.Mock()
                panel.toggle_launcher = mock.AsyncMock(side_effect=lambda whole: did.append("window"))
                answer = {"error": problem} if problem else {"ok": True}
                panel.launch = mock.AsyncMock(side_effect=lambda pid: (did.append(pid), answer)[1])
                panel.apply_pending = mock.AsyncMock(side_effect=lambda: did.append("moved"))
                panel.status = lambda: {"pending": True, "visible": True}
                self.host.PANEL = open_before
                self.host.use = lambda name: mock.Mock(get=lambda host: panel)
                answer = await self.open("plugin")
                self.assertEqual(answer.get("error"), problem)
                self.assertEqual(answer.get("opened"), None if problem else True)
                self.assertEqual(did, [*([] if open_before else ["window"]), "lamp", "moved"])
        self.assertEqual(self.host.sent, [])

    async def test_the_front_of_the_store_needs_no_game(self):
        self.assertEqual(await self.open("store"), {"opened": True})
        self.assertEqual(self.host.done, ["steam://open/storefront"])

    async def test_a_page_by_its_name(self):
        for place, page, address in (
            ("settings", "internet", "steam://open/settings/network"),
            ("settings", "Storage", "steam://open/settings/storage"),
            ("settings", "remoteplay", "/settings/remoteplay"),
            ("library", "installed", "/library/tab/Installed"),
            ("properties", "compatibility", "/app/42/properties/compatibility"),
        ):
            with self.subTest(place=place, page=page):
                self.host = Host(steam())
                self.assertEqual(await self.open(place, page=page, appId=42), {"opened": True})
                self.assertEqual(self.host.done[-1], address)

    async def test_the_card_opens_at_a_page(self):
        self.assertEqual(await self.open("quick", page="performance"), {"opened": True})
        self.assertEqual(self.host.done, ["tab 5", "card"])

    async def test_steams_cards_do_not_stay_in_front_of_a_page(self):
        await self.open("collections")
        self.assertEqual(self.host.done, ["closed", "/library/collections"])

    async def test_a_page_that_no_list_has_is_refused(self):
        for place, page in (
            ("settings", "../run"),
            ("settings", ""),
            ("properties", 5),
            ("quick", "friends"),
            ("library", {}),
        ):
            with self.subTest(place=place, page=page):
                answer = await self.open(place, page=page, appId=42)
                self.assertEqual(answer["code"], "bad_place")
        self.assertEqual(self.host.sent, [])

    async def test_a_page_that_steam_no_longer_has_is_said(self):
        """Steam shows the first page of its settings then."""
        self.host.world = steam(
            extra="pages['steam://open/settings/storage'] = '/settings/system';"
        )
        answer = await self.open("settings", page="storage")
        self.assertEqual(
            (answer["code"], answer["error"]), ("place_gone", places.WORDS["no_such_page"])
        )
        self.assertEqual(fy_platform.get(self.host).problems(), [], "the way in still works")

    async def test_a_collection_that_is_not_there_is_said_and_steam_stays_put(self):
        answer = await self.open("collection", id="gone")
        self.assertEqual(
            (answer["code"], answer["error"]), ("not_in_library", places.NO_COLLECTION)
        )
        self.assertEqual(self.host.done, [])

    async def test_what_a_place_needs(self):
        for place, given in (
            ("collection", {}),
            ("collection", {"id": 5}),
            ("collection", {"id": " "}),
            ("collection", {"id": "x" * 201}),
            ("search", {}),
            ("search", {"text": ""}),
            ("search", {"text": "\ud800"}),
        ):
            with self.subTest(place=place, given=given):
                self.assertEqual((await self.open(place, **given))["code"], "invalid_arguments")
        self.assertEqual(self.host.sent, [])

    async def test_back_leaves_only_what_the_plugin_opened_itself(self):
        self.assertEqual((await self.open("back"))["code"], "moved_on")
        self.assertEqual(self.host.sent, [])
        self.assertEqual(await self.open("downloads"), {"opened": True})
        self.assertEqual((await self.open("back", pid="clock"))["code"], "moved_on")
        self.host.world = steam("/library/downloads", "at.key = 'visit1';")
        self.assertEqual(await self.open("back"), {"opened": True})
        self.assertEqual((await self.open("back"))["code"], "moved_on", "only once")

    async def test_back_stays_when_the_person_went_on(self):
        await self.open("downloads")
        self.host.world = steam("/library/app/9", "at.key = 'their own';")
        self.assertEqual((await self.open("back"))["code"], "moved_on")
        self.assertEqual(self.host.done, ["steam://open/downloads"])

    async def test_a_steam_that_lost_one_function(self):
        for place, change in (
            ("collections", "delete here.Navigate;"),
            ("back", "delete here.NavigateBack;"),
            ("menu", "delete here.MenuStore;"),
            ("power", "delete SteamUIStore.OpenPowerMenu;"),
            ("quick", "delete here.VRDashboardBarWindow;"),
            ("quick", "button.sibling = null;"),
            ("quick", "delete window.SteamUIStore;"),
        ):
            with self.subTest(place=place, change=change):
                self.host = Host(steam(extra=change))
                self.assertEqual((await self.open(place, anywhere=True))["code"], "place_gone")
                problems = fy_platform.get(self.host).problems()
                self.assertEqual(len(problems), int(place == "collections"))

    async def test_an_address_that_a_decky_plugin_has(self):
        for address, done in (
            ("/library/app/42", "steam://open/library/details/42"),
            ("steam://nav/games/details/42", "steam://open/library/details/42"),
            (
                "/library/app/42/achievements/my/individual",
                "/library/app/42/achievements/my/individual",
            ),
            ("steam://store/42", "steam://store/42"),
            ("/library", "steam://open/library"),
            ("/library/home", "steam://open/library"),
            ("/library/tab/Installed", "/library/tab/Installed"),
            ("/library/downloads/", "steam://open/downloads"),
            ("/settings", "steam://open/settings"),
            ("/settings/internet", "steam://open/settings/network"),
            ("steam://open/settings/storage", "steam://open/settings/storage"),
            ("/app/42/properties/general", "/app/42/properties/general"),
            ("/library/collection/uc-a%2Bb%2Fc%3D", "/library/collection/uc-a%2Bb%2Fc%3D"),
            ("/media/grid", "/media/grid"),
        ):
            with self.subTest(address=address):
                self.host = Host(steam())
                self.assertEqual(await self.open(None, address=address), {"opened": True})
                self.assertEqual(self.host.done[-1], done)

    async def test_an_address_that_does_something_or_is_unknown_is_refused_by_name(self):
        for address in (
            "steam://run/42",
            "steam://rungameid/42",
            "steam://exit",
            "steam://signout",
            "steam://uninstall/42",
            "steam://install/42",
            "steam://purchase/42",
            "steam://friends/status/offline",
            "steam://devmode/enable",
            "steam://open/console",
            "steam://store/42/../../run",
            "steam://store/42\n",
            "steam://openurl/ftp://example.invalid",
            "/login",
            "/oobe/1",
            "/library/app/0",
            "/library/app/42/../../../login",
            "/settings/system?x",
            "//x",
            "",
            "x" * 5000,
            42,
            {},
            [],
        ):
            with self.subTest(address=str(address)[:40]):
                answer = await self.open("library", address=address)
                self.assertEqual(answer["code"], "bad_place")
                self.assertLess(len(answer["error"]), 140)
        self.assertEqual(self.host.sent, [])

    async def test_an_address_of_a_game_that_is_not_there(self):
        self.assertEqual(
            (await self.open(None, address="/library/app/9"))["code"], "not_in_library"
        )
        self.assertEqual(
            (await self.open(None, address="/library/app/4294967296"))["code"], "invalid_arguments"
        )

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
