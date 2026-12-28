"""A linked plugin sits among a person's own folders. Framey removes only what it can prove it made."""

import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

NAMES = (".old-tool", ".hold-tool", ".stage-tool", ".drop-tool", ".stage-tool.kept")


class LinkedCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.live = self.loader.home / "work" / "tool"
        self.make(self.live, "live")
        (self.loader.plugins / "tool").symlink_to(self.live)

    def make(self, folder, text, mark=False):
        folder.mkdir(parents=True)
        (folder / "plugin.json").write_text(json.dumps({"id": "tool", "name": "Tool"}))
        (folder / "work.txt").write_text(text)
        if mark:
            (folder / ".version").write_text("1" * 40)
        return folder

    def beside(self, name, mark=False):
        return self.make(self.live.with_name(name), "mine", mark)

    def text(self, folder):
        return (folder / "work.txt").read_text()

    def fill(self, stage):
        self.make(stage, "new", mark=True)


class PersonsFolderTests(LinkedCase):
    async def test_starting_framey_leaves_every_folder_it_did_not_make(self):
        folders = [self.beside(name) for name in NAMES]
        self.fy.recover()
        self.assertEqual([self.text(f) for f in (self.live, *folders)], ["live"] + ["mine"] * 5)
        for name in NAMES:
            self.assertIn(name, self.loader.errors.getvalue())

    async def test_one_folder_left_alone_does_not_stop_the_rest_of_the_recovery(self):
        kept, spent = self.beside(".stage-tool"), self.beside(".drop-tool", mark=True)
        self.fy.recover()
        self.assertEqual(self.text(kept), "mine")
        self.assertFalse(spent.exists())

    async def test_a_folder_it_did_not_make_never_becomes_the_plugin(self):
        old = self.beside(".old-tool")
        self.live.rename(self.live.with_name("moved-away"))
        self.fy.recover()
        self.assertEqual(self.text(old), "mine")
        self.assertFalse(self.live.exists())

    async def test_a_swap_stops_before_it_moves_anything(self):
        for name in NAMES:
            if name in (".hold-tool", ".stage-tool.kept"):
                continue  # Only fy_updates uses these names, and it checks them itself.
            with self.subTest(name=name):
                folder = self.beside(name)
                with self.assertRaisesRegex(OSError, name + " .*did not make"):
                    self.fy.stage_swap("tool", self.fill, dest=self.live, keep=True)
                self.assertEqual((self.text(self.live), self.text(folder)), ("live", "mine"))
                folder.rename(folder.with_name("seen" + name))

    async def test_keep_this_version_leaves_it_and_says_why(self):
        old = self.beside(".old-tool")
        self.assertIn("did not make", (await self.loader.core("finish", "tool"))["error"])
        self.assertEqual(self.text(old), "mine")
        (old / ".version").write_text("1" * 40)
        drop = self.beside(".drop-tool")
        self.assertEqual(await self.loader.core("finish", "tool"), {"ok": "tool"})
        kept = self.live.with_name("tool.before-framey")
        self.assertEqual((self.text(drop), self.text(kept)), ("mine", "mine"))

    async def test_restore_neither_uses_nor_removes_it(self):
        old = self.beside(".old-tool")
        (self.live / ".version").write_text("1" * 40)
        self.assertFalse(self.fy.held("tool"), "Restore must not be offered")
        self.assertIn("error", await self.loader.core("rollback", "tool"))
        with self.assertRaisesRegex(OSError, "did not make"):
            self.fy.restore(self.live)
        self.assertEqual((self.text(self.live), self.text(old)), ("live", "mine"))

    async def test_restore_does_not_delete_a_plugin_folder_that_was_replaced_by_hand(self):
        self.beside(".old-tool", mark=True)
        self.assertIn("did not make", (await self.loader.core("rollback", "tool"))["error"])
        self.assertEqual(self.text(self.live), "live")


class FrameysFolderTests(LinkedCase):
    async def test_the_copy_an_update_keeps_is_known_as_framey_s_own(self):
        self.fy.stage_swap("tool", self.fill, dest=self.live, keep=True)
        old = self.live.with_name(".old-tool")
        self.assertEqual((self.text(self.live), self.text(old)), ("new", "live"))
        self.fy.stage_swap("tool", self.fill, dest=self.live, keep=True)
        self.assertEqual(self.text(old), "new")
        self.assertEqual(await self.loader.core("finish", "tool"), {"ok": "tool"})
        self.assertFalse(old.exists())

    async def test_that_copy_can_be_restored(self):
        self.fy.stage_swap("tool", self.fill, dest=self.live, keep=True)
        self.assertEqual(await self.loader.core("rollback", "tool"), {"ok": "tool"})
        self.assertEqual(self.text(self.live), "live")
        left = {p.name: self.text(p) for p in self.live.parent.iterdir()}
        self.assertEqual(left, {"tool": "live", "tool.before-framey": "new"})

    async def test_a_removal_that_was_cut_off_is_finished_at_the_next_start(self):
        spent = self.live.with_name(".drop-tool")
        spent.mkdir()
        (spent / ".version").write_text("1" * 40)
        self.fy.recover()
        self.assertFalse(spent.exists())


class CutUpdateTests(LinkedCase):
    async def test_an_empty_leftover_of_a_cut_does_not_block_the_next_swap(self):
        for name in (".stage-tool", ".drop-tool"):
            self.live.with_name(name).mkdir()
        self.fy.stage_swap("tool", self.fill, dest=self.live, keep=True)
        self.assertEqual(self.text(self.live), "new")
        self.live.with_name(".stage-tool").mkdir()
        self.fy.recover()
        self.assertFalse(self.live.with_name(".stage-tool").exists())

    async def test_a_start_after_a_cut_update_brings_the_set_aside_copy_back(self):
        for live, held, expected in (
            (True, (".hold-tool",), {"tool": "live", ".old-tool": ".hold-tool"}),
            (
                True,
                (".hold-tool", ".old-tool"),
                {"tool": "live", ".old-tool": ".hold-tool", "tool.before-framey": ".old-tool"},
            ),
            (False, (".hold-tool", ".old-tool"), {"tool": ".old-tool", ".hold-tool": ".hold-tool"}),
            (False, (".hold-tool",), {"tool": ".hold-tool"}),
            (
                True,
                (".stage-tool.kept", ".old-tool"),
                {
                    "tool": "live",
                    ".old-tool": ".old-tool",
                    "tool.kept.before-framey": ".stage-tool.kept",
                },
            ),
        ):
            with self.subTest(live=live, held=held):
                for folder in list(self.live.parent.iterdir()):
                    H.shutil.rmtree(folder)
                if live:
                    self.make(self.live, "live", mark=True)
                for name in held:
                    self.make(self.live.with_name(name), name, mark=True)
                self.fy.recover()
                found = {p.name: self.text(p) for p in self.live.parent.iterdir()}
                self.assertEqual(found, expected)


class LoaderBackupTests(LinkedCase):
    """framey.bak is a name a person may have used for a copy of their own."""

    async def test_neither_repair_nor_done_removes_a_folder_framey_did_not_make(self):
        bak = self.fy.sib(".bak")
        bak.mkdir()
        (bak / "notes.txt").write_text("mine")
        reply = await self.fy.loader_update({"repair": True})
        self.assertIn("did not make", reply["error"])
        self.assertIn("did not make", (await self.fy.loader_done(None))["error"])
        self.assertEqual((bak / "notes.txt").read_text(), "mine")


class RestoreTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_protected_plugin_can_go_back_to_a_prerelease(self):
        loader = H.Loader()
        self.addAsyncCleanup(loader.close)
        fy, part = loader.fy, {"installed": "/etc/made-up/.version", "helper": "/etc/made-up/h"}
        live = loader.plugin("tool", {"version": "1.2.0", "privileged": part})
        old = live.with_name(".old-tool")
        old.mkdir()
        (old / "plugin.json").write_text(
            json.dumps({"id": "tool", "name": "T", "version": "1.2.0-rc.1", "privileged": part})
        )
        fy.marker = lambda p: "1.2.0-rc.1"
        self.assertEqual(await loader.core("rollback", "tool"), {"ok": "tool"})
        self.assertEqual(fy.manifest(live)["version"], "1.2.0-rc.1")


if __name__ == "__main__":
    unittest.main()
