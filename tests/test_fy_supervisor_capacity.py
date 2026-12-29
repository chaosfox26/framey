"""Worker slots, memory, queues, idle stops and shutdown."""

import asyncio
import time
import unittest
from unittest import mock

from supervisor_fixture import SupCase
import fy_supervisor
from fy_supervisor import BackendError


class CapTests(SupCase):
    def live(self):
        return sorted(p for p, s in self.sup.status().items() if s["state"] == "ready")

    async def test_lru_eviction_at_cap(self):
        self.host.prefs["workers_max"] = 2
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

    async def test_keepalive_is_evicted_last(self):
        self.host.prefs["workers_max"] = 2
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
        for value, expect in ((None, 3), (0, 3), (5, 3), (True, 3), ("2", 3), (1, 1), (3, 3), (4, 3)):
            self.host.prefs.clear()
            if value is not None:
                self.host.prefs["workers_max"] = value
            self.assertEqual(self.sup._cap(), expect, value)

    async def test_hard_cap_three_never_exceeded(self):
        self.host.prefs["workers_max"] = 4
        for pid in "abcde":
            self.reg(pid, "ok")
        for pid in "abcde":
            await self.sup.call(pid, "echo", 1)
            self.assertLessEqual(len(self.live()), 3)
        self.assertEqual(len(self.live()), 3)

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
        with mock.patch.object(fy_supervisor, "SLOT_WAIT", 8.0):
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
        with mock.patch.object(fy_supervisor, "SLOT_WAIT", 20):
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
