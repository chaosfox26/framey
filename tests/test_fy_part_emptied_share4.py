"""With any one of its files empty or cut short, Framey starts, says so and repairs itself.

This is one share of the files; all shares are the same. How they are shared out is in
fixtures/j/shares.py, what is done with each file in fixtures/j/any_part.py.
"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "fixtures" / "j"))

import any_part


class ShareTests(any_part.EmptiedCase):
    async def test_its_share_of_the_files(self):
        await self.share_of(__file__)


if __name__ == "__main__":
    unittest.main()
