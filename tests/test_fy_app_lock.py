"""Framey and the Framey App never move or delete each other's folders at the same moment.

The App's third review lost a person's plugins this way: the App tidied up while Framey went back to
its previous version. These tests run the real repair and the real buttons. Only the check that a copy
starts is replaced.
"""

import contextlib
import fcntl
import os
import shutil
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

FOLDERS = ("plugins", "store")
SHA = "c" * 40
DONE = {"ok": "framey", "restart": True}


@contextlib.contextmanager
def app_working():
    """Holds the App's lock as its own script does. Raises BlockingIOError if Framey has it."""
    with open(Path(os.environ["XDG_RUNTIME_DIR"]) / "framey-app.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class Case(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy, self.root = self.loader.fy, self.loader.root
        self.bak = self.root.with_name("framey.bak")
        self.loader.plugin("mine")
        (self.root / "store" / "kept.txt").write_text("mine")
        shutil.copytree(self.root, self.bak, ignore=shutil.ignore_patterns(*FOLDERS))
        (self.bak / "older.txt").write_text("from the backup")
        self.patch(self.fy, "starts", lambda _: True)
        self.patch(self.fy, "APP_WAIT", 0.3, create=True)

    def patch(self, *a, **k):
        patch = mock.patch.object(*a, **k)
        patch.start()
        self.addCleanup(patch.stop)

    def damage(self):
        (self.root / "fy_net.py").unlink()

    def without_the_repair_part(self):
        self.fy.MODS.pop("fy_unfinished_install", None)
        patch = mock.patch.dict(sys.modules, fy_unfinished_install=None)
        patch.start()
        self.addCleanup(patch.stop)

    def halfway_back(self, act):
        """Runs ACT in the moment the review found: the plugins are in the backup, nothing is renamed."""
        real = self.fy.mark_stage

        def mark(path):
            real(path)
            if path == self.root:
                self.assertTrue((self.bak / "plugins" / "mine").is_dir())
                act()

        self.patch(self.fy, "mark_stage", mark)

    def app_tidies(self):
        """The App's settle: whatever Framey does not have comes home from the backup."""
        for name in FOLDERS:
            (self.root / name).mkdir(exist_ok=True)
            for entry in (self.bak / name).iterdir():
                entry.rename(self.root / name / entry.name)

    def serve_the_newest(self):
        net = self.loader.net
        net.json("chaosfox26/framey/releases/latest", {"tag_name": "v9.0.0", "body": ""})
        net.commit("chaosfox26", "framey", "v9.0.0", SHA)
        net.archive("chaosfox26", "framey", SHA, H.mkzip(H.full_tree(), top="framey-" + SHA))

    def tree(self):
        found = self.root.parent.glob("framey*/**/*")
        return {str(p.relative_to(self.root.parent)) for p in found if "__pycache__" not in p.parts}

    def is_home(self):
        return (self.root / "plugins/mine/plugin.json").is_file() and (self.root / "store/kept.txt").is_file()

    def is_back(self):
        return (self.root / "older.txt").is_file() and (self.root / "fy_net.py").is_file()


class GoingBackTests(Case):
    """The repair at start, and Use previous version."""

    async def go_back(self, how):
        if how == "start":
            self.damage()
            return self.assertTrue(self.fy.recover())
        self.assertEqual((await self.fy.loader_roll(None)).get("ok"), "framey")

    async def test_the_app_is_kept_out_for_the_whole_move(self):
        for how in ("start", "button", "start without the repair part"):
            with self.subTest(how):
                self.setUp()
                if "without" in how:
                    self.without_the_repair_part()
                seen = []

                def app_tries():
                    try:
                        with app_working():
                            seen.append("got in")
                    except BlockingIOError:
                        seen.append("kept out")

                self.halfway_back(app_tries)
                await self.go_back(how.split()[0])
                self.assertEqual(seen, ["kept out"])
                self.assertTrue(self.is_home() and self.is_back())
                app_tries()
                self.assertEqual(seen, ["kept out", "got in"])

    async def test_an_older_app_that_knows_no_lock_costs_nobody_their_plugins(self):
        for how in ("start", "button"):
            with self.subTest(how):
                self.setUp()
                self.halfway_back(self.app_tidies)
                await self.go_back(how)
                self.assertTrue(self.is_home() and self.is_back())

    async def test_without_a_lock_to_check_it_moves_but_deletes_nothing(self):
        for how in ("start", "button"):
            with self.subTest(how):
                self.setUp()
                self.damage()
                (self.root / "notes.txt").write_text("in the damaged copy")
                with mock.patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.loader.base / "missing")):
                    if how == "start":
                        self.assertTrue(self.fy.recover())
                    else:
                        self.assertEqual((await self.fy.loader_roll(None)).get("ok"), "framey")
                self.assertTrue(self.is_home() and self.is_back())
                self.assertTrue(self.root.with_name("framey.aside").joinpath("notes.txt").is_file())


class AppAtWorkTests(Case):
    def test_a_damaged_framey_waits_a_limited_time_and_then_says_why(self):
        for part in ("whole", "without the repair part"):
            with self.subTest(part):
                self.setUp()
                if part != "whole":
                    self.without_the_repair_part()
                self.damage()
                before, began = self.tree(), time.monotonic()
                with app_working():
                    self.assertFalse(self.fy.recover())
                self.assertLess(time.monotonic() - began, 10)
                self.assertEqual(self.tree(), before)
                self.assertIn("Framey App", self.fy.UNREPAIRED)
                self.assertTrue(self.fy.recover())
                self.assertTrue(self.is_home() and self.is_back())

    def test_it_repairs_itself_when_the_app_is_done_in_time(self):
        self.fy.APP_WAIT = 20
        self.damage()
        holds, done = threading.Event(), threading.Event()

        def app():
            with app_working():
                holds.set()
                done.wait(5)

        worker = threading.Thread(target=app)
        worker.start()
        holds.wait(5)
        threading.Timer(0.3, done.set).start()
        self.assertTrue(self.fy.recover())
        worker.join()
        self.assertTrue(self.is_home() and self.is_back())

    def test_a_healthy_framey_does_not_wait(self):
        self.fy.APP_WAIT = 20
        before, began = self.tree(), time.monotonic()
        with app_working():
            self.assertFalse(self.fy.recover())
        self.assertLess(time.monotonic() - began, 10)
        self.assertEqual(self.tree(), before)
        self.assertIsNone(self.fy.UNREPAIRED)

    async def test_no_button_moves_or_deletes_a_copy(self):
        for name, arg in (("loader_roll", None), ("loader_done", None), ("loader_update", {"repair": True})):
            with self.subTest(name):
                self.setUp()
                if name == "loader_update":
                    (self.bak / "fy_net.py").unlink()  # Repair would clear a damaged backup away.
                before = self.tree()
                with app_working():
                    self.assertIn("Framey App", (await getattr(self.fy, name)(arg)).get("error", ""))
                self.assertEqual(self.tree(), before)

    def test_leftovers_of_going_back_stay_while_the_app_works(self):
        aside = self.root.with_name("framey.aside")
        aside.mkdir()
        self.fy.mark_stage(aside)
        with app_working():
            self.fy.recover()
            self.assertTrue(aside.exists())
        self.fy.recover()
        self.assertFalse(aside.exists())


class DeletingACopyTests(Case):
    def test_a_copy_that_holds_plugins_or_a_store_is_kept_whole(self):
        for name in FOLDERS:
            with self.subTest(name):
                self.setUp()
                (self.bak / name).mkdir()
                before = self.tree()
                self.fy.clear_stage(self.bak)
                self.assertEqual(self.tree(), before)

    def test_plugins_that_arrive_while_it_deletes_are_kept(self):
        real = self.fy.rmtree

        def rmtree(path):
            real(path)
            (self.bak / "plugins" / "late").mkdir(parents=True, exist_ok=True)

        with mock.patch.object(self.fy, "rmtree", rmtree):
            self.fy.clear_stage(self.bak)
        self.assertTrue((self.bak / "plugins" / "late").is_dir())

    async def test_done_and_repair_delete_nothing_when_the_lock_cannot_be_checked(self):
        for button in ("Done", "Repair"):
            with self.subTest(button):
                self.setUp()
                if button == "Repair":
                    (self.bak / "fy_net.py").unlink()
                with mock.patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.loader.base / "missing")):
                    if button == "Done":
                        self.assertEqual(await self.fy.loader_done(None), {"ok": True})
                    else:
                        self.serve_the_newest()
                        self.assertEqual((await self.fy.loader_update({"repair": True})).get("ok"), "framey")
                        self.assertFalse((self.bak / "older.txt").exists())
                        shutil.rmtree(self.bak)  # The copy that the repair replaced.
                self.assertFalse(self.bak.exists())
                self.assertTrue(self.root.with_name("framey.before-framey").joinpath("older.txt").is_file())


class WithoutTheLockPartTests(Case):
    """framey.py asks fy_app_lock for the lock, and must repair, go back and update without it."""

    def setUp(self):
        super().setUp()
        (self.root / "fy_app_lock.py").unlink()
        (self.root / "notes.txt").write_text("in the damaged copy")
        self.fy.MODS.pop("fy_app_lock", None)
        gone = mock.patch.dict(sys.modules, fy_app_lock=None)
        gone.start()
        self.addCleanup(gone.stop)

    async def test_it_repairs_goes_back_and_updates_but_deletes_nothing_it_moved(self):
        for how in ("start", "button", "update"):
            with self.subTest(how):
                self.setUp()
                if how == "start":
                    self.assertTrue(self.fy.recover())
                elif how == "button":
                    self.assertEqual(await self.fy.loader_roll(None), DONE)
                else:
                    shutil.rmtree(self.bak)
                    self.serve_the_newest()
                    reply = await self.fy.loader_update({"repair": True})
                    self.assertEqual(reply, {**DONE, "tag": "v9.0.0"})
                self.assertTrue(self.is_home())
                self.assertTrue((self.root / "fy_app_lock.py").is_file())
                kept = [p for p in self.root.parent.glob("framey.*") if (p / "notes.txt").is_file()]
                self.assertEqual(len(kept), 1)

    async def test_plugins_of_a_cut_off_install_wait_for_the_repair_and_the_person_is_told(self):
        shutil.rmtree(self.bak)
        parked = self.root.with_name("framey.next")
        parked.mkdir()
        shutil.copy(self.root / "framey.py", parked)
        (parked / ".version").write_text("b" * 40)
        for name in FOLDERS:
            (self.root / name).rename(parked / name)
        self.assertFalse(self.fy.recover())
        self.assertIn("your plugins are still in framey.next", self.fy.UNREPAIRED)
        self.assertTrue((parked / "plugins" / "mine").is_dir())
        del sys.modules["fy_app_lock"], self.fy.MODS["fy_app_lock"]  # Repaired.
        self.assertFalse(self.fy.recover())
        self.assertTrue(self.is_home())

    async def test_a_healthy_framey_starts_without_it(self):
        shutil.rmtree(self.bak)
        self.assertFalse(self.fy.recover())
        self.assertEqual(self.fy.damaged(), [])
        self.assertIsNone(self.fy.UNREPAIRED)


class WithoutTheGitHubPartTests(Case):
    async def test_framey_starts_and_updates_itself_without_fy_github(self):
        for arg in ({"repair": True}, {"confirm": True}):
            with self.subTest(arg):
                self.setUp()
                shutil.rmtree(self.bak)
                self.serve_the_newest()
                self.fy.MODS["fy_github"] = None
                self.assertFalse(self.fy.recover())
                self.assertEqual(self.fy.damaged(), [])
                self.assertEqual((await self.fy.loader_update(arg)).get("ok"), "framey")
                self.assertTrue(self.is_home())


if __name__ == "__main__":
    unittest.main()
