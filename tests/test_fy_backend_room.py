"""Room for one more backend: with real memory sharing, without it, and when it breaks."""

import asyncio
import shutil
import sys
import types
import unittest
from unittest import mock

from supervisor_fixture import SupCase
import fy_backend_room
import fy_backend_places
import fy_supervisor
from fy_supervisor import BackendError

BUSY = """import framey_api as fy

async def call(method, arg):
    if method == "busy":
        fy._busy(arg)
    if method == "jobs":
        fy._jobs(arg)
    if method == "memory":
        raise MemoryError()
    return method
"""


def worker(pid, memory_mb=64):
    return types.SimpleNamespace(pid=pid, os_pid=1, meta={"name": pid}, lim={"memory_mb": memory_mb})


class Shares:
    """Stands in for fy_backend_memory: `free` places, and what to answer when one runs out."""

    def __init__(self, free=9, again=True):
        self.free, self.again, self.shared, self.forgotten = free, again, 0, []

    def fits(self, running, new):
        return len([w for w in running if w is not new]) < self.free

    def share(self, running):
        self.shared += 1

    def ran_out(self, w, text):
        return "words about memory", self.again

    def forget(self, pid):
        self.forgotten.append(pid)


class RoomTests(unittest.TestCase):
    def room(self, module):
        self.log = []
        with mock.patch.dict(sys.modules, {"fy_backend_memory": module}):
            return fy_backend_room.Room(self.log.append)

    def test_without_the_sharing_module_declared_sizes_are_added_up(self):
        room = self.room(None)
        self.assertIn("fy_backend_memory", self.log[0])
        self.assertIsNone(room.refusal([worker("a", 50)], worker("b", 50)))
        error, may_wait = room.refusal([worker("a", 64)], worker("b", 64))
        self.assertEqual((error.code, may_wait), ("memory", False))
        self.assertIn("64 MB of 100 MB", error.message)
        room.share([])
        room.forget("a")

    def test_without_it_running_out_still_names_the_limit(self):
        found = self.room(None).ran_out(worker("a", 16), BackendError("exception", "x", trace="MemoryError"))
        self.assertEqual((found.code, "16 MB" in found.message), ("memory", True))
        other = BackendError("exception", "a plain mistake")
        self.assertIs(self.room(None).ran_out(worker("a"), other), other)

    def test_sharing_that_breaks_while_running_gives_way_to_declared_sizes(self):
        broken = types.SimpleNamespace(fits=mock.Mock(side_effect=KeyError("oops")))
        room = self.room(types.SimpleNamespace(MemoryShares=lambda: broken))
        self.assertIsNone(room.refusal([], worker("a")))
        self.assertIn("oops", self.log[0])
        self.assertIsNotNone(room.refusal([worker("a")], worker("b")))
        self.assertEqual(len(self.log), 1)

    def test_a_refusal_names_who_is_busy(self):
        room = self.room(types.SimpleNamespace(MemoryShares=lambda: Shares(free=1)))
        error, may_wait = room.refusal([worker("Music")], worker("Clock"))
        self.assertEqual((error.code, "busy: Music" in error.message, may_wait), ("memory", True, True))


class SharedMemoryTests(SupCase):
    def plugin(self, pid, **backend):
        d, _ = self.reg(pid, "ok", **backend)
        (d / "backend.py").write_text(BUSY)

    def sharing(self, **how):
        self.sup.memory.shares = shares = Shares(**how)
        return shares

    async def test_a_rested_backend_says_for_whom_until_it_runs_again(self):
        self.sharing(free=1)
        self.plugin("a")
        self.plugin("b")
        await self.sup.call("a", "x", None)
        await self.sup.call("b", "x", None)
        self.assertEqual(self.state("a"), "stopped")
        self.assertRegex(self.sup.status()["a"]["note"], r"^Rested to make room for .+\.$")
        await self.sup.call("a", "x", None)
        self.assertIsNone(self.sup.status()["a"]["note"])

    async def test_work_that_outlives_its_call_counts_as_busy(self):
        for name in ("fy_sdk.py", "fy_store.py"):  # the real ones, not the stand-ins
            shutil.copy(fy_backend_room.__file__.replace("fy_backend_room.py", name), self.root / name)
        self.sharing(free=1)
        self.plugin("a", idle=0.2)
        self.plugin("b")
        await self.sup.call("a", "busy", 1)
        await self.until(lambda: self.worker("a").open == 1)
        with self.assertRaises(BackendError) as refused:
            await self.sup.call("b", "x", None)
        self.assertEqual(refused.exception.code, "memory")
        self.assertEqual(self.state("a"), "ready")
        await self.sup.call("a", "busy", 0)
        await self.until(lambda: self.state("a") == "stopped", 10)

    async def test_jobs_of_its_own_are_known_but_do_not_keep_a_plugin_from_resting(self):
        for name in ("fy_sdk.py", "fy_store.py"):  # the real ones, not the stand-ins
            shutil.copy(fy_backend_room.__file__.replace("fy_backend_room.py", name), self.root / name)
        self.sharing(free=1)
        self.plugin("a")
        self.plugin("b")
        await self.sup.call("a", "jobs", 2)
        await self.until(lambda: self.worker("a").jobs == 2)
        await self.sup.call("b", "x", None)
        self.assertEqual((self.state("a"), self.worker("a").jobs), ("stopped", 0))

    async def test_the_sharing_module_chooses_who_rests_and_says_why_nobody_does(self):
        shares = self.sharing(free=2)
        for pid in ("a", "b", "c"):
            self.plugin(pid)
        await self.sup.call("a", "x", None)
        await self.sup.call("b", "x", None)
        shares.rests_first = lambda idle, waited=False: (next(w for w in idle if w.pid == "b"), None)
        await self.sup.call("c", "x", None)
        self.assertEqual([self.state(pid) for pid in "abc"], ["ready", "stopped", "ready"])
        shares.rests_first = lambda idle, waited=False: (None, "a has only just started")
        with self.assertRaises(BackendError) as refused:
            await self.sup.call("b", "x", None)
        self.assertEqual((refused.exception.code, refused.exception.message), ("memory", "a has only just started"))
        self.assertEqual([self.state(pid) for pid in "abc"], ["ready", "stopped", "ready"])

    async def crowded(self):
        """a and b run and have only just started; c needs a place. Says how each question was asked."""
        shares, asked = self.sharing(free=2), []
        for pid in "abcd":
            self.plugin(pid)
        await self.sup.call("a", "x", None)
        await self.sup.call("b", "x", None)

        def rests_first(idle, waited=False):
            asked.append(waited)
            ready = [w for w in idle if waited and not w.cut_short]
            return (ready[0], None) if ready else (None, "a has only just started")

        shares.rests_first = rests_first
        return asked

    async def test_after_waiting_a_plugin_that_only_just_started_may_rest(self):
        asked = await self.crowded()
        call = asyncio.ensure_future(self.sup.call("c", "x", None))
        await self.until(lambda: asked)
        said = self.sup.status()["c"]
        self.assertEqual((said["state"], said["note"]), ("starting", "Waiting for room. It starts by itself in a few seconds."))
        self.assertEqual(await call, "x")
        self.assertEqual((asked[0], asked[-1]), (False, True))
        self.assertEqual([self.state(pid) for pid in "abc"], ["stopped", "ready", "ready"])
        self.assertEqual([self.worker(pid).cut_short for pid in "abc"], [True, False, False])
        self.assertIsNone(self.sup.status()["c"]["note"])

    async def test_a_plugin_cut_short_once_is_not_cut_short_again_until_it_stops_otherwise(self):
        await self.crowded()
        self.assertEqual(await self.sup.call("c", "x", None), "x")  # a was cut short
        self.assertEqual(await self.sup.call("a", "x", None), "x")  # so was b
        self.assertEqual(await self.sup.call("b", "x", None), "x")  # and c
        with self.assertRaises(BackendError) as refused:
            await self.sup.call("c", "x", None)
        self.assertEqual(refused.exception.message, "a has only just started")
        self.assertIsNone(self.sup.status()["c"]["note"])
        await self.sup.stop("a")
        self.assertFalse(self.worker("a").cut_short)
        self.assertEqual(await self.sup.call("c", "x", None), "x")

    async def switch(self):
        """One plugin at a time, two used in turn: how long each start took."""
        self.host.prefs["workers_max"] = 1
        self.plugin("a")
        self.plugin("b")
        took, clock = [], asyncio.get_running_loop().time
        with mock.patch.object(fy_backend_places, "SLOT_WAIT", 5):
            for pid in "ababab":
                began = clock()
                self.assertEqual(await self.sup.call(pid, "x", None), "x")
                took.append(clock() - began)
        return took

    async def test_with_enough_memory_switching_at_a_setting_of_one_never_waits(self):
        shares, asked = self.sharing(), []

        def rests_first(idle, waited=False):
            asked.append(waited)
            ready = [w for w in idle if waited and not w.cut_short]
            return (ready[0], None) if ready else (None, "a has only just started")

        shares.rests_first = rests_first
        self.assertLess(max(await self.switch()), 4)
        self.assertEqual(asked, [True] * 5)
        self.assertFalse(self.worker("a").cut_short or self.worker("b").cut_short)

    async def test_switching_at_a_setting_of_one_with_the_real_sharing_rule(self):
        if self.sup.memory.shares is None:
            self.skipTest("fy_backend_memory is not in this copy")
        self.assertLess(max(await self.switch()), 4)

    async def test_at_a_setting_of_one_a_job_of_its_own_is_not_cut_off(self):
        self.host.prefs["workers_max"] = 1
        self.sharing().rests_first = lambda idle, waited=False: (None, "a is still at work")
        self.plugin("a")
        self.plugin("b")
        await self.sup.call("a", "x", None)
        with self.assertRaises(BackendError) as refused:
            await self.sup.call("b", "x", None)
        self.assertEqual(refused.exception.message, "a is still at work")
        self.assertEqual(self.state("a"), "ready")

    async def test_waiting_for_room_holds_nobody_else_up(self):
        asked = await self.crowded()
        with mock.patch.object(fy_backend_places, "SLOT_WAIT", 20):
            calls = [asyncio.ensure_future(self.sup.call(pid, "x", None)) for pid in "cd"]
            await self.until(lambda: len(asked) >= 2)
            began = asyncio.get_running_loop().time()
            self.assertEqual(await self.sup.call("a", "x", None), "x")
            await self.sup.stop("d", "disable")
            out = await self.sup.uninstall("b")
            self.assertTrue(out["ok"])
            self.assertEqual(await calls[0], "x")  # b left, so c starts at once
            with self.assertRaises(BackendError):
                await calls[1]
            self.assertLess(asyncio.get_running_loop().time() - began, 6)

    async def test_the_check_after_turning_a_plugin_on_never_waits_for_room(self):
        asked = await self.crowded()  # framey.py makes this call while it holds its main lock
        with mock.patch.object(fy_backend_places, "SLOT_WAIT", 20):
            began = asyncio.get_running_loop().time()
            with self.assertRaises(BackendError):
                await self.sup.call("c", "__ping__", None)
            self.assertLess(asyncio.get_running_loop().time() - began, 5)
        self.assertEqual(set(asked), {False})
        self.assertEqual(await self.sup.call("c", "x", None), "x")

    async def test_a_start_that_ran_out_still_waits_for_room_the_second_time(self):
        await self.crowded()
        shares, d = self.sup.memory.shares, self.worker("c").dir
        (d / "backend.py").write_text(
            "import pathlib\nm = pathlib.Path(__file__).with_name('tried')\n"
            "if not m.exists():\n    m.touch()\n    raise MemoryError()\n" + BUSY
        )
        shares.free = 3  # it fits at first, and no longer once it has run out

        def ran_out(w, text):
            shares.free = 2
            return "words about memory", True

        shares.ran_out = ran_out
        self.assertEqual(await self.sup.call("c", "x", None), "x")

    async def test_a_call_behind_one_that_ran_out_still_waits_for_room(self):
        await self.crowded()
        shares = self.sup.memory.shares
        shares.free = 3
        await self.sup.call("c", "x", None)

        def ran_out(w, text):
            shares.free = 2
            return "words about memory", True

        shares.ran_out = ran_out
        calls = [self.sup.call("c", method, None) for method in ("memory", "x")]
        first, second = await asyncio.gather(*calls, return_exceptions=True)
        self.assertEqual((first.message, second), ("words about memory", "x"))

    async def test_running_out_in_a_call_rests_an_idle_backend(self):
        shares = self.sharing(free=9)
        self.plugin("a")
        self.plugin("b")
        await self.sup.call("a", "x", None)
        await self.sup.call("b", "x", None)
        shares.free = 1
        with self.assertRaises(BackendError) as failed:
            await self.sup.call("b", "memory", None)
        self.assertEqual((failed.exception.code, failed.exception.message), ("memory", "words about memory"))
        await self.until(lambda: self.state("a") == "stopped", 10)
        self.assertEqual(await self.sup.call("b", "x", None), "x")

    async def test_a_start_that_runs_out_is_tried_again_while_its_caller_waits(self):
        self.sharing()
        self.plugin("a")
        path = self.worker("a").dir / "backend.py"
        mark = self.root / "tried"
        path.write_text("import pathlib\nm = pathlib.Path(%r)\nif not m.exists():\n    m.touch()\n    raise MemoryError()\n" % str(mark) + BUSY)
        self.assertEqual(await self.sup.call("a", "x", None), "x")
        self.assertEqual(self.sup.status()["a"]["crashes"], 0)

    async def test_a_start_that_always_runs_out_ends_in_words_not_in_a_loop(self):
        self.sharing()
        self.plugin("a")
        (self.worker("a").dir / "backend.py").write_text("raise MemoryError()\n")
        with self.assertRaises(BackendError) as failed:
            await asyncio.wait_for(self.sup.call("a", "x", None), 30)
        self.assertEqual(failed.exception.code, "memory")
        self.assertRegex(failed.exception.message, "^This plugin ran out of memory 5 times")
        self.assertEqual(self.state("a"), "failed")

    async def test_a_forgotten_plugin_is_forgotten_here_too(self):
        shares = self.sharing()
        self.plugin("a")
        await self.sup.call("a", "x", None)
        before = shares.shared
        self.sup.forget("a")
        self.assertEqual(shares.forgotten, ["a"])
        await self.until(lambda: shares.shared > before, 10)


if __name__ == "__main__":
    unittest.main()
