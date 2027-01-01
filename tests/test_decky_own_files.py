"""own_files.py: Framey itself gives a Decky plugin's page the plugin's own files. All plugins here are made up."""

import asyncio
import contextlib
import http.client
import json
import pathlib
import sys
import types
import unittest
from unittest import mock
from urllib.parse import quote, urlsplit

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE), str(HERE / "fixtures" / "j")]

import jharness as H
from decky_runtime import own_files, runtime, wrapper
from decky_runtime.compat import decky_streams

NAME = "Made Up!"
FILM = bytes(range(256)) * 2048


class OwnFiles(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.host = self.loader.fy
        self.allowed = True
        self.host.MODS["fy_decky_runtime"] = types.SimpleNamespace(
            allowed=lambda host, meta: self.allowed,
            waits=lambda host, meta: False,
            invalidate=lambda host, pid=None: None,
            files=self.files,
            shutdown=self.end,
        )
        self.addAsyncCleanup(self.end)
        self.folder = self.plugin("lamp")
        self.address = (await self.ask("lamp"))["address"]

    async def files(self, host, pid):
        self.framey = host
        return await runtime.files(host, pid)

    async def end(self, host=None):
        own_files.shutdown(self.framey)

    def plugin(self, pid, name=NAME):
        """A plugin without a helper: whatever is served here is served by Framey."""
        folder = self.loader.plugin(pid, {"decky_compat": {"profile": 1, "sha256": "a" * 64}})
        for path, content in {
            "plugin.json": json.dumps({"name": name}).encode(),
            "dist/assets/film.webm": FILM,
            "dist/assets/lamp.svg": b"<svg><script>1</script></svg>",
            "dist/sound.mp3": b"sound",
        }.items():
            file = folder / "vendor/decky" / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(content)
        return folder

    async def ask(self, pid):
        return await self.host.backend(pid, "framey_streams", {"streams": True})

    def _get(self, path, address, headers):
        address = urlsplit(address or self.address)
        connection = http.client.HTTPConnection("127.0.0.1", address.port, timeout=5)
        with contextlib.closing(connection):
            connection.request("GET", address.path + path, headers=headers)
            reply = connection.getresponse()
            return reply, reply.read()

    async def get(self, path, address="", name=NAME, **headers):
        path = "/plugins/" + quote(name) + "/" + path
        return await asyncio.to_thread(self._get, path, address, headers)

    async def test_a_plugin_without_a_helper_has_its_files_and_none_is_started(self):
        for path, kind, content in (
            ("assets/film.webm", "video/webm", FILM),
            ("dist/sound.mp3", "audio/mpeg", b"sound"),
        ):
            reply, body = await self.get(path)
            self.assertEqual((reply.status, reply.headers["content-type"]), (200, kind))
            self.assertEqual(body, content)
        self.assertFalse(self.host.supervisor and self.host.supervisor.status())

    async def test_its_data_folder_is_the_one_its_helper_has(self):
        data = self.host.use("fy_store").dirs("lamp", home=self.host.HOME).data
        (data / "covers").mkdir(parents=True)
        (data / "covers/7.json").write_bytes(b"[7]")
        reply, body = await self.get("data/covers/7.json")
        self.assertEqual((body, reply.headers["content-type"]), (b"[7]", "application/json"))

    async def test_a_drawing_with_a_script_may_not_run_it(self):
        reply, _ = await self.get("assets/lamp.svg")
        self.assertEqual(reply.headers["content-security-policy"], "sandbox")
        self.assertEqual(reply.headers["content-type"], "image/svg+xml")

    async def test_a_film_goes_on_where_it_was_after_a_long_pause(self):
        """After the pause its connection has ended. The browser asks for the rest, at the address that it knows."""
        with mock.patch.object(decky_streams, "SILENT", 0.05):
            address = urlsplit(self.address)
            reader, writer = await asyncio.open_connection("127.0.0.1", address.port, limit=1024)
            path = "%s/plugins/%s/assets/film.webm" % (address.path, quote(NAME))
            film = self.folder / "vendor/decky/dist/assets/film.webm"
            film.write_bytes(FILM * 20)  # More than the system takes in at once.
            writer.write(("GET %s HTTP/1.1\r\nHost: %s\r\n\r\n" % (path, address.netloc)).encode())
            served = own_files._SERVED[self.framey]["lamp"]
            await reader.read(1)
            for _ in range(500):
                if not served._live:
                    break
                await asyncio.sleep(0.01)
            self.assertFalse(served._live)
            writer.close()
        reply, body = await self.get("assets/film.webm", Range="bytes=1000-")
        self.assertEqual((reply.status, body[:9]), (206, (FILM * 20)[1000:1009]))

    async def test_the_address_stays_while_the_plugin_is_on(self):
        self.assertEqual((await self.ask("lamp"))["address"], self.address)

    async def test_a_new_version_with_another_name_has_its_files_too(self):
        (self.folder / "vendor/decky/plugin.json").write_text(json.dumps({"name": "New"}))
        new = (await self.ask("lamp"))["address"]
        self.assertEqual((await self.get("dist/sound.mp3", new, "New"))[1], b"sound")

    async def test_no_plugin_reaches_the_files_of_another(self):
        self.plugin("other", "Other")
        other = (await self.ask("other"))["address"]
        self.assertNotEqual(urlsplit(other).path, urlsplit(self.address).path)
        self.assertEqual((await self.get("dist/sound.mp3", other, "Other"))[0].status, 200)
        self.assertEqual((await self.get("dist/sound.mp3", other))[0].status, 404)
        mixed = other.rpartition("/")[0] + urlsplit(self.address).path
        self.assertEqual((await self.get("dist/sound.mp3", mixed, "Other"))[0].status, 404)

    async def test_a_plugin_that_is_turned_off_serves_nothing_more(self):
        self.allowed = False
        with self.assertRaises(OSError):
            await self.get("dist/sound.mp3")
        self.assertIsNone(own_files.address(self.framey, "lamp"))
        self.assertEqual(own_files._SERVED[self.framey], {})

    async def test_nothing_is_left_when_decky_support_ends(self):
        own_files.shutdown(self.framey)
        with self.assertRaises(OSError):
            await self.get("dist/sound.mp3")

    async def test_when_framey_cannot_the_helper_is_asked(self):
        (self.folder / "vendor/decky/plugin.json").write_bytes(b"broken")
        own_files.shutdown(self.framey)
        with self.assertRaises(LookupError):  # This one has no helper, and says so.
            await self.ask("lamp")

    async def test_an_address_on_the_internet_goes_by_the_rules_of_framey(self):
        path = "/web?url=" + quote("https://127.0.0.1/", safe="")
        reply, _ = await asyncio.to_thread(self._get, path, "", {})
        self.assertEqual(reply.status, 502)


class SmallPictures(unittest.TestCase):
    def test_the_text_gets_the_picture_wherever_it_names_it(self):
        own = wrapper.DECKY + NAME + "/"
        text = "a='%sassets/a.png'; b=`url(%sassets/a.png)`; c='%sassets/b.webp'" % (own, own, own)
        got = own_files.in_text(text, NAME, {"dist/assets/a.png": "data:made-up"})
        self.assertEqual(got, "a='data:made-up'; b=`url(data:made-up)`; c='%sassets/b.webp'" % own)
        self.assertEqual(own_files.in_text(text, NAME, None), text)


if __name__ == "__main__":
    unittest.main()
