"""With a core file empty, cut short or full of zeros, Framey starts, says so and repairs itself."""

import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import jharness as H
from fresh_fixture import MODULES, SMOKE_OK, FreshCase

REPAIR = {"repair": True, "confirm": True}


class EmptiedTests(FreshCase):
    async def repaired(self, name, kind):
        loader, finish = self.start_fresh(name, kind)
        try:
            fy = loader.fy
            task = await self.running(fy)
            self.assertFalse(task.done(), "Framey stopped")
            if any(part[:-3] in fy.ESSENTIAL for part in name.split("+")):
                self.assertIn("window cannot open", loader.errors.getvalue())
            with mock.patch("subprocess.run", return_value=SMOKE_OK):
                reply = await fy.loader_update(REPAIR)
            self.assertEqual(reply, {"ok": "framey", "tag": "v9.0.0", "restart": True})
            for part in name.split("+"):
                self.assertEqual((loader.root / part).read_text(), (H.REPO / part).read_text())
            self.assertEqual(await fy.loader_done(None), {"ok": True})
            await self.end(task)
        finally:
            await finish()

    async def test_any_module_empty_or_cut_short(self):
        for name in (*MODULES, "core-files.txt"):
            for kind in ("empty", "cut short"):
                with self.subTest(part=name, kind=kind):
                    await self.repaired(name, kind)

    async def test_zeros_where_a_module_was(self):
        for name in ("fy_core_layout.py", "fy_names.py", "fy_session.py", "fy_net.py"):
            with self.subTest(part=name):
                await self.repaired(name, "zeros")

    async def test_the_layout_check_and_a_part_the_window_needs_both_damaged(self):
        for kind in ("empty", "cut short", "missing"):
            with self.subTest(kind=kind):
                await self.repaired("fy_core_layout.py+fy_session.py", kind)

    async def test_a_framey_that_another_test_left_does_not_fill_the_gap(self):
        with tempfile.TemporaryDirectory() as left:
            for part in ("framey.py", "fy_session.py"):
                shutil.copy(H.REPO / part, left)
            with mock.patch.object(sys, "path", [*sys.path, left]):
                await self.repaired("fy_session.py", "missing")

    async def test_an_emptied_file_brings_the_backup_back_at_the_next_start(self):
        def back_up(loader):
            bak = loader.root.with_name("framey.bak")
            shutil.copytree(loader.root, bak, ignore=shutil.ignore_patterns("plugins", "store"))

        for name in ("fy_core_layout.py", "fy_net.py", "inject.js", "core-files.txt"):
            with self.subTest(part=name):
                loader, finish = self.start_fresh(name, "empty", back_up)
                try:
                    self.assertTrue(loader.fy.recover())
                    self.assertTrue((loader.root / name).read_text())
                    self.assertNotIn("failed", loader.errors.getvalue())
                finally:
                    await finish()


if __name__ == "__main__":
    unittest.main()
