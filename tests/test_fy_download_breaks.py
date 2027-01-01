"""Large files for plugins when the line breaks: never a mixed file, and how long and how Framey goes on (fy_download)."""

import asyncio
import gzip
import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]

import fy_download
import fy_startup
import test_fy_download as files
from test_fy_download import MB

SIZE = 4 * MB


class Versions(files.Case):
    """The server has another version of the file when Framey comes back for the rest."""

    def only_version_2(self, size=SIZE):
        file = self.file()
        self.assertEqual((file.count(b"1"), file.count(b"2")), (0, size))
        self.assertEqual(self.lies(), ["film.webm"])

    async def test_a_changed_file_is_never_joined_to_the_old_beginning(self):
        far = "to/302/https:~~other.test~versions~%d" % SIZE
        for path in (
            "versions/%d" % SIZE,
            "versions/%d?ifrange=no" % SIZE,
            "versions/%d?ifrange=no&tag=no" % SIZE,
            "versions/%d?ifrange=no&by=date" % SIZE,
            far,
            far + "?by=date",
        ):
            with self.subTest(path):
                self.server.version = 1
                await self.whole(path)
                self.only_version_2()

    async def test_a_new_version_that_ends_where_the_old_one_broke_off(self):
        self.server.sizes[2] = SIZE // 2
        await self.whole("versions/%d?ifrange=no" % SIZE)
        self.only_version_2(SIZE // 2)

    async def test_framey_ends_while_a_new_version_begins(self):
        self.change("PATIENCE", 0)
        path = "versions/%d" % SIZE
        await self.refused(self.whole(path), "network")
        with mock.patch.object(fy_download.Saving, "_go_on", side_effect=RuntimeError("the end")):
            await self.refused(self.whole(path), "network")
        self.host.downloads = fy_download.Downloads(self.host, lambda _: self.room)
        self.change("PATIENCE", 0.5)
        await self.whole(path)
        self.only_version_2()

    async def test_the_same_version_still_goes_on(self):
        await self.whole("file/%d?break=%d" % (SIZE, MB))
        self.assertIn("range", self.server.asked[-1][2])
        self.assertEqual(self.file(), files.net.content(SIZE))


class Patience(files.Case):
    """A router that starts again takes minutes. Framey goes on trying, and keeps nobody waiting meanwhile."""

    async def away(self):
        """The line breaks and no new connection comes until self.back()."""
        said = await self.begin("file/%d?break=%d" % (3 * MB, 2 * MB))
        away = mock.patch.object(fy_download.fy_net, "_open", side_effect=OSError("no network"))
        while said["bytes"] < MB:
            said = await self.ask(do="watch", job=said["job"], turn=said["turn"])
        away.start()
        self.back = away.stop
        self.addCleanup(mock.patch.stopall)
        return said

    def test_ten_minutes_at_growing_pauses(self):
        with self.subTest("as it is, not as the tests change it"):
            mock.patch.stopall()
            waits = fy_download.WAITS
            self.assertEqual((waits[0], waits[-1], fy_download.PATIENCE), (1, 30, 600))
            self.assertEqual(sorted(waits), list(waits))

    async def test_it_waits_without_a_place_and_goes_on_when_the_line_is_back(self):
        self.change("PATIENCE", 20)
        said = await self.away()
        while said["state"] != "waiting":
            said = await self.ask(do="watch", job=said["job"], turn=said["turn"])
        self.assertGreaterEqual(said["bytes"], MB)
        for _ in range(50):  # Far more tries than there are pauses.
            await asyncio.sleep(0.01)
        self.assertFalse(self.host.downloads.jobs[said["job"]].over)
        self.change("WAITS", (5,))
        while self.host.downloads.turns._has:
            await asyncio.sleep(0.01)
        self.assertEqual(self.host.downloads.turns._has, {}, "no place is held")
        self.change("WAITS", (0.01,))
        self.host.downloads.jobs[said["job"]].news.waiting.clear()
        self.back()
        await asyncio.wait_for(self.follow(said), 10)
        self.assertEqual(self.file(), files.net.content(3 * MB))

    async def test_it_gives_up_in_the_end_and_keeps_what_arrived(self):
        said = await self.away()
        began = asyncio.get_running_loop().time()
        await self.refused(self.follow(said), "network")
        self.assertGreater(asyncio.get_running_loop().time() - began, 0.4)
        self.assertEqual(len(self.lies()), 2)

    async def test_the_plugin_is_turned_off_while_it_waits(self):
        self.change("PATIENCE", 20)
        said = await self.away()
        self.change("WAITS", (15,))
        self.host.off.add("film")
        await asyncio.wait_for(self.refused(self.follow(said), "cancelled"), 5)

    async def test_nothing_is_asked_for_a_plugin_that_was_turned_off_in_the_line(self):
        for n in range(3):
            await self.begin("file/%d?slow=20&n=%d" % (MB, n), "f%d" % n)
        while len(self.server.asked) < 2:
            await asyncio.sleep(0.01)
        self.host.off.add("film")
        jobs = list(self.host.downloads.jobs.values())
        await asyncio.wait({it.task for it in jobs}, timeout=5)
        self.assertEqual(len(self.server.asked), 2)
        self.assertEqual({it.state for it in jobs}, {"failed"})

    async def test_what_waits_still_counts_for_the_free_space(self):
        self.change("PATIENCE", 20)
        said = await self.away()
        self.change("WAITS", (15,))
        while said["state"] != "waiting":
            said = await self.ask(do="watch", job=said["job"], turn=said["turn"])
        self.assertGreater(self.host.downloads._promised(None), 0)
        await self.ask(do="end", job=said["job"])


class Yes(files.Case):
    """The person said yes to a really large file. That holds for this file, also after a break and a new start."""

    def setUp(self):
        super().setUp()
        self.change("ASK", MB)
        self.change("PATIENCE", 0)
        self.host.window = types.SimpleNamespace(core="1")
        ask = self.host.call_core

        async def yes(window, function, arguments, part=None):
            await ask(window, function, arguments, part)
            if "question(" in function:
                ticket = arguments[0]["ticket"]
                await fy_download.answer(self.host, {"ticket": ticket, "yes": True})

        self.host.call_core = yes

    async def test_one_file_one_question(self):
        path = "file/%d?break=%d&always=1" % (4 * MB, MB)
        for _ in range(3):
            await self.refused(self.whole(path), "network")
            self.host.downloads = fy_download.Downloads(self.host, lambda _: self.room)
        await self.whole(path)
        self.assertEqual(len(self.host.asked), 1)
        self.assertEqual(self.file(), files.net.content(4 * MB))
        await self.refused(self.whole(path + "&other=1"), "network")
        self.assertEqual(len(self.host.asked), 2, "another file is another question")

    async def test_a_file_that_grew_is_asked_about_again(self):
        self.server.sizes[2] = 6 * MB
        await self.whole("versions/%d" % (4 * MB))
        self.assertEqual([it["bytes"] for it in self.host.asked], [4 * MB, 6 * MB])


class Kept(files.Case):
    async def test_old_parts_of_all_plugins_are_cleared_after_the_start(self):
        for pid in ("film", "music"):
            (self.folder / pid).mkdir()
            for name in (".fy-part-old", ".fy-part-old.json", ".fy-part-new", "mine"):
                (self.folder / pid / name).write_bytes(b"x")
                if name != ".fy-part-new":
                    os.utime(self.folder / pid / name, (1, 1))
        await fy_startup.clear_downloads(self.host)
        self.assertEqual(self.lies("film"), [".fy-part-new", "mine"])
        self.assertEqual(self.lies("music"), [".fy-part-new", "mine"])

    async def test_files_by_download_do_not_close_the_older_way(self):
        self.change("QUOTA", 3 * MB, fy_download.fy_net)
        for n in range(3):
            await self.whole("file/%d" % MB, to="m%d" % n)
        got = await self.ask(url="https://good.test/echo", dest="data:note.txt")
        self.assertGreater(got["bytes"], 0)
        for n in range(2):
            await self.ask(url="https://good.test/file/%d" % MB, dest="data:old%d" % n)
        await self.refused(
            self.ask(url="https://good.test/file/%d" % MB, dest="data:more"), "quota"
        )

    async def test_a_compressed_file_is_not_saved_under_a_name_that_promises_another(self):
        packed = gzip.compress(b'{"games": []}', mtime=0)
        await self.refused(self.whole("packed/gzip", "a.json"), "compressed")
        self.assertEqual(self.lies(), [])
        await self.whole("packed/gzip", "a.json.gz")
        self.assertEqual(self.file("a.json.gz"), packed)
        mark = fy_download.hashlib.sha256(packed).hexdigest()
        await self.whole("packed/gzip", "b.json", sha256=mark)
        self.assertEqual(self.file("b.json"), packed, "the maker knows what comes")

    async def test_a_wrong_word_about_packing_means_nothing(self):
        for kind in ("utf-8", "none", "", "aws-chunked"):
            with self.subTest(kind):
                await self.whole("packed/" + kind, "a.json")
        await self.refused(self.whole("packed/aws-chunked,GZIP", "c.json"), "compressed")

    async def test_a_name_is_counted_in_bytes_and_before_anything_is_loaded(self):
        await self.refused(self.begin("file/5", "語" * 100), "bad_dest")
        await self.whole("file/5", "語" * 85)


if __name__ == "__main__":
    unittest.main()
