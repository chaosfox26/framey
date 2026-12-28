"""Power lost while framey.bak is deleted, or a copy that lost its marks, never blocks an update."""

import os
import pathlib
import shutil
import subprocess
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

NEXT = "b" * 40
SMOKE_OK = subprocess.CompletedProcess([], 0, b"framey-smoke-ok\n", b"")
FEW = ("framey.py", "core-files.txt", "fy_core_layout.py", "LICENSE", "inject.js", "fy_names.py")


class Power(BaseException):
    pass


class PowerCut:
    """The disk accepts this many deletions, then the power goes."""

    def __init__(self, allowed):
        self.left, self.cut = allowed, False

    def __enter__(self):
        self.patches = [mock.patch.object(os, n, self.limit(n)) for n in ("unlink", "rmdir")]
        for patch in self.patches:
            patch.start()

    def __exit__(self, kind, error, trace):
        for patch in self.patches:
            patch.stop()
        self.cut = kind is Power
        return self.cut

    def limit(self, name):
        real = getattr(os, name)

        def once(*args, **kwargs):
            if self.left == 0:
                raise Power
            self.left -= 1
            return real(*args, **kwargs)

        return once


class CutDoneTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy, self.root = self.loader.fy, self.loader.root
        self.bak = self.fy.sib(".bak")
        self.loader.net.json("chaosfox26/framey/releases/latest", {"tag_name": "v9.0.0"})
        self.loader.net.commit("chaosfox26", "framey", "v9.0.0", NEXT)
        package = H.mkzip(H.full_tree(), top="x")
        self.loader.net.archive("chaosfox26", "framey", NEXT, package)
        run = mock.patch("subprocess.run", return_value=SMOKE_OK)
        run.start()
        self.addCleanup(run.stop)

    def back_up(self, version=True, stage=False):
        """A small backup is enough: what matters is the order in which its files go."""
        shutil.rmtree(self.bak, ignore_errors=True)
        (self.bak / "catalog").mkdir(parents=True)
        (self.bak / "catalog" / "index.json").write_text("{}")
        for name in FEW:
            shutil.copy(self.root / name, self.bak / name)
        if version:
            (self.bak / ".version").write_text("1" * 40)
        if stage:
            (self.bak / ".framey-stage").write_bytes(self.fy.STAGE_MARK)

    async def test_done_can_always_be_pressed_again(self):
        for marks in ({"stage": True}, {"version": True, "stage": False}):
            allowed = 0
            while True:
                self.back_up(**marks)
                power = PowerCut(allowed)
                with power:
                    await self.fy.loader_done(None)
                if not power.cut:
                    break
                with self.subTest(marks=marks, deletions=allowed):
                    self.fy.recover()
                    if self.bak.exists():
                        self.assertEqual(await self.fy.loader_done(None), {"ok": True})
                    self.assertIsNone(self.fy.bak_busy())
                allowed += 1
            self.assertGreater(allowed, len(FEW))

    async def test_a_repair_replaces_what_a_cut_done_left_behind(self):
        self.back_up(stage=True)
        with PowerCut(4):
            await self.fy.loader_done(None)
        reply = await self.fy.loader_update({"repair": True, "confirm": True})
        self.assertEqual(reply, {"ok": "framey", "tag": "v9.0.0", "restart": True})

    async def test_done_works_after_repairing_a_copy_that_lost_its_marks(self):
        (self.root / ".version").unlink()
        (self.root / "fy_net.py").unlink()
        arg = {"repair": True, "confirm": True}
        self.assertEqual((await self.fy.loader_update(arg)).get("ok"), "framey")
        self.assertEqual(await self.fy.loader_done(None), {"ok": True})
        self.assertFalse(self.bak.exists())


if __name__ == "__main__":
    unittest.main()
