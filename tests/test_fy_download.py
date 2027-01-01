"""Large files for plugins, over real connections to a made-up server on this computer: fy_download and fy_turns."""

import asyncio
import errno
import importlib
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(HERE.parent), str(HERE / "fixtures")]

import fy_download
import fy_net
import fy_turns
import shaky_server as net
from shaky_server import KB, MB

MANY = 1 << 40


def made_up_host(folder):
    """What the two parts for downloads ask of Framey."""
    host = types.SimpleNamespace(
        off=set(), window=None, asked=[], logged=[], HOME=folder, PLUGINS=folder / "plugins"
    )
    host.use = importlib.import_module  # As framey.py does it.
    host.settings = lambda: {"prefs": {}}
    host.CONF = folder / "settings.json"
    host.dirs = lambda pid: types.SimpleNamespace(
        data=folder / pid, runtime=folder / "memory" / pid
    )
    host.plugin_dir = lambda pid: host.PLUGINS / pid
    host.enabled = lambda pid: pid not in host.off
    host.ui_sender = lambda: host.window
    host.log = lambda *words: host.logged.append(words)
    host.parts = []

    async def send_family(name):
        host.parts.append(name)

    async def call_core(_window, function, arguments, part=None):
        host.told.append((function, arguments[0]))
        if "question(" in function:
            host.asked.append(arguments[0])

    host.send_family, host.call_core, host.told = send_family, call_core, []
    host.VERSION, host.decky = "1.1.0", set()
    host.manifest = lambda where: {
        "name": "Film Night",
        **({"decky_compat": {}} if where.name in host.decky else {}),
    }
    host.decky_managed = lambda meta: "decky_compat" in meta
    host.spawn = asyncio.ensure_future
    for pid in ("film", "music", "maps"):
        (host.PLUGINS / pid).mkdir(parents=True)
    return host


class Case(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.server = net.start(self)
        self.host = made_up_host(self.folder)
        self.room = MANY
        self.host.downloads = fy_download.Downloads(self.host, lambda _: self.room)
        self.change("WAITS", (0.01, 0.01, 0.01))
        self.change("PATIENCE", 0.5)
        self.change("LOOK", 0.05)

    def change(self, name, value, module=fy_download):
        change = mock.patch.object(module, name, value)
        change.start()
        self.addCleanup(change.stop)

    async def ask(self, pid="film", **what):
        return await fy_net.hostcall(self.host, pid, what)

    async def begin(self, path, to="film.webm", pid="film", host="good.test", **more):
        return await self.ask(pid, do="download", url="https://%s/%s" % (host, path), to=to, **more)

    async def follow(self, said, pid="film"):
        """All news until it is over. A failure raises, as it does for the plugin."""
        heard = [said]
        while said["state"] != "done":
            said = await self.ask(pid, do="watch", job=said["job"], turn=said["turn"])
            heard.append(said)
        return heard

    async def whole(self, *arguments, pid="film", **more):
        return (await self.follow(await self.begin(*arguments, pid=pid, **more), pid))[-1]

    async def refused(self, awaitable, code):
        with self.assertRaises(fy_net.NetError) as caught:
            await awaitable
        self.assertEqual(caught.exception.code, code)

    def lies(self, pid="film"):
        """Every file in the plugin's folder."""
        return sorted(os.listdir(self.folder / pid))

    def file(self, name="film.webm", pid="film"):
        return (self.folder / pid / name).read_bytes()


class Whole(Case):
    async def test_a_file_far_over_the_old_limit_arrives_whole(self):
        size = 25 * MB
        said = await self.whole("file/%d" % size, sha256=net.fingerprint(size).upper())
        self.assertEqual(
            (said["root"], said["path"], said["bytes"], said["total"]),
            ("data", "film.webm", size, size),
        )
        self.assertEqual(self.file(), net.content(size))
        self.assertEqual(self.lies(), ["film.webm"], "and nothing beside it")

    async def test_the_plugin_hears_how_far_it_is_and_not_more_than_four_times_a_second(self):
        began = asyncio.get_running_loop().time()
        heard = await self.follow(await self.begin("file/%d?slow=60" % MB))
        took = asyncio.get_running_loop().time() - began
        middle = [it for it in heard if it["state"] == "running" and 0 < it["bytes"] < MB]
        self.assertGreaterEqual(len(middle), 2)
        self.assertLessEqual(len(middle), took / fy_download.TELL + 1)
        self.assertEqual(sorted(it["bytes"] for it in middle), [it["bytes"] for it in middle])

    async def test_an_old_file_stays_until_the_new_one_is_whole(self):
        (self.folder / "film").mkdir()
        (self.folder / "film/film.webm").write_bytes(b"old")
        said = await self.begin("file/%d?slow=30" % MB)
        while not said["bytes"]:
            said = await self.ask(do="watch", job=said["job"], turn=said["turn"])
        self.assertEqual(self.file(), b"old")
        await self.follow(said)
        self.assertEqual(len(self.file()), MB)

    async def test_an_empty_file_and_one_without_a_length(self):
        self.assertEqual((await self.whole("file/0"))["bytes"], 0)
        self.assertEqual(self.file(), b"")

    async def test_a_post_can_bring_a_file_too(self):
        await self.whole("echo", method="POST", body="which one")
        self.assertTrue(self.file().startswith(b"POST 9 "))

    async def test_the_same_download_is_joined_and_another_one_to_that_name_refused(self):
        first = await self.begin("file/%d?slow=20" % MB)
        self.assertEqual((await self.begin("file/%d?slow=20" % MB))["job"], first["job"])
        await self.refused(self.begin("file/5"), "busy")
        await self.follow(first)
        self.assertEqual(len(self.server.asked), 1)


class Breaks(Case):
    async def test_after_a_break_it_goes_on_where_it_stopped(self):
        size = 3 * MB
        said = await self.whole("file/%d?break=%d" % (size, MB), sha256=net.fingerprint(size))
        self.assertEqual(said["bytes"], size)
        self.assertEqual(self.file(), net.content(size))
        ranges = [it[2].get("range") for it in self.server.asked]
        self.assertEqual(ranges[0], None)
        self.assertRegex(ranges[1], r"bytes=[1-9]\d*-")
        self.assertEqual(self.server.asked[1][2]["if-range"], '"one"')

    async def test_a_server_that_cannot_go_on_begins_again(self):
        for says in ("range=no", "new=yes", "tag=no"):
            with self.subTest(says):
                size = 2 * MB
                await self.whole("file/%d?break=%d&%s" % (size, MB, says))
                self.assertEqual(self.file(), net.content(size))

    async def test_a_server_that_lies_about_the_length_gives_no_file(self):
        await self.refused(self.whole("file/%d?says=%d&tag=no" % (100 * KB, 200 * KB)), "network")
        self.assertNotIn("film.webm", self.lies())

    async def test_a_server_that_falls_silent(self):
        self.change("SILENT", 0.2)
        await self.refused(self.whole("silent"), "timeout")
        self.assertNotIn("film.webm", self.lies())

    async def test_a_wrong_address_is_said_at_once(self):
        await self.refused(self.whole("status/404"), "http")
        await self.refused(self.whole("status/503"), "http")
        self.assertEqual(len(self.server.asked), 2)
        self.assertEqual([n for n in self.lies() if n != "film.webm"], [])

    async def test_framey_ends_in_the_middle_and_goes_on_after_its_start(self):
        """The old service is dropped as it is, without any goodbye, as when it is killed."""
        size, path = 4 * MB, "file/%d?slow=30" % (4 * MB)
        said = await self.begin(path)
        while said["bytes"] < MB:
            said = await self.ask(do="watch", job=said["job"], turn=said["turn"])
        old = self.host.downloads.jobs[said["job"]]
        old.transfer.abort()
        old.task.cancel()
        with mock.patch.object(fy_download, "forget_part"):
            await asyncio.wait({old.task})
        names = self.lies()
        self.assertEqual(len(names), 2, names)
        self.assertTrue(all(name.startswith(".fy-part-") for name in names))
        words = b"".join(
            (self.folder / "film" / n).read_bytes() for n in names if n.endswith(".json")
        )
        self.assertNotIn(b"good.test", words, "an address may hold a key")
        self.host.downloads = fy_download.Downloads(self.host, lambda _: self.room)
        await self.whole(path)
        self.assertRegex(self.server.asked[-1][2]["range"], r"bytes=[1-9]\d*-")
        self.assertEqual(self.file(), net.content(size))
        self.assertEqual(self.lies(), ["film.webm"])

    async def test_a_part_of_another_address_is_not_used(self):
        self.change("PATIENCE", 0)
        await self.refused(self.whole("file/%d?break=%d" % (2 * MB, MB)), "network")
        self.assertEqual(len(self.lies()), 2, "kept for later")
        await self.whole("file/%d" % (3 * MB))
        self.assertNotIn("range", self.server.asked[-1][2])
        self.assertEqual(self.file(), net.content(3 * MB))

    async def test_a_part_that_is_whole_already(self):
        self.change("PATIENCE", 0)
        path = "file/%d?break=%d" % (MB, MB)
        with mock.patch.object(
            fy_download.Saving, "_whole", side_effect=fy_net.NetError("network", "made up")
        ):
            await self.refused(self.whole(path), "network")
        await self.whole(path)
        self.assertEqual(self.file(), net.content(MB))

    async def test_parts_of_last_month_are_cleared_and_others_stay(self):
        folder = self.folder / "film"
        folder.mkdir()
        for name in (".fy-part-old", ".fy-part-old.json", ".fy-part-new", "mine"):
            (folder / name).write_bytes(b"x")
            if name != ".fy-part-new":
                os.utime(folder / name, (1, 1))
        await self.whole("file/10")
        self.assertEqual(self.lies(), [".fy-part-new", "film.webm", "mine"])


class Refused(Case):
    async def test_a_wrong_fingerprint_gives_no_file(self):
        await self.refused(self.whole("file/1000", sha256="0" * 64), "fingerprint")
        self.assertEqual(self.lies(), [])
        await self.refused(self.begin("file/1000", sha256="abc"), "bad_request")

    async def test_too_little_room_is_noticed_before_the_first_byte(self):
        self.room = fy_download.RESERVE + 10 * MB
        await self.refused(self.whole("file/%d" % (11 * MB)), "no_space")
        self.assertEqual(self.lies(), [])

    async def test_room_that_goes_meanwhile_and_a_disk_that_refuses(self):
        self.change("FLUSH", 256 * KB)
        rooms = iter([MANY, MANY])
        self.host.downloads.free = lambda _: next(rooms, 0)
        await self.refused(self.whole("file/%d" % (4 * MB)), "no_space")
        self.assertEqual(self.lies(), [])
        self.host.downloads.free = lambda _: MANY
        with mock.patch.object(os, "fdatasync", side_effect=OSError(errno.ENOSPC, "full")):
            await self.refused(self.whole("file/%d" % MB), "no_space")
        self.assertEqual(self.lies(), [])

    async def test_two_downloads_do_not_share_the_same_room(self):
        self.room = fy_download.RESERVE + 5 * MB
        first = await self.begin("file/%d?slow=30" % (4 * MB), "one")
        while not first["total"]:
            first = await self.ask(do="watch", job=first["job"], turn=first["turn"])
        await self.refused(self.whole("file/%d" % (4 * MB), "two"), "no_space")
        await self.ask(do="end", job=first["job"])

    async def test_endless_data_ends_at_the_limit_and_leaves_nothing(self):
        self.change("ASK", 4 * MB)
        self.change("FLUSH", MB)
        await self.refused(self.whole("endless"), "no_window")
        self.host.window = types.SimpleNamespace(core="1")

        async def yes(_window, _function, arguments, part=None):
            self.assertIsNone(arguments[0]["bytes"], "the server does not say how much it is")
            await fy_download.answer(self.host, {"ticket": arguments[0]["ticket"], "yes": True})

        self.host.call_core = yes
        full = fy_download.RESERVE + 12 * MB
        self.host.downloads.free = lambda folder: (
            full - sum(it.stat().st_size for it in folder.iterdir())
        )
        await self.refused(self.whole("endless"), "no_space")
        self.assertEqual(self.lies(), [])

    async def test_addresses_at_home_stay_closed(self):
        await self.refused(self.whole("file/5", host="home.test"), "blocked_address")
        await self.refused(self.whole("file/5", host="192.168.1.20"), "blocked_address")
        await self.refused(self.whole("to/302/https:~~home.test~file~5"), "blocked_address")
        await self.refused(self.whole("to/302/http:~~good.test~file~5"), "redirect_blocked")
        await self.refused(self.ask(do="download", url="http://good.test/file/5", to="a"), "scheme")
        self.assertEqual([it[1][:4] for it in self.server.asked], ["/to/", "/to/"])
        await self.whole(
            "to/302/https:~~other.test~file~5",
            headers={"Authorization": "made up", "Range": "bytes=2-"},
        )
        self.assertNotIn("authorization", self.server.asked[-1][2])
        self.assertNotIn("range", self.server.asked[-1][2])

    async def test_names_that_lead_elsewhere(self):
        for name in (
            "",
            ".",
            "..",
            "a/b",
            "../a",
            ".fy-part-1",
            "a\0",
            "a\nb",
            "x" * 200,
            None,
            5,
            {"root": "data"},
        ):
            await self.refused(self.begin("file/5", name), "bad_dest")
        (self.folder / "film/sub").mkdir(parents=True)
        await self.refused(self.begin("file/5", "sub"), "bad_dest")
        outside = self.folder / "outside"
        outside.write_bytes(b"mine")
        (self.folder / "film/link").symlink_to(outside)
        await self.whole("file/5", "link")
        self.assertEqual(outside.read_bytes(), b"mine")

    async def test_another_plugin_cannot_touch_it(self):
        said = await self.begin("file/%d?slow=20" % MB)
        for do in ("watch", "end"):
            await self.refused(self.ask("music", do=do, job=said["job"]), "gone")
        await self.refused(self.ask(do="unknown", job=said["job"]), "bad_request")
        await self.follow(said)


class Stopping(Case):
    async def some(self):
        said = await self.begin("file/%d?slow=20" % (4 * MB))
        while not said["bytes"]:
            said = await self.ask(do="watch", job=said["job"], turn=said["turn"])
        return said

    async def test_stopped_nothing_is_left(self):
        said = await self.some()
        watch = asyncio.ensure_future(self.follow(said))
        await asyncio.sleep(0)
        self.assertEqual(await self.ask(do="end", job=said["job"]), {"ok": True})
        await self.refused(watch, "cancelled")
        self.assertEqual(self.lies(), [])

    async def test_paused_it_goes_on_later(self):
        said = await self.some()
        await self.ask(do="end", job=said["job"], keep=True)
        self.assertEqual(len(self.lies()), 2)
        await self.whole("file/%d?slow=20" % (4 * MB))
        self.assertIn("range", self.server.asked[-1][2])
        self.assertEqual(self.file(), net.content(4 * MB))

    async def test_it_ends_with_its_plugin(self):
        said = await self.some()
        self.host.off.add("film")
        await self.refused(self.follow(said), "cancelled")
        self.assertNotIn("film.webm", self.lies())
        self.host.off.clear()
        (self.host.PLUGINS / "film").rename(self.folder / "gone")
        said = await self.some()
        self.host.off.add("film")
        await self.refused(self.follow(said), "cancelled")
        self.assertEqual(self.lies(), [], "a plugin that was removed")

    async def test_whoever_stops_listening_does_not_stop_it(self):
        said = await self.some()
        watch = asyncio.ensure_future(self.follow(said))
        await asyncio.sleep(0.01)
        watch.cancel()
        await self.host.downloads.jobs[said["job"]].task
        self.assertEqual(self.file(), net.content(4 * MB))


class Question(Case):
    def setUp(self):
        super().setUp()
        self.change("ASK", MB)

    async def asked(self):
        said = await self.begin("file/%d" % (3 * MB))
        while not self.host.asked:
            await asyncio.sleep(0.01)
        return said, self.host.asked.pop()

    async def test_a_yes_brings_it_and_an_ordinary_file_asks_nothing(self):
        await self.whole("file/%d" % MB)
        self.assertEqual(self.host.asked, [])
        self.host.window = types.SimpleNamespace(core="1")
        said, question = await self.asked()
        self.assertEqual(
            {k: question[k] for k in ("plugin", "bytes", "free")},
            {"plugin": "Film Night", "bytes": 3 * MB, "free": MANY},
        )
        self.assertEqual(self.host.parts, ["download"])
        self.assertEqual(
            await fy_download.answer(self.host, {"ticket": "other", "yes": True}),
            {"error": "This question is out of date", "code": "gone"},
        )
        self.assertEqual(
            await fy_download.answer(self.host, {"ticket": question["ticket"], "yes": True}),
            {"ok": True},
        )
        await self.follow(said)
        self.assertEqual(len(self.file()), 3 * MB)

    async def test_a_no(self):
        self.host.window = types.SimpleNamespace(core="1")
        said, question = await self.asked()
        await fy_download.answer(self.host, {"ticket": question["ticket"], "yes": "true"})
        await self.refused(self.follow(said), "said_no")
        self.assertNotIn("film.webm", self.lies())

    async def test_without_a_window_or_when_it_closes(self):
        await self.refused(self.whole("file/%d" % (3 * MB)), "no_window")
        self.host.window = types.SimpleNamespace(core="1")
        said, _ = await self.asked()
        self.host.window = None
        await self.refused(self.follow(said), "no_window")

    async def test_a_window_that_is_drawn_anew_has_lost_the_question(self):
        self.host.window = types.SimpleNamespace(core="1")
        said, _ = await self.asked()
        self.host.window.core = "2"
        await self.refused(asyncio.wait_for(self.follow(said), 10), "no_window")

    async def test_the_window_gets_both_files_at_once_when_they_are_wanted(self):
        import fy_frontend

        sent = []

        async def call_core(_window, function, arguments, part=None):
            sent.append(function)

        host = types.SimpleNamespace(
            ROOT=ROOT, call_core=call_core, ui_sender=lambda: "window", log=print
        )
        await fy_frontend.send_family(host, "download")
        (function,) = sent
        self.assertIn("const createFrameyPieces", function)
        self.assertIn("core.downloads = ", function)

    def test_no_plugin_can_answer_it(self):
        import fy_access
        import fy_calls

        self.assertEqual(fy_calls.OWNER["download_answer"], "fy_download")
        self.assertNotIn("download_answer", fy_access.SCOPED)


class Together(Case):
    async def test_ten_downloads_by_three_plugins_all_arrive_and_nobody_waits_for_all_of_another(
        self,
    ):
        """All ten stand in line before the first may begin, so the order in which they come decides nothing."""
        turns, over, met = self.host.downloads.turns, [], fy_download.PLACES - 1
        held = "abcd"
        for pid in held:
            await turns.take(pid)

        async def one(pid, number):
            path = "file/%d?beside=%d&n=%s" % (MB, met, pid)
            await self.whole(path, "f%d" % number, pid=pid)
            over.append(pid)

        wanted = (
            [("film", n) for n in range(4)]
            + [("music", n) for n in range(3)]
            + [("maps", n) for n in range(3)]
        )
        ten = asyncio.gather(*(one(*it) for it in wanted))
        while len(turns._waiting) < 10:
            await asyncio.sleep(0.01)
        for pid in held:
            turns.give_back(pid)
        await ten
        self.assertEqual(len(over), 10)
        asked = [path.split("n=")[1] for _, path, *_ in self.server.asked]
        self.assertEqual(set(asked[:3]), {"film", "music", "maps"}, "each has one of the first")
        # The last place stays free for a plugin that has none yet.
        self.assertEqual(self.server.most, met, asked)
        self.assertEqual([len(self.lies(pid)) for pid in ("film", "music", "maps")], [4, 3, 3])

    async def test_a_line_has_an_end(self):
        jobs = [
            await self.begin("file/%d?slow=50" % MB, "f%d" % n)
            for n in range(fy_download.MOST_EACH)
        ]
        await self.refused(self.begin("file/5", "more"), "busy")
        for said in jobs:
            await self.ask(do="end", job=said["job"])
        self.assertEqual(self.lies(), [])

    async def test_turns(self):
        turns = fy_turns.Turns(4, 2)
        got = []

        async def take(pid):
            await turns.take(pid)
            got.append(pid)

        tasks = [asyncio.ensure_future(take(pid)) for pid in ("a", "a", "a", "b", "b")]
        await asyncio.sleep(0.01)
        self.assertEqual(
            sorted(got), ["a", "a", "b"], "the last place waits for somebody without one"
        )
        await turns.take("c")
        tasks[2].cancel()
        turns.give_back("c")
        turns.give_back("a")
        await asyncio.sleep(0.01)
        self.assertEqual(sorted(got), ["a", "a", "b", "b"])
        for task in tasks:
            task.cancel()


if __name__ == "__main__":
    unittest.main()
