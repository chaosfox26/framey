"""Framey never deletes a person's own work: a git checkout, or a copy it cannot prove it made."""

import json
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
MARK = b"framey-update-stage-v1\n"


class WorkCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy, self.root = self.loader.fy, self.loader.root
        self.bak = self.fy.sib(".bak")
        run = mock.patch("subprocess.run", return_value=SMOKE_OK)
        run.start()
        self.addCleanup(run.stop)

    def work_in(self, folder, git=True):
        """Unsaved work, in a checkout or in a plain folder."""
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "unsaved.txt").write_text("my work")
        if git:
            (folder / ".git").mkdir()
            (folder / ".git" / "HEAD").write_text("ref: refs/heads/mine\n")
        return folder

    def works_found(self):
        """Every folder that still holds the unsaved work, with its .git."""
        return sorted(
            str(p.parent.relative_to(self.loader.home))
            for p in self.loader.home.rglob("unsaved.txt")
            if p.read_text() == "my work"
        )

    def git_found(self):
        return len(list(self.loader.home.rglob(".git/HEAD")))


class FrameyFolderTests(WorkCase):
    def back_up(self):
        shutil.copytree(self.root, self.bak, ignore=shutil.ignore_patterns("plugins", "store"))

    def list_a_new_file(self):
        source = (self.root / "framey.py").read_text()
        added = source.replace('"fy_dev.py",', '"fy_dev.py", "fy_new.py",', 1)
        self.assertNotEqual(source, added)
        (self.root / "framey.py").write_text(added)

    async def test_a_start_never_replaces_a_checkout(self):
        self.back_up()
        self.work_in(self.root)
        self.list_a_new_file()
        self.assertFalse(self.fy.recover())
        self.assertEqual((self.works_found(), self.git_found()), (["framey"], 1))
        self.assertIn("checkout", self.loader.errors.getvalue())

    async def test_a_start_keeps_a_copy_that_was_put_there_by_hand(self):
        """Such a copy has no .version file. Framey may step back from it, but not delete it."""
        self.back_up()
        self.work_in(self.root, git=False)
        (self.root / ".version").unlink()
        (self.root / "fy_net.py").unlink()
        self.assertTrue(self.fy.recover())
        self.assertTrue((self.root / "fy_net.py").is_file())
        self.fy.recover()
        self.assertEqual(self.works_found(), ["framey.aside"])

    async def test_that_copy_is_still_kept_after_it_was_a_backup(self):
        package = H.mkzip(H.full_tree(), top="x")
        self.loader.net.archive("chaosfox26", "framey", NEXT, package)
        self.work_in(self.root, git=False)
        (self.root / ".version").unlink()
        self.assertEqual((await self.fy.install_loader("v9.0.0", NEXT)).get("ok"), "framey")
        self.assertEqual((await self.fy.loader_roll(None)).get("ok"), "framey")
        self.back_up()
        (self.root / "fy_net.py").unlink()
        self.assertTrue(self.fy.recover())
        self.fy.recover()
        self.assertIn("framey.aside", self.works_found())

    async def test_done_and_repair_keep_a_checkout_that_an_update_set_aside(self):
        self.loader.net.json("chaosfox26/framey/releases/latest", {"tag_name": "v9.0.0"})
        self.loader.net.commit("chaosfox26", "framey", "v9.0.0", NEXT)
        package = H.mkzip(H.full_tree(), top="x")
        self.loader.net.archive("chaosfox26", "framey", NEXT, package)
        self.work_in(self.root)
        self.assertEqual((await self.fy.install_loader("v9.0.0", NEXT)).get("ok"), "framey")
        self.assertEqual(self.works_found(), ["framey.bak"])
        self.assertIn("error", await self.fy.loader_done(None))
        (self.bak / "fy_net.py").unlink()
        self.assertIn("error", await self.fy.loader_done(None))
        self.assertIn("error", await self.fy.loader_update({"repair": True, "confirm": True}))
        self.assertEqual((self.works_found(), self.git_found()), (["framey.bak"], 1))

    async def test_use_previous_version_keeps_the_checkout_it_replaces(self):
        self.back_up()
        self.work_in(self.root)
        self.assertEqual((await self.fy.loader_roll(None)).get("ok"), "framey")
        self.fy.recover()
        self.assertEqual((self.works_found(), self.git_found()), (["framey.aside"], 1))

    async def test_a_checkout_under_a_leftover_name_is_kept_even_with_framey_s_mark(self):
        for name in ("framey.new", "framey.aside", "framey.aside3"):
            (self.work_in(self.loader.home / name) / ".framey-stage").write_bytes(MARK)
        self.fy.recover()
        self.assertIn("error", await self.fy.install_loader("v9.0.0", NEXT))
        self.assertEqual(self.git_found(), 3)


class PluginFolderTests(WorkCase):
    def plugin(self, folder, version="1.0.0"):
        folder.mkdir(parents=True, exist_ok=True)
        meta = {"id": "tool", "name": "Tool", "version": version}
        (folder / "plugin.json").write_text(json.dumps(meta))
        (folder / "main.js").write_text("1")
        return folder

    def fill(self, stage):
        (self.plugin(stage, "2.0.0") / ".version").write_text("1" * 40)

    async def test_a_checkout_in_the_plugins_folder_is_never_replaced_or_removed(self):
        self.work_in(self.plugin(self.loader.plugins / "tool"))
        for keep in (True, False):
            with self.assertRaisesRegex(OSError, "git checkout"):
                self.fy.stage_swap("tool", self.fill, keep=keep)
        self.assertIn(
            "git checkout", (await self.loader.core("uninstall", {"id": "tool"}))["error"]
        )
        self.plugin(self.loader.plugins / ".old-tool")
        self.assertIn("git checkout", (await self.loader.core("rollback", "tool"))["error"])
        self.fy.recover()
        self.assertEqual((self.works_found(), self.git_found()), (["framey/plugins/tool"], 1))

    async def test_a_linked_checkout_is_never_replaced(self):
        live = self.work_in(self.plugin(self.loader.home / "work" / "tool"))
        (live / ".version").write_text("1" * 40)
        (self.loader.plugins / "tool").symlink_to(live)
        with self.assertRaisesRegex(OSError, "git checkout"):
            self.fy.stage_swap("tool", self.fill, dest=live, keep=True)
        self.assertEqual((self.works_found(), self.git_found()), (["work/tool"], 1))

    async def test_a_start_keeps_a_checkout_under_any_leftover_name(self):
        live = self.plugin(self.loader.home / "work" / "tool")
        (self.loader.plugins / "tool").symlink_to(live)
        names = [".old-", ".stage-", ".drop-", ".hold-"]
        for kind in names:
            self.plugin(self.work_in(self.loader.plugins / (kind + "other")))
            made = self.plugin(self.work_in(live.with_name(kind + "tool")))
            (made / ".version").write_text("1" * 40)
        self.plugin(self.loader.plugins / "other")
        for _ in range(2):
            self.fy.recover()
        self.assertEqual((len(self.works_found()), self.git_found()), (8, 8))

    async def test_uninstall_keeps_a_checkout_under_a_leftover_name(self):
        self.plugin(self.loader.plugins / "tool")
        self.plugin(self.work_in(self.loader.plugins / ".old-tool"))
        await self.loader.core("uninstall", {"id": "tool"})
        self.assertEqual(self.git_found(), 1)

    async def test_a_person_s_own_linked_folder_survives_every_later_update(self):
        live = self.work_in(self.plugin(self.loader.home / "work" / "tool"), git=False)
        (self.loader.plugins / "tool").symlink_to(live)
        for _ in range(3):
            self.fy.stage_swap("tool", self.fill, dest=live, keep=True)
        self.assertEqual(await self.loader.core("finish", "tool"), {"ok": "tool"})
        self.assertEqual(self.works_found(), ["work/tool.before-framey"])
        self.assertIn("tool.before-framey", self.loader.errors.getvalue())

    async def test_installing_a_store_copy_leaves_its_checkout_data_out(self):
        self.work_in(self.plugin(self.root / "store" / "tool"))
        self.assertEqual(await self.loader.core("add", "tool"), {"ok": "tool"})
        self.assertFalse((self.loader.plugins / "tool" / ".git").exists())
        self.assertEqual(self.git_found(), 1)


if __name__ == "__main__":
    unittest.main()
