"""Install progress and cancel: a cancelled install leaves the plugin folder as it was."""

import asyncio
import http.client
import contextlib
import importlib.util
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fy_catalog
import fy_catalog_job
from test_fy_catalog_install import OLD, REPOSITORY, Host, entry

SPEC = importlib.util.spec_from_file_location("framey_catalog_job", ROOT / "framey.py")
FRAMEY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FRAMEY)


class JobHost(Host):
    """The real loader's file swap, with a made-up download and plugin start."""

    def __init__(self, root):
        super().__init__(root)
        self.events, self.on_chunk, self.on_reload = [], None, None

    def archive(self, owner, repo, commit, progress=None):
        half = len(self.payload) // 2
        for done in (half, len(self.payload)):
            if self.on_chunk:
                self.on_chunk(done)
            progress(done, len(self.payload))
        return super().archive(owner, repo, commit)

    def stage_swap(self, pid, fill, keep=False):
        FRAMEY.stage_swap(pid, fill, keep=keep)
        self.swaps.append(pid)

    async def reload(self, pid):
        self.reloads.append(pid)
        if self.on_reload:
            await self.on_reload()

    async def notify_page(self, plugin, name, payload):
        self.events.append((plugin, name, json.loads(json.dumps(payload))))


class JobCase(unittest.IsolatedAsyncioTestCase):
    """A Store with one made-up plugin, installed by the real file swap."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="fy-catalog-job-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.fresh()

    def fresh(self, name="one"):
        root = self.root / name
        root.mkdir()
        self.host = JobHost(root)
        patcher = mock.patch.multiple(
            FRAMEY, ROOT=self.host.ROOT, HOME=self.host.HOME, CONF=self.host.CONF,
            PLUGINS=self.host.PLUGINS, pending=self.host.pending,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.selected, self.gate = entry(), None

        async def fetcher(url, limit):
            if self.gate:
                await self.gate.wait()
            return json.dumps({"schema": 1, "name": "Examples", "plugins": [self.selected]}).encode()

        self.catalog = fy_catalog.Catalog(self.host, fetcher)

    def existing(self):
        dest = self.host.PLUGINS / "sample"
        dest.mkdir()
        (dest / "plugin.json").write_text(json.dumps({"id": "sample", "name": "Sample", "version": "1.0.0"}))
        (dest / "old.txt").write_text("previous working version")
        source = {"repository": REPOSITORY, "commit": OLD, "path": "examples/sample"}
        (dest / ".catalog.json").write_text(json.dumps({"v": 1, "id": "sample", "source": source}))

    def files(self):
        """Everything under the loader and beside it, so leftovers of any name show up."""
        top = self.host.ROOT.parent
        skip = self.host.HOME
        return {
            str(p.relative_to(top)): p.read_bytes() if p.is_file() else None
            for p in top.rglob("*")
            if skip != p and skip not in p.parents
        }

    async def begin(self):
        row = (await self.catalog.list())["rows"][0]
        request = {"id": row["id"], "identity": row["identity"], "confirm": True}
        return asyncio.ensure_future(self.catalog.install(request))

    async def current(self):
        return (await self.catalog.job())["job"]

    async def cancel(self):
        return await self.catalog.cancel({"job": (await self.current())["job"]})

    async def until(self, ready):
        async with asyncio.timeout(5):
            while not ready():
                await asyncio.sleep(0.005)


class InstallJobs(JobCase):
    async def test_progress_names_each_step_and_measures_the_download(self):
        result = await (await self.begin())
        self.assertEqual(result["ok"], "sample")
        await self.until(lambda: self.host.events and self.host.events[-1][2]["state"] == "ok")
        self.assertEqual({(p, n) for p, n, _ in self.host.events}, {("_core", "catalog_progress")})
        last = self.host.events[-1][2]
        self.assertEqual((last["id"], last["action"], last["job"]), ("sample", "install", result["job"]))
        self.assertEqual((last["index"], last["total"], last["can_cancel"]), (5, 5, False))
        self.assertEqual(await self.current(), last)
        indexes = [e["index"] for _, _, e in self.host.events]
        self.assertEqual(indexes, sorted(indexes))

    async def test_download_reports_real_byte_counts(self):
        hold = threading.Event()
        self.host.on_chunk = lambda done: done == len(self.host.payload) and hold.wait(5)
        task = await self.begin()
        try:
            await self.until(lambda: (self.catalog.jobs.last or {}).get("measured"))
            now = await self.current()
            self.assertEqual(now["stage"], "download")
            size = len(self.host.payload)
            self.assertEqual(now["measured"], {"done": size // 2, "total": size})
            self.assertTrue(now["can_cancel"])
        finally:
            hold.set()
            await task

    async def test_cancel_while_the_catalog_is_checked(self):
        task_request = await self.begin()
        await task_request
        self.fresh("two")
        row = (await self.catalog.list())["rows"][0]
        self.host.on_chunk = lambda done: self.fail("nothing may be downloaded")
        before, self.gate = self.files(), asyncio.Event()
        task = asyncio.ensure_future(self.catalog.install(
            {"id": row["id"], "identity": row["identity"], "confirm": True, "refresh": True}))
        await self.until(lambda: self.catalog.jobs.last)
        self.assertEqual((await self.cancel())["ok"], True)
        result = await asyncio.wait_for(task, 1)
        self.assertEqual(result["code"], "cancelled")
        self.assertEqual(self.files(), before)
        self.gate.set()
        # The refresh itself carries on and saves; let it, before the folder is removed.
        await self.until(lambda: not self.catalog.refreshes)

    async def test_cancel_answers_at_once_even_when_the_download_is_stuck(self):
        self.existing()
        before, hold = self.files(), threading.Event()
        self.host.on_chunk = lambda done: hold.wait(5)
        task = await self.begin()
        try:
            await self.until(lambda: (self.catalog.jobs.last or {}).get("stage") == "download")
            await self.cancel()
            result = await asyncio.wait_for(task, 1)
            self.assertEqual(result["code"], "cancelled")
            self.assertIn("Nothing was changed", result["error"])
            self.assertEqual((await self.current())["state"], "cancelled")
            self.assertFalse(self.catalog.install_lock.locked())
        finally:
            hold.set()
        self.assertEqual(self.files(), before)
        self.assertEqual((self.host.swaps, self.host.reloads), ([], []))
        self.host.on_chunk = None
        self.assertEqual((await (await self.begin()))["ok"], "sample")

    async def test_cancel_at_every_point_changes_everything_or_nothing(self):
        """Cancel at the 1st, 2nd, 3rd... decision point until an install runs out of them."""
        outcomes = []
        for updating in (False, True):
            for point in range(60):
                self.fresh("%s-%d" % (updating, point))
                if updating:
                    self.existing()
                before, seen, job_type = self.files(), [0], fy_catalog_job.InstallJob

                def counted(name):
                    original = getattr(job_type, name)

                    def run(job, *args):
                        if seen[0] == point:
                            with contextlib.suppress(fy_catalog.CatalogError):  # Too late.
                                job.cancel()
                        seen[0] += 1
                        return original(job, *args)

                    return mock.patch.object(job_type, name, run)

                with counted("check"), counted("stage"), counted("commit"), counted("measure"):
                    result = await (await self.begin())
                if result.get("code") == "cancelled":
                    self.assertEqual(self.files(), before, point)
                    self.assertEqual(self.host.reloads, [], point)
                    outcomes.append("cancelled")
                else:
                    self.assertEqual(result.get("ok"), "sample", result)
                    self.assertTrue((self.host.PLUGINS / "sample/main.js").is_file())
                    self.assertEqual(
                        (self.host.PLUGINS / ".old-sample/old.txt").is_file(), updating)
                    outcomes.append("installed")
                names = {p.name for p in self.host.ROOT.parent.iterdir()}
                self.assertEqual(names, {"loader", "home"}, point)
                self.assertFalse((self.host.PLUGINS / ".stage-sample").exists())
                if point >= seen[0]:
                    break
            else:
                self.fail("the install never ran out of decision points")
        self.assertGreater(outcomes.count("cancelled"), 8)
        self.assertGreaterEqual(outcomes.count("installed"), 2)

    async def test_once_the_plugin_is_starting_it_is_too_late_to_cancel(self):
        starting, finish = asyncio.Event(), asyncio.Event()

        async def slow_start():
            starting.set()
            await finish.wait()

        self.host.on_reload = slow_start
        task = await self.begin()
        await asyncio.wait_for(starting.wait(), 5)
        now = await self.current()
        self.assertEqual((now["stage"], now["can_cancel"]), ("start", False))
        refused = await self.cancel()
        self.assertEqual(refused["code"], "too_late")
        finish.set()
        self.assertEqual((await task)["ok"], "sample")

    async def test_cancel_needs_the_job_that_is_running(self):
        self.assertEqual(await self.current(), None)
        self.assertEqual((await self.catalog.cancel({"job": 1}))["code"], "no_job")
        result = await (await self.begin())
        for request in ({"job": result["job"]}, {"job": result["job"] + 1}, {"job": True}, {}, None):
            self.assertEqual((await self.catalog.cancel(request))["code"], "no_job", request)

    async def test_a_silent_page_cannot_hold_up_an_install(self):
        async def silent(*_):
            await asyncio.Event().wait()

        self.host.notify_page = silent
        with mock.patch.object(fy_catalog_job, "NOTIFY_WAIT", 0.05):
            self.assertEqual((await asyncio.wait_for(await self.begin(), 5))["ok"], "sample")
            await asyncio.sleep(0.1)

    async def test_a_failed_download_says_what_went_wrong(self):
        def offline(done):
            raise TimeoutError("download too slow")

        self.host.on_chunk = offline
        self.host.why = lambda error: "timed out: " + str(error)
        result = await (await self.begin())
        self.assertEqual(result["code"], "download_failed")
        self.assertIn("download too slow", result["error"])
        now = await self.current()
        self.assertEqual((now["state"], now["error"]), ("failed", result["error"]))

    async def test_a_cut_off_download_is_explained_in_plain_words(self):
        def cut(done):
            raise http.client.IncompleteRead(b"")

        self.host.on_chunk = cut
        result = await (await self.begin())
        self.assertEqual(result["code"], "download_failed")
        self.assertIn("the connection was lost", result["error"])
        self.assertNotIn("IncompleteRead", result["error"])

    async def test_the_loader_can_pass_a_cancel_during_a_download(self):
        hold = threading.Event()
        self.host.on_chunk = lambda done: hold.wait(5)
        row = (await self.catalog.list())["rows"][0]
        request = {"id": row["id"], "identity": row["identity"], "confirm": True}
        with (
            mock.patch.object(FRAMEY, "LOCK", None),
            mock.patch.object(fy_catalog, "_service", return_value=self.catalog),
        ):
            task = asyncio.ensure_future(FRAMEY.core("catalog_install", request))
            try:
                await self.until(lambda: (self.catalog.jobs.last or {}).get("stage") == "download")
                # Held during a download only by a loader that still locks the whole install.
                held = FRAMEY.LOCK is not None and FRAMEY.LOCK.locked()
                self.assertEqual(held, "catalog_install" in FRAMEY.LOCKED)
                number = (await FRAMEY.core("catalog_job", None))["job"]["job"]
                self.assertTrue((await FRAMEY.core("catalog_cancel", {"job": number}))["ok"])
                self.assertEqual((await asyncio.wait_for(task, 1))["code"], "cancelled")
            finally:
                hold.set()


if __name__ == "__main__":
    unittest.main()
