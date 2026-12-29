"""The way back to Framey 1.0.1: people who come from it get it back from every place that offers it.

Framey 1.0.1 starts its whole service as soon as it is loaded, so these tests only ever read its files.
"""

import asyncio
import hashlib
import os
import shutil
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fixtures" / "j"))

from over_kept import HELD, OLDER, RUNNING, Case, PowerCut

RELEASED = "bf80954"
FILES = ("framey.py", "inject.js", "bar.js", "icon.svg")
BACK = {"ok": "framey", "restart": True}


class FirstCase(Case):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        shutil.rmtree(self.bak)
        never = mock.patch.object(self.fy, "starts", side_effect=AssertionError("1.0.1 was loaded"))
        never.start()
        self.addCleanup(never.stop)
        flush = mock.patch.object(self.fy, "sync_disk", mock.AsyncMock())  # The whole headset waits for it.
        self.flushed = flush.start()
        self.addCleanup(flush.stop)
        self.stored = {name: (self.root / "first" / (name + ".txt")).read_bytes() for name in FILES}

    def is_first(self, folder):
        return all((folder / name).read_bytes() == data for name, data in self.stored.items())

    def only_framey_is_left(self, *others):
        found = {p.name for p in self.root.parent.glob("framey*")}
        self.assertEqual(found, {"framey", *others})

    def first_as_backup(self):
        """What the released App leaves when its own last step fails."""
        self.bak.mkdir()
        for name, data in self.stored.items():
            (self.bak / name).write_bytes(data)
        (self.bak / ".version").write_text(OLDER)


class StoredCopyTests(FirstCase):
    async def test_the_four_files_are_exactly_the_released_ones(self):
        repo = HERE.parent
        if subprocess.run(["git", "-C", repo, "cat-file", "-e", RELEASED], capture_output=True).returncode:
            self.skipTest("this copy has no history to compare with")
        for name in FILES:
            show = ["git", "-C", repo, "show", RELEASED + ":" + name]
            released = subprocess.run(show, capture_output=True, check=True).stdout
            self.assertEqual((repo / "first" / (name + ".txt")).read_bytes(), released, name)

    async def test_nothing_in_the_folder_can_be_started_or_imported_by_its_name(self):
        self.assertEqual({p.suffix for p in (HERE.parent / "first").iterdir()}, {".txt"})

    async def test_every_file_is_checked_against_its_own_fingerprint(self):
        part = self.fy.use("fy_from_first")
        self.assertEqual(part.FILES, {n: hashlib.sha256(d).hexdigest() for n, d in self.stored.items()})
        self.assertTrue(part.whole(self.root))
        for name in FILES:
            stored = self.root / "first" / (name + ".txt")
            for damage in (b"", self.stored[name][:-1], self.stored[name] + b"\n"):
                stored.write_bytes(damage)
                self.assertFalse(part.whole(self.root), name)
            stored.unlink()
            self.assertFalse(part.whole(self.root), name)
            stored.write_bytes(self.stored[name])


class OfferTests(FirstCase):
    async def test_it_is_offered_while_there_is_no_working_newer_copy(self):
        offered = {"commit": RUNNING[:7], "kept": False, "first": "1.0.1"}
        self.assertEqual(await self.loader.core("loader"), offered)
        self.first_as_backup()
        self.assertEqual(await self.loader.core("loader"), {**offered, "kept": True})

    async def test_a_working_copy_of_a_newer_framey_always_comes_first(self):
        shutil.copytree(self.root, self.bak, ignore=shutil.ignore_patterns(*HELD, "__pycache__"))
        self.assertEqual(await self.loader.core("loader"), {"commit": RUNNING[:7], "kept": True})
        self.assertIn("error", await self.loader.core("loader_roll", "first"))
        self.assertEqual(self.version(self.root), RUNNING)

    async def test_a_kept_copy_is_read_whole_once_and_again_when_it_changed(self):
        """Reading it takes a tenth of a second, and the repair card asks every five seconds."""
        shutil.copytree(self.root, self.bak, ignore=shutil.ignore_patterns(*HELD, "__pycache__"))
        rescue = self.fy.use("fy_rescue")
        with mock.patch.object(self.fy, "loader_ok", wraps=self.fy.loader_ok) as full:
            for _ in range(3):
                self.assertNotIn("first", await self.loader.core("loader"))
                self.assertIn('"previous": true', rescue.show(self.fy.host, "", "k" * 32))
            self.assertEqual(full.call_count, 1)
            (self.bak / "framey.py").write_text("(")
            self.assertEqual((await self.loader.core("loader"))["first"], "1.0.1")
            self.assertEqual(full.call_count, 2)
            shutil.rmtree(self.bak)
            self.assertEqual((await self.loader.core("loader"))["first"], "1.0.1")
            self.assertIn('"previous": false', rescue.show(self.fy.host, "", "k" * 32))

    async def test_the_press_itself_checks_the_whole_copy_again(self):
        shutil.copytree(self.root, self.bak, ignore=shutil.ignore_patterns(*HELD, "__pycache__"))
        await self.loader.core("loader")
        (self.bak / "fy_cdp.py").unlink()  # Deep inside, so the quick look does not see it.
        self.assertEqual(await self.loader.core("loader_roll"), {"error": self.fy.BAD_BACKUP})
        self.assertEqual(self.version(self.root), RUNNING)

    async def test_it_is_not_offered_when_a_file_or_the_part_itself_is_damaged(self):
        for name in ("first/framey.py.txt", "fy_from_first.py"):
            with self.subTest(name):
                await self.asyncSetUp()
                self.fy.MODS.pop("fy_from_first", None)
                sys.modules.pop("fy_from_first", None)
                (self.root / name).write_text("(")
                self.assertNotIn("first", await self.loader.core("loader"))
                self.assertIn("error", await self.loader.core("loader_roll", "first"))
                self.assertEqual(self.version(self.root), RUNNING)
                self.only_framey_is_left()

    async def test_nobody_goes_back_to_it_without_having_asked_for_it(self):
        self.assertEqual(await self.loader.core("loader_roll"), {"error": "nothing to roll back"})
        self.first_as_backup()
        self.assertEqual(await self.loader.core("loader_roll"), {"error": self.fy.BAD_BACKUP})
        self.assertEqual(self.version(self.root), RUNNING)


class GoingBackTests(FirstCase):
    async def test_1_0_1_takes_its_place_with_the_plugins_and_settings(self):
        for backup in (False, True):
            with self.subTest(backup=backup):
                await self.asyncSetUp()
                if backup:
                    self.first_as_backup()
                settings = self.tree(self.root.parent / ".config")
                self.assertEqual(await self.loader.core("loader_roll", "first"), BACK)
                self.flushed.assert_awaited()
                self.assertTrue(self.is_first(self.root))
                self.assertRegex(self.version(self.root), "^" + RELEASED + "[0-9a-f]{33}$")
                self.plugins_are_home()
                kept = {"plugins", "store", ".version", *FILES}
                self.assertEqual({p.name for p in self.root.iterdir()}, kept)
                self.assertEqual(self.tree(self.root.parent / ".config"), settings)
                self.only_framey_is_left(*(["framey.bak"] if backup else []))

    async def test_a_full_disk_changes_nothing(self):
        real = Path.write_bytes

        def full(path, data):
            real(path, data[: len(data) // 2])
            raise OSError(28, "No space left on device")

        def silent(path, data):
            return real(path, data[: len(data) // 2])

        for write, why in ((full, "No space left"), (silent, "did not arrive complete")):
            with self.subTest(why), mock.patch.object(Path, "write_bytes", write):
                self.assertIn(why, (await self.loader.core("loader_roll", "first"))["error"])
                self.assertEqual(self.version(self.root), RUNNING)
                self.plugins_are_home()
                self.only_framey_is_left()

    async def test_the_released_app_may_delete_its_own_two_names_at_any_moment(self):
        """It runs rm -rf framey.bak and framey.new, and knows no lock."""
        real = self.fy.back

        def meanwhile(*args):
            for path in (self.bak, self.new):
                shutil.rmtree(path, ignore_errors=True)
            return real(*args)

        renamed = []
        rename = Path.rename

        def watched(path, target):
            renamed.append(Path(target).parent.name if Path(target).name in HELD else Path(target).name)
            return rename(path, target)

        with mock.patch.object(self.fy, "back", meanwhile), mock.patch.object(Path, "rename", watched):
            self.assertEqual(await self.loader.core("loader_roll", "first"), BACK)
        self.assertFalse({"framey.bak", "framey.new"} & set(renamed), renamed)
        self.plugins_are_home()

    async def test_the_app_is_waited_for(self):
        with mock.patch.object(self.fy, "app_kept_out") as lock:
            lock.return_value.__enter__.return_value = False
            self.assertEqual(await self.loader.core("loader_roll", "first"), {"error": self.fy.APP_BUSY})
        self.assertEqual(self.version(self.root), RUNNING)

    async def test_plugins_left_in_the_copy_come_home_beside_what_an_install_put_there(self):
        """The power went in the moment without Framey. Install, with the Fan Control box, came first."""
        for twice in (False, True):
            with self.subTest(twice=twice):
                await self.asyncSetUp()
                stage = self.fy.sib(".aside-first")
                stage.mkdir()
                self.fy.mark_stage(stage)
                self.fy.use("fy_from_first").lay_out(self.root, stage)
                for name in HELD:
                    (self.root / name).rename(stage / name)
                (self.root / "plugins").mkdir()
                (self.root / "plugins" / "fan").symlink_to(self.root.parent)
                if twice:
                    shutil.copytree(stage / "plugins" / "mine", self.root / "plugins" / "mine")
                    (stage / "plugins" / "mine" / "notes.txt").write_text("only in the older copy")
                self.fy.recover()
                self.plugins_are_home()
                self.assertTrue((self.root / "plugins" / "fan").is_symlink())
                self.only_framey_is_left(*(["framey.before-framey"] if twice else []))
                kept = self.root.with_name("framey.before-framey") / "plugins/mine/notes.txt"
                self.assertEqual(kept.is_file(), twice)
                self.assertEqual(await self.loader.core("loader_roll", "first"), BACK)
                self.plugins_are_home()

    async def test_a_power_cut_at_every_step_loses_no_plugin(self):
        """Either Framey starts and has everything, or there is none, and the App's Install brings it back."""
        seen, allowed = set(), 0
        while True:
            await self.asyncSetUp()
            with PowerCut(allowed, self.fy) as power:
                await self.fy.loader_roll("first")
            with self.subTest(allowed=allowed):
                if not self.root.exists():
                    seen.add("none")
                    shutil.copytree(HERE.parent / "first", self.root / "first")
                    for name in self.fy.MANIFEST:
                        (self.root / name).parent.mkdir(exist_ok=True)
                        shutil.copy(HERE.parent / name, self.root / name)
                    shutil.copy(HERE.parent / "LICENSE", self.root / "LICENSE")
                    (self.root / ".version").write_text(RUNNING)
                if self.version(self.root) == RUNNING:
                    seen.add("new")
                    self.fy.recover()
                    self.only_framey_is_left()
                else:
                    seen.add("first")
                    self.assertTrue(self.is_first(self.root))
                self.plugins_are_home()
            if not power.cut:
                break
            allowed += 1
        self.assertEqual(seen, {"new", "none", "first"})


class FlushTests(Case):
    """The released App ends its work without a flush, so a power cut soon after could empty files."""

    async def flushes(self, age):
        now = time.time()
        if age is None:
            (self.root / ".version").unlink()
        else:
            os.utime(self.root / ".version", (now - age, now - age))
        with mock.patch.object(self.fy, "sync_disk", mock.AsyncMock()) as flush:
            await self.fy.host.start_parts()
            await asyncio.gather(*self.fy.BG)
        return flush.await_count

    async def test_a_start_soon_after_an_install_puts_it_safely_on_the_disk(self):
        for name, age, times in (
            ("just installed", 1, 1),
            ("nine minutes", 540, 1),
            ("a clock that was wrong", -86400, 1),
            ("eleven minutes", 660, 0),
            ("a checkout", None, 0),
        ):
            with self.subTest(name):
                self.assertEqual(await self.flushes(age), times)

    async def test_the_start_does_not_wait_for_it(self):
        never = asyncio.Event()

        async def slow():
            await never.wait()

        os.utime(self.root / ".version")
        with mock.patch.object(self.fy, "sync_disk", slow):
            await asyncio.wait_for(self.fy.host.start_parts(), 20)
            self.assertTrue(self.fy.BG)
            never.set()


if __name__ == "__main__":
    unittest.main()
