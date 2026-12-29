"""Framey starts with any one of its parts empty, cut short or broken, and with its folders in a bad state."""

import asyncio
import json
import pathlib
import shutil
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

BACKEND = "async def call(method, arg):\n    return None\n"


def fy_names():
    return [n for n in sys.modules if n.startswith("fy_")]


class StartupTests(unittest.IsolatedAsyncioTestCase):
    async def boot(self, broken=None, text="", prep=None, check=None):
        saved = {n: sys.modules.pop(n) for n in fy_names()}
        path = list(sys.path)
        loader = H.Loader(prepare=lambda x: (x.root / broken).write_text(text) if broken else None)
        try:
            loader.plugin("a", {"api": 1}, backend=BACKEND)
            (loader.home / ".config" / "framey" / "settings.json").write_text(json.dumps({"prefs": {"autocheck": True}}))
            if prep:
                prep(loader)
            fy = loader.fy

            async def tabs():
                return []

            fy.tabs = tabs
            with mock.patch.object(asyncio.get_running_loop(), "add_signal_handler"):
                try:
                    await asyncio.wait_for(fy.main(), 0.2)
                except asyncio.TimeoutError:
                    if check:
                        check(fy)
                    return
            self.fail("main() returned instead of running")
        finally:
            await loader.close()
            for n in fy_names():
                del sys.modules[n]
            sys.modules.update(saved)
            sys.path[:] = path

    def variants(self, src):
        cut = src.find("\ndef ")
        if cut < 0:
            cut = src.find("\nclass ")
        return {"empty": "", "truncated": src[: cut + 1] if cut > 0 else src[: len(src) // 2], "syntax": "def broken(:\n"}

    def keeps_the_settings(self, fy):
        if "fy_config" in fy.damaged() or "fy_names" in fy.damaged():
            # Nothing can read the settings without these, so Framey only offers its repair.
            self.assertEqual(json.loads(fy.CONF.read_text()), {"prefs": {"autocheck": True}})
        else:
            self.assertIs(fy.pref("autocheck"), True)

    async def test_the_loader_starts_with_any_single_fy_module_empty_truncated_or_broken(self):
        for f in sorted(H.repo_files()):
            if not (f.name.startswith("fy_") and f.suffix == ".py"):
                continue
            for kind, text in self.variants(f.read_text()).items():
                with self.subTest(module=f.name, kind=kind):
                    await self.boot(f.name, text, check=self.keeps_the_settings)

    async def test_the_loader_starts_when_plugins_is_a_file(self):
        def make_file(loader):
            shutil.rmtree(loader.plugins)
            loader.plugins.write_text("not a folder")

        await self.boot(prep=make_file, check=lambda fy: self.assertEqual((fy.manifests(), fy.catalog()), ([], [])))

    async def test_the_loader_starts_when_the_store_is_missing(self):
        await self.boot(prep=lambda loader: shutil.rmtree(loader.root / "store"), check=lambda fy: self.assertEqual(fy.catalog(), []))


if __name__ == "__main__":
    unittest.main()
