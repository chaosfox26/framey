"""Pictures of plugins: the ones they bring themselves, and the Store's."""

import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "fixtures/j"))

import fy_media
import fy_net
import fy_pictures
import jharness
from decky_runtime import runtime as provider
from picture_fixture import jpeg, png
from test_fy_decky_catalog_flow import FakeHost, native_feed, upstream_plugin
from types import SimpleNamespace
from unittest import mock

COMMIT = "c" * 40
RAW = "https://raw.githubusercontent.com/example/framey-module/" + COMMIT + "/"
SHOTS = "https://cdn.tzatzikiweeb.moe/file/steam-deck-homebrew/artifact_images/"
START = "data:image/png;base64,"


class Own(unittest.IsolatedAsyncioTestCase):
    """A plugin's own icon, through the whole of Framey."""

    def setUp(self):
        self.loader = jharness.Loader()
        self.addAsyncCleanup(self.loader.close)

    def plugin(self, icon="assets/icon.png", data=None):
        folder = self.loader.plugin("lamp", {"icon": icon} if icon is not None else {})
        (folder / "assets").mkdir(exist_ok=True)
        (folder / "assets/icon.png").write_bytes(png() if data is None else data)
        return folder

    async def ask(self, pid="lamp"):
        return await self.loader.core("picture", {"plugin": pid})

    async def refused(self, words):
        self.assertEqual(await self.ask(), {"none": "bad"})
        self.assertIn(words, self.loader.errors.getvalue())

    async def test_the_picture_in_the_package_is_shown_and_only_page_framey_may_ask(self):
        self.plugin()
        self.assertTrue((await self.ask())["url"].startswith(START))
        self.assertEqual((await self.loader.core("list"))[0]["icon"], "assets/icon.png")

    async def test_the_type_comes_from_the_content(self):
        self.plugin(data=jpeg(64, 64))
        self.assertTrue((await self.ask())["url"].startswith("data:image/jpeg;base64,"))

    async def test_a_plugin_without_one_and_an_unknown_one_have_none(self):
        self.plugin(icon=None)
        self.assertEqual(await self.ask(), {"none": "none"})
        for pid in ("nobody", "../lamp", None, 5):
            self.assertEqual(await self.ask(pid), {"none": "none"})
        self.assertEqual(await self.loader.core("picture", None), {"none": "none"})

    async def test_a_drawing_with_scripts_is_not_shown_and_the_log_says_why_once(self):
        self.plugin(data=b"<svg><script>1</script></svg>")
        await self.refused("PNG, JPEG or WebP")
        await self.ask()
        self.assertEqual(self.loader.errors.getvalue().count("PNG, JPEG or WebP"), 1)

    async def test_a_big_or_missing_file_is_not_shown(self):
        folder = self.plugin(data=png(extra=bytes(300_000)))
        await self.refused("256 KB")
        (folder / "assets/icon.png").unlink()
        await self.refused("is not in the plugin's folder")

    async def test_a_link_out_of_the_folder_is_not_followed(self):
        folder = self.plugin()
        outside = self.loader.home / "private.png"
        outside.write_bytes(png())
        (folder / "assets/icon.png").unlink()
        os.symlink(outside, folder / "assets/icon.png")
        await self.refused("is not in the plugin's folder")

    async def test_a_linked_folder_of_a_maker_works(self):
        folder = self.plugin()
        folder.rename(self.loader.home / "my-lamp")
        os.symlink(self.loader.home / "my-lamp", folder)
        self.assertTrue((await self.ask())["url"].startswith(START))

    async def test_a_pipe_does_not_hold_framey_up(self):
        folder = self.plugin()
        (folder / "assets/icon.png").unlink()
        os.mkfifo(folder / "assets/icon.png")
        await asyncio.wait_for(self.refused("is not in the plugin's folder"), 5)

    async def test_installing_checks_the_picture_and_never_stops_for_it(self):
        copy = self.loader.root / "store/lamp"
        copy.mkdir()
        manifest = {"id": "lamp", "name": "Lamp", "version": "1.0.0", "icon": "icon.png"}
        (copy / "plugin.json").write_text(json.dumps(manifest))
        (copy / "main.js").write_text("1")
        (copy / "icon.png").write_bytes(b"no picture")
        self.assertEqual(await self.loader.core("add", "lamp"), {"ok": "lamp"})
        self.assertIn("PNG, JPEG or WebP", self.loader.errors.getvalue())

    async def test_without_this_part_plugins_are_still_listed_and_installed(self):
        self.plugin()
        self.loader.fy.MODS["fy_pictures"] = None
        self.assertIn("error", await self.ask())
        self.assertEqual((await self.loader.core("list"))[0]["id"], "lamp")
        self.assertEqual(await self.loader.core("disable", "lamp"), {"ok": True})


class Server:
    """Answers like the two servers the pictures come from, and writes down what was asked."""

    def __init__(self):
        self.files, self.asked, self.failure = {}, [], None

    async def __call__(self, url, most):
        self.asked.append(url)
        await asyncio.sleep(0)
        if self.failure:
            raise self.failure
        if url not in self.files:
            raise fy_net.NetError("network", "Not there", status=404)
        if len(self.files[url]) > most:
            raise fy_net.NetError("too_large", "Too large")
        return self.files[url]


class StoreCase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="fy-pictures-")
        self.addCleanup(temporary.cleanup)
        self.host = FakeHost(Path(temporary.name).resolve())
        import fy_catalog

        self.catalog = fy_catalog._service(self.host)
        self.feed, self.lists = native_feed(), []
        self.rows = [
            upstream_plugin(1, "Alpha", "", [], "", image_url=SHOTS + "Alpha%20One-1a.png"),
            upstream_plugin(2, "Bravo", "", [], "", image_url="https://other.example/b.png"),
            upstream_plugin(3, "Charlie", "", [], "", image_url=SHOTS + "../versions/c.zip"),
            upstream_plugin(4, "Delta", "", [], "", image_url=None),
        ]
        self.catalog.fetcher = self.fetch
        self.server = Server()
        self.server.files = {
            RAW + "plugin.json": json.dumps({"id": "native-module", "icon": "a/my icon.png"}).encode(),
            RAW + "a/my%20icon.png": png(),
            SHOTS + "Alpha%20One-1a.png": png(320, 200),
        }
        self.pictures = fy_pictures.Pictures(self.host, self.server)
        self.addAsyncCleanup(provider.shutdown, self.host)
        self.addAsyncCleanup(fy_media.close)
        lease = SimpleNamespace(entry=provider, generation=1)
        for name, answer in (
            ("fy_decky_runtime.acquire", lambda host: lease),
            ("fy_decky_runtime.current", lambda host, value=None: True),
        ):
            patch = mock.patch(name, answer)
            patch.start()
            self.addCleanup(patch.stop)

    async def fetch(self, url, most):
        self.lists.append(url)
        return json.dumps(self.rows if "deckbrew" in url else self.feed).encode()

    async def framey(self):
        return await self.pictures.picture({"source": "stable", "id": "native-module"})

    async def decky(self, number=1):
        return await self.pictures.picture({"source": "decky_stable", "id": "decky-%d" % number})

    def folder(self):
        return self.host.HOME / ".local/state/framey/.store-pictures"

    def files(self):
        return sorted(self.folder().iterdir()) if self.folder().is_dir() else []


class Store(StoreCase):
    async def test_a_listed_plugin_shows_the_icon_of_exactly_that_commit(self):
        row = (await self.catalog.list({"source": "stable"}))["rows"][0]
        self.assertIs(row["picture"], True)
        self.assertTrue((await self.framey())["url"].startswith(START))
        self.assertEqual(self.server.asked, [RAW + "plugin.json", RAW + "a/my%20icon.png"])

    async def test_a_saved_picture_is_not_downloaded_again_also_after_a_restart(self):
        await self.catalog.list({"source": "stable"})
        first = await self.framey()
        self.pictures = fy_pictures.Pictures(self.host, self.server)
        self.assertEqual(await self.framey(), first)
        self.assertEqual(len(self.server.asked), 2)

    async def test_a_plugin_without_icon_is_asked_about_once(self):
        self.server.files[RAW + "plugin.json"] = b'{"icon": "battery"}'
        await self.catalog.list({"source": "stable"})
        self.assertEqual([await self.framey(), await self.framey()], [{"none": "none"}] * 2)
        self.assertEqual(self.server.asked, [RAW + "plugin.json"])

    async def test_asking_for_a_picture_never_downloads_a_list(self):
        self.assertEqual(await self.decky(), {"none": "none"})
        self.assertEqual(self.lists + self.server.asked, [])

    async def test_a_decky_picture_is_shown_and_only_from_deckys_picture_folder(self):
        rows = (await self.catalog.list({"source": "decky_stable"}))["rows"]
        self.assertEqual([row["picture"] for row in rows], [True, False, False, False])
        self.assertTrue((await self.decky())["url"].startswith(START))
        for number in (2, 3, 4, 9):
            self.assertEqual(await self.decky(number), {"none": "none"})
        self.assertEqual(self.server.asked, [SHOTS + "Alpha%20One-1a.png"])

    async def test_the_picture_survives_in_the_saved_list_and_does_not_change_the_listing(self):
        first = (await self.catalog.list({"source": "decky_stable"}))["rows"][0]
        provider._SERVICES.pop(self.host)  # As after a restart: only the saved file is left.
        again = (await self.catalog.list({"source": "decky_stable"}))["rows"][0]
        self.assertEqual((again["picture"], again["identity"]), (True, first["identity"]))
        self.assertEqual(len(self.lists), 1)
        self.rows[0]["image_url"] = SHOTS + "Alpha-2b.png"
        new = (await self.catalog.list({"source": "decky_stable", "refresh": True}))["rows"][0]
        self.assertEqual(new["identity"], first["identity"])

    async def test_a_big_picture_comes_through_a_short_lived_link(self):
        self.server.files[SHOTS + "Alpha%20One-1a.png"] = png(320, 200, extra=bytes(200_000))
        await self.catalog.list({"source": "decky_stable"})
        self.assertRegex((await self.decky())["url"], r"^http://127\.0\.0\.1:\d+/m/[0-9a-f]{32}$")

    async def test_no_picture_too_big_or_too_many_points_is_remembered(self):
        await self.catalog.list({"source": "decky_stable"})
        for data in (b"<html>", png(extra=bytes(3_100_000)), jpeg(5000, 5000)):
            with self.subTest(size=len(data)):
                for path in self.files():
                    path.unlink()
                self.server.files[SHOTS + "Alpha%20One-1a.png"] = data
                self.server.asked.clear()
                self.assertEqual([await self.decky(), await self.decky()], [{"none": "bad"}] * 2)
                self.assertEqual(len(self.server.asked), 1)

    async def test_a_picture_that_is_gone_is_asked_for_again_after_a_week(self):
        self.server.files.clear()
        await self.catalog.list({"source": "decky_stable"})
        await self.decky()
        await self.decky()
        self.assertEqual(len(self.server.asked), 1)
        self.host.clock += 8 * 86400
        await self.decky()
        self.assertEqual(len(self.server.asked), 2)

    async def test_offline_it_waits_a_minute_and_saves_nothing(self):
        self.server.failure = fy_net.NetError("network", "The connection failed")
        await self.catalog.list({"source": "decky_stable"})
        self.assertEqual([await self.decky(), await self.decky()], [{"none": "later"}] * 2)
        self.assertEqual((len(self.server.asked), self.files()), (1, []))
        self.server.failure = None
        self.host.clock += 61
        self.assertIn("url", await self.decky())

    async def test_a_server_that_refuses_is_left_alone_as_long_as_it_says(self):
        await self.catalog.list({"source": "decky_stable"})
        for status, code, wait in ((429, "rate_limited", 3600), (503, "network", 1800), (403, "access_denied", None)):
            with self.subTest(status=status):
                self.server.asked.clear()
                self.server.failure = fy_net.NetError(code, "No", status=status, retry_after=wait)
                await self.decky()
                self.host.clock += (wait or 900) - 5
                await self.decky()
                self.assertEqual(len(self.server.asked), 1)
                self.host.clock += 10

    async def test_a_busy_framey_only_means_later(self):
        await self.catalog.list({"source": "decky_stable"})
        self.server.failure = fy_net.NetError("busy", "Too many downloads are running")
        self.assertEqual(await self.decky(), {"none": "later"})
        self.server.failure = None
        self.assertIn("url", await self.decky())

    async def test_one_download_at_a_time_and_the_same_one_only_once(self):
        await self.catalog.list({"source": "decky_stable"})
        replies = await asyncio.gather(*(self.decky() for _ in range(4)))
        self.assertTrue(all("url" in reply for reply in replies))
        self.assertEqual(len(self.server.asked), 1)

    async def test_the_folder_stays_small_and_the_longest_unused_go_first(self):
        folder = self.folder()
        folder.mkdir(parents=True)
        for number in range(6):
            path = folder / ("%064x.png" % number)
            path.write_bytes(bytes(1000))
            os.utime(path, (1000 + number, 1000 + number))
        await self.catalog.list({"source": "decky_stable"})
        with mock.patch.object(fy_pictures, "FOLDER_FILES", 4):
            await self.decky()
        names = [path.name for path in self.files()]
        self.assertEqual(len(names), 4)
        self.assertNotIn("%064x.png" % 2, names)
        self.assertIn("%064x.png" % 5, names)
        with mock.patch.object(fy_pictures, "FOLDER_BYTES", 1):
            self.pictures.trim("")
        self.assertEqual(self.files(), [])

    async def test_a_damaged_saved_file_is_fetched_again(self):
        await self.catalog.list({"source": "decky_stable"})
        await self.decky()
        self.files()[0].write_bytes(b"")
        self.assertTrue((await self.decky())["url"].startswith(START))
        self.assertEqual(len(self.server.asked), 2)

    async def test_an_address_that_cannot_be_asked_for_does_not_stop_the_other_pictures(self):
        name = "/".join(["\u6f22" * 100] * 3) + ".png"
        self.server.files[RAW + "plugin.json"] = json.dumps({"icon": name}).encode()
        await self.catalog.list({"source": "stable"})

        async def strict(url, most):
            fy_net._target(url, False)
            return await self.server(url, most)

        self.pictures.fetcher = strict
        self.assertEqual([await self.framey(), await self.framey()], [{"none": "bad"}] * 2)
        self.assertEqual((self.server.asked, self.pictures.closed), ([RAW + "plugin.json"], {}))

    async def test_a_redirect_elsewhere_costs_only_that_picture(self):
        await self.catalog.list({"source": "decky_stable"})
        self.server.failure = fy_net.NetError("redirect_blocked", "The redirect was not allowed")
        self.assertEqual([await self.decky(), await self.decky()], [{"none": "none"}] * 2)
        self.assertEqual((len(self.server.asked), self.pictures.closed), (1, {}))

    async def test_a_missing_file_in_frameys_own_list_is_asked_for_again_after_a_week(self):
        gone = self.server.files.pop(RAW + "plugin.json")
        await self.catalog.list({"source": "stable"})
        self.assertEqual([await self.framey(), await self.framey()], [{"none": "none"}] * 2)
        self.assertEqual(len(self.server.asked), 1)
        self.server.files[RAW + "plugin.json"] = gone
        self.host.clock += 8 * 86400
        self.assertIn("url", await self.framey())

    async def test_a_full_disk_is_left_alone_for_a_minute(self):
        await self.catalog.list({"source": "decky_stable"})
        with mock.patch.object(fy_pictures.os, "replace", side_effect=OSError(28, "No space left on device")):
            self.assertEqual([await self.decky() for _ in range(5)], [{"none": "later"}] * 5)
            self.assertEqual((len(self.server.asked), self.files()), (1, []))
        self.host.clock += 61
        self.assertIn("url", await self.decky())

    async def test_a_picture_never_takes_the_link_of_a_plugin(self):
        self.server.files[SHOTS + "Alpha%20One-1a.png"] = png(320, 200, extra=bytes(200_000))
        await self.catalog.list({"source": "decky_stable"})
        sound, media = self.host.HOME / "sound.wav", fy_media.get()
        links = []
        for owner in range(16):
            sound = self.host.HOME / ("sound%d.wav" % owner)
            sound.write_bytes(b"made up")
            links.append((await media.url_for("p%d" % owner, str(sound), data_max=1))["token"])
        self.assertEqual(await self.decky(), {"none": "later"})
        self.assertEqual(sorted(media._tokens), sorted(links))

    async def test_a_saved_file_that_was_exchanged_is_fetched_again(self):
        await self.catalog.list({"source": "decky_stable"})
        first = await self.decky()
        saved, outside = self.files()[0], self.host.HOME / "private.txt"
        outside.write_text("made up")

        def folder():
            saved.mkdir()
            (saved / "x").write_text("x")

        ways = (
            lambda: saved.write_bytes(jpeg(5000, 5000)),
            lambda: saved.symlink_to(outside),
            lambda: saved.symlink_to(self.host.HOME / "nowhere"),
            folder,
        )
        for count, exchange in enumerate(ways, 2):
            with self.subTest(way=count):
                saved.unlink()
                exchange()
                self.assertEqual(await self.decky(), first)
                self.assertEqual(len(self.server.asked), count)
        self.assertEqual(outside.read_text(), "made up")

    async def test_a_picture_is_saved_once_when_a_folder_on_the_way_is_a_link(self):
        for linked in (".local", ".local/state", ".local/state/framey"):
            with self.subTest(linked=linked):
                home = self.host.HOME.parent / linked.replace("/", "-")
                (home / linked).parent.mkdir(parents=True)
                (home / "elsewhere").mkdir()
                (home / linked).symlink_to(home / "elsewhere")
                self.server.asked.clear()
                await self.catalog.list({"source": "decky_stable"})
                with mock.patch.object(self.host, "HOME", home):
                    self.pictures = fy_pictures.Pictures(self.host, self.server)
                self.assertIn("url", await self.decky())
                self.assertIn("url", await self.decky())
                self.assertEqual(len(self.server.asked), 1)

    async def test_only_its_own_files_are_ever_cleared_out(self):
        await self.catalog.list({"source": "decky_stable"})
        folder, other = self.folder(), self.host.HOME / "holiday"
        (other / "beach").mkdir(parents=True)
        (other / "beach/sand.png").write_bytes(png())
        (other / "sea.png").write_bytes(png())
        (other / "dead.png").symlink_to(self.host.HOME / "nowhere")
        folder.parent.mkdir(parents=True)
        folder.symlink_to(other)
        before = sorted(other.rglob("*"))
        self.pictures = fy_pictures.Pictures(self.host, self.server)
        with mock.patch.object(fy_pictures, "FOLDER_FILES", 1):
            self.assertIn("url", await self.decky())
            self.pictures.trim("")
        self.assertEqual([path for path in before if path not in other.rglob("*")], [])

    async def test_a_disk_that_cannot_be_written_costs_only_the_picture(self):
        self.folder().parent.mkdir(parents=True)
        self.folder().write_text("in the way")
        await self.catalog.list({"source": "decky_stable"})
        self.assertEqual(await self.decky(), {"none": "later"})

    async def test_an_older_decky_support_without_pictures_is_no_fault(self):
        async def older(host, operation, arg, lease, **more):
            raise ValueError("Unknown compatibility catalog operation")

        with mock.patch.object(provider, "catalog_dispatch", older):
            self.assertEqual(await self.decky(), {"none": "none"})

    async def test_strange_questions_get_no_picture(self):
        await self.catalog.list({"source": "stable"})
        for arg in (None, {}, {"source": "stable"}, {"source": [], "id": "x"}, {"source": "other", "id": "x"},
                    {"source": "testing", "id": "native-module"}, {"source": "stable", "id": {}}):
            with self.subTest(arg=arg):
                self.assertEqual(await self.pictures.picture(arg), {"none": "none"})
        self.assertEqual(self.server.asked, [])


class Outside(StoreCase):
    async def test_the_server_learns_only_which_file_and_that_it_is_framey(self):
        self.pictures = fy_pictures.Pictures(self.host)
        await self.catalog.list({"source": "decky_stable"})
        fetch = mock.AsyncMock(return_value=png())
        with mock.patch.object(fy_net, "fetch_bytes", fetch):
            await self.decky()
        (_, url), more = fetch.await_args
        self.assertEqual(url, SHOTS + "Alpha%20One-1a.png")
        self.assertEqual(list(more["headers"]), ["User-Agent"])
        self.assertRegex(more["headers"]["User-Agent"], r"^Framey/1\.0\.2 \(\+https://github\.com/")
        self.assertIs(more["stay"], True)


if __name__ == "__main__":
    unittest.main()
