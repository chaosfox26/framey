"""An undamaged Framey starts, helps the person and stops.

The same is asked with each of its files missing or broken, in test_module_failures_share1.py and its
neighbours. They would pass or fail for a reason of their own if this did not hold.
"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "fixtures" / "j"))

import jharness as H
from module_cases import problem_with


class WholeFrameyTests(unittest.TestCase):
    def test_a_whole_framey_does_all_of_it(self):
        self.assertIsNone(problem_with("icon.svg", (H.REPO / "icon.svg").read_text()))


if __name__ == "__main__":
    unittest.main()
