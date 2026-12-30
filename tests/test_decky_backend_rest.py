"""Which Decky plugin rests when memory is short: real importer, supervisor and workers.

Needs both halves of memory sharing: fy_backend_memory.py and the supervisor that asks it.
"""

import asyncio
import os
import signal
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import fy_backend_memory
import fy_backend_places
import fy_supervisor
import test_decky_backend_limits as limits

try:
    import fy_backend_room  # noqa: F401
except ModuleNotFoundError as missing:
    raise unittest.SkipTest("The supervisor here does not share memory yet: %s" % missing)

QUIET = """
class Plugin:
    async def ping(self):
        return True
"""
# As in Decky's own plugin template: a button starts a job that no call waits for.
TIMER = """
import asyncio
from pathlib import Path
class Plugin:
    async def _main(self):
        self.loop = asyncio.get_event_loop()
    async def count(self, go, done):
        while not Path(go).exists():
            await asyncio.sleep(0.05)
        Path(done).touch()
    async def start_timer(self, go, done):
        self.loop.create_task(self.count(go, done))
"""
LATE = """
import asyncio
class Plugin:
    async def _main(self):
        await asyncio.sleep(0.5)
        self.kept = bytearray(15 << 20)
    async def ready(self):
        return hasattr(self, "kept")
"""

# Starts a program of its own that would live on by itself, as plugins with a helper do.
HELPER = """
import subprocess
from pathlib import Path
class Plugin:
    async def _main(self):
        program = subprocess.Popen(["sleep", "300"], start_new_session=True)
        with open(%r, "a") as f:
            f.write(f"{program.pid}\\n")
    async def ping(self):
        return True
    async def hold(self, megabytes):
        self.kept = bytearray(megabytes << 20)
"""

# Says goodbye slowly, and can be given a long call.
SLOW = """
import asyncio
class Plugin:
    async def ping(self):
        return True
    async def wait(self, seconds):
        await asyncio.sleep(seconds)
    async def hold(self, megabytes):
        self.kept = bytearray(megabytes << 20)
    async def _unload(self):
        await asyncio.sleep(1)
"""


class Resting(limits.ImportedCase):
    def started(self):
        return {pid: row["os_pid"] for pid, row in self.supervisor.status().items()}

    async def open(self, pid, source=QUIET):
        self.install(pid, source=source)
        await self.call(pid, "ping")

    async def test_the_template_timer_finishes_while_other_plugins_open(self):
        go, done = self.root / "go", self.root / "done"
        with mock.patch.object(fy_backend_memory, "WORK_FIRST", 0):
            self.install("timer", source=TIMER)
            await self.call("timer", "start_timer", str(go), str(done))
            process = self.worker("timer")[1]
            for pid in ("one", "two", "three", "four"):
                await self.open(pid)
        states = [self.worker(pid)[0] for pid in ("one", "two", "three", "four")]
        self.assertIn("stopped", states, "Nobody had to rest, so this shows nothing")
        self.assertEqual(self.worker("timer"), ("ready", process))
        go.touch()
        for _ in range(100):
            if done.exists():
                break
            await asyncio.sleep(0.05)
        self.assertTrue(done.exists())

    def helpers(self, started):
        """Which of the programs written down in `started` still run."""
        found = []
        for pid in map(int, started.read_text().split()):
            try:
                if b"sleep" in Path(f"/proc/{pid}/cmdline").read_bytes():
                    found.append(pid)
            except OSError:
                pass
        return found

    def end_helpers(self, started):
        for pid in self.helpers(started):
            os.kill(pid, signal.SIGKILL)

    async def test_the_programs_of_a_plugin_end_with_its_process_and_never_pile_up(self):
        started = self.root / "started"
        started.touch()
        self.addCleanup(self.end_helpers, started)
        self.supervisor.host.prefs["workers_max"] = 1
        with mock.patch.object(fy_backend_memory, "WORK_FIRST", 0):
            self.install("helper", source=HELPER % str(started))
            self.install("other", source=QUIET)
            for turn in range(1, 5):
                await self.call("helper", "ping")
                for _ in range(100):  # `_main` runs beside the first call.
                    if len(started.read_text().split()) == turn:
                        break
                    await asyncio.sleep(0.05)
                self.assertEqual(len(self.helpers(started)), 1, f"awake, turn {turn}")
                with (
                    mock.patch.object(fy_backend_places, "SLOT_WAIT", 0.2),
                    self.assertRaisesRegex(fy_supervisor.BackendError, "runs a program of its own"),
                ):
                    await self.call("other", "ping")
                self.assertEqual(len(self.helpers(started)), 1, f"not ended for another, turn {turn}")
                await self.supervisor.stop("helper", "reload")
                self.assertEqual(self.helpers(started), [], f"resting, turn {turn}")
            before = await self.call("helper", "ping") and self.worker("helper")[1]
            with self.assertRaises(fy_supervisor.BackendError):
                await self.call("helper", "hold", 90)  # More than one alone may use.
            await asyncio.sleep(0.3)
            await self.call("helper", "ping")
            self.assertEqual(self.worker("helper")[1], before, "its program may be at work")
            self.assertEqual(len(self.helpers(started)), 1, "after running out of memory")

    async def test_one_opened_while_another_says_goodbye_starts_with_room_to_load(self):
        self.install("slow", source=SLOW)
        self.install("new", source="LOADED = bytearray(12 << 20)\n" + QUIET)
        for _ in range(4):
            await self.call("slow", "ping")
            ending = asyncio.create_task(self.supervisor.stop("slow", "disable"))
            await asyncio.sleep(0.1)
            self.assertEqual(self.worker("slow")[0], "stopping")
            self.assertTrue(await asyncio.wait_for(self.call("new", "ping"), 8))
            await ending
            await self.supervisor.stop("new", "reload")

    async def test_one_opened_beside_a_long_call_of_a_plugin_that_ran_out_starts_too(self):
        self.install("slow", source=SLOW)
        self.install("new", source="LOADED = bytearray(12 << 20)\n" + QUIET)
        await self.call("slow", "ping")
        long = asyncio.create_task(self.call("slow", "wait", 20))
        await asyncio.sleep(0.2)
        with self.assertRaises(fy_supervisor.BackendError):
            await self.call("slow", "hold", 90)
        self.assertTrue(await asyncio.wait_for(self.call("new", "ping"), 8))
        self.assertFalse(long.done())
        long.cancel()

    async def test_files_in_memory_refuse_a_start_without_marking_the_plugin_failed(self):
        self.install("one", source=QUIET)
        with (
            mock.patch.object(fy_backend_places, "SLOT_WAIT", 0.2),
            mock.patch.object(fy_backend_memory.MemoryShares, "_framey", return_value=110),
            self.assertRaisesRegex(fy_supervisor.BackendError, "files in /tmp, use 110 of 120 MB"),
        ):
            await self.call("one", "ping")
        self.assertEqual(self.worker("one")[0], "stopped")
        self.assertTrue(await self.call("one", "ping"))

    async def test_a_plugin_that_asked_for_too_much_once_opens_again(self):
        self.install("slow", source=SLOW)
        for framey in (36.4, 45):
            with (
                self.subTest(framey),
                mock.patch.object(fy_backend_memory.MemoryShares, "_framey", return_value=framey),
            ):
                await self.call("slow", "ping")
                with self.assertRaises(fy_supervisor.BackendError):
                    await self.call("slow", "hold", 80)
                self.assertTrue(await asyncio.wait_for(self.call("slow", "ping"), 4))

    async def test_a_fourth_plugin_starts_by_itself_after_the_wait(self):
        names = ("one", "two", "three", "four")
        with mock.patch.object(fy_backend_places, "SLOT_WAIT", 0.3):
            for pid in names:
                await self.open(pid)
        self.assertEqual(self.worker("four")[0], "ready")
        self.assertIn("stopped", [self.worker(pid)[0] for pid in names[:3]])
        held = 0
        for _, os_pid in (self.worker(pid) for pid in names):
            if os_pid:
                status = Path(f"/proc/{os_pid}/status").read_text()
                held += int(status.split("RssAnon:")[1].split()[0]) / 1024
        self.assertLessEqual(held + fy_backend_memory.FRAMEY_MB, fy_backend_memory.SERVICE_MB)

    async def test_plugins_with_jobs_of_their_own_are_not_cut_short_and_the_refusal_names_them(
        self,
    ):
        go, done = self.root / "go", self.root / "done"
        with mock.patch.object(fy_backend_places, "SLOT_WAIT", 0.3):
            self.install("timer", source="LOADED = bytearray(28 << 20)\n" + TIMER)
            await self.call("timer", "start_timer", str(go), str(done))
            process = self.worker("timer")[1]
            self.install("large", source="LOADED = bytearray(28 << 20)\n" + QUIET)
            with self.assertRaisesRegex(
                fy_supervisor.BackendError, "Still at work: Example. Turn it off, or try again in"
            ):
                await self.call("large", "ping")
        self.assertEqual(self.worker("timer"), ("ready", process))

    async def test_two_large_plugins_do_not_keep_pushing_each_other_out(self):
        large = "LOADED = bytearray(28 << 20)\n" + QUIET
        with mock.patch.object(fy_backend_places, "SLOT_WAIT", 0.3):
            await self.open("first", large)
            await self.open("second", large)  # After the wait, which cuts the first one short.
            self.assertEqual(self.worker("first")[0], "stopped")
            self.assertTrue(await self.call("first", "ping"))  # Now the first has a full turn.
            process = self.worker("first")[1]
            for _ in range(3):
                with self.assertRaisesRegex(fy_supervisor.BackendError, "Still at work: Example"):
                    await self.call("second", "ping")
                self.assertTrue(await self.call("first", "ping"))
            self.assertEqual(self.worker("first")[1], process)
            with mock.patch.object(fy_backend_memory, "WORK_FIRST", 0):
                self.assertTrue(await self.call("second", "ping"))  # As half a minute later.
        self.assertEqual(self.worker("first")[0], "stopped")

    async def test_a_main_that_loads_late_gets_its_room_after_one_message(self):
        with mock.patch.object(fy_backend_memory, "WORK_FIRST", 0):
            for pid in ("one", "two"):
                await self.open(pid)
            self.install("late", source=LATE)
            told, ready = [], False
            for _ in range(40):
                try:
                    ready = await self.call("late", "ready")
                except fy_supervisor.BackendError as error:
                    told.append(error.message)
                if ready:
                    break
                await asyncio.sleep(0.1)
        self.assertTrue(ready, told)
        self.assertLessEqual(len(told), 2, told)
        for words in told:
            self.assertNotIn("needs more memory than", words)


if __name__ == "__main__":
    unittest.main()
