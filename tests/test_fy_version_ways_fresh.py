"""An older version from the local store, or after the plugin was removed: no settings are lost. See version_ways_case."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fy_version_ways_back as B


class FreshAndForward(B.Ways):
    async def test_the_local_store_and_removed_first(self):
        cells = self.cells("the local store", "removed, then an older one")
        await self.every_cell(cells, self.walk)


if __name__ == "__main__":
    unittest.main()
