"""While a plugin is being installed its folder is there without plugin.json. That is no fault, so the log says nothing."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent / "fixtures" / "j"))
import jharness as H


class UnfinishedFolderTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.lines = []
        patch = mock.patch.object(
            self.loader.fy, "log", lambda *a: self.lines.append(" ".join(map(str, a)))
        )
        patch.start()
        self.addCleanup(patch.stop)

    async def test_a_folder_that_is_being_filled_is_no_plugin_yet_and_no_line_in_the_log(self):
        self.loader.plugin("clock", {"name": "Clock"})
        (self.loader.plugins / "decky-900").mkdir()
        for _ in range(3):
            self.assertEqual([m["id"] for m in self.loader.fy.manifests()], ["clock"])
        self.assertIsNone(self.loader.fy.manifest(self.loader.plugins / "not-there"))
        self.assertEqual(self.lines, [])

    async def test_a_damaged_one_is_still_named(self):
        folder = self.loader.plugins / "broken"
        folder.mkdir()
        (folder / "plugin.json").write_text("{")
        self.assertEqual([m["id"] for m in self.loader.fy.manifests()], [])
        self.assertIn("skipping plugin broken", self.lines[0])


if __name__ == "__main__":
    unittest.main()
