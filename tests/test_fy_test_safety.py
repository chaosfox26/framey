"""Test runs must leave the headset as they found it."""

import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))

import jharness as H


class HarnessCleanupTests(unittest.IsolatedAsyncioTestCase):
    @unittest.skipIf(os.name != "posix" or os.geteuid() == 0, "needs enforced folder permissions")
    async def test_closing_the_loader_removes_read_only_folders_too(self):
        loader = H.Loader()
        locked = loader.base / "home" / "versions" / "one"
        locked.mkdir(parents=True)
        (locked / "file").write_text("x")
        outside = loader.base.parent / (loader.base.name + "-outside")
        outside.mkdir(mode=0o500)
        self.addCleanup(outside.rmdir)
        (loader.base / "home" / "link").symlink_to(outside, target_is_directory=True)
        locked.chmod(0o500)
        await loader.close()
        self.assertFalse(loader.base.exists())
        self.assertEqual(outside.stat().st_mode & 0o777, 0o500)


class GuardTests(unittest.TestCase):
    def test_a_guarded_test_can_import_a_module_python_has_not_cached(self):
        """Also with `python -m unittest`, which does not turn Python's cache off as run.py does."""
        with tempfile.TemporaryDirectory() as box:
            code, own = pathlib.Path(box, "code"), pathlib.Path(box, "own")
            code.mkdir()
            own.mkdir()
            (code / "fresh.py").write_text("")
            script = "import sys; sys.path[:0] = sys.argv[1:3]; import guard; guard.install(sys.argv[3]); import fresh"
            run = subprocess.run(
                [sys.executable, "-I", "-c", script, str(HERE), str(code), str(own)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual([path.name for path in code.iterdir()], ["fresh.py"])


if __name__ == "__main__":
    unittest.main()
