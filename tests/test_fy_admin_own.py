"""Plugins made for Framey that need an administrator right: what their manifest, the Store's list and the other ways in say."""

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import fy_backends
import fy_catalog
import fy_file_install
import fy_pkg
import test_fy_catalog_install as way

NEEDS = {"backend": {"administrator": "network"}, "framey": {"min": "1.1"}}
MINE = {"id": "sample", "name": "Sample", "version": "1.1.0"}


class Manifest(unittest.TestCase):
    def test_the_line_names_a_known_right_and_a_framey_that_knows_it(self):
        good = fy_pkg.normalize_manifest({**MINE, **NEEDS})
        self.assertTrue(good["ok"], good)
        self.assertEqual(fy_pkg.right({**MINE, **NEEDS}), "network")
        self.assertEqual(fy_pkg.right(MINE), "")
        for wrong in (
            {"backend": {"administrator": "everything"}, "framey": {"min": "1.1"}},
            {"backend": {"administrator": True}, "framey": {"min": "1.1"}},
            {"backend": {"administrator": "network"}},
            {"backend": {"administrator": "network"}, "framey": {"min": "1.0.1"}},
        ):
            self.assertFalse(fy_pkg.normalize_manifest({**MINE, **wrong})["ok"], wrong)


class Store(way.CatalogInstall):
    """One made-up entry with a right. The tests of its parent are not run again."""

    def setUp(self):
        super().setUp()
        self.host.VERSION = "1.1"
        self.selected = way.entry(administrator="network", framey={"min": "1.1"})

    async def test_a_yes_that_names_the_right_comes_first(self):
        said = await self.install()
        self.assertEqual(said["code"], "administrator_first")
        self.assertEqual(self.host.downloads, [])

    async def test_a_package_that_asks_for_more_than_the_store_says_stays_out(self):
        self.selected = way.entry()
        self.host.payload = way.archive({**MINE, **NEEDS})
        self.assertEqual((await self.install())["code"], "identity_mismatch")
        self.assertEqual(self.host.swaps, [])

    async def test_somebody_s_own_list_cannot_give_rights(self):
        checked = fy_catalog.normalize_catalog({"schema": 1, "plugins": [self.selected]})
        entry = checked["plugins"][0]
        self.assertTrue(self.catalog._row(entry, "stable")["eligible"])
        row = self.catalog._row(entry, "custom")
        self.assertFalse(row["eligible"])
        self.assertIn("only to plugins on its own list", row["reason"])

    async def test_a_list_cannot_name_a_right_nobody_knows(self):
        for wrong in ({"administrator": "everything"}, {"administrator": ""}, {"framey": {}}):
            row = {**self.selected, **wrong}
            with self.assertRaises(fy_catalog.CatalogError):
                fy_catalog.normalize_catalog({"schema": 1, "plugins": [row]})


for name in [x for x in dir(way.CatalogInstall) if x.startswith("test_")]:
    setattr(Store, name, None)


class OtherWays(unittest.TestCase):
    def test_a_file_cannot_bring_one_and_it_never_starts_without_its_right(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        host = SimpleNamespace(PLUGINS=folder, ROOT=ROOT, HOME=folder, ok_id=lambda _: True)
        code, words = fy_file_install._blocked(host, "sample", {**MINE, **NEEDS})
        self.assertEqual(code, "administrator")
        self.assertIn("through its Store", words)
        host.manifest = lambda _: {**MINE, **NEEDS}
        host.use = __import__
        with self.assertRaisesRegex(OSError, "Get it from the Store"):
            fy_backends.backend_before(host, "sample")


if __name__ == "__main__":
    unittest.main()
