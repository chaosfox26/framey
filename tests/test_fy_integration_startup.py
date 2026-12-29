"""Framey starts with its folders in a bad state. With a damaged part: test_fy_integration_startup_share*.py."""

import pathlib
import shutil
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "fixtures" / "j"))

import start_up


class StartupTests(start_up.StartCase):
    async def test_the_loader_starts_when_plugins_is_a_file(self):
        def make_file(loader):
            shutil.rmtree(loader.plugins)
            loader.plugins.write_text("not a folder")

        await self.boot(prep=make_file, check=lambda fy: self.assertEqual((fy.manifests(), fy.catalog()), ([], [])))

    async def test_the_loader_starts_when_the_store_is_missing(self):
        await self.boot(prep=lambda loader: shutil.rmtree(loader.root / "store"), check=lambda fy: self.assertEqual(fy.catalog(), []))


if __name__ == "__main__":
    unittest.main()
