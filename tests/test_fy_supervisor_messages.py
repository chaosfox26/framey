"""Events a backend sends and calls it makes to Framey."""

import asyncio
import unittest
from unittest import mock

from supervisor_fixture import SupCase
import fy_proto
import fy_backend_events
import fy_backend_requests
import fy_supervisor
import fy_worker
from fy_supervisor import EventHub


class EventTests(SupCase):
    async def test_backend_emits_reach_the_hub_with_caps(self):
        self.reg("a", "emit_flood")
        self.assertEqual(await self.sup.call("a", "bad", None), [False, False, True])
        got = self.sup.events.take(10)
        self.assertEqual([(e["plugin"], e["name"], e["payload"]) for e in got], [("a", "fine", {"a": 1})])
        await self.sup.call("a", "flood", 5000)
        total = 0
        while True:
            batch = self.sup.events.take(10)
            if not batch:
                break
            total += len(batch)
        self.assertLessEqual(total, fy_backend_events.EVENT_QUEUE)
        self.assertGreater(total, 0)

    async def test_notify_fires_once_when_the_queue_becomes_non_empty(self):
        self.reg("a", "emit_flood")
        await self.sup.call("a", "flood", 5)
        self.assertEqual(self.host.ready_signals, 1)
        self.sup.events.take(10)
        await self.sup.call("a", "flood", 5)
        self.assertEqual(self.host.ready_signals, 2)


class HubTests(unittest.TestCase):
    def hub(self):
        self.clock = [0.0]
        self.signals = []
        return EventHub(lambda: self.signals.append(1), clock=lambda: self.clock[0])

    def test_put_and_take_oldest_first_across_plugins(self):
        h = self.hub()
        for i in range(3):
            h.put("a", "e", i)
            h.put("b", "e", 10 + i)
        got = h.take(4)
        self.assertEqual([(e["plugin"], e["payload"]) for e in got], [("a", 0), ("b", 10), ("a", 1), ("b", 11)])
        self.assertEqual(len(h.take(10)), 2)
        self.assertEqual(h.take(), [])

    def test_queue_cap_drops_oldest_and_counts_once(self):
        h = self.hub()
        keep = fy_backend_events.EVENT_QUEUE
        for i in range(keep + 36):
            self.clock[0] += 0.1
            self.assertTrue(h.put("a", "e", i))
        got = h.take(1000)
        self.assertEqual(len(got), keep)
        self.assertEqual([e["payload"] for e in got], list(range(36, keep + 36)))
        self.assertEqual(got[0]["dropped"], 36)
        self.assertTrue(all(e["dropped"] == 0 for e in got[1:]))
        h.put("a", "e", 1)
        self.assertEqual(h.take()[0]["dropped"], 0)

    def test_a_worker_that_keeps_to_no_pace_is_held_here(self):
        h = self.hub()
        rate = fy_backend_events.EVENT_RATE
        self.assertGreater(rate, 2 * fy_worker.EMIT_RATE, "two seconds' worth of a worker can come together")
        results = [h.put("a", "e", i) for i in range(rate + 30)]
        self.assertEqual(results.count(True), rate)
        self.assertTrue(h.put("b", "e", 1))
        self.clock[0] += 1.0
        self.assertTrue(h.put("a", "e", 1))
        first = h.take(1)[0]
        self.assertEqual(first["dropped"], 30)

    def test_invalid_names_and_payloads_are_dropped_and_counted(self):
        h = self.hub()
        self.assertFalse(h.put("a", "Bad Name", 1))
        self.assertFalse(h.put("a", "ok", "x" * fy_proto.EVENT_MAX))
        self.assertFalse(h.put("a", "ok", object()))
        self.assertEqual(h.take(), [])
        h.put("a", "ok", 1)
        self.assertEqual(h.take()[0]["dropped"], 3)

    def test_notify_only_when_going_from_empty_to_non_empty(self):
        h = self.hub()
        h.put("a", "e", 1)
        h.put("a", "e", 2)
        self.assertEqual(len(self.signals), 1)
        h.take(10)
        h.put("b", "e", 1)
        self.assertEqual(len(self.signals), 2)

    def test_clear_one_and_all(self):
        h = self.hub()
        h.put("a", "e", 1)
        h.put("b", "e", 2)
        h.clear("a")
        self.assertEqual([e["plugin"] for e in h.take(10)], ["b"])
        h.put("a", "e", 1)
        h.clear()
        self.assertEqual(h.take(), [])
        h.put("a", "e", 1)
        self.assertEqual(len(self.signals), 3)

    def test_take_limit(self):
        h = self.hub()
        for i in range(30):
            h.put("a", "e", i)
        self.assertEqual(len(h.take()), 10)
        self.assertEqual(len(h.take(0)), 0)
        self.assertEqual(len(h.take(5)), 5)


class HostCallTests(SupCase):
    async def test_fetch_routed_through_hostcalls_with_plugin_id(self):
        seen = []

        async def fetch(pid, arg):
            seen.append((pid, arg))
            return {"status": 200, "text": "hi"}

        self.host.hostcalls["fetch"] = fetch
        self.reg("a", "host_fetch")
        self.assertEqual(await self.sup.call("a", "x", "https://example.test/"), {"status": 200, "text": "hi"})
        self.assertEqual(seen, [("a", {"url": "https://example.test/"})])

    async def test_sync_hostcall_and_error_codes(self):
        class Boom(Exception):
            code = "blocked_address"
            message = "that address is not allowed"

        def fetch(pid, arg):
            raise Boom()

        self.host.hostcalls["fetch"] = fetch
        self.reg("a", "host_fetch")
        out = await self.sup.call("a", "x", "http://127.0.0.1:8080/")
        self.assertEqual(out, {"failed": "blocked_address", "message": "that address is not allowed"})

    async def test_unknown_and_unavailable_host_calls(self):
        self.reg("a", "host_fetch")
        self.assertEqual(await self.sup.call("a", "raw", "nope"), {"failed": "bad_op"})
        self.assertEqual(await self.sup.call("a", "raw", "files"), {"failed": "unavailable"})

    async def test_oversize_host_result_is_an_error_not_a_crash(self):
        async def fetch(pid, arg):
            return "z" * fy_proto.PAYLOAD_MAX

        self.host.hostcalls["fetch"] = fetch
        self.reg("a", "host_fetch")
        self.assertEqual(await self.sup.call("a", "raw", "fetch"), {"failed": "too_large"})
        self.assertEqual(self.state("a"), "ready")

    async def test_at_most_four_outstanding_host_calls_fifth_is_busy(self):
        gate = asyncio.Event()
        started = []

        async def fetch(pid, arg):
            started.append(arg["i"])
            await gate.wait()
            return {"i": arg["i"]}

        self.host.hostcalls["fetch"] = fetch
        self.reg("a", "host_fetch", timeout=20)
        call = asyncio.ensure_future(self.sup.call("a", "many", None))
        await self.until(lambda: len(started) >= 4)
        await asyncio.sleep(0.3)
        self.assertEqual(len(started), 4)
        gate.set()
        out = await call
        self.assertEqual(sum(1 for r in out if r == "err:busy"), 2)
        self.assertEqual(sorted(r["i"] for r in out if isinstance(r, dict)), sorted(started))

    async def test_host_call_timeout_is_bounded(self):
        async def fetch(pid, arg):
            await asyncio.sleep(30)

        self.host.hostcalls["fetch"] = fetch
        self.reg("a", "host_fetch", timeout=20)
        with mock.patch.object(fy_backend_requests, "HOST_TIMEOUT", 0.3):
            self.assertEqual(await self.sup.call("a", "raw", "fetch"), {"failed": "timeout"})


if __name__ == "__main__":
    unittest.main()
