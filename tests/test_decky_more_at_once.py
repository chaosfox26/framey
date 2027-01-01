"""More than three imported Decky plugins run their Python part at once: real importer, supervisor and workers."""

import asyncio
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[1]))
try:
    import test_decky_backend_limits as limits
    import fy_backend_memory
    import fy_backend_pack
except ModuleNotFoundError as missing:
    raise unittest.SkipTest("Decky support is not in this copy: %s" % missing)

USUAL = "import json, logging, os, re, socket, subprocess, urllib.request\n" + limits.SOURCE
LOOPS = (
    USUAL
    + """
    async def _main(self):
        self.turned = 0
        while True:
            self.turned += 1
            await asyncio.sleep(0.1)

    async def turns(self):
        return self.turned
"""
)
SPLITS = ("fy_old_worker.py", "fy_old_plugins.py", "fy_give_back.py")


class MoreDecky(limits.ImportedCase):
    async def asyncSetUp(self):
        with mock.patch.object(limits, "WORKER_FILES", limits.WORKER_FILES + SPLITS):
            await super().asyncSetUp()
        change = mock.patch.object(fy_backend_memory, "WORK_FIRST", 0)
        change.start()
        self.addCleanup(change.stop)

    async def test_six_run_at_once_and_the_seventh_lets_the_least_used_one_rest(self):
        names = ["p%d" % n for n in range(7)]
        for pid in names[:6]:
            self.install(pid, source=USUAL)
            self.assertTrue(await self.call(pid, "ping"))
        numbers = [self.worker(pid) for pid in names[:6]]
        self.assertTrue(all(await asyncio.gather(*(self.call(pid, "ping") for pid in names[:6]))))
        self.assertEqual([self.worker(pid) for pid in names[:6]], numbers, "nobody had to rest")
        for pid in names[:6]:  # Calls at the same moment end in any order, and then p0 need not be the least used.
            self.assertTrue(await self.call(pid, "ping"))
        for pid in names[6:]:
            self.install(pid, source=USUAL)
            self.assertTrue(await self.call(pid, "ping"))
        self.assertEqual([pid for pid in names if self.worker(pid)[0] == "stopped"], ["p0"])
        self.assertTrue(await self.call("p0", "ping"), "it comes back by itself")

    async def test_one_that_needs_much_gets_it_and_the_others_come_back(self):
        for pid in ("one", "two", "three", "large"):
            self.install(pid, source=USUAL)
            await self.call(pid, "ping")
        self.assertEqual(await self.call("large", "hold", 8), 8 << 20)
        for pid in ("one", "two", "three"):
            self.assertTrue(await self.call(pid, "ping"))

    async def test_ten_with_work_of_their_own_run_at_once_because_quiet_ones_pack_what_they_do_not_use(self):
        """Nobody rests, and the work of each goes on. Counted as in the real service, where there is swap to spare."""
        shares = self.supervisor.memory.shares
        if not shares._swap():
            self.skipTest("this computer has no swap")
        change = mock.patch.object(shares, "_spare_swap", lambda: 1000)
        change.start()
        self.addCleanup(change.stop)
        # Framey packs only where swap is packed memory, as on the headset. Linux does the same with swap on a disk, as at GitHub.
        change = mock.patch.object(fy_backend_pack.Packs, "_possible", lambda _: True)
        change.start()
        self.addCleanup(change.stop)
        names = ["p%d" % n for n in range(10)]
        numbers = {}
        for pid in names:
            self.install(pid, source=LOOPS)
            self.assertTrue(await self.call(pid, "ping"))
            numbers[pid] = self.worker(pid)
            shares.began[pid] = shares.began[pid][0], 0  # as if a minute had gone by
            self.supervisor._ws[pid].called -= 61
        self.assertEqual({pid: self.worker(pid) for pid in names}, numbers, "nobody had to rest")
        self.assertGreater(self.supervisor._ws["p0"].packed, 0)
        self.assertGreater(shares._parts(self.supervisor._ws["p0"].os_pid)["Swap"], 2)
        before = [await self.call(pid, "turns") for pid in names]
        await asyncio.sleep(0.5)
        after = [await self.call(pid, "turns") for pid in names]
        self.assertTrue(all(b > a for a, b in zip(before, after)), (before, after))
        used = shares._used(self.supervisor._running())
        self.assertLess(sum(used.values()) + fy_backend_memory.FRAMEY_MB, fy_backend_memory.SERVICE_MB)


if __name__ == "__main__":
    unittest.main()
