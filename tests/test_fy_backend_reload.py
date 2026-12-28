"""What plugins are told, and what still works, while Framey reloads them."""

import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))

import jharness as H

QUICK = """
def call(method, arg):
    return arg


def unload(reason):
    with open("reasons", "a") as f:
        f.write(reason + chr(10))
"""
SLOW = """
import pathlib
import time


def call(method, arg):
    return arg


def unload(reason):
    pathlib.Path("unloading").touch()
    end = time.monotonic() + 30
    while not pathlib.Path("finish").exists() and time.monotonic() < end:
        time.sleep(0.02)
"""


class ReloadTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)

    def data(self, pid):
        return self.loader.fy.dirs(pid).data

    def reasons(self, pid):
        return (self.data(pid) / "reasons").read_text().split()

    async def test_reload_all_never_tells_a_plugin_it_is_being_uninstalled(self):
        fy = self.loader.fy
        self.loader.plugin("quick", {"api": 1}, backend=QUICK)
        self.loader.plugin("slow", {"api": 1}, backend=SLOW)
        fy.load_backends()
        for pid in ("quick", "slow"):
            self.assertEqual(await fy.backend(pid, "x", 1), 1)
        patience = mock.patch.object(fy.use("fy_supervisor"), "UNLOAD_WAIT", 30)
        patience.start()
        self.addCleanup(patience.stop)
        reload = fy.spawn(fy.reload())
        self.assertTrue(await H.settle(lambda: (self.data("slow") / "unloading").exists()))
        self.assertTrue(
            await H.settle(lambda: fy.supervisor.status()["quick"]["state"] == "stopped")
        )
        self.assertEqual(await fy.backend("quick", "x", 2), 2)
        (self.data("slow") / "finish").touch()
        await reload
        self.assertTrue(await H.settle(lambda: len(self.reasons("quick")) == 2))
        self.assertEqual(self.reasons("quick"), ["reload", "reload"])

    async def test_removing_a_plugin_still_tells_it_so(self):
        fy = self.loader.fy
        self.loader.plugin("quick", {"api": 1}, backend=QUICK)
        fy.load_backends()
        await fy.backend("quick", "x", 1)
        self.assertEqual(await self.loader.core("uninstall", "quick"), {"ok": True})
        self.assertEqual(self.reasons("quick"), ["uninstall"])


if __name__ == "__main__":
    unittest.main()
