"""Faults the second review found: marks left inside copies, a lost LICENSE, and no way on."""

import pathlib
import shutil
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

from fresh_fixture import SMOKE_OK, FreshCase
from test_fy_own_folders import LinkedCase

REPAIR = {"repair": True, "confirm": True}


class CoreCase(FreshCase):
    async def fresh(self, name=None, kind="damaged", prepare=None):
        loader, finish = self.start_fresh(name, kind, prepare)
        self.addAsyncCleanup(finish)
        smoke = mock.patch("subprocess.run", return_value=SMOKE_OK)
        smoke.start()
        self.addCleanup(smoke.stop)
        return loader

    async def updated(self):
        loader = await self.fresh()
        self.assertEqual((await loader.fy.loader_update({"confirm": True})).get("ok"), "framey")
        return loader


class CopiedMarkTests(CoreCase):
    """A person copies ~/framey under a name that Framey also uses for its leftovers."""

    NAMES = ("framey.new", "framey.aside", "framey.aside1", "framey.aside-mine")

    def copies_after_a_start(self, loader):
        copies = [loader.root.with_name(name) for name in self.NAMES]
        for copy in copies:
            shutil.copytree(loader.root, copy)
            (copy / "notes.txt").write_text("mine")
        loader.fy.recover()
        return [copy.name for copy in copies if (copy / "notes.txt").is_file()]

    async def test_a_copy_made_after_an_update_is_kept(self):
        loader = await self.updated()
        self.assertFalse((loader.root / ".framey-stage").exists())
        self.assertEqual(self.copies_after_a_start(loader), list(self.NAMES))

    async def test_a_copy_of_a_framey_that_still_has_the_old_mark_is_kept(self):
        loader = await self.updated()
        (loader.root / ".framey-stage").write_bytes(loader.fy.STAGE_MARK)
        self.assertEqual(self.copies_after_a_start(loader), list(self.NAMES))
        self.assertFalse((loader.root / ".framey-stage").exists(), "taken out at a start")

    async def test_a_copy_is_not_taken_for_the_replaced_version_because_of_an_old_note(self):
        loader = await self.updated()
        (loader.root / ".framey-traded").write_text(str(loader.root.stat().st_ino))
        self.assertEqual(self.copies_after_a_start(loader), list(self.NAMES))
        self.assertFalse((loader.root / ".framey-traded").exists(), "taken out at a start")

    async def test_framey_s_own_leftovers_are_still_removed(self):
        loader = await self.updated()
        left = [loader.root.with_name(name) for name in ("framey.new", "framey.aside")]
        for path in left:
            path.mkdir()
            (path / "framey.py").write_text("half")
            loader.fy.mark_stage(path)
        loader.fy.recover()
        self.assertEqual([path.name for path in left if path.exists()], [])


class LicenceTests(CoreCase):
    async def test_a_repair_of_the_layout_part_leaves_a_whole_framey(self):
        for kind in ("missing", "empty", "cut short"):
            with self.subTest(kind=kind):
                loader = await self.fresh("fy_core_layout.py", kind)
                self.assertEqual((await loader.fy.loader_update(REPAIR)).get("ok"), "framey")
                self.assertTrue((loader.root / "LICENSE").is_file())
                sys.modules.pop("fy_core_layout", None)
                loader.fy.MODS.pop("fy_core_layout", None)
                self.assertTrue(loader.fy.loader_ok(loader.root))


class WayOnTests(CoreCase):
    """Framey and its backup are both damaged."""

    async def damaged_twice(self, *only_in_backup):
        loader = await self.fresh()
        bak = loader.root.with_name("framey.bak")
        shutil.copytree(loader.root, bak)
        for name in only_in_backup:
            shutil.rmtree(loader.root / name)
        for copy in (loader.root, bak):
            (copy / "fy_net.py").write_text("")
        self.assertFalse(loader.fy.recover())
        return loader

    async def repaired(self, loader):
        reply = await loader.fy.loader_update(REPAIR)
        self.assertEqual(reply.get("ok"), "framey", reply)
        self.assertEqual(await loader.fy.loader_done(None), {"ok": True})
        self.assertTrue((loader.root / "plugins" / "sample" / "plugin.json").is_file())

    async def test_plugins_in_the_backup_come_home_and_repair_works(self):
        loader = await self.damaged_twice("plugins", "store")
        self.assertTrue((loader.root / "plugins" / "sample" / "plugin.json").is_file())
        await self.repaired(loader)
        self.assertFalse(loader.root.with_name("framey.before-framey").exists())

    async def test_a_backup_with_plugins_of_its_own_is_kept_and_repair_works(self):
        loader = await self.damaged_twice()
        await self.repaired(loader)
        kept = loader.root.with_name("framey.before-framey")
        self.assertTrue((kept / "plugins" / "sample" / "plugin.json").is_file())


class SayItTests(CoreCase):
    async def test_a_missing_or_empty_file_is_named_even_if_nothing_uses_it_yet(self):
        for name in (
            "fy_core_layout.py",
            "core-files.txt",
            "fy_rescue.py",
            "fy-rescue.js",
            "fy_media.py",
        ):
            for kind in ("missing", "empty"):
                with self.subTest(name=name, kind=kind):
                    loader = await self.fresh(name, kind)
                    await self.end(await self.running(loader.fy))
                    self.assertIn(name, loader.errors.getvalue())
                    self.assertIn(name, loader.fy.UNREPAIRED)

    async def test_a_whole_framey_says_nothing(self):
        loader = await self.fresh()
        await self.end(await self.running(loader.fy))
        self.assertIsNone(loader.fy.UNREPAIRED)


class LinkedFolderTests(LinkedCase):
    """What was beside a linked plugin is set aside. A .version file does not say who wrote it."""

    def notes(self):
        return sorted(p.read_text() for p in self.live.parent.rglob("notes.txt"))

    async def swap(self):
        self.fy.stage_swap("tool", self.fill, dest=self.live, keep=True)

    async def test_a_folder_with_its_own_version_file_survives_done(self):
        (self.live / ".version").write_text("1.0.0")
        (self.live / "notes.txt").write_text("mine")
        await self.swap()
        self.assertEqual(await self.loader.core("finish", "tool"), {"ok": "tool"})
        self.assertEqual(self.notes(), ["mine"])
        kept = self.live.with_name("tool.before-framey")
        self.assertEqual((kept / ".version").read_text(), "1.0.0")

    async def test_work_done_after_an_update_survives_the_next_ones(self):
        for n in range(3):
            (self.live / "notes.txt").write_text("edit %d" % n)
            await self.swap()
        self.assertEqual(await self.loader.core("finish", "tool"), {"ok": "tool"})
        self.assertEqual(self.notes(), ["edit 0", "edit 1", "edit 2"])

    async def test_going_back_keeps_the_version_that_was_replaced(self):
        await self.swap()
        (self.live / "notes.txt").write_text("written in the new version")
        self.assertEqual(await self.loader.core("rollback", "tool"), {"ok": "tool"})
        self.assertEqual(self.text(self.live), "live")
        self.assertEqual(self.notes(), ["written in the new version"])

    async def test_a_start_deletes_nothing_that_has_content(self):
        for name in (".old-tool", ".hold-tool", ".drop-tool", ".stage-tool", ".stage-tool.kept"):
            (self.beside(name, mark=True) / "notes.txt").write_text(name)
        self.fy.recover()
        self.fy.recover()
        self.assertEqual(len(self.notes()), 5)

    async def test_a_plugin_in_framey_s_own_folder_leaves_nothing_behind(self):
        live = self.loader.plugin("own", {"version": "1"})
        self.fy.stage_swap("own", self.fill, dest=live, keep=True)
        self.assertEqual(await self.loader.core("finish", "own"), {"ok": "own"})
        self.assertEqual(sorted(p.name for p in self.loader.plugins.iterdir()), ["own", "tool"])


if __name__ == "__main__":
    unittest.main()
