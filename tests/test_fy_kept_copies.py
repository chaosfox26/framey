"""The copy kept for "Restore previous version" is whole or gone, and removal always finishes."""

import contextlib
import json
import pathlib
import shutil
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H


class Power(BaseException):
    pass


@contextlib.contextmanager
def power_cut_during_delete(name):
    """Deleting the copy with version NAME, wherever it was moved to, stops after main.js."""
    real_tree, real_file = shutil.rmtree, pathlib.Path.unlink

    def is_copy(folder):
        if not (folder / "main.js").is_file() or not (folder / "plugin.json").is_file():
            return False
        return json.loads((folder / "plugin.json").read_text()).get("version") == name

    def rmtree(path, *args, **kwargs):
        path = pathlib.Path(path)
        if is_copy(path):
            real_file(path / "main.js")
            raise Power
        return real_tree(path, *args, **kwargs)

    def unlink(path, *args, **kwargs):
        cut = path.name == "main.js" and is_copy(path.parent)
        real_file(path, *args, **kwargs)
        if cut:
            raise Power

    with (
        mock.patch.object(shutil, "rmtree", rmtree),
        mock.patch.object(pathlib.Path, "unlink", unlink),
    ):
        yield


class KeptCopyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.live = self.loader.plugin("sample", {"version": "2.0.0"})
        self.old = self.loader.plugins / ".old-sample"

    def keep(self):
        shutil.copytree(self.live, self.old)
        (self.old / "plugin.json").write_text(
            json.dumps({"id": "sample", "name": "sample", "version": "1.0.0"})
        )

    async def test_a_cut_while_forgetting_the_kept_copy_leaves_nothing_to_restore(self):
        self.keep()
        with power_cut_during_delete("1.0.0"), self.assertRaises(Power):
            await self.loader.core("finish", "sample")
        self.fy.recover()
        self.assertFalse(self.fy.held("sample"))
        self.assertIn("error", await self.loader.core("rollback", "sample"))
        self.assertTrue((self.live / "main.js").is_file())

    async def test_a_cut_while_a_new_copy_replaces_the_kept_one_leaves_no_half_copy(self):
        self.keep()

        def fill(stage):
            shutil.copytree(self.live, stage)

        with power_cut_during_delete("1.0.0"), self.assertRaises(Power):
            self.fy.stage_swap("sample", fill, keep=True)
        self.fy.recover()
        if self.fy.held("sample"):
            self.assertTrue((self.old / "main.js").is_file())
        self.assertTrue((self.live / "main.js").is_file())

    async def test_a_failed_update_keeps_the_previous_version(self):
        self.keep()

        def damaged(stage):
            stage.mkdir()
            raise ValueError("damaged package")

        with self.assertRaisesRegex(ValueError, "damaged package"):
            self.fy.stage_swap("sample", damaged, keep=True)
        self.assertTrue(self.fy.held("sample"))
        self.assertTrue((self.old / "main.js").is_file())


class UninstallTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.loader.plugin("sample")
        self.token = self.fy.new_tok("sample")

    async def test_uninstall_finishes_when_the_disk_is_full(self):
        full = OSError(28, "No space left on device")
        with mock.patch.object(self.fy, "save", side_effect=full):
            reply = await self.loader.core("uninstall", {"id": "sample"})
        self.assertIs(reply.get("ok"), True)
        self.assertIn("No space left on device", reply["warning"])
        self.assertFalse((self.loader.plugins / "sample").exists())
        self.assertNotIn(self.token, self.fy.TOKS)

    async def test_uninstall_with_data_finishes_when_storage_is_unavailable(self):
        self.fy.MODS["fy_store"] = None
        reply = await self.loader.core("uninstall", {"id": "sample", "purge": True})
        self.assertIs(reply.get("ok"), True)
        self.assertIn("fy_store unavailable", reply["warning"])
        self.assertNotIn(self.token, self.fy.TOKS)


if __name__ == "__main__":
    unittest.main()
