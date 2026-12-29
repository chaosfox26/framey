"""tools/structure.py must notice each way the repository can go out of shape."""

import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import structure

LOADER = "NATIVE_CORE_LAYOUT = 1\nMANIFEST = (%s)\n"
WINDOW = 'PANEL_JS = ("fy-optional.js",)\n'
SHIPPED = (
    "framey.py",
    "core-files.txt",
    "fy_core_layout.py",
    "fy_decky_runtime.py",
    "fy_frontend.py",
    "fy-optional.js",
)


class StructureTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = pathlib.Path(folder.name)
        subprocess.run(["git", "init", "-q", folder.name], check=True)
        for name in SHIPPED + ("LICENSE", structure.OVERSIZED):
            self.write(name, "")
        self.write("fy_frontend.py", WINDOW)
        self.ship(SHIPPED)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def record(self, rows):
        """Make the first list of long files, and commit it."""
        self.write(structure.OVERSIZED, rows)
        person = ["-c", "user.name=Made Up", "-c", "user.email=made-up@example.invalid"]
        for command in (["add", structure.OVERSIZED], [*person, "commit", "-qm", "The list"]):
            subprocess.run(["git", "-C", self.root, *command], check=True)

    def ship(self, names):
        self.write("framey.py", LOADER % "".join('"%s", ' % name for name in names))
        self.write(
            "core-files.txt",
            structure.generate_manifest((self.root / "framey.py").read_bytes()).decode(),
        )

    def problems(self):
        return list(structure.problems(self.root, not_run=()))

    def test_a_sound_repository_has_no_problems(self):
        self.write("fine.py", "x\n" * 1000)
        self.assertEqual(self.problems(), [])

    def test_a_long_file_is_refused_in_any_folder(self):
        self.write("tests/long.test.js", "x\n" * 1001)
        self.assertEqual(
            self.problems(), ["tests/long.test.js has 1001 lines; 1000 is the most it may have"]
        )

    def test_every_kind_of_code_is_measured(self):
        long = "x\n" * 1001
        names = "a.cjs a.jsx a.tsx a.c a.cpp a.h a.hpp a.mm a.rs a.qml".split()
        for name in names:
            self.write(name, long)
        self.write("bin/start", "#!/bin/sh\n" + long)
        self.write("NOTES", long)
        self.assertEqual(len(self.problems()), len(names) + 1)

    def test_a_long_file_cannot_be_excused_by_hand(self):
        self.record("1200 old.py\n")
        self.write("old.py", "x\n" * 1100)
        self.write("new.py", "x\n" * 1001)
        self.write(structure.OVERSIZED, "1300 old.py\n1001 new.py\n")
        self.assertEqual(
            self.problems(),
            [
                "tools/oversized.txt allows old.py more than when the list was made",
                "tools/oversized.txt excuses new.py, which was not in the first list",
            ],
        )

    def test_a_recorded_long_file_may_shrink_but_not_grow(self):
        self.record("1200 old.py\n")
        self.write("old.py", "x\n" * 1100)
        self.assertEqual(self.problems(), [])
        self.write("old.py", "x\n" * 1201)
        self.assertEqual(self.problems(), ["old.py has 1201 lines; 1200 is the most it may have"])

    def test_a_record_must_go_once_its_file_is_short_or_gone(self):
        self.record("1200 gone.py\n1500 old.py\n1300 split.py\n")
        self.write("old.py", "x\n" * 1100)
        self.write("split.py", "x\n")
        self.assertEqual(len(self.problems()), 2)
        structure.shrink(self.root)
        self.assertEqual(self.problems(), [])
        self.assertEqual((self.root / structure.OVERSIZED).read_text(), "1100 old.py\n")

    def test_shrinking_never_excuses_a_new_long_file(self):
        self.write("new.py", "x\n" * 1001)
        structure.shrink(self.root)
        self.assertEqual(len(self.problems()), 1)

    def test_leaving_out_a_file_that_framey_needs_is_refused(self):
        self.write(".gitattributes", "/%s export-ignore\n" % SHIPPED[-1])
        self.assertEqual(
            self.problems(),
            ["the download has no %s, which Framey needs: see .gitattributes" % SHIPPED[-1]],
        )

    def test_ignored_files_do_not_count(self):
        self.write(".gitignore", "node_modules/\n")
        self.write("node_modules/long.js", "x\n" * 2000)
        self.assertEqual(self.problems(), [])

    def test_an_old_core_list_is_refused(self):
        self.write("core-files.txt", "framey-native-core-v1\n")
        self.assertIn("--write-manifest", self.problems()[0])

    def test_a_module_that_would_not_ship_is_refused(self):
        self.write("fy_new.py", "")
        self.write("fy-new.js", "")
        self.assertEqual(
            self.problems(),
            [
                "MANIFEST does not ship the module fy-new.js",
                "MANIFEST does not ship the module fy_new.py",
            ],
        )

    def test_a_shipped_module_that_is_missing_is_refused(self):
        self.ship(SHIPPED + ("fy_gone.py",))
        self.assertEqual(self.problems(), ["MANIFEST names fy_gone.py, which does not exist"])

    def test_a_stray_test_file_is_refused_wherever_it_is(self):
        python = "class A(unittest.TestCase):\n    def test_a(self):\n        pass\n"
        script = "test('a', () => {});\n"
        strays = {
            "modules/fan/checks/cooling.py": python,
            "tests/fan_test.py": "",
            "tests/js/cooling.js": script,
            "tests/js/fan.test.mjs": "",
            "tools/more/fan.spec.js": "",
        }
        for name, text in strays.items():
            self.write(name, text)
        found = [problem.split(" looks like a test")[0] for problem in self.problems()]
        self.assertEqual(sorted(found), sorted(strays))

    def test_a_reason_for_not_running_must_go_with_its_file(self):
        found = list(structure.problems(self.root, not_run={"tests/js/gone.test.js": "a helper"}))
        self.assertEqual(len(found), 1)
        self.assertIn("no longer exists", found[0])

    def test_shared_copies_must_match(self):
        self.write("a.js", "same")
        self.write("b.js", "same")
        self.assertEqual(list(structure.copy_problems(self.root, [("a.js", "b.js")])), [])
        self.write("b.js", "different")
        self.assertEqual(len(list(structure.copy_problems(self.root, [("a.js", "b.js")]))), 1)


if __name__ == "__main__":
    unittest.main()
