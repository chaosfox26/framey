"""Stopping a plugin while its update starts must never cost the person their settings."""

import asyncio
import json
import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))

import jharness as H

MINE = {"colour": "my choice"}
# Version 2 changes the settings, waits at the step named in `step`, and saves again as it stops.
BACKEND = """
import asyncio, pathlib
import framey_api as fy

HERE = pathlib.Path(__file__).parent
VERSION = %r


async def pause(name):
    if VERSION != "1.0.0" and (HERE / "step").read_text() == name:
        (HERE / "reached").touch()
        await asyncio.sleep(60)


async def migrate(ctx):
    if VERSION != "1.0.0":
        fy.settings.set("colour", "")
        await pause("migrate")


async def startup():
    await pause("startup")


async def unload(reason):
    if VERSION != "1.0.0":
        await asyncio.sleep(float((HERE / "linger").read_text()))
        fy.settings.set("colour", "saved while stopping")


def call(method, arg):
    if method == "save":
        fy.settings.set("colour", arg)
    return fy.settings.all()
"""
WAYS = ("disable", "reload", "update", "reload everything", "remove", "shut down")


class StoppedStartTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.config = self.fy.dirs("m").config
        self.copy = self.config / "settings.json.premigrate"
        self.folder = self.loader.plugins / "m"

    def install(self, version, step="", linger=0.1):
        meta = {"api": 1, "version": version, "backend": {"startup_timeout": 1}}
        self.loader.plugin("m", meta, backend=BACKEND % version)
        (self.folder / "step").write_text(step)
        (self.folder / "linger").write_text(str(linger))
        (self.folder / "reached").unlink(missing_ok=True)

    def saved(self):
        return json.loads((self.config / "settings.json").read_text())

    async def working_version_one(self):
        self.install("1.0.0")
        await self.fy.reload("m")
        self.assertEqual(await self.fy.backend("m", "save", MINE["colour"]), MINE)

    async def updating(self, step, wait=0.0, linger=0.1):
        """Start version 2 and return its waiting caller once it stands still at `step`."""
        self.install("2.0.0", step, linger)
        await self.fy.reload("m")
        caller = asyncio.ensure_future(self.fy.backend("m", "read", None))
        caller.add_done_callback(lambda task: task.cancelled() or task.exception())
        self.assertTrue(await H.settle(lambda: (self.folder / "reached").exists()))
        await asyncio.sleep(wait)
        return caller

    async def stop(self, way):
        if way == "shut down":
            await self.fy.supervisor.shutdown(1.5)
        elif way == "remove":
            await self.fy.supervisor.uninstall("m", False, do_purge=False)
            await self.fy.reload("m", "uninstall")
        elif way == "reload everything":
            await self.fy.reload()
        else:
            await self.fy.reload("m", way)

    async def test_every_way_of_stopping_at_every_step(self):
        # Second round: the start gives up by itself (after 1.5 s) while the plugin is still stopping.
        for step in ("migrate", "startup"):
            for wait, linger in ((0.0, 0.1), (0.8, 1.2)):
                for way in WAYS:
                    with self.subTest(step=step, wait=wait, way=way):
                        self.fy.supervisor = None
                        self.fy.sup()
                        await self.working_version_one()
                        caller = await self.updating(step, wait, linger)
                        await self.stop(way)
                        await asyncio.wait({caller}, timeout=5)
                        self.assertTrue(caller.done())
                        self.assertEqual(self.saved(), MINE)
                        self.assertFalse(self.copy.exists())
                        self.assertIsNone((self.fy.supervisor.status().get("m") or {}).get("os_pid"))

    async def test_framey_ending_mid_update_is_put_right_at_the_next_start(self):
        for version in ("1.0.0", "3.0.0"):  # going back, or trying a newer one
            with self.subTest(next=version):
                await self.working_version_one()
                with mock.patch.object(self.fy, "restore_snapshot", side_effect=OSError("killed")):
                    await self.updating("startup")
                    await self.stop("disable")
                self.assertTrue(self.copy.exists())
                self.assertNotEqual(self.saved(), MINE)
                self.loader.plugin("m", {"api": 1, "version": version}, backend=BACKEND % "1.0.0")
                await self.fy.reload("m")
                self.assertEqual(await self.fy.backend("m", "read", None), MINE)
                self.assertFalse(self.copy.exists())

    async def test_a_copy_left_by_a_finished_update_never_replaces_newer_settings(self):
        await self.working_version_one()
        self.copy.write_text('{"colour": "long ago"}')
        self.install("2.0.0", "startup")
        await self.updating("startup")
        await self.stop("disable")
        self.assertEqual(self.saved(), MINE)

    async def test_the_copy_stays_when_the_restored_file_is_not_the_same(self):
        await self.working_version_one()
        store = self.fy.use("fy_store")
        real = store.restore_snapshot

        def damaged(folder):
            done = real(folder)
            (pathlib.Path(folder) / "settings.json").write_text("{}")
            return done

        with mock.patch.object(store, "restore_snapshot", damaged):
            await self.updating("startup")
            await self.stop("disable")
        self.assertEqual(json.loads(self.copy.read_text()), MINE)


if __name__ == "__main__":
    unittest.main()
