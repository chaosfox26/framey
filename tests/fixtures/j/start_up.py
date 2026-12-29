"""Framey's real start, with one of its parts damaged beforehand. Used by the start-up tests."""

import asyncio
import json
import sys
import unittest
from unittest import mock

import jharness as H
from shares import share

BACKEND = "async def call(method, arg):\n    return None\n"


def fy_names():
    return [n for n in sys.modules if n.startswith("fy_")]


class StartCase(unittest.IsolatedAsyncioTestCase):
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

    @staticmethod
    def variants(src):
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


class DamagedCase(StartCase):
    async def one(self, name, kind, text):
        await self.boot(name, text, check=self.keeps_the_settings)

    async def share_of(self, file):
        cases = [
            (f.name, kind, text)
            for f in sorted(H.repo_files())
            if f.name.startswith("fy_") and f.suffix == ".py"
            for kind, text in self.variants(f.read_text()).items()
        ]
        for case in share(file, cases):
            with self.subTest(module=case[0], kind=case[1]):
                await self.one(*case)
