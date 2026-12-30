"""Exchanging the part itself: a power cut at any step leaves one that works, and the next start finishes the rest."""

import contextlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import place
import units


class PowerCut(BaseException):
    """Nothing in the part may catch this: after a power cut nothing runs any more."""


class Systemd(units.Units):
    """Real unit files in a made-up folder, and no systemctl."""

    def ask(self, *words):
        self.asked = [*getattr(self, "asked", []), words]


class Exchange(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home, self.system = Path(folder.name) / "home", Path(folder.name) / "system"
        self.source = Path(folder.name) / "file"
        self.system.mkdir()
        self.large = Path(folder.name) / "large"  # SteamOS's folder on the large disk. Not there at first.
        self.enterContext(mock.patch.object(units, "LARGE", self.large))
        self.systemd = Systemd(self.system)
        self.put("1.0")

    def put(self, version, answers=lambda home: None):
        """Stands in for the two programs of the new part that a real exchange runs."""
        self.source.write_text(version)

        def own(home, account):
            text = (home / "part/file").read_text()
            self.systemd.put({"framey-admin.socket": text, "framey-admin@.service": text})

        with (
            mock.patch.object(place, "own_units", own),
            mock.patch.object(place, "loads", lambda part: None),
            mock.patch.object(place, "answers", answers),
        ):
            place.put("root", {"file": self.source}, version, self.home, self.systemd)

    def now(self):
        part = self.home / "part"
        return (part / "file").read_text(), (part / "framey-version").read_text().strip()

    def written(self):
        return {x.read_text() for x in self.system.glob("framey-admin*") if x.is_file()}

    def folders(self):
        return len(list(self.home.glob("part-*")))

    def test_large_things_go_to_the_large_disk_where_steamos_has_a_folder_for_them(self):
        self.assertFalse((self.home / "room").is_symlink(), "without that folder all stays together")
        self.home = self.home.with_name("framey-admin")
        self.large.mkdir()
        self.put("1.0")
        there = self.large / "framey-admin"
        for name in ("plugins", "kept"):
            (self.home / "room" / name).mkdir()
            self.assertTrue((there / name).is_dir())
        self.put("2.0")
        self.assertTrue((there / "plugins").is_dir(), "a newer part leaves everything as it is")
        (self.home / "room").unlink()
        self.put("3.0")
        left = [x.name for x in there.iterdir()]
        self.assertEqual(left, ["kept"], "set up anew, no plugin has rights, but its settings are there")
        place.away(self.home)
        self.assertEqual((self.home.exists(), list(self.large.iterdir())), (False, []))

    def test_the_new_one_stands_in_place_of_the_old_one(self):
        self.put("2.0")
        self.assertEqual((self.now(), self.written()), (("2.0", "2.0"), {"2.0"}))
        self.assertFalse(place.unfinished(self.home))

    def test_the_version_before_stays_for_a_helper_that_still_runs_from_it(self):
        old = (self.home / "part").resolve()
        self.put("2.0")
        self.assertEqual((old / "file").read_text(), "1.0")
        self.put("3.0")
        self.assertFalse(old.exists(), "only the one before is kept")
        self.assertEqual(self.folders(), 2)

    def test_a_power_cut_while_the_account_is_written_leaves_the_one_that_was_there(self):
        account, real = self.home / "account", Path.write_text

        def cut(path, text, *more, **others):
            if path.name.startswith("account"):
                real(path, "")
                raise PowerCut
            return real(path, text, *more, **others)

        with mock.patch.object(Path, "write_text", cut), contextlib.suppress(PowerCut):
            self.put("2.0")
        self.assertEqual(account.read_text(), "root\n")

    def test_one_that_does_not_answer_gives_way_to_the_one_before_with_its_units(self):
        def silent(home):
            raise ValueError("made up")

        with self.assertRaises(ValueError):
            self.put("2.0", silent)
        self.assertEqual((self.now(), self.written()), (("1.0", "1.0"), {"1.0"}))
        self.assertEqual(self.folders(), 1)

    def test_a_first_one_that_does_not_answer_leaves_nothing_behind(self):
        self.home = self.home.with_name("other")
        with self.assertRaises(ValueError):
            self.put("2.0", mock.Mock(side_effect=ValueError))
        self.assertFalse(self.home.exists())
        self.assertEqual([x.name for x in self.system.rglob("*") if x.is_file()], [])

    def test_when_systemctl_fails_on_the_way_back_too_the_first_reason_is_said(self):
        class Broken(Systemd):
            def ask(self, *words):
                raise OSError("systemctl " + words[0])

        silent = mock.Mock(side_effect=ValueError("the first reason"))
        self.systemd = Broken(self.system)
        first, self.home = self.home, self.home.with_name("other")
        with self.assertRaisesRegex(OSError, "daemon-reload"):
            self.put("2.0", silent)
        self.assertFalse(self.home.exists(), "a first part that failed is gone")
        self.assertEqual([x.name for x in self.system.glob("framey-admin*")], [])
        self.home = first
        with self.assertRaisesRegex(OSError, "daemon-reload"):
            self.put("2.0", silent)
        self.assertEqual(self.now(), ("1.0", "1.0"), "the one before counts again")
        self.assertTrue(place.unfinished(self.home), "the next request at the door finishes it")

    def test_a_power_cut_at_any_step_leaves_a_whole_part_and_the_next_start_finishes(self):
        steps = 0
        while True:
            left = [steps]

            def cut(real, left=left):
                def step(*args, **more):
                    if left[0] == 0:
                        raise PowerCut
                    left[0] -= 1
                    return real(*args, **more)

                return step

            names = ("os.replace", "os.sync", "shutil.copyfile", "shutil.rmtree")
            patches = [
                mock.patch(x, cut(eval(x, {"os": place.os, "shutil": place.shutil}))) for x in names
            ]
            try:
                for one in patches:
                    one.start()
                self.put("2.0")
                whole = True
            except PowerCut:
                whole = False
            finally:
                mock.patch.stopall()
            if whole:
                break
            steps += 1
            now = self.now()
            self.assertIn(now, (("1.0", "1.0"), ("2.0", "2.0")), "step %d" % steps)
            for text in self.written():
                self.assertIn(text, ("1.0", "2.0"), "no half written file")
            with mock.patch.object(
                place,
                "write_units",
                lambda *_: self.systemd.put(
                    dict.fromkeys(("framey-admin.socket", "framey-admin@.service"), now[0])
                ),
            ):
                place.finish(self.home, self.systemd)
            self.assertEqual((self.now(), self.written()), (now, {now[0]}), "step %d" % steps)
            self.assertFalse(place.unfinished(self.home))
            self.assertEqual((self.home / "account").read_text(), "root\n")
            self.put("1.0")
            self.assertLessEqual(self.folders(), 2)
        self.assertGreater(steps, 5)


if __name__ == "__main__":
    unittest.main()
