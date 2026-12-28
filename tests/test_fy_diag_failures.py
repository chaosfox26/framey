"""Diagnostics from a running loader must show the plugin failures the Modules page shows."""

import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))

import jharness as H

BACKEND = """
def startup(ctx):
    raise RuntimeError("cannot start: password=hunter22")


def call(method, arg):
    return arg
"""


class LiveFailureTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader(prefs={"dev.enabled": True})
        self.addAsyncCleanup(self.loader.close)

    async def failures(self):
        return (await self.loader.core("diag"))["failures"]

    async def test_a_failed_backend_is_listed_without_its_secret(self):
        fy = self.loader.fy
        self.assertEqual(await self.failures(), {})
        self.loader.plugin("broken", {"api": 1}, backend=BACKEND)
        fy.load_backends()
        with self.assertRaises(fy.use("fy_supervisor").BackendError):
            await fy.backend("broken", "x", 1)
        found = (await self.failures())["broken"]
        self.assertEqual((found["what"], found["stage"]), ("backend", "startup"))
        self.assertIn("cannot start", found["last_error"])
        self.assertNotIn("hunter22", found["last_error"])

    async def test_a_page_that_failed_to_load_is_listed(self):
        self.loader.fy.mark("page", "load", "SyntaxError: Unexpected token")
        found = (await self.failures())["page"]
        self.assertEqual((found["what"], found["last_error"]), ("load", "SyntaxError: Unexpected token"))


if __name__ == "__main__":
    unittest.main()
