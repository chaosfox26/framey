"""Every way to the next version, also when it throws the settings away. See version_ways_case."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fy_versions as V
import version_ways_case as W

OWN = {"source": "custom", "url": V.OWN}


class Ways(W.Ways):
    """What the tests here and in test_fy_version_ways_broken share."""

    async def own_list(self, release):
        try:
            await self.from_store(release, **OWN)
        except W.Refused:
            await self.choose(release)

    async def chosen(self, release):
        self.offer_release(release)
        await self.loader.core("catalog_details", {"id": "lamp", "refresh": True})
        await self.choose(release, **({} if self.live.exists() else {"source": "stable"}))

    async def removed(self, release):
        if self.live.exists():
            await self.remove()
        await self.from_store(release)

    async def all_at_once(self, release):
        await (self.update_all if self.live.exists() else self.from_store)(release)

    def ways(self):
        return {
            "Store": self.from_list,
            "own list": self.own_list,
            "Update all": self.all_at_once,
            "Versions": self.chosen,
            "a file": self.file,
            "a link to a file": self.link,
            "the local store": self.local_store,
            "removed, then the next one": self.removed,
        }

    def cells(self):
        return [{"way": way} for way in self.ways()]

    async def on(self, release):
        """That way, or where the numbers forbid it, a file."""
        try:
            await self.ways()[self.way](release)
        except W.Refused:
            await self.file(release)

    async def both(self, way):
        self.way = way
        await self.step("a", lambda: self.on("a"))
        await self.step(way, lambda: self.on("b"))
        self.assertEqual(self.release(self.live), "b", self.told)


class There(Ways):
    async def test_back_twice(self):
        async def walk(way):
            await self.both(way)
            for _ in range(4):
                await self.step("Go back", self.go_back)
            await self.end(self.on)

        await self.every_cell(self.cells(), walk)

    async def test_nobody_goes_back(self):
        """A bad update threw the settings away, and more updates follow."""

        async def walk(way):
            await self.both(way)
            await self.end(self.on)

        await self.every_cell(self.cells(), walk)


if __name__ == "__main__":
    unittest.main()
