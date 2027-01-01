"""Worker slots, memory, queues, idle stops and shutdown."""

import asyncio
import math
import time
import unittest
from unittest import mock

from supervisor_fixture import SupCase
import fy_backend_places
import fy_backend_room
import fy_supervisor
from fy_supervisor import BackendError


class CapTests(SupCase):
    def live(self):
        return sorted(p for p, s in self.sup.status().items() if s["state"] == "ready")

    async def test_lru_eviction_at_cap(self):
        self.sup.places.most = lambda: 2  # as if no more had room
        for pid in "abc":
            self.reg(pid, "ok")
        await self.sup.call("a", "echo", 1)
        await self.sup.call("b", "echo", 1)
        await self.sup.call("a", "echo", 2)
        await self.sup.call("c", "echo", 1)
        self.assertEqual(self.live(), ["a", "c"])
        self.assertIn("unload lru", self.hooks("b"))
        self.assertNotIn("unload lru", self.hooks("a"))
        await self.sup.call("b", "echo", 1)
        self.assertEqual(self.live(), ["b", "c"])
        self.assertIn("unload lru", self.hooks("a"))

    async def test_an_early_start_makes_nobody_rest_and_gives_way_to_a_person(self):
        self.declared_sizes_only()  # three of 32 MB fit
        for pid in "abcde":
            self.reg(pid, "ok")
        self.assertIs(await self.sup.early("a"), True)
        self.assertIs(await self.sup.early("a"), True, "it runs already")
        self.assertIs(await self.sup.early("b"), True)
        self.assertIs(await self.sup.early("c"), True)
        self.assertIs(await self.sup.early("d"), False, "nobody rests for it")
        self.assertEqual(self.live(), ["a", "b", "c"])
        await self.sup.call("e", "echo", 1)
        self.assertEqual(self.live(), ["a", "b", "e"], "the one that started last gives way")
        self.assertIs(await self.sup.early("d"), False)
        self.assertEqual(self.live(), ["a", "b", "e"])

    async def test_with_one_at_a_time_none_starts_before_it_is_used(self):
        self.host.prefs["workers_max"] = 1
        self.reg("a", "ok")
        self.assertIs(await self.sup.early("a"), False)

    async def test_early_ones_that_nobody_used_give_way_to_a_person_at_once(self):
        """Also while they run programs of their own, and before one that a person has used."""

        async def programs(workers):
            return {pid: (1, "made-up", 0) for pid in workers.values() if pid.startswith("early")}

        self.sup.places.most = lambda: 3  # as if no more had room
        for pid in ("early1", "early2", "a", "b", "c"):
            self.reg(pid, "ok")
        with mock.patch.object(self.sup.processes, "programs", programs):
            for pid in ("early1", "early2"):
                self.assertIs(await self.sup.early(pid), True)
            began = time.monotonic()
            for pid in "abc":
                await self.sup.call(pid, "echo", 1)
            self.assertLess(time.monotonic() - began, 10)
            self.assertEqual(self.live(), ["a", "b", "c"])

    async def test_an_early_one_that_a_person_has_used_gets_room_like_any_other(self):
        for pid in "ab":
            self.reg(pid, "ok")
        self.assertIs(await self.sup.early("a"), True)
        await self.sup.call("b", "echo", 1)
        with mock.patch.object(self.sup.memory, "gives", lambda w: 50):
            self.assertIs(await self.sup.places.rest_for(self.worker("a"), 10), False)
            self.assertEqual(self.live(), ["a", "b"], "nobody rests for one that nobody has used")
            await self.sup.call("a", "echo", 1)
            self.assertIs(await self.sup.places.rest_for(self.worker("a"), 10), True)
        self.assertEqual(self.live(), ["a"])

    async def test_nobody_rests_for_an_early_start_of_one_that_was_used_before(self):
        self.opened_minutes_apart()  # so that each of them may have to rest
        self.sup.places.most = lambda: 3  # as if no more had room
        for pid in "abcd":
            self.reg(pid, "ok")
        await self.sup.early("a")
        await self.sup.call("a", "echo", 1)
        await self.sup.stop("a", "lru")
        for pid in "bcd":
            await self.sup.call(pid, "echo", 1)
        with mock.patch.object(self.sup.places, "holders", lambda w: None):  # It was free a moment ago.
            with self.assertRaises(BackendError):
                await self.sup.early("a")
        self.assertEqual(self.live(), ["b", "c", "d"])

    async def test_an_early_start_takes_only_memory_that_is_free(self):
        self.declared_sizes_only()
        self.reg("a", "ok", memory_mb=64)
        await self.sup.call("a", "echo", 1)
        self.reg("b", "ok", memory_mb=64)
        self.assertIs(await self.sup.early("b"), False)
        self.assertEqual(self.live(), ["a"], "it is idle, and stays all the same")

    async def test_who_uses_the_room_that_an_early_start_waits_for(self):
        self.declared_sizes_only()
        for pid in "abc":
            self.reg(pid, "ok", memory_mb=48)
        self.assertIsNone(self.sup.holders("c"), "there is room")
        for pid in "ab":
            await self.sup.early(pid)
        names = [fy_backend_room.title(self.worker(pid)) for pid in "ab"]
        self.assertEqual(sorted(self.sup.holders("c")), sorted(names))
        await self.sup.stop("a", "disable")
        self.assertIsNone(self.sup.holders("c"))

    async def test_who_uses_the_memory_that_an_early_start_waits_for(self):
        self.declared_sizes_only()
        for pid in "ab":
            self.reg(pid, "ok", memory_mb=64)
        await self.sup.call("a", "echo", 1)
        self.assertEqual(self.sup.holders("b"), [fy_backend_room.title(self.worker("a"))])

    async def test_keepalive_is_evicted_last(self):
        self.sup.places.most = lambda: 2  # as if no more had room
        self.reg("a", "ok", keepalive=True)
        self.reg("b", "ok")
        self.reg("c", "ok")
        await self.sup.call("a", "echo", 1)
        await self.sup.call("b", "echo", 1)
        await self.sup.call("c", "echo", 1)
        self.assertEqual(self.live(), ["a", "c"])

    async def test_keepalive_is_evicted_when_nothing_else_is_idle(self):
        self.host.prefs["workers_max"] = 1
        self.reg("a", "ok", keepalive=True)
        self.reg("b", "ok")
        await self.sup.call("a", "echo", 1)
        await self.sup.call("b", "echo", 1)
        self.assertEqual(self.live(), ["b"])

    async def test_memory_sum_evicts_least_recent_idle_workers(self):
        self.declared_sizes_only()
        for pid in "abc":
            self.reg(pid, "ok")
            await self.sup.call(pid, "echo", 1)
        self.assertEqual(sum(w.lim["memory_mb"] for w in self.sup._running()), 96)
        self.reg("d", "ok", memory_mb=64)
        await self.sup.call("d", "echo", 1)
        self.assertEqual(self.live(), ["c", "d"])
        self.assertIn("unload lru", self.hooks("a"))
        self.assertIn("unload lru", self.hooks("b"))
        self.assertEqual(sum(w.lim["memory_mb"] for w in self.sup._running()), 96)

    async def test_memory_sum_refuses_when_running_workers_cannot_be_evicted(self):
        self.declared_sizes_only()
        self.reg("a", "slow", timeout=30, memory_mb=64)
        self.reg("b", "ok", memory_mb=64)
        running = asyncio.ensure_future(self.sup.call("a", "x", 30))
        await self.until(lambda: self.worker("a").inflight == 1)
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("b", "echo", 1)
        self.assertEqual(ctx.exception.code, "memory")
        self.assertIn("100 MB", ctx.exception.message)
        self.assertEqual(self.state("a"), "ready")
        running.cancel()

    async def test_declared_memory_above_64_is_clamped_and_logged(self):
        self.reg("a", "ok", memory_mb=500)
        self.assertEqual(self.worker("a").lim["memory_mb"], 64)
        self.assertTrue(any("memory_mb 500 clamped to 64" in line for line in self.host.logged))

    async def test_cap_values(self):
        """The setting was a number up to 3 once. Only 1 still holds plugins back."""
        fit = math.inf
        for value, expect in ((None, fit), (0, fit), (5, fit), (True, fit), ("2", fit), (1, 1), (2, fit), (3, fit), (4, fit)):
            self.host.prefs.clear()
            if value is not None:
                self.host.prefs["workers_max"] = value
            self.assertEqual(self.sup.places.most(), expect, value)

    async def test_no_number_holds_them_back_only_memory(self):
        for pid in "abcde":
            self.reg(pid, "ok")
        with mock.patch.object(self.sup.memory, "refusal", lambda running, w: None):
            for pid in "abcde":
                await self.sup.call(pid, "echo", 1)
        self.assertEqual(len(self.live()), 5)

    async def test_busy_workers_when_nobody_can_be_evicted(self):
        self.host.prefs["workers_max"] = 1
        self.reg("a", "slow", timeout=30)
        self.reg("b", "ok")
        running = asyncio.ensure_future(self.sup.call("a", "x", 30))
        await self.until(lambda: self.worker("a").inflight == 1)
        started = time.monotonic()
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("b", "echo", 1)
        self.assertEqual(ctx.exception.code, "busy_workers")
        self.assertLess(time.monotonic() - started, 2.5)
        self.assertEqual(self.state("a"), "ready")
        running.cancel()

    async def test_waits_for_a_slot_that_frees_up(self):
        self.host.prefs["workers_max"] = 1
        self.reg("a", "slow", timeout=30)
        self.reg("b", "ok")
        with mock.patch.object(fy_backend_places, "SLOT_WAIT", 8.0):
            running = asyncio.ensure_future(self.sup.call("a", "x", 1.0))
            await self.until(lambda: self.worker("a").inflight == 1)
            self.assertEqual(await self.sup.call("b", "echo", 1), {"echo": 1})
            await running
        self.assertEqual(self.live(), ["b"])

    async def test_queue_cap_is_sixteen_then_busy(self):
        self.reg("a", "slow", timeout=30)
        await self.sup.call("a", "x", 0)
        calls = [asyncio.ensure_future(self.sup.call("a", "x", 0.05)) for _ in range(18)]
        results = await asyncio.gather(*calls, return_exceptions=True)
        busy = [r for r in results if isinstance(r, BackendError) and r.code == "busy"]
        done = [r for r in results if isinstance(r, dict)]
        self.assertEqual((len(busy), len(done)), (1, 17))

    async def test_concurrency_two_runs_calls_in_parallel(self):
        self.reg("a", "slow", timeout=30, concurrency=2)
        await self.sup.call("a", "x", 0)
        started = time.monotonic()
        await asyncio.gather(self.sup.call("a", "x", 0.8), self.sup.call("a", "x", 0.8))
        self.assertLess(time.monotonic() - started, 1.5)

    async def test_concurrency_one_serialises(self):
        self.reg("a", "slow", timeout=30)
        await self.sup.call("a", "x", 0)
        started = time.monotonic()
        await asyncio.gather(self.sup.call("a", "x", 0.4), self.sup.call("a", "x", 0.4))
        self.assertGreaterEqual(time.monotonic() - started, 0.8)

    async def test_cancelled_waiter_does_not_leak_a_slot(self):
        self.reg("a", "slow", timeout=30)
        await self.sup.call("a", "x", 0)
        first = asyncio.ensure_future(self.sup.call("a", "x", 0.5))
        await asyncio.sleep(0.1)
        second = asyncio.ensure_future(self.sup.call("a", "x", 0))
        await asyncio.sleep(0.1)
        second.cancel()
        await first
        self.assertEqual(self.worker("a").inflight, 0)
        self.assertEqual(len(self.worker("a").waiters), 0)
        self.assertEqual(await self.sup.call("a", "x", 0), {"slept": 0})


class IdleTests(SupCase):
    async def test_idle_stop_with_unload_reason_and_restart_on_next_call(self):
        self.reg("a", "ok", idle=0.4)
        await self.sup.call("a", "echo", 1)
        w = self.worker("a")
        self.assertIsNotNone(w.timer)
        await self.until(lambda: self.state("a") == "stopped", 6)
        self.assertIn("unload idle", self.hooks("a"))
        self.assertIsNone(w.timer)
        self.assertEqual(await self.sup.call("a", "echo", 2), {"echo": 2})

    async def test_timer_is_cancelled_while_a_call_runs_and_rearmed_after(self):
        self.reg("a", "slow", idle=0.5, timeout=30)
        await self.sup.call("a", "x", 0)
        w = self.worker("a")
        long_call = asyncio.ensure_future(self.sup.call("a", "x", 1.2))
        await asyncio.sleep(0.1)
        self.assertIsNone(w.timer)
        await long_call
        self.assertEqual(self.state("a"), "ready")
        self.assertIsNotNone(w.timer)

    async def test_keepalive_never_arms_a_timer(self):
        self.reg("a", "ok", idle=0.3, keepalive=True)
        await self.sup.call("a", "echo", 1)
        self.assertIsNone(self.worker("a").timer)
        await asyncio.sleep(0.8)
        self.assertEqual(self.state("a"), "ready")

    async def test_no_timer_without_a_worker(self):
        self.reg("a", "ok", idle=0.3)
        self.assertIsNone(self.worker("a").timer)
        self.assertEqual(self.sup._tasks, set())

    async def test_idle_stop_uses_one_call_later_per_worker(self):
        scheduled = []
        real = self.host.loop

        class Loop:
            def __getattr__(self, name):
                return getattr(real(), name)

            def call_later(self, delay, cb, *args):
                scheduled.append(delay)
                return real().call_later(delay, cb, *args)

        self.host.loop = Loop
        self.reg("a", "ok", idle=0.5)
        await self.sup.call("a", "echo", 1)
        await self.sup.call("a", "echo", 2)
        await self.sup.call("a", "echo", 3)
        self.assertEqual(scheduled, [0.5, 0.5, 0.5])
        self.assertIsNotNone(self.worker("a").timer)


class CallWhileRestingTests(SupCase):
    """Framey stops idle backends by itself; a call that lands meanwhile must still work."""

    BACKEND = """import asyncio
from pathlib import Path


def note(text):
    with open("hooks.log", "a") as f:
        f.write(text + chr(10))


def call(method, arg):
    return arg


def uninstall(ctx):
    note("uninstall")


async def unload(reason):
    note("unload " + reason)
    while not Path("finish").exists():
        await asyncio.sleep(0.02)
"""

    def reg_slow(self, pid, **backend):
        d, _ = self.reg(pid, "ok", **backend)
        (d / "backend.py").write_text(self.BACKEND)

    async def stopping(self, pid, reason):
        await self.until(lambda: "unload " + reason in self.hooks(pid))

    def finish(self, pid):
        (self.data_dir(pid) / "finish").touch()

    async def test_a_call_during_an_idle_stop_waits_and_succeeds(self):
        self.reg_slow("a", idle=0.2)
        first = await self.sup.call("a", "x", 1)
        await self.stopping("a", "idle")
        call = asyncio.ensure_future(self.sup.call("a", "x", 2))
        await asyncio.sleep(0.1)
        self.finish("a")
        self.assertEqual((first, await asyncio.wait_for(call, 20)), (1, 2))
        self.assertEqual(self.sup.status()["a"]["crashes"], 0)

    async def test_the_newcomer_keeps_the_slot_and_the_evicted_backend_comes_back(self):
        self.declared_sizes_only()
        self.reg_slow("a", memory_mb=64)
        self.reg("b", "slow", memory_mb=64, timeout=10)
        self.assertEqual(await self.sup.call("a", "x", 1), 1)
        newcomer = asyncio.ensure_future(self.sup.call("b", "x", 0))
        await self.stopping("a", "lru")
        call = asyncio.ensure_future(self.sup.call("a", "x", 2))
        await asyncio.sleep(0.1)
        self.finish("a")
        self.assertEqual(await asyncio.wait_for(newcomer, 20), {"slept": 0})
        with self.assertRaises(BackendError) as ctx:
            await asyncio.wait_for(call, 20)
        self.assertEqual(ctx.exception.code, "memory")
        self.assertEqual(await self.sup.call("a", "x", 3), 3)

    async def test_an_evicted_backend_takes_the_next_free_slot(self):
        self.opened_minutes_apart()
        self.host.prefs["workers_max"] = 1
        self.reg_slow("a")
        self.reg("b", "ok")
        await self.sup.call("a", "x", 1)
        with mock.patch.object(fy_backend_places, "SLOT_WAIT", 20):
            newcomer = asyncio.ensure_future(self.sup.call("b", "echo", 1))
            await self.stopping("a", "lru")
            call = asyncio.ensure_future(self.sup.call("a", "x", 2))
            await asyncio.sleep(0.1)
            self.finish("a")
            self.assertEqual(await asyncio.wait_for(newcomer, 20), {"echo": 1})
            self.assertEqual(await asyncio.wait_for(call, 20), 2)

    async def test_a_reload_during_an_idle_stop_still_refuses_waiting_and_new_calls(self):
        self.reg_slow("a", idle=0.2)
        await self.sup.call("a", "x", 1)
        await self.stopping("a", "idle")
        waiting = asyncio.ensure_future(self.sup.call("a", "x", 2))
        await asyncio.sleep(0.05)
        stop = asyncio.ensure_future(self.sup.stop("a", "reload"))
        await asyncio.sleep(0.05)
        for call in (waiting, self.sup.call("a", "x", 3)):
            with self.assertRaises(BackendError) as ctx:
                await asyncio.wait_for(call, 1)
            self.assertEqual(ctx.exception.code, "stopped")
        self.finish("a")
        await stop
        self.assertEqual((self.state("a"), self.worker("a").proc), ("stopped", None))

    async def test_removing_a_plugin_during_its_idle_stop_still_runs_its_uninstall_hook(self):
        self.reg_slow("a", idle=0.2)
        await self.sup.call("a", "x", 1)
        await self.stopping("a", "idle")
        self.finish("a")
        self.assertEqual((await self.sup.uninstall("a"))["hook"], "ran")
        self.assertIn("uninstall", self.hooks("a"))


class ShutdownTests(SupCase):
    async def test_shutdown_is_bounded_even_with_a_hanging_unload(self):
        self.reg("a", "ok")
        self.reg("b", "unload_hang")
        self.reg("c", "unload_hang")
        for pid in "abc":
            await self.sup.call(pid, "x", None)
        started = time.monotonic()
        await self.sup.shutdown(total=0.6)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 0.6 + 1.0 + 1.0 + 1.0)
        self.assertEqual({s["os_pid"] for s in self.sup.status().values()}, {None})
        self.assertIn("unload shutdown", self.hooks("a"))
        with self.assertRaises(BackendError) as ctx:
            await self.sup.call("a", "x", None)
        self.assertEqual(ctx.exception.code, "shutdown")

    async def test_shutdown_with_nothing_running_is_instant(self):
        self.reg("a", "ok")
        started = time.monotonic()
        await self.sup.shutdown()
        self.assertLess(time.monotonic() - started, 0.2)

    async def test_shutdown_fails_queued_calls(self):
        self.reg("a", "slow", timeout=30)
        await self.sup.call("a", "x", 0)
        running = asyncio.ensure_future(self.sup.call("a", "x", 30))
        await asyncio.sleep(0.1)
        queued = asyncio.ensure_future(self.sup.call("a", "x", 0))
        await asyncio.sleep(0.1)
        await self.sup.shutdown(total=1.0)
        with self.assertRaises(BackendError):
            await queued
        with self.assertRaises(BackendError):
            await running


if __name__ == "__main__":
    unittest.main()
