"""Memory that Framey has finished with goes back to Linux, and only where that is safe."""

import asyncio
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent)]
import fy_give_back
import fy_startup
from supervisor_fixture import SupCase
from updates_fixture import Base

ROOT = Path(__file__).resolve().parent.parent
# Many pieces are freed and one after them stays, so the C library cannot shorten its store by itself.
SCATTERED = """
import ctypes, os, sys
sys.path.insert(0, sys.argv[1])
import fy_give_back
c = ctypes.CDLL(None)
c.malloc.restype, c.malloc.argtypes, c.free.argtypes = ctypes.c_void_p, [ctypes.c_size_t], [ctypes.c_void_p]
held = lambda: int(open("/proc/self/statm").read().split()[1]) * os.sysconf("SC_PAGESIZE") / (1 << 20)
pieces = [c.malloc(60000) for _ in range(400)]
for piece in pieces:
    ctypes.memset(piece, 1, 60000)
last = c.malloc(60000)
for piece in pieces:
    c.free(piece)
before = held()
fy_give_back.give_back()
print(before - held())
"""

# As in Framey: threads that stay fetch and unpack something, one after the other, and some small thing of each is kept.
IN_THREADS = """
import ctypes, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, sys.argv[1])
import fy_give_back
if sys.argv[2] == "small":
    fy_give_back.keep_small()
c = ctypes.CDLL(None)
c.malloc.restype, c.malloc.argtypes, c.free.argtypes = ctypes.c_void_p, [ctypes.c_size_t], [ctypes.c_void_p]
own = lambda: int(next(r for r in open("/proc/self/smaps_rollup") if r.startswith("Private_Dirty")).split()[1]) / 1024
def used(size):
    piece = c.malloc(size)
    ctypes.memset(piece, 1, size)
    return piece
def work():
    c.free(used(8 << 20))
    pieces = [used(8 << 20)] + [used(60000) for _ in range(40)]
    used(60000)
    for piece in pieces:
        c.free(piece)
threads = [ThreadPoolExecutor(1) for _ in range(6)]
[t.submit(int).result() for t in threads]
before = own()
[t.submit(work).result() for t in threads]
print(own() - before, c.prctl(42, *map(ctypes.c_ulong, (0, 0, 0, 0))))
"""


class StayingSmall(unittest.TestCase):
    def grown(self, how):
        done = subprocess.run(
            [sys.executable, "-B", "-c", IN_THREADS, str(ROOT), how], capture_output=True, text=True
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        grown, no_large_pages = done.stdout.split()
        return float(grown), no_large_pages == "1"

    def test_what_threads_used_for_a_moment_does_not_stay(self):
        grown, no_large_pages = self.grown("small")
        self.assertTrue(no_large_pages)
        self.assertLess(grown, 6)

    def test_framey_asks_for_it_before_anything_else(self):
        framey, asked = sys.modules.get("framey") or __import__("framey"), []
        part = SimpleNamespace(keep_small=lambda: asked.append("small"))
        loop = mock.Mock(run_until_complete=lambda work: (work.close(), asked.append("start")))
        with (
            mock.patch.object(framey, "use", lambda name: part if name == "fy_give_back" else None),
            mock.patch.object(framey.asyncio, "new_event_loop", lambda: loop),
            mock.patch.object(framey.asyncio, "set_event_loop"),
            mock.patch.object(framey.os, "_exit"),
        ):
            framey.main_entry()
            self.assertEqual(asked, ["small", "start"])
            for part in (None, SimpleNamespace()):  # Missing, or damaged: Framey starts all the same.
                framey.main_entry()
        self.assertEqual(asked, ["small", "start", "start", "start"])

    def test_where_it_cannot_be_asked_nothing_happens(self):
        with mock.patch("ctypes.CDLL", side_effect=OSError("another C library")):
            self.assertIsNone(fy_give_back.keep_small())


class GivingBack(unittest.TestCase):
    def test_what_was_freed_goes_back_to_linux(self):
        done = subprocess.run(
            [sys.executable, "-B", "-c", SCATTERED, str(ROOT)], capture_output=True, text=True
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertGreater(float(done.stdout), 15)

    def test_where_it_cannot_be_asked_nothing_happens_and_nothing_is_loaded(self):
        for there in ({}, {"ctypes": SimpleNamespace(CDLL=lambda _: SimpleNamespace())}):
            with self.subTest(there), mock.patch.object(sys, "modules", there):
                self.assertIsNone(fy_give_back.give_back())
                self.assertEqual(len(sys.modules), len(there))

    def test_it_is_asked_once_all_files_were_read(self):
        host = mock.Mock(NOTED=set(), MANIFEST=())
        asyncio.run(fy_startup.name_damaged_parts(host))
        host.use("fy_give_back").give_back.assert_called_once_with()


class AfterTheLook(Base):
    async def test_it_is_asked_after_every_look_also_one_that_failed(self):
        asked = mock.Mock()
        self.host.state["prefs"] = {"autocheck": True}
        use = self.host.use
        self.host.use = lambda name: asked if name == "fy_give_back" else use(name)
        for error in (None, OSError("offline")):
            asked.reset_mock()
            self.host.clock += 10**6
            with mock.patch.object(self.up.auto, "check_all", mock.AsyncMock(side_effect=error)):
                await self.up.auto.cycle(0)
            asked.give_back.assert_called_once_with()


class Backends(SupCase):
    async def test_each_backend_asks_when_it_has_started(self):
        for name, there in (("one", False), ("two", True)):  # It starts without that file, too.
            if there:
                shutil.copy(ROOT / "fy_give_back.py", self.root)
            folder, _ = self.reg(name, "ok")
            (folder / "backend.py").write_text(
                "import sys\n\n\nasync def call(method, arg):\n    return 'fy_give_back' in sys.modules\n"
            )
            self.assertIs(await self.sup.call(name, "x", None), there)


if __name__ == "__main__":
    unittest.main()
