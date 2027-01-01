"""A plugin from its own project: the same version again, one that does not start, and Reset. See version_ways_case."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_fy_version_ways_github as G


class GitHubMore(G.Ways):
    async def test_nobody_goes_back_and_the_same_one_clean(self):
        async def walk(way, clean):
            await self.step(way, lambda: self.on(way))
            if clean:
                await self.step("clean", lambda: self.choose("b"))
            await self.end(self.later)

        await self.every_cell([{"way": x, "clean": y} for x in self.ways() for y in (0, 1)], walk)

    async def test_one_that_does_not_start(self):
        async def walk(way):
            await self.step(way, lambda: self.on(way))
            self.broken.add("c")
            await self.step("broken", lambda: self.ways()[way]("c"))
            self.assertEqual(self.release(self.live), "b", self.told)
            self.assertIn(self.read(self.config), self.wanted, "it has all of its settings back")
            self.broken.clear()
            await self.step("Go back", self.go_back)
            await self.end(self.later)

        await self.every_cell([{"way": x} for x in self.ways()], walk, refused=0.6)

    async def test_a_reset_that_was_asked_for_keeps_nothing(self):
        """That button says that the settings go for good. So no copy of them stays, and no folder appears later."""
        for earlier in (False, True):
            with self.subTest(earlier=earlier):
                await self.begin("plainly newer", "kept")
                if earlier:
                    await self.step("Versions", lambda: self.choose("b"))
                self.write("a-made-up-secret", self.release(self.live))
                arg = {"id": "lamp", "reset": True, "confirm": True}
                self.good(await self.loader.core("repair", arg))
                self.assertNotIn("a-made-up-secret", self.on_the_drive())


if __name__ == "__main__":
    unittest.main()
