"""Framey starts with any one of its parts empty, cut short or broken.

This is one share of the parts; all shares are the same. How they are shared out is in
fixtures/j/shares.py, what is done with each part in fixtures/j/start_up.py.
"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "fixtures" / "j"))

import start_up


class ShareTests(start_up.DamagedCase):
    async def test_its_share_of_the_parts(self):
        await self.share_of(__file__)


if __name__ == "__main__":
    unittest.main()
