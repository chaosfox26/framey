"""What a plugin gets when it asks localhost:8080/json which windows Steam has: Framey's own answer, through the same code
as every other request. All windows are made up. No port is opened."""

import asyncio
import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fy_net  # noqa: E402
import fy_platform  # noqa: E402
from inside_steam import window_list  # noqa: E402

STEAM = "https://%s/routes/?browserviewpopup=1&vrOverlayKey=" % fy_platform.PAGE_HOST
KEY = "valve.steam.gamepadui."


def page(title, url, kind="page"):
    door = "ws://127.0.0.1:8080/devtools/page/MADEUP"
    return {"type": kind, "title": title, "url": url, "webSocketDebuggerUrl": door, "id": "MADEUP"}


PAGES = [
    page("SharedJSContext", "https://%s/index.html" % fy_platform.PAGE_HOST),
    page("SteamVR", STEAM + KEY + "main"),
    page("SteamVR - bar", STEAM + KEY + "bar"),
    page("Keys", "about:blank?createflags=0&vrOverlayKey=%skeyboard" % KEY),  # As Steam opens them.
    page("Login", STEAM + KEY + "loginqrcode"),
    page("A friend's name", STEAM + "valve.steam.friendsui.chat_1"),
    page("What somebody looks at", "https://store.steampowered.com/app/1"),
    page("Looks like one", "https://example.com/?vrOverlayKey=" + KEY + "bar"),
    page("No page", STEAM + KEY + "tooltip", kind="worker"),
    page("Framey", "about:blank?vrOverlayKey=framey.panel"),
]


class Case(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.asked = 0

        async def tabs():
            self.asked += 1
            if isinstance(self.pages, Exception):
                raise self.pages
            return self.pages

        self.pages = PAGES
        self.host = types.SimpleNamespace(tabs=tabs)

    async def get(self, url="http://localhost:8080/json", **how):
        return await fy_net.fetch_plugin(
            "made-up", url, way=window_list.way(self.host, url), **{"timeout": 5, **how}
        )

    async def test_the_names_and_titles_of_steams_own_windows_and_nothing_else(self):
        said = await self.get()
        self.assertEqual((said["status"], said["truncated"]), (200, False))
        self.assertIn("application/json", said["headers"]["content-type"])
        self.assertEqual(
            json.loads(said["text"]),
            [
                {"id": it, "title": title, "type": "page", "url": ""}
                for it, title in (
                    ("SharedJSContext", "SharedJSContext"),
                    (KEY + "main", "SteamVR"),
                    (KEY + "bar", "SteamVR - bar"),
                    (KEY + "keyboard", "Keys"),
                )
            ],
        )
        for secret in ("ws:", "devtools", "MADEUP", "friend", "store", "http"):
            self.assertNotIn(secret, said["text"])
        self.assertEqual(self.asked, 1, "Steam is asked once for each request, and not before")

    async def test_the_ways_to_write_the_address_and_to_ask(self):
        for url in (
            "http://127.0.0.1:8080/json",
            "http://[::1]:8080/json/list",
            "HTTP://LocalHost:8080/json/",
            "http://localhost:8080/json?t=1",
        ):
            for how in ({}, {"method": "POST", "body": "{}"}):  # Decky's older call asks with POST.
                with self.subTest(url=url, **how):
                    self.assertEqual(len(json.loads((await self.get(url, **how))["text"])), 4)
        self.assertEqual((await self.get(method="HEAD"))["text"], "")

    async def test_every_other_address_of_the_inspector_stays_closed(self):
        for url in (
            "http://localhost:8080/json/version",
            "http://localhost:8080/json/new?about:blank",
            "http://localhost:8080/json/close/MADEUP",
            "http://localhost:8080/devtools/page/MADEUP",
            "http://localhost:8080/",
            "http://localhost:8081/json",
            "http://localhost:8080@example.com/json",
            "http://localhost:8080.example.com/json",
            "https://localhost:8080/json",
            "http://localhost:8080/json\n",
            None,
            7,
        ):
            with self.subTest(url):
                self.assertIsNone(window_list.way(self.host, url))
        with self.assertRaises(fy_net.NetError):
            await fy_net.fetch_plugin("made-up", "http://localhost:8080/json/version", allow_http=True)

    async def test_a_steam_that_does_not_answer_is_a_failed_request(self):
        for wrong in (OSError("closed"), ValueError("no list"), asyncio.TimeoutError()):
            with self.subTest(repr(wrong)):
                self.pages = wrong
                with self.assertRaises(fy_net.NetError) as said:
                    await self.get()
                self.assertEqual(said.exception.code, "network")

        async def never():
            await asyncio.sleep(60)

        self.host.tabs = never
        with mock.patch.object(window_list, "PATIENCE", 0.05):
            with self.assertRaises(fy_net.NetError):
                await self.get()

    async def test_a_list_with_nonsense_in_it(self):
        self.pages = [None, {}, page(None, STEAM + KEY + "bar"), page("x" * 5000, STEAM + KEY + "main")]
        titles = [it["title"] for it in json.loads((await self.get())["text"])]
        self.assertEqual(titles, ["", "x" * window_list.TITLE])


if __name__ == "__main__":
    unittest.main()
