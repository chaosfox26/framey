"""Large Decky packages go through the disk in pieces: downloaded, checked and imported without filling the memory."""

import asyncio
import contextlib
import errno
import hashlib
import http.server
import json
import os
import random
import signal
import subprocess
import sys
import tempfile
import threading
import tracemalloc
import unittest
import urllib.error
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fy_fetch
import fy_net
import test_fy_decky_import_flow as flow
from decky_runtime import catalog as decky
from decky_runtime import importer, package

BLOCK = random.Random(7).randbytes(1_000_000)
MB = 1_000_000
# Framey looks for pictures in "assets", so a large file there must not be read as one.
PLACES = ("assets/film.webm", "assets/poster.png")


def write(path, large=(), many=0, version="1.0.0"):
    """A made-up package on the disk. large: megabytes of each large file, which cannot be packed smaller."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as archive:
        archive.writestr("p/plugin.json", json.dumps({"name": "Original fixture", "flags": []}))
        archive.writestr("p/package.json", json.dumps({"version": version, "type": "module"}))
        archive.writestr("p/dist/index.js", "export default () => ({content: null});")
        for number, size in enumerate(large):
            with archive.open("p/" + PLACES[number], "w") as file:
                for _ in range(size):
                    file.write(BLOCK)
        for number in range(many):
            archive.writestr("p/many/%d.txt" % number, "x")
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


class Large(flow.DeckyImportFlow):
    """The whole way from the Store's page, with the download written to the disk by Framey's own code."""

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.catalog.archive_fetcher = None
        self.file = self.root / "served.zip"
        self.served = []
        self.host.PINS, self.host.FETCH_S = {}, 45

        def fetch(host, url, headers=None, hosts=None, limit=0, progress=None, to=None):
            self.served.append((url, limit, headers, host.FETCH_S))
            done, total = 0, self.file.stat().st_size
            if total > limit:
                raise ValueError("download too large")
            with self.file.open("rb") as file:
                while piece := file.read(65536):
                    done += len(piece)
                    to.write(piece)
                    progress(done, total)
            return to

        patched = mock.patch.object(fy_fetch, "fetch", fetch)
        patched.start()
        self.addCleanup(patched.stop)

    async def offer(self, **shape):
        self.hashes["1.0.0"] = write(self.file, **shape)
        self.feed[0]["versions"][1]["hash"] = self.hashes["1.0.0"]
        return await self.selection()

    def left(self):
        return [path.name for path in self.host.PLUGINS.iterdir()]

    async def test_a_large_package_is_imported_with_little_memory(self):
        chosen = await self.offer(large=(20, 12))
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        result = await self.invoke(chosen)
        most = tracemalloc.get_traced_memory()[1]
        self.assertEqual(result.get("ok"), "decky-31", result)
        self.assertLess(most, 8 * MB)
        self.assertEqual(self.left(), ["decky-31"])
        kept = self.destination() / "vendor/decky" / PLACES[1]
        self.assertEqual((kept.stat().st_size, kept.stat().st_nlink), (12 * MB, 1))
        ((url, limit, headers, seconds),) = self.served
        self.assertEqual((url, limit), (decky.CDN + self.hashes["1.0.0"] + ".zip", 100 * MB))
        self.assertIn("Framey", headers["User-Agent"])
        self.assertGreater(seconds, 300, "100 MB take a while on a slow connection")

    async def test_the_check_alone_leaves_nothing_and_counts_the_size(self):
        chosen = await self.offer(large=(9,))
        chosen = {k: v for k, v in chosen.items() if k != "profile"} | {"large": True}
        found = (await self.catalog.assess(chosen))["assessment"]
        self.assertGreater(found["unpacked_bytes"], 9 * MB)
        self.assertEqual(self.left(), [])

    async def test_without_room_it_stops_before_most_of_the_download_and_keeps_nothing(self):
        chosen = await self.offer(large=(9,))
        # It asks twice: when the server has said the size, and when the files have been counted.
        for free, words in (([5 * MB], "download"), ([10**9, 5 * MB], "unpack")):
            answers = [SimpleNamespace(free=each) for each in free]
            with (
                self.subTest(words),
                mock.patch.object(package.shutil, "disk_usage", side_effect=answers),
            ):
                result = await self.invoke(chosen)
                self.assertEqual(result["code"], "storage_full")
                self.assertIn(
                    "To %s this plugin, the headset needs 209 MB free, and 5 MB is free" % words,
                    result["error"],
                )
                self.assertEqual(self.left(), [])

    async def test_a_disk_that_fills_up_on_the_way_is_named(self):
        chosen = await self.offer(large=(9,))
        full = OSError(errno.ENOSPC, "No space left on device")
        with (
            mock.patch.object(importer, "import_plugin", side_effect=full),
            mock.patch("decky_runtime.install.import_plugin", side_effect=full),
        ):
            result = await self.invoke(chosen)
        self.assertEqual(result["code"], "storage_full")
        self.assertEqual(self.left(), [])

    async def test_a_damaged_download_leaves_nothing(self):
        chosen = await self.offer(large=(9,))
        with self.file.open("r+b") as file:
            file.seek(4 * MB)
            file.write(b"damaged")
        result = await self.invoke(chosen)
        self.assertEqual(result["code"], "digest_mismatch")
        self.assertEqual(self.left(), [])

    async def test_cancelling_a_download_stops_it_and_leaves_nothing(self):
        chosen = await self.offer(large=(9,))
        jobs = []

        def progress(job, done, total=None):
            jobs.append(done)
            raise decky.CatalogError("cancelled", "stopped")

        with mock.patch("fy_catalog_job.InstallJob.measure", progress):
            result = await self.invoke(chosen)
        self.assertEqual((result["code"], len(jobs)), ("cancelled", 1))
        self.assertEqual(self.left(), [])

    @contextlib.contextmanager
    def file_made_while_its_folder_goes(self, stop):
        """Stop is pressed as the download makes its file. The file appears after the work folder was
        looked through and before it is removed. Each side waits for the other, so nothing is left to luck."""
        loop, waiting, looked, made = asyncio.get_running_loop(), *(threading.Event() for _ in range(3))
        rmdir = os.rmdir

        def late(make):
            def create(*args):
                if threading.current_thread() is threading.main_thread():
                    loop.call_soon(stop)  # Here the folder cannot go at the same time.
                    return make(*args)
                waiting.set()
                loop.call_soon_threadsafe(stop)
                self.assertTrue(looked.wait(10))
                try:
                    return make(*args)
                finally:
                    made.set()

            return create

        def removed(path, *args, **more):
            if ".stage-work." in str(path) and waiting.is_set():
                looked.set()
                made.wait(10)
            return rmdir(path, *args, **more)

        with (
            mock.patch.object(package.Saved, "__init__", late(package.Saved.__init__)),
            mock.patch.object(Path, "write_bytes", late(Path.write_bytes)),
            mock.patch.object(os, "rmdir", removed),
        ):
            yield

    async def test_stop_is_never_called_a_failure_while_the_download_makes_its_file(self):
        chosen = await self.offer()
        check = {k: v for k, v in chosen.items() if k != "profile"}

        async def given(url, limit):
            return self.file.read_bytes()

        for fetcher in (None, given):
            self.catalog.archive_fetcher = fetcher
            for run, arg, stop in (
                (self.invoke, chosen, lambda: self.catalog.jobs.job.cancel()),
                (
                    self.catalog.assess,
                    check,
                    lambda: self.catalog.checks.cancel(self.catalog.checks.last["job"]),
                ),
            ):
                with self.subTest(run.__name__, fetcher=fetcher), self.file_made_while_its_folder_goes(stop):
                    result = await run(arg)
                    self.assertEqual(result.get("code"), "cancelled", result)
                    self.assertEqual(self.left(), [])

    async def test_a_download_that_breaks_off_half_way_leaves_nothing(self):
        chosen = await self.offer(large=(9,))
        whole = fy_fetch.fetch

        def broken(host, url, headers=None, hosts=None, limit=0, progress=None, to=None):
            whole(host, url, headers, hosts, limit, progress, to)
            self.half = self.left()
            raise ValueError("download incomplete: the connection closed early")

        with mock.patch.object(fy_fetch, "fetch", broken):
            result = await self.invoke(chosen)
        self.assertEqual(result["code"], "network")
        self.assertIn("connection dropped", result["error"])
        self.assertEqual(len(self.half), 1, "it had begun to write")
        self.assertEqual(self.left(), [])

    async def test_a_server_that_answers_without_the_package_is_not_called_a_dropped_connection(self):
        chosen = await self.offer(large=(9,))
        for status in (404, 500):

            def gone(host, url, *_):
                raise urllib.error.HTTPError(url, status, "made up", {}, None)

            with self.subTest(status), mock.patch.object(fy_fetch, "fetch", gone):
                result = await self.invoke(chosen)
                self.assertEqual(result["code"], "import_failed")
                self.assertNotIn("connection", result["error"])
                self.assertEqual(self.left(), [])

    async def test_a_check_says_the_size_before_a_large_download(self):
        chosen = await self.offer(large=(9,))
        chosen = {k: v for k, v in chosen.items() if k != "profile"}
        with mock.patch.object(
            package.shutil, "disk_usage", return_value=SimpleNamespace(free=9 * 10**9)
        ):
            asked = await self.catalog.assess(chosen)
        self.assertEqual(asked["code"], "large_download")
        self.assertIn("The download is 9 MB, and this headset has 9.0 GB free.", asked["error"])
        self.assertEqual(self.left(), [])
        for unclear in (1, "yes", None):
            again = await self.catalog.assess({**chosen, "large": unclear})
            self.assertEqual(again["code"], "large_download")
        self.assertIn("assessment", await self.catalog.assess({**chosen, "large": True}))

    async def test_a_check_asks_too_when_the_store_does_not_say_the_size(self):
        step = package.ask_first(self.host.PLUGINS)
        step(5 * MB)
        with self.assertRaises(decky.CatalogError) as asked:
            step(5 * MB + 1)
        self.assertIn(
            "does not say how large the download is. It can be up to 100 MB", str(asked.exception)
        )

    async def test_a_compatibility_check_can_be_stopped(self):
        chosen = await self.offer(large=(9,))
        chosen = {k: v for k, v in chosen.items() if k != "profile"} | {"large": True}
        stop = self.catalog.checks.cancel
        begun, ended = threading.Event(), threading.Event()

        def slow(host, url, headers=None, hosts=None, limit=0, progress=None, to=None):
            fy_fetch._WAITED_FOR.get().add(
                ended.set
            )  # As a real download: a stop cuts its connection.
            begun.set()
            if not ended.wait(10):
                raise AssertionError("nobody stopped it")
            raise TimeoutError("cut")

        with mock.patch.object(fy_fetch, "fetch", slow):
            check = asyncio.ensure_future(self.catalog.assess(chosen))
            await asyncio.to_thread(begun.wait, 10)
            stop(self.catalog.checks.last["job"])
            result = await check
        self.assertEqual(result["code"], "cancelled")
        self.assertTrue(await asyncio.to_thread(ended.wait, 5))
        self.assertEqual(self.left(), [])
        again = await self.catalog.assess(chosen)
        self.assertIn("assessment", again)

    async def test_a_framey_that_was_killed_leaves_nothing_after_its_next_start(self):
        await self.offer(large=(20,))
        killed = """
import os, signal, sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
from decky_runtime import importer, package
from fy_catalog import work_folder
write, seen = package.Saved.write, 0
def cut(self, piece):
    global seen
    write(self, piece)
    seen += len(piece)
    if seen > 12_000_000:
        os.kill(os.getpid(), signal.SIGKILL)
package.Saved.write = cut
with work_folder(SimpleNamespace(PLUGINS=Path(sys.argv[2]))) as folder:
    importer.import_plugin(Path(sys.argv[3]), sys.argv[4], Path(folder) / "package", "decky-31")
"""
        root = str(Path(__file__).resolve().parents[1])
        command = [sys.executable, "-B", "-c", killed, root, str(self.host.PLUGINS), str(self.file)]
        ended = await asyncio.to_thread(subprocess.run, [*command, self.hashes["1.0.0"]])
        self.assertEqual(ended.returncode, -signal.SIGKILL)
        cut = [path.stat().st_size for path in self.host.PLUGINS.rglob("*") if path.is_file()]
        self.assertGreater(sum(cut), 10 * MB, "it was in the middle of unpacking")
        with mock.patch.multiple(flow.FRAMEY, ROOT=self.host.ROOT, PLUGINS=self.host.PLUGINS):
            flow.FRAMEY.recover()
        self.assertEqual(self.left(), [])

    async def test_the_page_can_ask_for_the_size_before_the_question(self):
        chosen = await self.offer(large=(1,))
        asked = []

        async def head(pid, url, **options):
            asked.append((url, options["method"]))
            return {"status": 200, "headers": {"content-length": "75100000"}}

        arg = {"source": "decky_stable", "id": "decky-31"}
        with (
            mock.patch.object(decky.fy_net, "fetch_plugin", head),
            mock.patch.object(
                package.shutil, "disk_usage", return_value=SimpleNamespace(free=9 * 10**9)
            ),
        ):
            self.assertNotIn("download", await self.catalog.details(arg))
            self.assertEqual(asked, [], "opening the details asks nobody")
            reply = await self.catalog.details({**arg, "measure": chosen["version_identity"]})
        self.assertEqual(reply["download"], {"bytes": 75_100_000, "free": 9 * 10**9})
        self.assertEqual(asked, [(decky.CDN + self.hashes["1.0.0"] + ".zip", "HEAD")])

        async def offline(*_, **__):
            raise decky.fy_net.NetError("network", "The connection failed")

        with mock.patch.object(decky.fy_net, "fetch_plugin", offline):
            reply = await self.catalog.details({**arg, "measure": chosen["version_identity"]})
        self.assertIsNone(reply["download"]["bytes"])
        self.assertEqual(reply["entry"]["id"], "decky-31")


# The tests of the ordinary import run in their own file.
for name in [name for name in dir(flow.DeckyImportFlow) if name.startswith("test_")]:
    setattr(Large, name, None)


class Limits(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.file = self.folder / "package.zip"

    def refused(self, **shape):
        sha = write(self.file, **shape)
        with self.assertRaises(importer.ImportError):
            importer.import_plugin(self.file, sha, self.folder / "plugin", "decky-1")
        self.assertEqual([path.name for path in self.folder.iterdir()], ["package.zip"])

    def test_each_limit_refuses(self):
        self.assertEqual(
            (package.ARCHIVE_MAX, package.UNPACKED_MAX, package.FILES_MAX),
            (100 * MB, 150 * MB, 2000),
        )
        self.refused(many=2000)
        for name in ("ARCHIVE_MAX", "UNPACKED_MAX"):
            with self.subTest(name), mock.patch.object(package, name, 2 * MB):
                self.refused(large=(1, 1))

    def test_a_page_too_large_for_framey_is_refused_without_reading_it(self):
        with zipfile.ZipFile(self.file, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("p/plugin.json", '{"name": "Made up"}')
            archive.writestr("p/package.json", '{"version": "1.0.0"}')
            archive.writestr("p/dist/index.js", b" " * 30 * MB)
        sha = hashlib.sha256(self.file.read_bytes()).hexdigest()
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        with self.assertRaisesRegex(importer.ImportError, "page is over 5 MB"):
            importer.import_plugin(self.file, sha, self.folder / "plugin", "decky-1")
        self.assertLess(tracemalloc.get_traced_memory()[1], 8 * MB)

    def test_a_file_exchanged_after_the_check_is_not_what_gets_installed(self):
        sha = write(self.file, many=1)
        other = self.folder / "other.zip"
        write(other, many=5, version="6.6.6")
        checked = importer.inspect_archive

        def exchange(*args):
            found = checked(*args)
            other.replace(self.file)
            return found

        with mock.patch.object(importer, "inspect_archive", exchange):
            report = importer.import_plugin(self.file, sha, self.folder / "plugin", "decky-1")
        self.assertEqual(report["version"], "1.0.0")
        many = self.folder / "plugin/vendor/decky/many"
        self.assertEqual([path.name for path in many.iterdir()], ["0.txt"])

    def test_a_package_in_memory_and_one_on_the_disk_come_out_the_same(self):
        sha = write(self.file, large=(1,), many=3)
        for name, source in (("disk", self.file), ("memory", self.file.read_bytes())):
            importer.import_plugin(source, sha, self.folder / name, "decky-1")
        tree = lambda top: {
            p.relative_to(top).as_posix(): p.read_bytes() for p in top.rglob("*") if p.is_file()
        }
        self.assertEqual(tree(self.folder / "disk"), tree(self.folder / "memory"))


class Answers(http.server.BaseHTTPRequestHandler):
    """A made-up store server: the path says how it behaves."""

    def do_GET(self):
        kind = self.path.strip("/")
        self.send_response({"busy": 429, "gone": 404}.get(kind, 200))
        if kind == "busy":
            self.send_header("Retry-After", "120")
        size = 101 * MB if kind == "huge" else 3 * MB
        if kind != "unsaid":
            self.send_header("Content-Length", str(size))
        self.end_headers()
        with contextlib.suppress(OSError):
            for _ in range(1 if kind in ("broken", "busy", "gone") else size // MB):
                self.wfile.write(BLOCK)

    def log_message(self, *_):
        pass


class Download(unittest.IsolatedAsyncioTestCase):
    """Through Framey's own download code, from a server on this computer."""

    def setUp(self):
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answers)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.address = "http://127.0.0.1:%d/" % server.server_port
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "package.zip"
        self.host = SimpleNamespace(use=lambda name: None, PINS={}, GITHUB=())

    async def bring(self, kind, progress=None):
        self.file.unlink(missing_ok=True)
        await package.download(self.host, self.address + kind, self.file, {}, progress)

    async def test_a_whole_download_arrives_with_or_without_a_named_size(self):
        for kind, total in (("fine", 3 * MB), ("unsaid", None)):
            steps = []
            await self.bring(kind, lambda done, size, steps=steps: steps.append((done, size)))
            self.assertEqual(self.file.read_bytes(), BLOCK * 3)
            self.assertEqual(steps[-1], (3 * MB, total))

    async def test_without_a_named_size_there_must_be_room_for_the_largest(self):
        for free, fits in ((299 * MB, False), (301 * MB, True)):
            left = SimpleNamespace(free=free)
            with (
                self.subTest(free),
                mock.patch.object(package.shutil, "disk_usage", return_value=left),
            ):
                if fits:
                    await self.bring("unsaid")
                    continue
                with self.assertRaisesRegex(decky.CatalogError, "needs 300 MB free") as refused:
                    await self.bring("unsaid")
                self.assertEqual(refused.exception.code, "storage_full")
                self.assertLess(self.file.stat().st_size, MB)

    async def test_what_goes_wrong_is_named(self):
        for kind, code, wait in (
            ("busy", "rate_limited", 120),
            ("gone", "network", 0),
            ("broken", "network", None),
        ):
            with self.subTest(kind), self.assertRaises(fy_net.NetError) as refused:
                await self.bring(kind)
            self.assertEqual((refused.exception.code, refused.exception.retry_after), (code, wait))

    async def test_one_over_the_limit_stops_at_once(self):
        with self.assertRaises(fy_net.NetError) as refused:
            await self.bring("huge")
        self.assertEqual(refused.exception.code, "too_large")
        self.assertLess(self.file.stat().st_size, MB)

    async def test_nobody_there(self):
        self.address = "http://127.0.0.1:1/"
        with self.assertRaises(fy_net.NetError) as refused:
            await self.bring("fine")
        self.assertEqual(refused.exception.code, "network")


if __name__ == "__main__":
    unittest.main()
