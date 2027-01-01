"""As many programs of plugins run at once as fit in memory, split off from one that is ready. Real processes."""

import asyncio
import os
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from supervisor_fixture import LINUX, SupCase

import fy_backend_memory
import fy_backend_ready
from fy_backend_rules import BackendError

REPO = Path(__file__).resolve().parents[1]
FILES = "fy_old_worker fy_old_plugins fy_store fy_sdk fy_give_back".split()
SMALL = """
import framey_api as fy
kept = []
async def call(method, arg):
    if method == "surroundings":
        import os, resource, sys
        status = open("/proc/self/status").read()
        return {
            "env": sorted(os.environ), "plugin": os.environ["FRAMEY_PLUGIN"], "folder": os.getcwd(),
            "nice": os.nice(0), "path": sys.path, "files": resource.getrlimit(resource.RLIMIT_NOFILE)[0],
            "core": resource.getrlimit(resource.RLIMIT_CORE)[1], "gains": "NoNewPrivs:\\t1" in status,
            "alone": os.getsid(0) == os.getpid(), "open": len(os.listdir("/proc/self/fd")),
        }
    if method == "copy":  # As a program does that wants to go on by itself: two forks, and a session of its own.
        import os, time
        hear, tell = os.pipe()
        if os.fork() == 0:
            os.setsid()
            if os.fork() == 0:
                os.write(tell, b"%d" % os.getpid())
                for n in range(3):
                    os.close(n)
                time.sleep(60)
            os._exit(0)
        os.wait()
        return int(os.read(hear, 20))
    if method == "wait":
        import asyncio
        await asyncio.sleep(arg)
    if method == "take":
        while True:
            kept.append(bytearray(1 << 20))
    if method == "answer":
        return "x" * arg
    return arg
"""


def alive(number):
    """A dead one whose number nobody has cleared away yet does not count."""
    try:
        return Path("/proc/%d/stat" % number).read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


@LINUX
class MoreAtOnce(SupCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        for name in FILES:
            shutil.copy(REPO / (name + ".py"), self.root)
        if splits := getattr(self.sup, "splits", None):
            splits.missing = False

    def small(self, *pids, **backend):
        for pid in pids:
            folder, _ = self.reg(pid, "ok", **backend)
            (folder / "backend.py").write_text(SMALL)

    def live(self):
        return [pid for pid, it in self.sup.status().items() if it["state"] == "ready"]

    def held(self):
        """MB that all of them hold and may still take, as Linux limits them."""
        shares = self.sup.memory.shares
        return sum(shares._used(self.sup._running()).values())

    async def test_eight_small_ones_run_at_once_and_all_answer(self):
        names = ["p%d" % n for n in range(8)]
        self.small(*names)
        for pid in names:
            await self.sup.call(pid, "echo", 1)
        numbers = {pid: self.worker(pid).os_pid for pid in names}
        for turn in range(5):
            answers = await asyncio.gather(*(self.sup.call(pid, "echo", turn) for pid in names))
            self.assertEqual(answers, [turn] * 8)
        self.assertEqual({pid: self.worker(pid).os_pid for pid in names}, numbers, "nobody had to rest")
        self.assertLess(self.held() + fy_backend_memory.FRAMEY_MB, fy_backend_memory.SERVICE_MB)

    async def test_when_memory_is_full_the_least_used_one_rests_and_comes_back(self):
        self.opened_minutes_apart()
        names = ["p%02d" % n for n in range(20)]
        self.small(*names)
        for pid in names:
            await self.sup.call(pid, "echo", 1)
        live = self.live()
        self.assertGreaterEqual(len(live), 8)
        self.assertLess(len(live), 20)
        self.assertEqual(live, names[-len(live) :], "the ones used last")
        self.assertRegex(self.sup.status()["p00"]["note"], "^Rested to make room for ")
        self.assertEqual(await self.sup.call("p00", "echo", 2), 2)

    async def test_a_greedy_one_fails_alone(self):
        names = ["p%d" % n for n in range(5)]
        self.small(*names, "greedy")
        for pid in (*names, "greedy"):
            await self.sup.call(pid, "echo", 1)
        with self.assertRaises(BackendError) as refused:
            await self.sup.call("greedy", "take", None)
        self.assertEqual(refused.exception.code, "memory")
        self.assertLess(self.held() + fy_backend_memory.FRAMEY_MB, fy_backend_memory.ALMOST_MB)
        for pid in names:
            self.assertEqual(await self.sup.call(pid, "echo", 3), 3)
            self.assertEqual(self.sup.status()[pid]["crashes"], 0)

    async def test_the_largest_answer_fits_also_beside_seven_others(self):
        names = ["p%d" % n for n in range(8)]
        self.small(*names)
        for pid in names:
            await self.sup.call(pid, "echo", 1)
        for pid in names:
            self.assertEqual(len(await self.sup.call(pid, "answer", 700_000)), 700_000)
        self.assertEqual(sorted(self.live()), names)

    async def test_the_setting_of_one_at_a_time_still_counts(self):
        self.host.prefs["workers_max"] = 1
        self.small("a", "b", keepalive=True)
        for pid in "abab":
            await self.sup.call(pid, "echo", 1)
            self.assertEqual(self.live(), [pid])

    async def test_turning_on_one_at_a_time_counts_at_once_for_those_that_run(self):
        self.small("a", "b", "d", "works", "last")
        for pid in ("last", "a", "works", "b", "d"):
            await self.sup.call(pid, "echo", 1)
        await self.sup.call("last", "echo", 1)
        number = self.worker("last").os_pid
        self.host.prefs["workers_max"] = 1
        self.sup.room_changed()
        await self.until(lambda: self.live() == ["last"])
        self.assertEqual(self.worker("last").os_pid, number)
        self.host.prefs["workers_max"] = 3
        self.sup.room_changed()
        for pid in ("a", "works", "last"):
            await self.sup.call(pid, "echo", 1)
        self.assertEqual(sorted(self.live()), ["a", "last", "works"], "turned off, it holds nobody back")
        working = [asyncio.ensure_future(self.sup.call(pid, "wait", time)) for pid, time in (("works", 0.6), ("a", 1.2))]
        await self.until(lambda: self.worker("works").inflight and self.worker("a").inflight)
        await self.sup.call("last", "echo", 1)
        self.host.prefs["workers_max"] = 1
        self.sup.room_changed()
        await self.until(lambda: "last" not in self.live())
        self.assertEqual(await asyncio.gather(*working), [0.6, 1.2], "whoever works finishes first")
        await self.until(lambda: self.live() == ["a"])
        self.assertTrue(self.sup.places.following.done(), "nothing goes on looking")

    async def test_as_many_start_by_themselves_as_fit_and_nobody_waits_beside_free_room(self):
        names = ["p%d" % n for n in range(6)]
        self.small(*names)
        for pid in names[:3]:
            await self.sup.call(pid, "echo", 1)
        for pid in names[3:]:
            self.assertIsNone(self.sup.holders(pid), "there is room")
            self.assertIs(await self.sup.early(pid), True)
        self.assertEqual(self.live(), names)

    async def test_the_one_whose_page_is_open_rests_last_of_all(self):
        self.opened_minutes_apart()
        self.sup.places.most = lambda: 3  # as if no more had room

        async def open_plugin():
            return "page"

        self.host.open_plugin = open_plugin
        self.small("page", "a", "b", "c", "d")
        for pid in ("page", "a", "b", "c", "d"):
            await self.sup.call(pid, "echo", 1)
        self.assertEqual(self.live(), ["page", "c", "d"])

    async def test_one_that_asked_to_stay_is_never_ended_for_the_memory_of_another(self):
        self.opened_minutes_apart()
        self.small("stays", keepalive=True)
        await self.sup.call("stays", "echo", 1)
        number = self.worker("stays").os_pid
        names = ["p%02d" % n for n in range(14)]
        self.small(*names)
        for pid in names:
            await self.sup.call(pid, "echo", 1)
        self.assertLess(len(self.live()), 15, "memory was full")
        self.assertEqual(self.worker("stays").os_pid, number)

    async def test_it_has_the_same_surroundings_as_a_program_of_its_own(self):
        self.small("a")
        split = await self.sup.call("a", "surroundings", None)
        self.assertTrue(self.worker("a").split)
        await self.sup.stop("a")
        self.sup.splits.missing = True
        alone = await self.sup.call("a", "surroundings", None)
        self.assertFalse(self.worker("a").split)
        for one in (split, alone):
            one["env"] = [name for name in one["env"] if name != "LC_CTYPE"]  # Python sets it for itself.
        self.assertEqual(split, alone)

    async def test_a_copy_of_itself_that_left_its_group_is_found_and_ends_with_it(self):
        """Linux shows for such a copy the surroundings of the ready program, where the plugin's mark has to be then."""
        self.small("leaves", "other")
        await self.sup.call("other", "echo", 1)
        number = await self.sup.call("leaves", "copy", None)
        self.addCleanup(lambda: alive(number) and os.kill(number, 9))
        self.assertTrue(self.worker("leaves").split)
        self.assertEqual(self.sup.processes.mark(number)[0], "leaves")
        await self.sup.places.look()
        self.assertEqual(self.worker("leaves").program[0], number)
        self.assertIsNone(self.worker("other").program)
        await self.sup.stop("leaves")
        await self.until(lambda: not alive(number))

    async def test_the_ready_program_stays_for_two_and_ends_when_it_is_of_no_use(self):
        gone = mock.patch.object(fy_backend_ready, "UNUSED", 0.3)
        gone.start()
        self.addCleanup(gone.stop)
        self.small("a", "b")
        await self.sup.call("a", "echo", 1)
        await self.sup.call("b", "echo", 1)
        number = self.sup.ready.program.pid
        await asyncio.sleep(0.8)
        self.assertTrue(Path("/proc/%d" % number).exists(), "the next plugin starts from it")
        self.assertIsNone(self.sup.ready.ending, "no clock runs at rest")
        await self.sup.stop("b")
        await self.until(lambda: not Path("/proc/%d" % number).exists())
        self.assertEqual(await self.sup.call("a", "echo", 2), 2)
        self.assertEqual(await self.sup.call("b", "echo", 2), 2)

    async def test_without_the_ready_program_each_gets_a_program_of_its_own(self):
        (self.root / "fy_old_worker.py").write_text("raise SystemExit(1)\n")
        self.small("a", "b", "c")
        for pid in "abc":
            self.assertEqual(await self.sup.call(pid, "echo", 1), 1)
        said = [line for line in self.host.logged if "a program of its own" in line]
        self.assertEqual(len(said), 2, "after two in a row it is not tried again")

    async def test_one_failed_start_does_not_cost_the_later_ones(self):
        self.small("a", "b")
        shared = self.sup.ready
        with mock.patch.object(shared, "split", mock.AsyncMock(side_effect=OSError("made up"))):
            self.assertEqual(await self.sup.call("a", "echo", 1), 1)
        await self.sup.call("b", "echo", 1)
        self.assertEqual([self.worker(pid).split for pid in "ab"], [False, True])

    async def test_the_ready_program_may_end_without_taking_anybody_along(self):
        self.small("a", "b", "c")
        for pid in "ab":
            await self.sup.call(pid, "echo", 1)
        numbers = [self.worker(pid).os_pid for pid in "ab"]
        self.sup.ready.program.kill()
        await self.sup.ready.program.wait()
        for pid in "abc":
            self.assertEqual(await self.sup.call(pid, "echo", 2), 2)
        self.assertEqual([self.worker(pid).os_pid for pid in "ab"], numbers)


if __name__ == "__main__":
    unittest.main()
