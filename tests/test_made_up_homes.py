"""The made-up homes of the tests (fixtures/j/jharness.py) are gone when their tests are over, also after a bad end."""

import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures/j"
BEGIN = """
import os, signal, sys
sys.path.insert(0, %r)
import jharness
loader = jharness.Loader(files=[jharness.REPO / name for name in sys.argv[1:]])
""" % str(FIXTURES)


class MadeUpHomes(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)

    def start(self, end, *files):
        """A program that makes a Framey in a made-up home and then does `end`."""
        command = [sys.executable, "-B", "-c", BEGIN + end, *(files or ("framey.py", "fy_state.py"))]
        program = subprocess.Popen(
            command,
            env={**os.environ, "TMPDIR": str(self.folder)},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        self.addCleanup(program.communicate)
        self.addCleanup(program.kill)
        return program

    def run_it(self, end, *files):
        self.start(end, *files).communicate(timeout=60)

    def homes(self):
        return sorted(path.name for path in self.folder.glob("fy-test-home-*"))

    def make_old(self):
        for home in self.folder.glob("fy-test-home-*"):
            os.utime(home, (1, 1))

    def test_a_framey_that_nobody_closed_is_gone_when_its_program_ends(self):
        self.run_it("print('made')")
        self.assertEqual(self.homes(), [])

    def test_one_that_could_not_be_made_is_gone_too(self):
        self.run_it("", "fy_state.py")  # Without framey.py there is nothing to load.
        self.assertEqual(self.homes(), [])

    def test_what_a_killed_program_left_goes_with_the_next_one(self):
        self.run_it("os.kill(os.getpid(), signal.SIGKILL)")
        self.assertEqual(len(self.homes()), 1)
        self.make_old()
        self.run_it("")
        self.assertEqual(self.homes(), [])

    def test_one_in_use_stays_and_so_does_a_folder_of_somebody_else(self):
        other = self.start("print('made', flush=True); sys.stdin.read()")
        self.assertEqual(other.stdout.readline(), "made\n")
        (self.folder / "mine").mkdir()
        before = self.homes()
        self.assertEqual(len(before), 1)
        self.make_old()
        self.run_it("")
        self.assertEqual(self.homes(), before)
        self.assertTrue((self.folder / "mine").is_dir())


if __name__ == "__main__":
    unittest.main()
