"""What is tried with each of Framey's files in turn: an update, a repair, and going back."""

import pathlib
import shutil
import sys
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

import jharness as H
from fresh_fixture import MODULES, PARTS, SMOKE_OK, FreshCase
from shares import share

UPDATES = [(name, "damaged") for name in PARTS] + [(name, "missing") for name in MODULES]
RESTORES = [(name,) for name in PARTS]
EMPTIED = [(n, kind) for n in (*MODULES, "core-files.txt") for kind in ("empty", "cut short")]
REPAIR = {"repair": True, "confirm": True}


class UpdateCase(FreshCase):
    async def one(self, name, kind):
        loader, finish = self.start_fresh(name, kind)
        try:
            fy = loader.fy
            task = await self.running(fy)
            self.assertFalse(task.done(), "Framey stopped")
            if name in MODULES:
                fy.use(name[:-3])
                self.assertIn(name[:-3], loader.errors.getvalue())
            if name[:-3] in fy.ESSENTIAL:
                self.assertIn("window cannot open", loader.errors.getvalue())
            with mock.patch("subprocess.run", return_value=SMOKE_OK):
                reply = await fy.loader_update(REPAIR)
            self.assertEqual(reply, {"ok": "framey", "tag": "v9.0.0", "restart": True})
            self.assertEqual((loader.root / name).read_text(), (H.REPO / name).read_text())
            self.assertTrue((loader.plugins / "sample" / "plugin.json").is_file())
            await self.end(task)
        finally:
            await finish()

    async def share_of(self, file):
        for name, kind in share(file, UPDATES):
            with self.subTest(part=name, kind=kind):
                await self.one(name, kind)


def back_up(loader):
    bak = loader.root.with_name(loader.root.name + ".bak")
    shutil.copytree(loader.root, bak, ignore=shutil.ignore_patterns("plugins", "store"))
    (bak / "which").write_text("previous")


class RestoreCase(FreshCase):
    async def one(self, name):
        loader, finish = self.start_fresh(name, prepare=back_up)
        try:
            fy = loader.fy
            task = await self.running(fy)
            if name[:-3] in fy.ESSENTIAL:
                self.assertTrue(task.done(), "a restart is needed")
            else:
                self.assertFalse(task.done(), "Framey stopped")
                reply = await fy.loader_roll(None)
                self.assertEqual(reply, {"ok": "framey", "restart": True})
            await self.end(task)
            self.assertEqual((loader.root / "which").read_text(), "previous")
            self.assertTrue((loader.plugins / "sample" / "plugin.json").is_file())
        finally:
            await finish()

    async def share_of(self, file):
        # Loading a whole backup in its own process is tested in test_fy_card_in_use.
        with mock.patch("subprocess.run", return_value=SMOKE_OK):
            for (name,) in share(file, RESTORES):
                with self.subTest(part=name):
                    await self.one(name)


class EmptiedCase(FreshCase):
    async def one(self, name, kind):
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

    async def share_of(self, file):
        for name, kind in share(file, EMPTIED):
            with self.subTest(part=name, kind=kind):
                await self.one(name, kind)
