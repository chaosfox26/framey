"""The version that is there already, once more on every way: no settings are lost. See version_ways_case."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fy_version_ways_there as T


class Again(T.Ways):
    async def test_the_same_one_again(self):
        async def walk(way):
            await self.both(way)
            again = self.release(self.live)
            await self.step("again", lambda: self.ways()[way](again))
            await self.step("clean", lambda: self.choose(again))
            await self.step("Go back", self.go_back)
            await self.end(self.on)

        await self.every_cell(self.cells(), walk)


if __name__ == "__main__":
    unittest.main()
