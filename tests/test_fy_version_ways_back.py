"""Every way to the version before, and every way forward again, from a list: no settings are lost. See version_ways_case."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import version_ways_case as W


class Ways(W.Ways):
    """What the tests here and in test_fy_version_ways_older share."""

    async def removed_first(self, release):
        await self.remove()
        await self.choose(release, source="stable")

    def there(self):
        return {
            "Go back": self.go_back,
            "Versions": self.choose,
            "an older file": self.file,
            "a link to an older file": self.link,
            "the local store": self.local_store,
            "Plugin tools": self.tools,
            "removed, then an older one": self.removed_first,
        }

    def forward(self):
        return {
            "Go back": self.go_back,
            "Update": self.update,
            "Versions": self.choose,
            "a file": self.file,
        }

    async def update(self, release):
        if self.frozen():
            await self.let_it_update()
        await self.from_list(release)

    async def walk(self, there, forward):
        await self.step("a", lambda: self.from_list("a"))
        await self.step("b", lambda: self.from_list("b"))
        await self.step(there, lambda: self.there()[there]("a"))
        await self.step(forward, lambda: self.forward()[forward]("b"))
        await self.end(self.later)

    def cells(self, *there):
        return [{"there": x, "forward": y} for x in there for y in self.forward()]


class BackAndForward(Ways):
    async def test_go_back(self):
        await self.every_cell(self.cells("Go back"), self.walk)

    async def test_versions(self):
        await self.every_cell(self.cells("Versions"), self.walk)


if __name__ == "__main__":
    unittest.main()
