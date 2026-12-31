"""Plugins made for Framey that need an administrator right: what their manifest, the Store's list and the other ways in say."""

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import fy_admin
import fy_admin_entry
import fy_catalog
import fy_file_install
import fy_pkg
import fy_receipts
import test_fy_catalog_install as way

NEEDS = {"backend": {"administrator": "backend"}, "framey": {"min": "1.1"}}
MINE = {"id": "sample", "name": "Sample", "version": "1.1.0"}


SERVICE = {
    "service": "root/clock.service",
    "words": {"@CONFIG@": "~/.config/clock/settings.json"},
    "does": {"en": "This one sets the clock."},
}


class Entry(unittest.TestCase):
    def test_what_the_store_may_say(self):
        fy_admin_entry.check(SERVICE)
        fy_admin_entry.check("backend")
        self.assertEqual(fy_admin_entry.right(SERVICE), "service")
        self.assertEqual(fy_admin_entry.unit(SERVICE), "clock")
        for wrong in (
            {"service": "clock.service"},
            {"service": "../root/clock.service"},
            {"service": "root/framey-admin.service"},
            {"service": "root/frame-fan.service"},
            {"service": "root/clock.sh"},
            {"service": "root/a clock.service"},
            {"words": {"CONFIG": "~/x"}},
            {"words": {"@CONFIG@": "/etc/passwd"}},
            {"words": {"@CONFIG@": "~/../x"}},
            {"words": {"@CONFIG@": "~/a b"}},
            {"does": {"de": "Nur Deutsch."}},
            {"does": {"en": "x" * 111}},
            {"more": 1},
        ):
            with self.subTest(wrong), self.assertRaises(ValueError):
                fy_admin_entry.check({**SERVICE, **wrong})
        for wrong in ("", "service", None, 1, [], {}):
            with self.subTest(wrong), self.assertRaises(ValueError):
                fy_admin_entry.check(wrong)


class Manifest(unittest.TestCase):
    def test_the_line_names_a_known_right_and_a_framey_that_knows_it(self):
        good = fy_pkg.normalize_manifest({**MINE, **NEEDS})
        self.assertTrue(good["ok"], good)
        self.assertEqual(fy_pkg.right({**MINE, **NEEDS}), "backend")
        self.assertEqual(fy_pkg.right(MINE), "")
        for wrong in (
            {"backend": {"administrator": "everything"}, "framey": {"min": "1.1"}},
            {"backend": {"administrator": True}, "framey": {"min": "1.1"}},
            {"backend": {"administrator": "backend"}},
            {"backend": {"administrator": "backend"}, "framey": {"min": "1.0.1"}},
        ):
            self.assertFalse(fy_pkg.normalize_manifest({**MINE, **wrong})["ok"], wrong)


class Store(way.CatalogInstall):
    """One made-up entry with a right. The tests of its parent are not run again."""

    def setUp(self):
        super().setUp()
        self.host.VERSION = "1.1"
        self.selected = way.entry(administrator="backend", framey={"min": "1.1"})

    async def test_installing_asks_nothing_and_the_receipt_knows_what_the_store_said(self):
        self.selected = way.entry(
            administrator=SERVICE, supported=True, must_know=["administrator"]
        )
        self.host.payload = way.archive(MINE, files={"root/clock.service": "[Service]"})
        said = await self.install()
        self.assertEqual(said.get("ok"), "sample", said)
        receipt = fy_receipts.read_receipt(self.host.PLUGINS / "sample")
        self.assertEqual((receipt["administrator"], receipt["supported"]), (SERVICE, True))
        self.assertEqual(fy_admin.asks(self.host, "sample"), SERVICE)

    async def test_a_package_without_the_service_that_the_store_names_stays_out(self):
        self.selected = way.entry(administrator=SERVICE)
        self.host.payload = way.archive(MINE)
        self.assertEqual((await self.install())["code"], "identity_mismatch")
        self.assertEqual(self.host.swaps, [])

    async def test_a_package_that_asks_for_more_than_the_store_says_stays_out(self):
        self.selected = way.entry()
        self.host.payload = way.archive({**MINE, **NEEDS})
        self.assertEqual((await self.install())["code"], "identity_mismatch")
        self.assertEqual(self.host.swaps, [])

    async def test_somebody_s_own_list_cannot_give_rights(self):
        """Asked as a page asks, because the rows know their list only there."""
        self.selected["supported"] = True
        self.assertTrue((await self.catalog.list({"source": "stable"}))["rows"][0]["eligible"])
        own = {"source": "custom", "url": "https://example.com/list.json"}
        row = (await self.catalog.list(own))["rows"][0]
        self.assertFalse(row["eligible"])
        self.assertIn("only to plugins on its own list", row["reason"])
        self.assertNotIn("supported", row)

    async def test_a_list_cannot_name_a_right_nobody_knows(self):
        for wrong in ({"administrator": "everything"}, {"administrator": ""}, {"supported": "yes"}):
            row = {**self.selected, **wrong}
            with self.assertRaises(fy_catalog.CatalogError):
                fy_catalog.normalize_catalog({"schema": 1, "plugins": [row]})


for name in [x for x in dir(way.CatalogInstall) if x.startswith("test_")]:
    setattr(Store, name, None)


class OtherWays(unittest.TestCase):
    def test_a_file_cannot_bring_one(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        host = SimpleNamespace(PLUGINS=folder, ROOT=ROOT, HOME=folder, ok_id=lambda _: True)
        code, words = fy_file_install._blocked(host, "sample", {**MINE, **NEEDS})
        self.assertEqual(code, "administrator")
        self.assertIn("through its Store", words)


if __name__ == "__main__":
    unittest.main()
