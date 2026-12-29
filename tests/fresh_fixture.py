"""Starts Framey with one of its files missing or damaged, as a new process would find it."""

import ast
import asyncio
import pathlib
import subprocess
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

NEXT = "b" * 40
SMOKE_OK = subprocess.CompletedProcess([], 0, b"framey-smoke-ok\n", b"")
PARTS = sorted(
    f.relative_to(H.REPO).as_posix()
    for f in H.repo_files()
    if f.suffix in (".py", ".js") and f.name != "framey.py"
)
PACKAGE = H.mkzip(H.full_tree(), top="framey-" + NEXT)
# The Python files in starters/ are shown and copied, never loaded as a part of Framey.
MODULES = [name for name in PARTS if name.endswith(".py") and "/" not in name]


def cut_short(text, python):
    """The first part of a file. For Python the cut that is hardest to see: the rest still loads."""
    lines = text.splitlines(True)
    if not python:
        return "".join(lines[: len(lines) // 2])
    tops = [node.lineno - 1 for node in ast.parse(text).body[1:]]
    return "".join(lines[: next(n for n in tops if n >= len(lines) // 2 or n == tops[-1])])


class FreshCase(unittest.IsolatedAsyncioTestCase):
    """Each start imports its own copy of every module, as a new process would."""

    def start_fresh(self, name, kind="damaged", prepare=None):
        saved = {n: sys.modules.pop(n) for n in list(sys.modules) if n.startswith("fy_")}
        path = list(sys.path)
        # Also a copy that an earlier test left in the same process: it would fill the gap.
        sys.path[:] = [p for p in path if not (pathlib.Path(p or ".") / "framey.py").exists()]

        def broken(loader):
            if prepare:
                prepare(loader)
            if name:
                self.damage(loader, name, kind)

        loader = H.Loader(prepare=broken)
        loader.plugin("sample")
        loader.net.json("chaosfox26/framey/releases/latest", {"tag_name": "v9.0.0", "body": ""})
        loader.net.commit("chaosfox26", "framey", "v9.0.0", NEXT)
        loader.net.archive("chaosfox26", "framey", NEXT, PACKAGE)

        async def tabs():
            return []

        loader.fy.tabs = tabs

        async def finish():
            await loader.close()
            for n in [n for n in sys.modules if n.startswith("fy_")]:
                del sys.modules[n]
            sys.modules.update(saved)
            sys.path[:] = path

        return loader, finish

    def damage(self, loader, name, kind):
        """What a power cut or a slip can leave: nothing, an empty file, half of it, or nonsense."""
        for path in (loader.root / part for part in name.split("+")):
            if kind == "missing":
                path.unlink()
            elif kind == "empty":
                path.write_bytes(b"")
            elif kind == "zeros":
                path.write_bytes(b"\0" * path.stat().st_size)
            elif kind == "cut short":
                path.write_text(cut_short(path.read_text(), path.suffix == ".py"))
            else:
                path.write_text("def broken(:\n")

    async def running(self, fy):
        """Start Framey and return its task once start-up settled."""
        with mock.patch.object(asyncio.get_running_loop(), "add_signal_handler"):
            task = asyncio.ensure_future(fy.main())
            await asyncio.wait((task,), timeout=0.1)
        return task

    async def end(self, task):
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
