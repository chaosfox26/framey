"""A Framey that already keeps an older copy, and a power cut after any number of changes on the disk."""

import os
import shutil
import unittest
from unittest import mock

import jharness as H

OLDER, RUNNING, NEXT = "1" * 40, "a" * 40, "b" * 40
BEFORE = {OLDER: None, RUNNING: OLDER, NEXT: RUNNING}
HELD = ("plugins", "store")


class Power(BaseException):
    pass


class PowerCut:
    """The disk accepts this many changes. Then the power goes, and nothing after it arrives."""

    def __init__(self, allowed, fy):
        self.allowed, self.done, self.fy = allowed, [], fy

    def __enter__(self):
        parts = [(os, name) for name in ("rename", "unlink", "rmdir", "mkdir")]
        moves = self.fy.use("fy_unfinished_install")
        if hasattr(moves, "trade_places"):
            parts.append((moves, "trade_places"))
        self.patches = [mock.patch.object(owner, name, self.limit(owner, name)) for owner, name in parts]
        for patch in self.patches:
            patch.start()
        return self

    def __exit__(self, kind, error, trace):
        for patch in self.patches:
            patch.stop()
        self.cut = kind is Power
        return self.cut

    def limit(self, owner, name):
        real = getattr(owner, name)

        def once(*args, **kwargs):
            if len(self.done) >= self.allowed:
                raise Power
            result = real(*args, **kwargs)
            self.done.append(name)
            return result

        return once


class Case(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy, self.root = self.loader.fy, self.loader.root
        self.bak, self.new = self.fy.sib(".bak"), self.fy.sib(".new")
        self.loader.plugin("mine")
        (self.root / "store" / "kept.txt").write_text("mine")
        shutil.copytree(self.root, self.bak, ignore=shutil.ignore_patterns(*HELD, "__pycache__"))
        (self.bak / ".version").write_text(OLDER)
        self.serve()
        patch = mock.patch.object(self.fy, "starts", lambda _: True)
        patch.start()
        self.addCleanup(patch.stop)

    def serve(self, files=None, tag="v9.0.0"):
        net = self.loader.net
        net.json("chaosfox26/framey/releases/latest", {"tag_name": tag, "body": "", "assets": []})
        net.json("chaosfox26/framey/releases/tags/" + tag, {"tag_name": tag, "body": "", "assets": []})
        net.commit("chaosfox26", "framey", tag, NEXT)
        top = "framey-" + NEXT
        net.archive("chaosfox26", "framey", NEXT, H.mkzip(files, top=top) if files else H.whole_package(top))

    def version(self, folder):
        return (folder / ".version").read_text() if (folder / ".version").is_file() else None

    def tree(self, folder):
        found = (p for p in folder.rglob("*") if "__pycache__" not in p.parts)
        return {str(p.relative_to(folder)): p.read_bytes() if p.is_file() else None for p in found}

    async def cut_right_after_the_swap(self, allowed):
        await self.asyncSetUp()
        with PowerCut(allowed, self.fy):
            await self.fy.install_loader("v9.0.0", NEXT)
        return self.version(self.root) == NEXT

    def plugins_are_home(self):
        self.assertTrue((self.root / "plugins" / "mine" / "plugin.json").is_file())
        self.assertEqual((self.root / "store" / "kept.txt").read_text(), "mine")

    async def one_runs_and_going_back_works(self):
        now = self.version(self.root)
        self.assertTrue(self.fy.loader_ok(self.root))
        self.plugins_are_home()
        self.assertEqual(await self.fy.loader_roll(None), {"ok": "framey", "restart": True})
        self.assertEqual(self.version(self.root), BEFORE[now])
        self.assertTrue(self.fy.loader_ok(self.root))
        self.plugins_are_home()
        return now
