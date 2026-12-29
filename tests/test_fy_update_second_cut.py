"""A second power cut, during the start that finishes a cut update, costs nothing.

The Framey and the power cut are in fixtures/j/over_kept.py. Each long search has a file of its own,
because every test file has its own time limit.
"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "fixtures" / "j"))

from over_kept import NEXT, Case, PowerCut


class PowerTests(Case):
    async def test_a_second_power_cut_during_the_start_that_finishes_it_costs_nothing(self):
        first = 0
        while not await self.cut_right_after_the_swap(first):
            first += 1
        for allowed in range(0, 400, 7):
            with self.subTest(allowed):
                self.assertTrue(await self.cut_right_after_the_swap(first))
                with PowerCut(allowed, self.fy) as power:
                    self.fy.recover()
                self.fy.recover()
                self.assertEqual(await self.one_runs_and_going_back_works(), NEXT)
            if not power.cut:
                break


if __name__ == "__main__":
    unittest.main()
