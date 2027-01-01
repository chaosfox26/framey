"""Framey ends in the middle of a change, after an update threw the settings away: at every rename and before every
deletion. The next start has a whole plugin, and no settings are lost. See version_ways_case."""

import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import version_ways_case as W
from test_fy_version_settings import Cut


class CutOff(W.Ways):
    async def every_cut(self, prepare, press, gone="nothing"):
        cut_at, finished, real = 0, False, {Path: Path.rename, shutil: shutil.rmtree}
        while not finished:
            cut_at, count = cut_at + 1, 0

            def until(change, stop=cut_at):
                def run(*a, **k):
                    nonlocal count
                    count += 1
                    if count >= stop:
                        raise Cut  # Nothing after it is done either.
                    return change(*a, **k)

                return run

            await prepare()
            with (
                mock.patch.object(Path, "rename", until(real[Path])),
                mock.patch.object(shutil, "rmtree", until(real[shutil])),
            ):
                try:
                    await press()
                except Cut:
                    pass
                finished = count < cut_at
            self.fy.recover()
            await self.fy.reload("lamp")
            with self.subTest(cut=cut_at, finished=finished):
                self.assertIn(self.release(self.live) or gone, "abc")
                self.lost(self.on_the_drive())
                await self.end(self.from_list)
        self.assertGreater(cut_at, 6)

    async def used(self, kind="reset"):
        await self.begin("plainly newer", kind)
        await self.step("a", lambda: self.from_list("a"))
        await self.step("b", lambda: self.from_list("b"))
        self.type_over("typed-last")

    def method(self, module, name, **arg):
        """Past the door that turns every fault into a sentence."""
        return self.fy.use(module).METHODS[name](self.fy.host, {"id": "lamp", **arg})

    async def test_the_next_update(self):
        for kind in ("reset", "data"):

            async def prepare(kind=kind):
                await self.used(kind)
                self.offer_release("c")
                row = await self.loader.core("catalog_details", {"id": "lamp", "refresh": True})
                self.identity = row["entry"]["identity"]

            await self.every_cut(
                prepare,
                lambda: self.method(
                    "fy_catalog", "catalog_install", identity=self.identity, confirm=True
                ),
            )

    async def test_going_back(self):
        for kind in ("reset", "data"):
            await self.every_cut(
                lambda kind=kind: self.used(kind), lambda: self.method("fy_versions", "versions_back")
            )

    async def test_going_back_and_forward(self):
        async def prepare():
            await self.used()
            await self.step("Go back", self.go_back)
            self.type_over("typed-in-the-older-one")

        await self.every_cut(prepare, lambda: self.method("fy_versions", "versions_back"))

    async def test_removing_it(self):
        await self.every_cut(self.used, lambda: self.fy.uninstall({"id": "lamp", "purge": False}), "")


if __name__ == "__main__":
    unittest.main()
