"""A real supervisor with real worker processes and short time limits, for the supervisor tests."""

import asyncio
import os
import shutil
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent / "fixtures" / "a"))

import harness
import fy_backend_process
import fy_backend_rules
import fy_backend_start
import fy_backend_places
import fy_backend_talk
import fy_supervisor
from fy_supervisor import Supervisor

LINUX = unittest.skipUnless(sys.platform.startswith("linux"), "needs Linux: process groups, SIGTERM semantics, /proc")
FAST_LIMITS = {
    "timeout": (10, 0.2, 60),
    "idle": (120, 0.2, 3600),
    "concurrency": (1, 1, 8),
    "memory_mb": (32, 16, 64),
    "startup_timeout": (10, 0.5, 60),
}


TEST_LIMIT = 60  # seconds for one test, so that a wait without an end fails instead of staying for ever


def end_after(seconds=TEST_LIMIT):
    """Cancel everything in the running test when it takes too long. Call it first in asyncSetUp."""

    def late():
        for task in asyncio.all_tasks(loop):
            task.cancel("the test took longer than %d seconds" % seconds)

    loop = asyncio.get_running_loop()
    return loop.call_later(seconds, late)


def take_away(folder, limit=5):
    """Remove a test's folder. A thread of Framey may still be clearing a plugin's temporary files in it, so it is tried
    again for a moment. What stays all the same is named, and fails the test."""
    end = time.monotonic() + limit
    while folder.exists():
        shutil.rmtree(folder, ignore_errors=True)
        if folder.exists():
            if time.monotonic() > end:
                left = sorted(str(it.relative_to(folder)) for it in folder.rglob("*"))
                raise AssertionError("the folder of this test stays: %s" % left[:20])
            time.sleep(0.05)


class SupCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.addCleanup(end_after().cancel)
        self.root = harness.make_root()
        self.host = harness.FakeHost(self.root)
        self.sup = Supervisor(self.host)
        env = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.root / "run")})
        env.start()
        self.addCleanup(env.stop)
        for owner, name, value in (
            (fy_backend_talk, "PING_GRACE", 0.5),
            (fy_backend_process, "TERM_WAIT", 1.0),
            (fy_backend_process, "KILL_WAIT", 1.0),
            (fy_supervisor, "UNLOAD_WAIT", 1.5),
            (fy_backend_places, "SLOT_WAIT", 0.6),
            (fy_backend_start, "HOOK_GRACE", 0.3),
        ):
            patcher = mock.patch.object(owner, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.dict(fy_backend_rules.LIMITS, FAST_LIMITS)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(take_away, self.root)
        self.addAsyncCleanup(self.sup.shutdown, 2.0)

    def reg(self, pid, fixture, **backend):
        manifest = {"backend": backend} if backend else {}
        d, m = harness.make_plugin(self.root, pid, fixture, manifest)
        self.sup.register(pid, d, m)
        return d, m

    def declared_sizes_only(self):
        """As where fy_backend_memory is missing, or real use cannot be read."""
        self.sup.memory.shares = None

    def opened_minutes_apart(self):
        """No plugin is still in its first 30 seconds, in which fy_backend_memory lets it work on."""
        try:
            import fy_backend_memory
        except ModuleNotFoundError:
            return  # without it any idle plugin may rest at once
        early = mock.patch.object(fy_backend_memory, "WORK_FIRST", 0)
        early.start()
        self.addCleanup(early.stop)

    def worker(self, pid):
        return self.sup._ws[pid]

    def state(self, pid):
        return self.sup.status()[pid]["state"]

    def data_dir(self, pid):
        return self.host.HOME / ".local" / "share" / "framey" / pid

    def hooks(self, pid):
        p = self.data_dir(pid) / "hooks.log"
        return p.read_text().splitlines() if p.exists() else []

    async def until(self, predicate, limit=8):
        end = time.monotonic() + limit
        while not predicate():
            if time.monotonic() > end:
                self.fail("condition not reached")
            await asyncio.sleep(0.02)
