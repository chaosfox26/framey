"""Imported Decky backends at their memory limits: real importer, supervisor and workers."""

import asyncio
import resource
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[1]))
try:
    import test_decky_backend_limits as limits
    import fy_backend_memory
except ModuleNotFoundError as missing:
    raise unittest.SkipTest("Decky support is not in this copy: %s" % missing)
import fy_backend_places
import fy_supervisor
from supervisor_fixture import end_after


class BackendMemory(limits.ImportedCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.peak = 0, 0  # the most `used` has said while a plugin was being filled
        self.addCleanup(end_after(120).cancel)
        # as if every plugin had been opened minutes apart: none is still in its first 30 seconds
        early = mock.patch.object(fy_backend_memory, "WORK_FIRST", 0)
        early.start()
        self.addCleanup(early.stop)

    def used(self):
        """MB all plugins hold now, and the most Linux lets them hold together."""
        held = most = 0
        for row in self.supervisor.status().values():
            if row["os_pid"]:
                try:
                    lines = Path(f"/proc/{row['os_pid']}/status").read_text().splitlines()
                except OSError:
                    continue  # it has just ended
                held += (
                    next(
                        int(x.split()[1]) for x in [*lines, "RssAnon: 0"] if x.startswith("RssAnon")
                    )
                    / 1024
                )
                most += resource.prlimit(row["os_pid"], resource.RLIMIT_DATA)[0] / (1 << 20)
        return held, most

    async def fill(self, pid):
        """Take memory until the plugin is refused. Returns the MB it got."""
        held = 0
        while True:
            try:
                await self.call(pid, "more", 2)
            except fy_supervisor.BackendError as error:
                self.assertEqual(error.code, "memory")
                return held
            now = self.used()
            self.peak = max(self.peak[0], now[0]), max(self.peak[1], now[1])
            held += 2
            self.assertLess(held, 70)

    async def test_plugins_at_their_limits_leave_framey_its_memory(self):
        free = fy_backend_memory.SERVICE_MB - fy_backend_memory.FRAMEY_MB
        for pid in ("one", "two", "three"):
            self.install(pid)
            await self.call(pid, "ping")
        for pid in ("one", "two", "three"):
            self.assertGreater(await self.fill(pid), 0)
            held, most = self.peak
            self.assertLessEqual(held, free)
            self.assertLessEqual(most, free + 0.1)

    async def test_one_plugin_may_use_what_the_others_do_not(self):
        self.install("alone")
        self.assertGreaterEqual(await self.fill("alone"), 45)

    async def test_a_plugin_that_loads_a_lot_at_start_pushes_out_an_idle_one(self):
        for pid in ("one", "two"):
            self.install(pid)
            await self.call(pid, "ping")
        self.install("big", source="LOADED = bytearray(28 << 20)\n" + limits.SOURCE)
        self.assertTrue(await self.call("big", "ping"))
        states = self.supervisor.status()
        self.assertEqual(states["one"]["state"], "stopped")
        self.assertEqual(states["one"]["note"], "Rested to make room for Example.")
        self.assertEqual(states["big"]["crashes"], 0)
        self.assertTrue(await self.call("one", "ping"))
        self.assertIsNone(self.supervisor.status()["one"]["note"])

    async def test_a_plugin_that_can_never_fit_says_so(self):
        self.install("huge", source="LOADED = bytearray(90 << 20)\n" + limits.SOURCE)
        with self.assertRaisesRegex(fy_supervisor.BackendError, "needs more memory than the"):
            await self.call("huge", "ping")
        self.assertEqual(self.worker("huge")[0], "failed")

    async def test_running_out_makes_room_and_trying_again_works(self):
        for pid in ("one", "two", "three"):
            self.install(pid)
            await self.call(pid, "ping")
        with self.assertRaisesRegex(fy_supervisor.BackendError, "try again"):
            await self.call("three", "hold", 20)
        for _ in range(200):
            if self.worker("one")[0] == "stopped":
                break
            await asyncio.sleep(0.05)
        self.assertEqual(self.worker("one")[0], "stopped")
        self.assertEqual(await self.call("three", "hold", 20), 20 << 20)

    async def test_a_long_call_is_never_stopped_to_make_room(self):
        self.install("download")
        done = self.root / "done"
        asked = {"args": [str(done)], "legacy": False}
        ticket = await self.supervisor.call("download", "wait_for", asked)
        self.assertIn("__framey_decky_rpc_pending__", ticket)  # Nobody is waiting for it now.
        self.install("idle")
        await self.call("idle", "ping")
        self.install("big", source="LOADED = bytearray(50 << 20)\n" + limits.SOURCE)
        with mock.patch.object(fy_backend_places, "SLOT_WAIT", 0.5):
            with self.assertRaisesRegex(fy_supervisor.BackendError, "busy: Example"):
                await self.call("big", "ping")
        self.assertEqual(self.worker("download")[0], "ready")
        self.assertEqual(self.worker("idle")[0], "stopped")
        done.touch()
        reply = await self.supervisor.call(
            "download", "wait_for", {"ticket": ticket["__framey_decky_rpc_pending__"]}
        )
        while "value" not in reply:
            reply = await self.supervisor.call(
                "download", "wait_for", {"ticket": ticket["__framey_decky_rpc_pending__"]}
            )
        self.assertEqual(reply["value"], "finished")
        self.assertTrue(await self.call("big", "ping"))  # Now there is room.

    async def test_a_quiet_plugin_rests_only_after_its_long_call(self):
        self.install("download", keepalive=False)
        self.supervisor._ws["download"].lim["idle"] = 0.2
        await self.supervisor.call("download", "work", {"args": [1.2], "legacy": False})
        await asyncio.sleep(0.5)
        self.assertEqual(self.worker("download")[0], "ready")
        for _ in range(60):
            if self.worker("download")[0] == "stopped":
                break
            await asyncio.sleep(0.1)
        self.assertEqual(self.worker("download")[0], "stopped")


if __name__ == "__main__":
    unittest.main()
