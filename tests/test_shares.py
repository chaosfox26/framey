"""Tests shared out over several files still try every file of Framey, each one exactly once.

The real test files are run here. Only the damaging is replaced: it notes what it was asked to do.
"""

import collections
import importlib
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE))

import any_part
import jharness as H
import module_cases
import self_repair
import shares
import start_up

SHIPPED = [f.relative_to(H.REPO).as_posix() for f in H.repo_files()]
SHIPPED = [name for name in SHIPPED if name not in ("framey.py", "LICENSE")]
PYTHON = [name for name in SHIPPED if name.endswith(".py")]
SCRIPTS = [name for name in SHIPPED if name.endswith(".js")]
LOADED = [name for name in PYTHON if "/" not in name]  # The others are loaded in another way.
WANTED = {
    "test_module_failures": (
        module_cases.DamageCase,
        [(name, "missing") for name in SHIPPED] + [(name, "broken") for name in PYTHON],
    ),
    "test_fy_any_part_update": (
        any_part.UpdateCase,
        [(name, "damaged") for name in PYTHON + SCRIPTS] + [(name, "missing") for name in LOADED],
    ),
    "test_fy_any_part_restore": (
        any_part.RestoreCase,
        [(name, "damaged") for name in PYTHON + SCRIPTS],
    ),
    "test_fy_part_emptied": (
        any_part.EmptiedCase,
        [(name, kind) for name in [*LOADED, "core-files.txt"] for kind in ("empty", "cut short")],
    ),
    "test_fy_integration_startup": (
        start_up.DamagedCase,
        [
            (name, kind)
            for name in LOADED
            if name.startswith("fy_")
            for kind in ("empty", "truncated", "syntax")
        ],
    ),
    "test_fy_self_repair": (self_repair.MissingCase, [(name, "damaged") for name in SHIPPED]),
}


def files_of(family):
    return sorted(HERE.glob(family + "_share*.py"))


class ShareTests(unittest.TestCase):
    def asked_for(self, family, case):
        """Run every share of this family. Return what they would have damaged, and how."""
        asked = []

        def note(self, name, kind="damaged", *_):
            words = {None: "missing", "def broken(:\n": "broken"}
            asked.append((name, words.get(kind, kind)))

        async def note_later(self, *what):
            note(self, *what)

        stand_in = note if case is module_cases.DamageCase else note_later
        with mock.patch.object(case, "one", stand_in):
            for file in files_of(family):
                tests = unittest.defaultTestLoader.loadTestsFromModule(
                    importlib.import_module(file.stem)
                )
                self.assertEqual(tests.countTestCases(), 1, file.name)
                result = unittest.TestResult()
                tests.run(result)
                self.assertTrue(result.wasSuccessful(), result.errors + result.failures)
        return asked

    def test_every_file_is_tried_once_and_none_twice(self):
        self.assertGreater(len(SCRIPTS), 40)
        for family, (case, wanted) in WANTED.items():
            with self.subTest(family):
                asked = self.asked_for(family, case)
                self.assertEqual(collections.Counter(asked), collections.Counter(wanted))

    def test_every_family_is_known_here(self):
        found = {file.name.rsplit("_share", 1)[0] for file in HERE.glob("test_*_share*.py")}
        self.assertEqual(found, set(WANTED))

    def test_all_files_of_a_family_are_the_same_and_numbered_from_one(self):
        for family in WANTED:
            with self.subTest(family):
                files = files_of(family)
                self.assertEqual(len({file.read_text() for file in files}), 1)
                numbers = {file.stem.rsplit("_share", 1)[1] for file in files}
                self.assertEqual(numbers, {str(n + 1) for n in range(len(files))})

    def test_one_more_file_makes_every_share_shorter(self):
        cases = list(range(100))
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(shares, "TESTS", pathlib.Path(folder)),
        ):
            for number in range(1, 13):
                files = [
                    pathlib.Path(folder, "test_x_share%d.py" % n) for n in range(1, number + 1)
                ]
                files[-1].touch()
                parts = [shares.share(file, cases) for file in files]
                self.assertEqual(sorted(sum(parts, [])), cases)
                self.assertLessEqual(max(map(len, parts)) - min(map(len, parts)), 1)


if __name__ == "__main__":
    unittest.main()
