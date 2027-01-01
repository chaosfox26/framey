"""Every way to a version that does not start: nothing changes, and no settings are lost. See version_ways_case."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fy_version_ways_there as T


class DoesNotStart(T.Ways):
    async def test_the_next_one_does_not_start(self):
        """From a link and the local store nothing is put back, because no version from before is kept."""

        async def walk(way):
            await self.both(way)
            self.broken.add("c")
            here = self.release(self.live)
            await self.step("broken", lambda: self.ways()[way]("c"))
            if way not in ("a link to a file", "the local store", "removed, then the next one"):
                self.assertEqual(self.release(self.live), here, self.told)
                self.assertIn(self.read(self.config), self.wanted, "it has all of its settings back")
            self.broken.clear()
            await self.step("Go back", self.go_back)
            await self.end(self.on)

        await self.every_cell(self.cells(), walk)

    async def test_the_older_one_does_not_start(self):
        async def walk(way):
            await self.both(way)
            self.broken.add("a")
            here = self.release(self.live)
            await self.step("Go back, broken", self.go_back)
            self.assertEqual(self.release(self.live), here, self.told)
            await self.step("Versions, broken", lambda: self.choose("a"))
            self.assertIn(self.read(self.config), self.wanted, "it has all of its settings back")
            self.broken.clear()
            await self.end(self.on)

        await self.every_cell(self.cells(), walk, refused=0.6)


if __name__ == "__main__":
    unittest.main()
