"""Installing a plugin from a web link: the same look inside, checks and undo as for a ZIP on the headset."""

import asyncio
import contextlib
import json
import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

LINK = "https://example.com/lamp.zip"
BROKEN = "raise RuntimeError('made-up fault')\n"


class FromALink(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy, self.net = self.loader.fy, self.loader.net
        public = mock.patch("fy_net._gai", lambda h, p: ["93.184.216.34"])
        public.start()
        self.addCleanup(public.stop)

    def put(self, link=LINK, files=None, top=None, **manifest):
        meta = {"id": "lamp", "name": "Desk Lamp", "version": "1.2.0", **manifest}
        self.net.routes[link] = H.mkzip({"plugin.json": json.dumps(meta), "main.js": "1", **(files or {})}, top)

    async def look(self, link=LINK):
        return await self.loader.core("link_look", {"link": link})

    async def install(self, seen, link=LINK, **more):
        arg = {"link": link, "identity": seen.get("identity"), "confirm": True}
        return await self.loader.core("file_install", {**arg, **more})

    def installed(self):
        return self.loader.plugins / "lamp"

    async def test_it_shows_what_is_inside_and_installs_exactly_that(self):
        self.put(source="https://github.com/example-maker/lamp")
        seen = await self.look()
        self.assertEqual((seen["name"], seen["maker"], seen["eligible"]), ("Desk Lamp", "example-maker", True))
        self.assertFalse(self.installed().exists())
        self.put(files={"main.js": "changed since"})
        self.assertEqual((await self.install(seen))["ok"], "lamp")
        self.assertEqual((self.installed() / "main.js").read_text(), "1")
        self.assertEqual(self.net.calls.count(LINK), 1, "what was looked at is not fetched again")

    def held(self):
        """Open files without a name in the plugins folder: what a look keeps while a person decides."""
        found = 0
        for fd in pathlib.Path("/proc/self/fd").iterdir():
            with contextlib.suppress(OSError):
                target = str(fd.readlink())
                found += target.startswith(str(self.loader.plugins.resolve())) and "(deleted)" in target
        return found

    async def test_the_fetched_copy_is_let_go_after_the_install_and_only_one_is_ever_kept(self):
        self.put()
        await asyncio.gather(self.look(), self.look())
        seen = await self.look()
        self.assertEqual(self.held(), 1)
        self.assertEqual((await self.install(seen))["ok"], "lamp")
        self.assertEqual(self.held(), 0)

    async def test_nothing_is_left_beside_the_plugins_by_a_look(self):
        self.put()
        before = sorted(p.name for p in self.loader.plugins.iterdir())
        await self.look()
        self.assertEqual(sorted(p.name for p in self.loader.plugins.iterdir()), before)

    async def test_after_a_restart_it_is_fetched_again_and_only_the_same_goes_in(self):
        self.put()
        seen = await self.look()
        self.fy.use("fy_link_file").forget(self.fy.host)
        self.assertEqual((await self.install(seen))["ok"], "lamp")
        self.assertEqual(self.net.calls.count(LINK), 2)
        self.fy.use("fy_link_file").forget(self.fy.host)
        self.put(files={"main.js": "changed since"})
        self.assertEqual((await self.install(seen))["code"], "changed")

    async def test_the_page_of_a_github_project_is_enough(self):
        for page, archive in (
            ("https://github.com/example-maker/lamp", "https://github.com/example-maker/lamp/archive/HEAD.zip"),
            ("https://github.com/example-maker/lamp/tree/beta", "https://github.com/example-maker/lamp/archive/beta.zip"),
        ):
            self.put(archive, top="lamp-main")
            self.assertEqual((await self.look(page))["id"], "lamp", page)

    async def test_only_public_https_addresses(self):
        for link in ("http://example.com/x.zip", "ftp://example.com/x", "lamp", "", None, "https://a:b@example.com/x.zip"):
            self.assertIn("https://", (await self.look(link))["error"], link)
        with mock.patch("fy_net._gai", lambda h, p: ["192.168.1.2"]):
            self.assertIn("error", await self.look("https://router.example/x.zip"))
        self.assertEqual(self.net.calls, [])

    async def test_a_page_instead_of_a_zip_says_what_to_copy(self):
        self.net.routes[LINK] = b"<!doctype html><p>Download"
        self.assertRegex((await self.look())["error"], "does not lead to a ZIP")

    async def test_nothing_there_and_no_internet_are_told_in_plain_words(self):
        self.assertRegex((await self.look())["error"], "nothing at that address")
        self.net.routes[LINK] = TimeoutError("download too slow")
        self.assertRegex((await self.look())["error"], "took too long")
        self.net.routes[LINK] = OSError("made-up [Errno 101] fault")
        self.assertNotIn("Errno", (await self.look())["error"])

    async def test_a_decky_package_says_so(self):
        self.net.routes[LINK] = H.mkzip({"plugin.json": '{"name": "Made-up Deck"}', "main.py": "x"})
        self.assertEqual((await self.look())["format"], "decky")

    async def test_one_that_does_not_start_is_off_the_list_and_the_old_one_comes_back(self):
        self.put(files={"backend.py": BROKEN})
        self.assertIn("error", await self.install(await self.look()))
        self.assertFalse(self.installed().exists())
        self.loader.plugin("lamp", {"version": "1.0.0"}, main="old")
        self.assertIn("error", await self.install(await self.look()))
        self.assertEqual((self.installed() / "main.js").read_text(), "old")

    async def test_without_this_part_a_file_still_works(self):
        self.fy.MODS["fy_link_file"] = None
        self.assertIn("error", await self.look())
        self.assertIn("code", await self.loader.core("file_places", {}))


class LargeFiles(unittest.TestCase):
    def test_a_silent_server_is_given_up_long_before_a_slow_one(self):
        """A large package may take minutes, but nobody waits minutes for a server that says nothing any more."""
        import io
        import socket
        import time
        from types import SimpleNamespace

        import fy_fetch

        waits = []
        sock = SimpleNamespace(settimeout=waits.append)

        def silent(size):
            raise socket.timeout

        reply = SimpleNamespace(
            headers={},
            fp=SimpleNamespace(raw=SimpleNamespace(_sock=sock)),
            isclosed=lambda: False,
            read1=silent,
        )
        with self.assertRaises(TimeoutError):
            fy_fetch.read_body(reply, time.monotonic() + 600, 100, None, io.BytesIO(), 45)
        self.assertEqual(waits, [45])


if __name__ == "__main__":
    unittest.main()
