"""A slow download never holds up other changes; the change itself still happens one at a time.

Framey's loader runs plugin changes one after another under one lock. These tests use the real
loader's call function, once with the Store's calls still on its locked list and once without.
"""

import asyncio
import shutil
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fy_catalog
import test_fy_catalog_job as jobs
import test_fy_decky_import_flow as decky

STORE = {"catalog_install", "catalog_import"}


class SharedLock:
    """Lets the made-up host see and set the real loader's lock."""

    @property
    def LOCK(self):
        return self.loader.LOCK

    @LOCK.setter
    def LOCK(self, value):
        self.loader.LOCK = value

    @property
    def LOCKED(self):
        return self.loader.LOCKED


def share(case, loader, locked):
    host = case.host
    host.__class__ = type(
        "Sharing" + type(host).__name__, (SharedLock, type(host)), {"loader": loader}
    )
    for patch in (
        mock.patch.object(loader, "LOCK", None),
        mock.patch.object(
            loader, "LOCKED", loader.LOCKED | STORE if locked else loader.LOCKED - STORE
        ),
        mock.patch.object(fy_catalog, "_service", return_value=case.catalog),
    ):
        patch.start()
        case.addCleanup(patch.stop)


class InstallLock(jobs.JobCase):
    def setUp(self):
        super().setUp()
        share(self, jobs.FRAMEY, locked=False)
        self.hold = threading.Event()
        self.addCleanup(self.hold.set)

    async def start(self):
        row = (await self.catalog.list())["rows"][0]
        request = {"id": row["id"], "identity": row["identity"], "confirm": True}
        return asyncio.ensure_future(jobs.FRAMEY.core("catalog_install", request))

    async def test_other_changes_go_ahead_during_a_download(self):
        self.host.on_chunk = lambda done: self.hold.wait(5)
        task = await self.start()
        await self.until(lambda: (self.catalog.jobs.last or {}).get("stage") == "download")
        change = await asyncio.wait_for(
            jobs.FRAMEY.core("catalog_sources", {"source": "stable"}), 2
        )
        self.assertNotIn("busy", change)
        self.hold.set()
        self.assertEqual((await task)["ok"], "sample")

    async def test_the_change_waits_its_turn_and_looks_again(self):
        self.existing()
        before = self.files()
        jobs.FRAMEY.LOCK = asyncio.Lock()
        async with jobs.FRAMEY.LOCK:
            task = await self.start()
            await self.until(lambda: "Waiting" in (self.catalog.jobs.last or {}).get("label", ""))
            self.assertEqual(self.files(), before)
            self.host.state["modules"]["frozen"]["sample"] = {"at": 1}
        self.assertEqual((await asyncio.wait_for(task, 5))["code"], "not_eligible")
        self.assertEqual(self.files(), before)
        self.assertFalse(jobs.FRAMEY.LOCK.locked())

    async def test_a_plugin_removed_during_its_update_stays_removed(self):
        sample = self.host.PLUGINS / "sample"

        def remove(done):
            if sample.exists():
                shutil.rmtree(sample)

        self.existing()
        self.host.on_chunk = remove
        result = await (await self.start())
        self.assertEqual(result["code"], "removed", result)
        self.assertIn("removed", result["error"])
        self.assertFalse(sample.exists())
        self.assertEqual((self.host.swaps, self.host.reloads), ([], []))

    async def test_a_plugin_removed_while_the_list_is_checked_stays_removed(self):
        self.existing()
        row = (await self.catalog.list())["rows"][0]
        request = {"id": row["id"], "identity": row["identity"], "confirm": True, "refresh": True}
        self.gate = asyncio.Event()
        task = asyncio.ensure_future(jobs.FRAMEY.core("catalog_install", request))
        await self.until(lambda: self.catalog.refreshes)
        shutil.rmtree(self.host.PLUGINS / "sample")
        self.gate.set()
        self.assertEqual((await task).get("code"), "removed")
        self.assertFalse((self.host.PLUGINS / "sample").exists())

    async def test_other_changes_wait_while_files_are_swapped_and_started(self):
        seen = []

        async def starting():
            seen.append(jobs.FRAMEY.LOCK.locked())
            with mock.patch.object(sys.modules["fy_calls"], "TURN_WAIT", 0.1):
                reply = await jobs.FRAMEY.core("catalog_sources", {"source": "stable"})
            seen.append(reply.get("busy"))

        self.host.on_reload = starting
        self.assertEqual((await (await self.start()))["ok"], "sample")
        self.assertEqual(seen, [True, True])
        self.assertFalse(jobs.FRAMEY.LOCK.locked())

    async def test_giving_up_while_waiting_frees_the_lock(self):
        for how in ("cancel", "disconnect"):
            with self.subTest(how=how):
                jobs.FRAMEY.LOCK = asyncio.Lock()
                await jobs.FRAMEY.LOCK.acquire()
                task = await self.start()
                await self.until(
                    lambda: "Waiting" in (self.catalog.jobs.last or {}).get("label", "")
                )
                if how == "cancel":
                    await self.cancel()
                    self.assertEqual((await asyncio.wait_for(task, 2))["code"], "cancelled")
                else:
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
                jobs.FRAMEY.LOCK.release()
                await asyncio.sleep(0.02)
                self.assertFalse(jobs.FRAMEY.LOCK.locked())
                self.assertFalse(self.catalog.install_lock.locked())
                self.assertEqual(self.host.swaps, [])

    async def moving(self):
        """An install that has its download while Framey's window opens or moves."""
        self.window = {"pending": True}
        self.host.panel_controller = SimpleNamespace(status=lambda: self.window)
        task = await self.start()
        await self.until(lambda: jobs.FRAMEY.LOCK and jobs.FRAMEY.LOCK.locked())
        return task

    def free(self):
        self.assertFalse(jobs.FRAMEY.LOCK.locked())
        self.assertFalse(self.catalog.install_lock.locked())

    async def test_an_install_waits_until_the_window_stands_still(self):
        task = await self.moving()
        await asyncio.sleep(1.5)
        self.assertEqual((task.done(), self.host.swaps), (False, []))
        self.window["pending"] = False
        self.assertEqual((await asyncio.wait_for(task, 5)).get("ok"), "sample")
        self.free()

    async def test_nothing_changes_while_the_panel_is_switching(self):
        with mock.patch.object(sys.modules["fy_calls"], "TURN_WAIT", 0.3):
            reply = await asyncio.wait_for(await self.moving(), 5)
        self.assertEqual(reply["code"], "busy")
        self.assertEqual(reply["error"], "Framey's panel is changing. Try again in a moment")
        self.assertEqual(self.host.swaps, [])
        self.free()

    async def test_cancel_works_while_the_window_moves(self):
        before = self.files()
        task = await self.moving()
        self.assertTrue((await self.current())["can_cancel"])
        await self.cancel()
        self.assertEqual((await asyncio.wait_for(task, 2))["code"], "cancelled")
        await asyncio.sleep(0.02)
        self.free()
        self.assertEqual((self.host.swaps, self.files()), ([], before))
        self.window["pending"] = False
        self.assertEqual((await asyncio.wait_for(await self.start(), 5)).get("ok"), "sample")

    async def test_a_restart_ends_the_wait_at_once(self):
        self.host.RESTART_AT, self.host.mono = None, jobs.FRAMEY.mono
        task = await self.moving()
        self.host.RESTART_AT = self.host.mono()
        self.assertIn("Framey is restarting", (await asyncio.wait_for(task, 2))["error"])
        self.assertEqual(self.host.swaps, [])
        self.free()

    async def test_a_second_install_is_refused_instead_of_queued(self):
        self.host.on_chunk = lambda done: self.hold.wait(5)
        task = await self.start()
        await self.until(lambda: (self.catalog.jobs.last or {}).get("stage") == "download")
        self.assertEqual((await asyncio.wait_for(await self.start(), 2))["code"], "busy")
        self.hold.set()
        self.assertEqual((await task)["ok"], "sample")

    async def test_a_loader_that_locks_the_whole_install_still_works(self):
        jobs.FRAMEY.LOCKED = jobs.FRAMEY.LOCKED | STORE
        self.assertEqual((await asyncio.wait_for(await self.start(), 5))["ok"], "sample")


class ImportLock(decky.ImportCase):
    def setUp(self):
        super().setUp()
        share(self, decky.FRAMEY, locked=False)

    async def test_a_decky_download_does_not_hold_the_lock(self):
        seen, selected = [], await self.selection()
        self.before_download = lambda: seen.append(bool(self.host.LOCK and self.host.LOCK.locked()))
        self.host.on_reload = lambda pid: seen.append(self.host.LOCK.locked())
        self.assertEqual((await self.invoke(selected))["ok"], "decky-31")
        self.assertEqual(seen, [False, True])

    async def test_an_older_decky_package_holds_it_throughout_as_before(self):
        seen, selected = [], await self.selection()

        async def older(host, operation, arg, lease, *, install_lock, **_):
            async with install_lock:
                seen.append(self.host.LOCK.locked())
                return {"ok": arg["id"], "version": "1.0.0"}

        self.lease.entry = SimpleNamespace(catalog_dispatch=older)
        self.assertEqual((await self.invoke(selected))["ok"], "decky-31")
        self.assertEqual(seen, [True])
        self.assertFalse(self.host.LOCK.locked())


if __name__ == "__main__":
    unittest.main()
