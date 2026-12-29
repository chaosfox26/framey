"""A Framey that can be damaged on disk, and what a new process makes of it with one file missing."""

import asyncio
import json
import shutil
import subprocess
import sys
import unittest
from unittest import mock

import jharness as H
from shares import share

NEXT = "b" * 40
SMOKE_OK = subprocess.CompletedProcess([], 0, b"framey-smoke-ok\n", b"")


class RepairCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy, self.root = self.loader.fy, self.loader.root
        self.loader.plugin("sample")
        self.loader.net.archive(
            "chaosfox26", "framey", NEXT, H.whole_package("framey-" + NEXT)
        )
        self.new, self.bak = self.fy.sib(".new"), self.fy.sib(".bak")

    async def install(self):
        with mock.patch("subprocess.run", return_value=SMOKE_OK):
            return await self.fy.install_loader("v9.0.0", NEXT)

    def back_up(self):
        shutil.copytree(self.root, self.bak, ignore=shutil.ignore_patterns("plugins", "store"))


FRESH = """
import importlib.util, json, pathlib, sys
root = pathlib.Path(sys.argv[1])
pathlib.Path.home = classmethod(lambda cls: root.parent)
spec = importlib.util.spec_from_file_location("fresh_framey", root / "framey.py")
fy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fy)
if sys.argv[2] == "quick":
    fy.starts = lambda copy: True
fy.recover()
print(json.dumps([fy.loader_ok(fy.ROOT), fy.sib(".bak").exists()]))
"""


class MissingCase(RepairCase):
    async def one(self, name):
        self.back_up()
        (self.root / name).unlink()
        # Loading the whole backup first is the same for every file, so three do it for real.
        check = "whole" if name in ("fy_net.py", "fy_names.py", "inject.js") else "quick"
        out = await asyncio.to_thread(
            subprocess.run,
            [sys.executable, "-I", "-B", "-c", FRESH, str(self.root), check],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), [True, False])
        self.assertTrue((self.root / "plugins" / "sample" / "plugin.json").is_file())

    async def share_of(self, file):
        for name in share(file, sorted(set(self.fy.MANIFEST) - {"framey.py"})):
            with self.subTest(missing=name):
                await self.one(name)
