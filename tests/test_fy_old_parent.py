"""The program that backends made for Framey 1.0 are split off from is there only while one of them is on."""

import asyncio
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from supervisor_fixture import LINUX
from test_fy_old_backends import ECHO, REPO, OldCase, alive

import fy_backend_ready


@LINUX
class ParentTests(OldCase):
    def ends_after(self, seconds):
        short = mock.patch.object(fy_backend_ready, "UNUSED", seconds)
        short.start()
        self.addCleanup(short.stop)

    async def test_it_ends_after_the_last_of_them_and_comes_back_for_the_next(self):
        self.ends_after(0.5)
        self.reg("modern", "ok")
        self.old("a", ECHO)
        self.old("b", ECHO)
        await self.ready("a", "b")
        first = self.sup.ready.program.pid
        await self.sup.call("modern", "echo", 1)
        modern = self.worker("modern").os_pid
        self.sup.let_go("a", "disable")
        await asyncio.sleep(1)
        self.assertTrue(alive(first), "the other one is still on")
        self.sup.let_go("b", "disable")
        await self.until(lambda: not Path("/proc/%d" % first).exists(), 5)
        self.assertIsNone(self.sup.ready.ending, "nothing goes on looking")
        self.assertTrue(alive(modern))
        self.assertEqual(self.worker("modern").os_pid, modern)
        self.old("b", ECHO)
        await self.ready("b")
        self.assertNotEqual(self.sup.ready.program.pid, first)

    async def test_off_and_on_a_restart_and_an_update_keep_it(self):
        self.ends_after(3)
        self.host.manifest = lambda folder: {"id": folder.name, "version": "1.0.0", "_framey_1_0": True}
        self.old("a", ECHO)
        await self.ready("a")
        first = self.sup.ready.program.pid
        self.sup.let_go("a", "disable")
        await asyncio.sleep(0.3)
        self.old("a", ECHO)
        await self.ready("a")
        await self.sup.restart("a")
        await self.ready("a")
        await self.sup.renew("a", "update", lambda: self.old("a", ECHO))
        await self.ready("a")
        await asyncio.sleep(3.5)
        self.assertEqual(self.sup.ready.program.pid, first)
        self.assertTrue(alive(first), "no earlier wait goes on")
        self.assertEqual(await self.sup.call("a", "echo", 1), 1)

    async def test_one_that_starts_just_as_the_wait_is_over_is_not_lost(self):
        self.ends_after(0.2)
        self.old("a", ECHO)
        await self.ready("a")
        shared = self.sup.ready
        first, split = shared.program.pid, shared._split
        began, go_on = asyncio.Event(), asyncio.Event()

        async def slow(env):
            began.set()
            await go_on.wait()
            return await split(env)

        with mock.patch.object(shared, "_split", slow):
            self.sup.let_go("a", "disable")
            # As for a call to one that nobody keeps running.
            env = {**os.environ, "FRAMEY_RUN": "made-up", "FRAMEY_PLUGIN": "b"}  # Without them it cannot start.
            starting = asyncio.create_task(self.sup.old.start(env))
            await began.wait()
            await asyncio.sleep(0.6)
            self.assertTrue(alive(first), "it is just being used")
            go_on.set()
            process = await starting
        self.assertTrue(alive(process.pid))
        await self.until(lambda: not alive(first), 5)
        process.kill()
        await process.wait()

    async def test_it_may_have_ended_by_itself_before(self):
        self.ends_after(0.2)
        self.old("a", ECHO)
        await self.ready("a")
        self.sup.ready.program.kill()
        await self.sup.ready.program.wait()
        self.sup.let_go("a", "disable")
        await asyncio.sleep(0.6)
        self.old("a", ECHO)
        await self.ready("a")

    async def test_the_last_one_made_for_1_0_leaves_it_to_the_others_that_use_it(self):
        """It has one owner. Before, turning that one off ended it under today's plugins, and the next start needed another."""
        self.ends_after(0.3)
        shutil.copy(REPO / "fy_sdk.py", self.root)
        self.sup.splits.missing = False
        self.old("a", ECHO)
        await self.ready("a")
        for pid in ("one", "two"):
            self.reg(pid, "ok")
            await self.sup.call(pid, "echo", 1)
        first = self.sup.ready.number()
        self.sup.let_go("a", "disable")
        await self.until(lambda: len(self.sup.ready.users) == 2)
        await asyncio.sleep(1)
        self.assertTrue(alive(first), "two others use it")
        self.reg("three", "ok")
        await self.sup.call("three", "echo", 1)
        self.assertEqual(self.sup.ready.number(), first)
        for pid in ("one", "two"):
            await self.sup.stop(pid)
        await self.until(lambda: not alive(first), 5)

    async def test_without_one_of_them_it_never_starts(self):
        with mock.patch.object(self.sup.ready, "_begin", mock.AsyncMock()) as begun:
            self.reg("modern", "ok")
            await self.sup.call("modern", "echo", 1)
            self.sup.let_go("modern", "disable")
            await asyncio.sleep(0.2)
        begun.assert_not_awaited()
        self.assertIsNone(self.sup.ready.program)
        self.assertIsNone(self.sup.ready.ending)


if __name__ == "__main__":
    unittest.main()
