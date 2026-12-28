"""A full disk, a crash or a failed start leaves the plugin, its settings and the disk as they were."""

import errno
import io
import shutil
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "tests/fixtures/a"))

import fy_pkg
import test_fy_catalog_job as jobs


def no_space(*args, **kwargs):
    raise OSError(errno.ENOSPC, "No space left on device")


class FullDisk(jobs.JobCase):
    async def test_a_full_disk_is_named_at_every_step(self):
        steps = {
            "making the work folder": ("tempfile.mkdtemp", no_space),
            "unpacking": ("fy_pkg._save", no_space),
            "adding the licence": ("shutil.copy2", no_space),
            "recording the origin": ("pathlib.Path.write_text", no_space),
            "copying into place": ("shutil.copyfile", no_space),
        }
        for number, (step, (target, fails)) in enumerate(steps.items()):
            with self.subTest(step=step):
                self.fresh("full-%d" % number)
                self.existing()
                before = self.files()
                with mock.patch(target, fails):
                    result = await (await self.begin())
                self.assertEqual(result["code"], "storage_full", result)
                self.assertIn("storage is full", result["error"])
                self.assertIn("Nothing was changed", result["error"])
                self.assertEqual(self.files(), before)
                self.assertEqual(self.host.reloads, [])

    async def test_a_damaged_package_is_still_called_damaged(self):
        self.host.payload = self.host.payload[:-40]
        result = await (await self.begin())
        self.assertEqual(result["code"], "bad_archive")
        self.assertNotIn("full", result["error"])


class PowerCut(jobs.JobCase):
    """The disk is copied mid-install, as a power cut would leave it, and Framey starts on the copy."""

    def cut(self, name):
        copy = self.root / ("after-cut-" + name)
        shutil.copytree(self.host.ROOT.parent, copy, symlinks=True)
        return copy

    def start_again(self, copy):
        with mock.patch.multiple(jobs.FRAMEY, ROOT=copy / "loader", PLUGINS=copy / "loader/plugins"):
            jobs.FRAMEY.recover()
        return {
            str(p.relative_to(copy)): p.read_bytes()
            for p in copy.rglob("*")
            if p.is_file() and copy / "home" not in p.parents
        }

    async def test_a_restart_clears_what_a_cut_install_left(self):
        self.existing()
        own = self.host.ROOT.parent / ".framey-catalog-mine"
        own.mkdir()
        (own / "notes.txt").write_text("not made by Framey")
        before = {k: v for k, v in self.files().items() if v is not None}
        copies, save, copyfile = {}, fy_pkg._save, shutil.copyfile

        def unpacking(*args):
            save(*args)
            if not copies:
                copies["unpacking"] = self.cut("unpacking")

        def copying(*args, **kwargs):
            if "copying" not in copies and "after-cut" not in str(args[1]) and copies:
                copies["copying"] = None
                copies["copying"] = self.cut("copying")
            return copyfile(*args, **kwargs)

        with mock.patch.object(fy_pkg, "_save", unpacking), mock.patch("shutil.copyfile", copying):
            result = await (await self.begin())
        self.assertEqual(result.get("ok"), "sample", result)
        self.assertEqual(set(copies), {"unpacking", "copying"})
        for name, copy in copies.items():
            with self.subTest(cut_while=name):
                self.assertEqual(self.start_again(copy), before)

    async def test_the_unpacked_copy_is_gone_before_the_plugin_starts(self):
        left = []

        async def starting():
            left.extend(p.name for p in self.host.ROOT.parent.rglob(".*-*") if p.is_dir())

        self.host.on_reload = starting
        self.assertEqual((await (await self.begin()))["ok"], "sample")
        self.assertEqual(left, [])


class FailedStart(jobs.JobCase):
    def setUp(self):
        super().setUp()
        self.settings = self.host.HOME / ".config/framey/plugins/sample/settings.json"
        self.existing()
        self.started = []

        async def start():
            version = jobs.json.loads((self.host.PLUGINS / "sample/plugin.json").read_text())["version"]
            text = self.settings.read_text() if self.settings.exists() else None
            self.started.append((version, text))
            self.host.health = "Backend failed to start" if version == "1.1.0" else ""
            if version == "1.1.0":
                self.settings.parent.mkdir(parents=True, exist_ok=True)
                self.settings.write_text('{"rewritten": true}')

        self.host.on_reload = start

    async def test_a_failed_update_puts_the_settings_back_before_the_old_version_starts(self):
        for name, saved in (("kept", '{"volume": 3,   "own": "spacing"}'), ("none", None)):
            with self.subTest(settings=name):
                self.started.clear()
                if saved:
                    self.settings.parent.mkdir(parents=True, exist_ok=True)
                    self.settings.write_text(saved)
                else:
                    self.settings.unlink()
                result = await (await self.begin())
                self.assertEqual(result["code"], "load_failed")
                self.assertIn("Other files it changed were not put back", result["error"])
                self.assertIn("Backend failed to start", result["error"])
                self.assertEqual(self.started, [("1.1.0", saved), ("1.0.0", saved)])
                self.assertEqual(self.settings.read_text() if self.settings.exists() else None, saved)

    async def test_a_good_update_keeps_what_the_new_version_saved(self):
        async def start():
            self.settings.parent.mkdir(parents=True, exist_ok=True)
            self.settings.write_text('{"rewritten": true}')

        self.host.on_reload = start
        self.assertEqual((await (await self.begin()))["ok"], "sample")
        self.assertEqual(self.settings.read_text(), '{"rewritten": true}')

    async def test_an_update_that_cannot_be_undone_says_what_to_do(self):
        self.host.restore = mock.Mock(side_effect=OSError(errno.EACCES, "Permission denied"))
        result = await (await self.begin())
        self.assertEqual(result["code"], "restore_failed")
        self.assertIn("Restore previous version", result["error"])
        self.assertTrue((self.host.PLUGINS / ".old-sample/old.txt").is_file())


class FailedStartOfARealProgram(jobs.JobCase):
    """The same promise with Framey's own plugin service and a real plugin process."""

    OLD = b"import framey_api as fy\nasync def call(method, arg): return fy.settings.get('volume')\n"
    NEW = (
        b"import framey_api as fy\n"
        b"async def startup(ctx):\n"
        b"    fy.settings.set('volume', 99)\n"
        b"    raise RuntimeError('cannot start')\n"
    )

    async def test_new_code_under_the_same_version_number_cannot_change_the_settings(self):
        import fy_supervisor
        import harness

        program = harness.FakeHost(self.root / "service")
        program.ROOT.mkdir()
        program.HOME = self.host.HOME
        for name in ("fy_worker.py", "fy_proto.py", "fy_sdk.py", "fy_store.py", "fy_decky_runtime.py"):
            shutil.copy(ROOT / name, program.ROOT / name)
        service = self.host.supervisor = fy_supervisor.Supervisor(program)
        self.addAsyncCleanup(service.shutdown)
        self.existing()
        folder = self.host.PLUGINS / "sample"
        manifest = {"id": "sample", "name": "Sample", "version": "1.1.0"}
        (folder / "plugin.json").write_text(jobs.json.dumps(manifest))
        (folder / "backend.py").write_bytes(self.OLD)
        packed = io.BytesIO(self.host.payload)
        with zipfile.ZipFile(packed, "a") as package:
            package.writestr("project/examples/sample/backend.py", self.NEW)
        self.host.payload = packed.getvalue()

        async def reload(pid):
            await service.stop(pid)
            service.forget(pid)
            service.register(pid, folder, program.manifest(folder))

        async def backend_check(pid):
            try:
                await service.call(pid, "__ping__", None)
            except fy_supervisor.BackendError as error:
                return error.message
            return ""

        self.host.reload, self.host.backend_check = reload, backend_check
        settings = self.host.HOME / ".config/framey/plugins/sample/settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text('{"volume": 3}')
        await reload("sample")
        with mock.patch.dict("os.environ", {"HOME": str(self.host.HOME)}):
            self.assertEqual(await service.call("sample", "volume", None), 3)
            result = await (await self.begin())
            self.assertEqual(result["code"], "load_failed", result)
            self.assertIn("cannot start", result["error"])
            self.assertEqual(settings.read_text(), '{"volume": 3}')
            self.assertEqual(await service.call("sample", "volume", None), 3)


if __name__ == "__main__":
    unittest.main()
