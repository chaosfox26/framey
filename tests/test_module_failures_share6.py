"""With any one of its files missing or broken, Framey starts, helps the person and stops.

This is one share of the files; all shares are the same. How they are shared out is in
fixtures/j/shares.py, what is done with each file in fixtures/j/module_cases.py.
"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "fixtures" / "j"))

import module_cases


class ShareTests(module_cases.DamageCase):
    def test_its_share_of_the_files(self):
        self.share_of(__file__)


if __name__ == "__main__":
    unittest.main()
