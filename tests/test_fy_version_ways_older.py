"""An older version from a file or Plugin tools, and forward again: no settings are lost. See version_ways_case."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fy_version_ways_back as B


class OlderAndForward(B.Ways):
    async def test_plugin_tools(self):
        await self.every_cell(self.cells("Plugin tools"), self.walk)

    async def test_an_older_file(self):
        await self.every_cell(self.cells("an older file", "a link to an older file"), self.walk)


if __name__ == "__main__":
    unittest.main()
