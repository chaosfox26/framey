"""Updating from the Store again and again, as a person does it. Going back always leads to the version just before.

Runs the real Store, file swap and start-up repair. Only the network is made up.
"""

import asyncio
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H
import test_fy_update_over_kept as over_kept

STORE = "https://github.com/example/framey-plugins"
COMMITS = {"1.0.0": "1" * 40, "1.1.0": "2" * 40, "1.2.0": "3" * 40}
STARTS = "async def call(method, arg):\n    return 1\n"
BROKEN = "raise RuntimeError('made-up fault')\n"


def manifest(version, **more):
    return {"id": "lamp", "name": "Desk Lamp", "version": version, "platform": ["linux-aarch64"], **more}


def whole(folder):
    """The version of a complete plugin folder, or None when a file is missing or from another version."""
    try:
        version = json.loads((folder / "plugin.json").read_text())["version"]
        return version if (folder / "main.js").read_text() == "// " + version else None
    except (OSError, ValueError):
        return None


class StoreCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.fy.PLATFORM = "linux-aarch64"
        self.live, self.old = self.loader.plugins / "lamp", self.loader.plugins / ".old-lamp"
        self.offered = {}

        async def listed(url, *_):
            return json.dumps({"schema": 1, "name": "Made up", "plugins": [self.offered]}).encode()

        self.fy.use("fy_catalog")._service(self.fy.host).fetcher = listed
        self.fy.load_backends()

    def offer(self, version, backend=None):
        commit = COMMITS[version]
        source = {"repository": STORE, "commit": commit, "path": "lamp"}
        about = {"description": "Made up", "category": "utilities", "tags": []}
        self.offered = {**manifest(version), **about, "source": source}
        files = {"lamp/plugin.json": json.dumps(manifest(version)), "lamp/main.js": "// " + version}
        if backend:
            files["lamp/backend.py"] = backend
        self.loader.net.archive("example", "framey-plugins", commit, H.mkzip(files, top="made-up"))

    async def row(self):
        return (await self.loader.core("catalog_details", {"id": "lamp", "refresh": True}))["entry"]

    async def update(self, version, **more):
        """What a person does: see the new version in the Store, and press the button."""
        self.offer(version, **more)
        row = await self.row()
        arg = {"id": "lamp", "identity": row["identity"], "confirm": True}
        return await self.loader.core("catalog_install", arg)

    async def updated_once(self):
        for version in ("1.0.0", "1.1.0"):
            self.assertEqual((await self.update(version)).get("ok"), "lamp")
        self.assertEqual(self.versions(), ("1.1.0", "1.0.0"))

    def versions(self):
        return whole(self.live), whole(self.old)

    def left(self):
        return sorted(p.name for p in self.loader.plugins.iterdir() if p.name.startswith("."))


class SecondUpdateTests(StoreCase):
    async def test_two_updates_in_a_row_and_then_back_to_the_version_just_before(self):
        await self.updated_once()
        self.offer("1.2.0")
        row = await self.row()
        self.assertEqual((row["update_available"], row["eligible"], row["reason"]), (True, True, ""))
        reply = await self.update("1.2.0")
        self.assertEqual((reply.get("ok"), reply.get("updated")), ("lamp", True), reply)
        self.assertEqual(self.versions(), ("1.2.0", "1.1.0"))
        self.assertEqual(self.left(), [".old-lamp"])
        self.assertEqual(await self.loader.core("rollback", "lamp"), {"ok": "lamp"})
        self.assertEqual(self.versions(), ("1.1.0", None))

    async def test_an_older_version_with_the_newer_one_kept_beside_it_can_be_updated(self):
        """Choosing an older version keeps the newer one. Plugins updates over that too."""
        await self.updated_once()
        aside = self.old.with_name("aside")
        self.live.rename(aside)
        self.old.rename(self.live)
        aside.rename(self.old)
        self.assertEqual(self.versions(), ("1.0.0", "1.1.0"))
        self.assertEqual((await self.update("1.2.0")).get("ok"), "lamp")
        self.assertEqual(self.versions(), ("1.2.0", "1.0.0"))

    async def test_what_must_not_be_replaced_is_still_refused_with_its_reason(self):
        async def frozen():
            await self.loader.core("mod_freeze", {"id": "lamp", "frozen": True})

        async def pending():
            self.fy.pending = lambda _: {"installed": "/etc/made-up/.version"}

        async def protected():
            meta = manifest("1.1.0", privileged={"installed": "/etc/made-up/.version", "helper": "/etc/made-up/helper"})
            (self.live / "plugin.json").write_text(json.dumps(meta))

        async def linked():
            own = self.loader.base / "own"
            self.live.rename(own)
            self.live.symlink_to(own)

        async def checkout():
            (self.live / ".git").mkdir()

        async def only_aside():
            """Undoing an update failed, so the next start of Framey brings the working version back."""
            shutil.rmtree(self.old)
            self.live.rename(self.old)

        for change, reason in (
            (checkout, "your own Git project"),
            (only_aside, "Restart Framey"),
            (frozen, "Unfreeze"),
            (pending, "Keep or restore"),
            (protected, "protected"),
            (linked, "linked"),
        ):
            with self.subTest(change.__name__):
                await self.asyncSetUp()
                await self.updated_once()
                await change()
                before = {p: p.read_bytes() for p in self.loader.plugins.rglob("*") if p.is_file()}
                reply = await self.update("1.2.0")
                self.assertEqual(reply.get("code"), "not_eligible")
                self.assertIn(reason, reply["error"])
                after = {p: p.read_bytes() for p in self.loader.plugins.rglob("*") if p.is_file()}
                self.assertEqual(after, before)


class FailureTests(StoreCase):
    def test_the_store_loads_while_the_updater_s_base_file_is_broken(self):
        code = "import sys; sys.modules['fy_update_base'] = None; import fy_catalog"
        run = subprocess.run([sys.executable, "-B", "-c", code], cwd=HERE.parent, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)

    async def test_a_version_that_does_not_start_leaves_both_versions_from_before(self):
        await self.updated_once()
        reply = await self.update("1.2.0", backend=BROKEN)
        self.assertRegex(reply["error"], "you had are back")
        self.assertEqual((self.versions(), self.left()), (("1.1.0", "1.0.0"), [".old-lamp"]))

    async def test_a_full_disk_at_any_copy_leaves_both_versions_from_before(self):
        await self.updated_once()

        def full(*_, **__):
            raise OSError(28, "No space left on device")

        for target in ("shutil.copyfile", "shutil.copytree", "pathlib.Path.write_text"):
            with self.subTest(target):
                self.offer("1.2.0")
                row = await self.row()
                arg = {"id": "lamp", "identity": row["identity"], "confirm": True}
                with mock.patch(target, full):
                    reply = await self.loader.core("catalog_install", arg)
                self.assertEqual(reply.get("code"), "storage_full")
                self.assertEqual((self.versions(), self.left()), (("1.1.0", "1.0.0"), [".old-lamp"]))

    async def test_cancel_while_the_files_are_copied_leaves_both_versions_from_before(self):
        await self.updated_once()
        copy, loop = shutil.copyfile, asyncio.get_running_loop()

        def cancelled(*args, **more):
            job = self.fy.use("fy_catalog")._service(self.fy.host).jobs.last["job"]
            asyncio.run_coroutine_threadsafe(self.loader.core("catalog_cancel", {"job": job}), loop).result(5)
            return copy(*args, **more)

        with mock.patch("shutil.copyfile", cancelled):
            reply = await self.update("1.2.0")
        self.assertEqual(reply.get("code"), "cancelled", reply)
        self.assertEqual((self.versions(), self.left()), (("1.1.0", "1.0.0"), [".old-lamp"]))

    async def test_after_a_power_cut_at_any_step_one_whole_version_runs_and_going_back_works(self):
        async def cut_after(allowed):
            await self.asyncSetUp()
            await self.updated_once()
            with over_kept.PowerCut(allowed, self.fy) as power:
                await self.update("1.2.0")
            return power

        steps, seen = len((await cut_after(10**6)).done), set()
        self.assertGreater(steps, 10)
        for allowed in range(steps):
            power = await cut_after(allowed)
            with self.subTest(allowed, last=power.done[-1:]):
                self.fy.recover()
                live, old = self.versions()
                self.assertEqual(old, {"1.1.0": "1.0.0", "1.2.0": "1.1.0"}.get(live, "a whole version"))
                self.assertEqual(self.left(), [".old-lamp"])
                self.assertEqual(await self.loader.core("rollback", "lamp"), {"ok": "lamp"})
                self.assertEqual(self.versions(), (old, None))
                seen.add(live)
        self.assertEqual(seen, {"1.1.0", "1.2.0"})


if __name__ == "__main__":
    unittest.main()
