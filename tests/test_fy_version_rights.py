"""Another version of a plugin with administrator rights: it never gets a right that its part did not confirm."""

import contextlib
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fy_catalog_install as install
import fy_hold
from fy_receipts import CatalogError


class Part:
    """Stands for the part with administrator rights. It gives a package only when it is the newest one."""

    def __init__(self, code=""):
        self.code, self.swapped = code, []

    def moves_along(self, host, pid, asks):
        return bool(asks)

    async def ready(self, host):
        pass

    async def fetch(self, host, pid, package, far):
        if self.code:
            raise CatalogError(self.code, "Made up.")

    @contextlib.asynccontextmanager
    async def swap(self, host, pid, new):
        self.swapped.append(new)
        yield


class Rights(unittest.IsolatedAsyncioTestCase):
    async def go(self, part, chosen=True):
        async def wait(work):
            return await work

        job = SimpleNamespace(wait=wait, measure=None)
        around = fy_hold.choosing("lamp") if chosen else contextlib.nullcontext()
        with mock.patch.object(install, "_with_rights", lambda host: part), around:
            await install.fetch_along(None, "lamp", "backend", "made-up", job)
            async with install.moved_along(None, "lamp", "backend"):
                pass
        return part.swapped

    async def test_the_newest_one_takes_its_right_along(self):
        self.assertEqual(await self.go(Part()), ["backend"])

    async def test_an_older_one_goes_in_without_the_right(self):
        self.assertEqual(await self.go(Part("administrator_other_version")), [""])

    async def test_an_update_that_nobody_chose_stops_there_as_before(self):
        part = Part("administrator_other_version")
        with self.assertRaises(CatalogError):
            await self.go(part, chosen=False)
        self.assertEqual(part.swapped, [])

    async def test_every_other_fault_of_that_part_stops_the_change(self):
        part = Part("administrator_failed")
        with self.assertRaises(CatalogError):
            await self.go(part)
        self.assertEqual(part.swapped, [])

    def test_a_choice_counts_for_that_plugin_only_and_only_while_it_lasts(self):
        host = SimpleNamespace(
            settings=lambda: {"modules": {"frozen": {p: {"at": 1} for p in ("lamp", "clock")}}}
        )
        with fy_hold.choosing("lamp"):
            self.assertEqual([fy_hold.frozen(host, p) for p in ("lamp", "clock")], [False, True])
        self.assertTrue(fy_hold.frozen(host, "lamp"))


if __name__ == "__main__":
    unittest.main()
