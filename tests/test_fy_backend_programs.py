"""Programs a plugin started end with it, also those that left its process group."""

import asyncio
import os
import signal
import subprocess
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from supervisor_fixture import LINUX, SupCase
import fy_backend_process
from fy_backend_process import Processes
from fy_backend_rules import BackendError

PLUGIN = """import os, subprocess, sys
SLEEP = [sys.executable, "-c", "import time; time.sleep(60)"]
THROUGH = "import subprocess, sys; p = subprocess.Popen(%r, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); print(p.pid, flush=True)" % SLEEP
def call(method, arg):
    if method == "session":
        return subprocess.Popen(SLEEP, start_new_session=True).pid
    if method == "through":
        return int(subprocess.run([sys.executable, "-c", THROUGH], capture_output=True, start_new_session=True).stdout.split()[0])
    if method == "exit":
        os._exit(1)
    return method
"""


def alive(pid):
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


@LINUX
class ProgramTests(SupCase):
    def plugin(self, pid, **backend):
        d, m = self.reg(pid, "ok", **backend)
        (d / "backend.py").write_text(PLUGIN)
        return d, m

    async def started(self, pid):
        found = [await self.sup.call(pid, how, None) for how in ("session", "through")]
        for program in found:
            self.addCleanup(self.end, program)
        self.assertTrue(all(map(alive, found)))
        return found

    def end(self, pid):
        if alive(pid):
            os.kill(pid, signal.SIGKILL)

    async def gone(self, programs):
        await self.until(lambda: not any(map(alive, programs)), 3)

    async def test_off_reload_and_remove_end_them_and_leave_others_alone(self):
        self.plugin("b")
        others = await self.started("b")
        for way in ("disable", "reload", "uninstall"):
            with self.subTest(way=way):
                self.plugin("a")
                programs = await self.started("a")
                if way == "uninstall":
                    await self.sup.uninstall("a")
                else:
                    await self.sup.stop("a", way)
                self.assertFalse(any(map(alive, programs)))
        self.assertTrue(all(map(alive, others)))

    async def test_a_crash_a_removal_from_the_list_and_the_end_of_framey_end_them(self):
        self.plugin("a")
        programs = await self.started("a")
        with self.assertRaises(Exception):
            await self.sup.call("a", "exit", None)
        await self.gone(programs)
        self.plugin("b")
        programs = await self.started("b")
        self.sup.forget("b")
        await self.gone(programs)
        self.plugin("c")
        programs = await self.started("c")
        await self.sup.shutdown(2.0)
        await self.gone(programs)

    async def rest(self, pid):
        await self.sup._join(self.sup._stopper(self.worker(pid), "lru"))

    async def test_resting_ends_them_so_that_waking_again_and_again_leaves_one_set(self):
        self.plugin("a")
        every = []
        for _ in range(3):
            self.assertFalse(any(map(alive, every)))
            every += await self.started("a")
            await self.rest("a")
        self.assertFalse(any(map(alive, every)))

    async def test_none_is_left_when_everything_is_reloaded_while_the_plugin_wakes(self):
        d, m = self.plugin("a")
        programs = await self.started("a")
        await self.rest("a")
        waking = asyncio.ensure_future(self.sup.call("a", "x", None))
        await asyncio.sleep(0)
        self.sup.forget("a")
        self.sup.register("a", d, m)
        await asyncio.wait({waking})
        waking.exception()
        await self.sup.stop("a", "disable")
        self.assertFalse(any(map(alive, programs)))

    async def test_an_idle_plugin_rests_only_when_its_programs_have_ended(self):
        self.plugin("a", idle=0.2)
        looks, real = [], self.sup.processes.programs

        async def programs(but):
            looks.append(1)
            return await real(but)

        self.sup.processes.programs = programs
        started = await self.started("a")
        await asyncio.sleep(1.2)
        self.assertEqual(self.state("a"), "ready")
        self.assertTrue(all(map(alive, started)))
        self.assertLessEqual(len(looks), 1)  # it waits for the end and does not keep asking
        for program in started:
            self.end(program)
        await self.until(lambda: self.state("a") == "stopped")

    async def test_an_idle_plugin_goes_on_when_nobody_could_look_for_its_programs(self):
        self.plugin("a", idle=0.3)
        started = await self.started("a")
        held, real = [], self.sup.processes.mark

        def mark(number):
            if not held:
                held.append(number)
                time.sleep(0.6)
            return real(number)

        with (
            mock.patch.object(self.sup.processes, "mark", mark),
            mock.patch.object(fy_backend_process, "END_WAIT", 0.2),
        ):
            await self.until(lambda: held)
            await asyncio.sleep(1)
            self.assertEqual(self.state("a"), "ready")
            self.assertTrue(all(map(alive, started)))

    async def test_a_call_while_it_waits_for_a_program_is_answered(self):
        self.plugin("a", idle=0.2)
        await self.started("a")
        await asyncio.sleep(0.5)
        self.assertEqual(await self.sup.call("a", "x", None), "x")
        await self.sup.stop("a", "disable")
        self.assertEqual(self.state("a"), "stopped")

    async def test_who_is_in_the_way_is_named_with_its_program(self):
        seen = []

        class Shares:
            def fits(self, others, w):
                return not others

            def rests_first(self, idle, waited=False):
                seen.extend(bool(w.jobs) for w in idle)
                return None, "Still at work: a."

            def share(self, running):
                pass

            def forget(self, pid):
                pass

        self.sup.memory.shares = Shares()
        self.plugin("a")
        self.plugin("b")
        programs = await self.started("a")
        with open("/proc/%d/comm" % programs[0]) as f:
            name = f.read().strip()
        with self.assertRaises(BackendError) as refused:
            await self.sup.call("b", "x", None)
        self.assertRegex(refused.exception.message, r"^Still at work: a\. .+ program.+" + name)
        self.assertTrue(seen and all(seen))  # the sharing module takes it for a job of its own

    async def test_a_search_that_hangs_never_ends_the_new_copy(self):
        self.plugin("a")
        await self.sup.call("a", "x", None)
        processes, free, held = self.sup.processes, threading.Event(), threading.Event()
        self.addCleanup(free.set)
        real = processes.mark

        def mark(number):
            if not held.is_set():
                held.set()
                free.wait(20)
            return real(number)

        with (
            mock.patch.object(processes, "mark", mark),
            mock.patch.object(fy_backend_process, "END_WAIT", 0.3),
        ):
            await self.sup.stop("a", "disable")
            self.assertTrue(held.is_set())
            self.assertEqual(await self.sup.call("a", "x", None), "x")
            number = self.worker("a").os_pid
            free.set()
            await asyncio.sleep(0.5)
        self.assertEqual((self.state("a"), self.worker("a").os_pid), ("ready", number))
        self.assertTrue(alive(number))

    async def test_searches_that_hang_for_ever_hold_nothing_else_up(self):
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(2))
        self.plugin("a")
        await self.sup.call("a", "x", None)
        processes, free, stuck = self.sup.processes, threading.Event(), []

        def mark(number):
            stuck.append(number)
            free.wait(30)

        with (
            mock.patch.object(processes, "mark", mark),
            mock.patch.object(fy_backend_process, "END_WAIT", 0.2),
        ):
            try:
                for _ in range(4):
                    self.assertIsNone(await processes.programs(set()))
                self.assertEqual(len(stuck), 1)
                await asyncio.wait_for(asyncio.to_thread(int), 1)
                await asyncio.wait_for(self.sup.stop("a", "disable"), 5)
                self.assertEqual(await asyncio.wait_for(self.sup.call("a", "x", None), 5), "x")
                await asyncio.wait_for(self.sup.uninstall("a"), 5)
            finally:
                free.set()

    async def test_only_programs_of_this_start_or_earlier_ones_are_ended(self):
        processes = Processes()
        processes.count = 5
        found = []
        for start in (4, 5, 6):
            env = dict(os.environ, FRAMEY_PLUGIN="a", FRAMEY_RUN="%s-%d" % (processes.run, start))
            found.append(
                subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], env=env)
            )
            self.addCleanup(found[-1].wait)
            self.addCleanup(found[-1].kill)
        await self.until(lambda: all(processes.mark(p.pid) for p in found))
        await processes.end_programs("a")
        await self.until(lambda: found[0].poll() is not None and found[1].poll() is not None)
        self.assertIsNone(found[2].poll())

    async def test_the_same_plugin_of_another_framey_is_left_alone(self):
        self.plugin("a")
        await self.sup.call("a", "x", None)
        env = dict(os.environ, FRAMEY_PLUGIN="a", FRAMEY_RUN="another")
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], env=env)
        self.addCleanup(other.wait)
        self.addCleanup(other.kill)
        await self.sup.stop("a", "disable")
        self.assertIsNone(other.poll())

    async def test_a_number_used_again_by_another_program_is_not_ended(self):
        bystander = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(bystander.wait)
        self.addCleanup(bystander.kill)
        processes = Processes()
        real, asked = processes.mark, []

        def mark(number):
            asked.append(number)  # it looked like the plugin's the first time only
            if number == bystander.pid and asked.count(number) == 1:
                return "a", 0
            return real(number)

        with mock.patch.object(processes, "mark", mark):
            await processes.end_programs("a")
        self.assertGreaterEqual(asked.count(bystander.pid), 2)
        self.assertIsNone(bystander.poll())

    async def test_only_this_persons_programs_are_looked_at(self):
        self.plugin("a")
        await self.sup.call("a", "x", None)
        number, processes = self.worker("a").os_pid, self.sup.processes
        self.assertEqual(processes.mark(number), ("a", processes.count))
        with mock.patch.object(
            fy_backend_process.os, "getuid", lambda: os.stat("/proc/self").st_uid + 1
        ):
            self.assertIsNone(processes.mark(number))


if __name__ == "__main__":
    unittest.main()
