"""A web link opens where the person is: in Steam itself. Then in a browser they have installed, or its address is said."""

import asyncio
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import fy_browser  # noqa: E402
import fy_links  # noqa: E402
import fy_platform  # noqa: E402
import fy_report  # noqa: E402
from steam_page_fixture import NODE, Host as Steam  # noqa: E402

URL = "https://example.test/new?title=A%20lamp%26more&body=one%0Atwo#end"
# Steam as its installed files describe it: its own pages in one place of its window, all others in another.
STEAM = """
const at = {pathname: '/library/home'};
window.SteamUIStore = {WindowStore: {VRGamepadUIMainWindowInstance: {m_history: {location: at}}}};
window.SteamClient = {URL: {ExecuteSteamURL(url) { done.push(url); setTimeout(() => { at.pathname = url.includes('steampowered') ? '/steamweb' : '/externalweb'; }, 20); }}};
"""
DEAF = STEAM + "SteamClient.URL.ExecuteSteamURL = url => { done.push(url); };"
GONE = STEAM + "delete SteamClient.URL;"
INSTALLER = "[Desktop Entry]\nExec=sh -c 'xdg-open appstream://org.example.Browser' %U\nMimeType=text/html;x-scheme-handler/https\n"
BROWSER = "[Desktop Entry]\nExec=/usr/bin/made-up %U\nMimeType=text/html;x-scheme-handler/https;\n"


# Steam shows a web page already. It keeps the address of that page beside the place, and gives each visit its own key.
THERE = STEAM + "Object.assign(at, {pathname: '/externalweb', key: 'one', state: {url: 'https://example.test/before'}});"
MOVES = THERE + """SteamClient.URL.ExecuteSteamURL = url => { done.push(url);
  setTimeout(() => Object.assign(at, {key: 'two', state: {url: url.replace('steam://openurl/', '')}}), 20); };"""
STAYS = THERE + "SteamClient.URL.ExecuteSteamURL = url => { done.push(url); };"
AWAY = STEAM + "SteamClient.URL.ExecuteSteamURL = () => { setTimeout(() => { at.pathname = '/library/app/42'; }, 20); };"


class Browsers(unittest.TestCase):
    def test_a_program_that_only_installs_a_browser_is_none(self):
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder)
            places = [place / "missing", place]
            self.assertFalse(fy_platform.has_browser(places))
            (place / "install.desktop").write_text(INSTALLER)
            (place / "notes.desktop").write_text("[Desktop Entry]\nMimeType=text/plain;\n")
            self.assertFalse(fy_platform.has_browser(places))
            (place / "browser.desktop").write_text(BROWSER)
            self.assertTrue(fy_platform.has_browser(places))


@unittest.skipUnless(NODE, "Node is required to run the page script")
class Links(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.patch(fy_links, "WAIT_MS", 200)
        self.browser(False)
        self.spawn = self.patch(
            fy_report.asyncio, "create_subprocess_exec", mock.AsyncMock(side_effect=self.start)
        )
        self.ends = 0

    def patch(self, *what):
        patch = mock.patch.object(*what)
        self.addCleanup(patch.stop)
        return patch.start()

    def browser(self, there):
        self.patch(fy_platform, "has_browser", lambda: there)

    async def start(self, *_, **__):
        """xdg-open. With some browsers it runs for as long as the browser does."""

        async def wait():
            if self.ends is None:
                await asyncio.sleep(3600)
            return self.ends

        return types.SimpleNamespace(wait=wait, returncode=0)

    def steam(self, world=STEAM):
        host = Steam(world)
        host.use = lambda name: {"fy_links": fy_links, "fy_platform": fy_platform}.get(name)
        host.plugin_dir, host.manifest = Path, lambda folder: {"id": folder.name}
        return host

    async def test_steam_opens_the_page_with_the_address_as_it_was(self):
        for url in (URL, "https://store.steampowered.com/app/42/"):
            host = self.steam()
            self.assertEqual(await fy_report.browse(host, url), "steam")
            self.assertEqual(host.done, ["steam://openurl/" + url])
        self.spawn.assert_not_awaited()

    async def test_a_second_page_counts_only_once_steam_shows_it(self):
        self.assertEqual(await fy_report.browse(self.steam(MOVES), URL), "steam")
        self.assertEqual(await fy_report.browse(self.steam(STAYS), URL), "no_browser")
        self.assertEqual(await fy_report.browse(self.steam(AWAY), URL), "no_browser", "the person went elsewhere")
        same = "https://example.test/before"
        self.assertEqual(await fy_report.browse(self.steam(STAYS), same), "steam", "it is on show already")

    async def test_a_plugin_s_link_too(self):
        host = self.steam()
        answer = await fy_browser.open_url(host, {"pid": "lamp", "url": URL})
        await fy_browser.shutdown(host)
        self.assertEqual(answer, {"requested": True})
        self.assertEqual(host.done, ["steam://openurl/" + URL])
        self.spawn.assert_not_awaited()

    async def test_without_steam_an_installed_browser_is_asked(self):
        self.browser(True)
        for world in (DEAF, GONE):
            self.assertEqual(await fy_report.browse(self.steam(world), URL), "browser")
        self.assertEqual(self.spawn.await_count, 2)

    async def test_with_neither_nobody_says_that_it_was_opened(self):
        for world in (DEAF, GONE):
            self.assertEqual(await fy_report.browse(self.steam(world), URL), "no_browser")
            host = self.steam(world)
            answer = await fy_browser.open_url(host, {"pid": "lamp", "url": URL})
            await fy_browser.shutdown(host)
            self.assertEqual(answer["code"], "browser_unavailable")
        self.spawn.assert_not_awaited()

    async def test_only_web_addresses_reach_steam(self):
        for url in ("steam://open/console", "http://example.test/", "ftp://example.test/", "", None):
            host = self.steam()
            self.assertIs(await fy_links.in_steam(host, url), False)
            self.assertEqual(host.done, [])

    async def test_a_silent_steam_is_not_waited_for_long(self):
        self.patch(fy_links, "DEADLINE", 0.05)
        host = self.steam()
        host.silent = True
        self.assertIs(await fy_links.in_steam(host, URL), False)
        self.assertTrue(host.links[0].closed)

    async def test_a_browser_that_stays_open_does_not_block_the_next_link(self):
        self.browser(True)
        self.patch(fy_report, "PATIENCE", 0.05)
        self.ends = None
        for _ in range(2):
            self.assertEqual(await fy_report.browse(self.steam(GONE), URL), "browser")
        self.assertEqual(self.spawn.await_count, 2)


if __name__ == "__main__":
    unittest.main()
