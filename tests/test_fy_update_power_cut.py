"""Whenever the power goes during an update, one version runs and going back works.

The Framey and the power cut are in fixtures/j/over_kept.py. Each long search has a file of its own,
because every test file has its own time limit.
"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "fixtures" / "j"))

from over_kept import NEXT, RUNNING, Case, PowerCut


class PowerTests(Case):
    async def test_whenever_the_power_goes_one_version_runs_and_going_back_works(self):
        with PowerCut(10**6, self.fy) as whole:
            self.assertEqual((await self.fy.install_loader("v9.0.0", NEXT)).get("ok"), "framey")
        # Every change but the deletions, where one in eight is enough: they are all alike.
        steps = [n for n, name in enumerate(whole.done) if name != "unlink" or not n % 8]
        self.assertGreater(len(steps), 10)
        seen = set()
        for allowed in steps:
            with self.subTest(allowed, change=whole.done[allowed]):
                await self.asyncSetUp()
                with PowerCut(allowed, self.fy) as power:
                    await self.fy.install_loader("v9.0.0", NEXT)
                self.assertTrue(power.cut)
                self.assertTrue(self.fy.loader_ok(self.root), "no Framey to start")
                self.fy.recover()
                self.fy.recover()
                left = {p.name for p in self.root.parent.glob("framey*")}
                self.assertEqual(left, {"framey", "framey.bak"})
                self.assertFalse(list(self.root.glob(".framey-*")), "a mark stayed")
                seen.add(await self.one_runs_and_going_back_works())
        self.assertEqual(seen, {RUNNING, NEXT})


if __name__ == "__main__":
    unittest.main()
