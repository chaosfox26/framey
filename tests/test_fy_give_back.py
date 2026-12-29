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
