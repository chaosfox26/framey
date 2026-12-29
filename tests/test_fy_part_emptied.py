"""With a core file empty, cut short or full of zeros, Framey starts, says so and repairs itself.

Here are the cases of their own. Each file in turn, empty and cut short, is in the files beside this
one whose names end in _share and a number.
"""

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
from any_part import EmptiedCase


class EmptiedTests(EmptiedCase):
    async def test_zeros_where_a_module_was(self):
        for name in ("fy_core_layout.py", "fy_names.py", "fy_session.py", "fy_net.py"):
            with self.subTest(part=name):
                await self.one(name, "zeros")

    async def test_the_layout_check_and_a_part_the_window_needs_both_damaged(self):
        for kind in ("empty", "cut short", "missing"):
            with self.subTest(kind=kind):
                await self.one("fy_core_layout.py+fy_session.py", kind)

    async def test_a_framey_that_another_test_left_does_not_fill_the_gap(self):
        with tempfile.TemporaryDirectory() as left:
            for part in ("framey.py", "fy_session.py"):
                shutil.copy(H.REPO / part, left)
            with mock.patch.object(sys, "path", [*sys.path, left]):
                await self.one("fy_session.py", "missing")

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
