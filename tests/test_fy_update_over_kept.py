"""An update may start while the version before the last one is still kept, and it goes last of all.

Whatever fails, and whenever the power goes, one Framey runs and "Go back a version" works. These tests
run the real update, start-up repair and buttons. Only the check that a copy starts is replaced.
"""

import contextlib
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H
from over_kept import HELD, NEXT, RUNNING, Case, PowerCut


class OverAKeptCopyTests(Case):
    async def test_an_update_and_a_picked_version_replace_the_kept_copy_with_the_running_one(self):
        for method, arg in (
            ("loader_update", {"confirm": True}),
            ("ver_install", {"id": "_loader", "tag": "v9.0.0", "confirm": True}),
        ):
            with self.subTest(method):
                await self.asyncSetUp()
                reply = await self.loader.core(method, arg)
                self.assertEqual(reply, {"ok": "framey", "tag": "v9.0.0", "restart": True})
                self.assertEqual(await self.loader.core("loader"), {"commit": NEXT[:7], "kept": True})
                self.assertEqual(self.version(self.bak), RUNNING)
                self.assertEqual({p.name for p in self.root.parent.glob("framey*")}, {"framey", "framey.bak"})
                self.assertFalse((self.root / ".framey-stage").exists())
                self.assertEqual(await self.one_runs_and_going_back_works(), NEXT)

    async def test_the_question_about_an_older_version_costs_nothing(self):
        self.serve(tag="v0.0.1")
        before = self.tree(self.bak)
        self.assertIn("confirm", await self.loader.core("loader_update"))
        self.assertEqual(self.tree(self.bak), before)

    async def test_a_failure_leaves_the_running_version_and_the_kept_copy(self):
        broken = {**H.full_tree(), "fy_state.py": "def broken(:\n"}
        less = {k: v for k, v in H.full_tree().items() if k != "fy_updates.py"}

        def full_disk(real=Path.write_bytes):
            def write(path, data):
                if path.name == "fy_net.py":
                    raise OSError(28, "No space left on device")
                return real(path, data)

            return mock.patch.object(Path, "write_bytes", write)

        def no_move(what, to, real=os.rename):
            def rename(source, target):
                if Path(source).name == what and Path(target) == to:
                    raise OSError(5, "Input/output error")
                return real(source, target)

            return mock.patch.object(os, "rename", rename)

        @contextlib.contextmanager
        def no_swap():
            part = self.fy.use("fy_unfinished_install")
            with mock.patch.object(part, "trade_places", lambda a, b: False), no_move("framey.new", self.root):
                yield

        for name, change in {
            "no answer": lambda: mock.patch.object(self.fy, "archive", side_effect=OSError("cut off")),
            "not a zip": lambda: self.loader.net.archive("chaosfox26", "framey", NEXT, b"half a zip"),
            "damaged": lambda: self.serve(broken),
            "incomplete": lambda: self.serve(less),
            "does not start": lambda: mock.patch.object(self.fy, "starts", lambda copy: copy != self.new),
            "full disk": full_disk,
            "moving the store": lambda: no_move("store", self.root / "store"),
            "the replaced version's new name": lambda: no_move("framey.new", self.bak),
            "the only way on a disk that cannot swap": no_swap,
        }.items():
            with self.subTest(name):
                await self.asyncSetUp()
                before = self.tree(self.root), self.tree(self.bak)
                with change() or contextlib.nullcontext():
                    reply = await self.fy.loader_update({"confirm": True})
                self.assertIn("error", reply)
                self.assertNotIn("Finish the previous", reply["error"])
                after = self.tree(self.root), self.tree(self.bak)
                after[1].pop(".framey-stage", None)  # Only says that Framey made this copy.
                self.assertEqual(after, before)
                self.assertFalse(self.new.exists())
                self.assertEqual(await self.one_runs_and_going_back_works(), RUNNING)

    async def test_a_repair_that_fails_deletes_no_damaged_copy_before_the_new_one_is_ready(self):
        (self.bak / "fy_net.py").unlink()
        (self.root / "fy_files.py").unlink()
        before = self.tree(self.bak)
        with mock.patch.object(self.fy, "archive", side_effect=OSError("cut off")):
            self.assertIn("cut off", (await self.fy.loader_update({"repair": True}))["error"])
        self.assertEqual(self.tree(self.bak), before)
        self.assertEqual((await self.fy.loader_update({"repair": True})).get("ok"), "framey")
        self.assertTrue(self.fy.loader_ok(self.root))
        self.plugins_are_home()


class UndeletableTests(Case):
    """Something in the kept copy cannot be deleted, such as a folder an administrator's command left."""

    KINDS = "a folder in it", "all of it"

    def lock(self, kind):
        inside = self.bak / "__pycache__"
        inside.mkdir()
        (inside / "left.pyc").write_bytes(b"left")
        locked = inside if kind == "a folder in it" else self.bak
        locked.chmod(0o555)

        def unlock():
            for path in self.root.parent.glob("framey*"):
                path.chmod(0o755)
                if (path / "__pycache__").is_dir():
                    (path / "__pycache__").chmod(0o755)

        self.addCleanup(unlock)

    async def test_the_update_works_and_so_do_the_next_one_and_the_buttons(self):
        for kind in self.KINDS:
            with self.subTest(kind):
                await self.asyncSetUp()
                self.lock(kind)
                for repair in ({"confirm": True}, {"repair": True, "confirm": True}):
                    (self.root / ".version").write_text(RUNNING)
                    if "repair" in repair:
                        (self.bak / "fy_net.py").unlink()  # Or Repair offers to go back instead.
                    self.assertEqual((await self.fy.loader_update(repair)).get("ok"), "framey")
                    self.assertEqual(self.version(self.bak), RUNNING)
                    self.assertFalse(self.fy.recover())
                self.assertIsNone(self.fy.UNREPAIRED)
                self.assertEqual(await self.one_runs_and_going_back_works(), NEXT)

    async def test_keep_this_version_really_removes_it_from_the_window(self):
        self.lock("a folder in it")
        self.assertEqual(await self.fy.loader_done(None), {"ok": True})
        self.assertFalse((await self.loader.core("loader"))["kept"])

    async def test_after_a_power_cut_the_plugins_come_home(self):
        for kind in self.KINDS:
            allowed = 0
            while not await self.cut_right_after_the_swap(allowed):
                allowed += 1
            for later in range(4):
                with self.subTest(kind, later=later):
                    await self.asyncSetUp()
                    self.lock(kind)
                    with PowerCut(allowed + later, self.fy) as power:
                        await self.fy.install_loader("v9.0.0", NEXT)
                    self.assertTrue(power.cut)
                    self.fy.recover()
                    self.assertIsNone(self.fy.UNREPAIRED)
                    self.assertEqual(await self.one_runs_and_going_back_works(), NEXT)


class CopiesThatAreNotOursTests(Case):
    async def test_a_checkout_or_a_copy_with_plugins_stops_the_update_and_stays(self):
        for name in (".git", *HELD):
            with self.subTest(name):
                await self.asyncSetUp()
                (self.bak / name).mkdir()
                (self.bak / name / "mine.txt").write_text("my work")
                before = self.tree(self.root), self.tree(self.bak)
                self.assertIn("error", await self.fy.loader_update({"confirm": True}))
                self.assertEqual((self.tree(self.root), self.tree(self.bak)), before)

    async def test_a_copy_framey_did_not_install_or_cannot_guard_is_kept_under_another_name(self):
        for why in ("put there by hand", "no lock to check"):
            with self.subTest(why):
                await self.asyncSetUp()
                (self.bak / "notes.txt").write_text("my work")
                change = contextlib.nullcontext()
                if why == "put there by hand":
                    (self.bak / ".version").unlink()
                else:
                    change = mock.patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.loader.base / "missing"))
                with change:
                    self.assertEqual((await self.fy.loader_update({"confirm": True})).get("ok"), "framey")
                kept = self.root.with_name("framey.before-framey")
                self.assertEqual((kept / "notes.txt").read_text(), "my work")
                self.assertEqual(await self.one_runs_and_going_back_works(), NEXT)

    async def test_it_also_works_where_two_folders_cannot_trade_places(self):
        for why in ("the disk cannot", "the part is missing"):
            with self.subTest(why):
                await self.asyncSetUp()
                part = self.fy.use("fy_unfinished_install")
                change = mock.patch.object(part, "trade_places", lambda a, b: False)
                if why == "the part is missing":
                    change = mock.patch.dict(self.fy.MODS, fy_unfinished_install=None)
                with change:
                    self.assertEqual((await self.fy.loader_update({"confirm": True})).get("ok"), "framey")
                self.assertEqual(await self.one_runs_and_going_back_works(), NEXT)


if __name__ == "__main__":
    unittest.main()
