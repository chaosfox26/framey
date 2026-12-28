"""Test runs must leave the headset as they found it."""

import os
import pathlib
import sys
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


if __name__ == "__main__":
    unittest.main()
