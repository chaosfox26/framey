"""Which page requests wait for a running change, and what the plugin list says."""

import asyncio
import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H


class CallTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy

    async def test_reading_the_store_choice_never_waits_but_changing_it_does(self):
        async def sources(host, arg):
            return {"asked": arg}

        self.fy.LOCK = asyncio.Lock()
        with mock.patch.dict(self.fy.use("fy_catalog").METHODS, {"catalog_sources": sources}):
            async with self.fy.LOCK:
                for arg in (None, {}):
                    self.assertEqual(await self.fy.core("catalog_sources", arg), {"asked": arg})
                reply = await self.fy.core("catalog_sources", {"id": "stable"})
        self.assertTrue(reply["busy"])

    async def test_every_request_a_module_offers_can_be_reached_and_no_other_is_listed(self):
        owned = {}
        for method, module in self.fy.OWNER.items():
            owned.setdefault(module, set()).add(method)
        for module, listed in owned.items():
            with self.subTest(module=module):
                offers = self.fy.upd() if module == "fy_updates" else self.fy.use(module)
                self.assertEqual(listed, set(offers.METHODS))

    async def test_the_list_says_which_plugins_have_a_page(self):
        self.loader.plugin("window")
        (self.loader.plugin("quiet") / "main.js").unlink()
        rows = {row["id"]: row["has_page"] for row in await self.fy.core("list", None)}
        self.assertEqual(rows, {"window": True, "quiet": False})


if __name__ == "__main__":
    unittest.main()
