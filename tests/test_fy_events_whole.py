"""Events of plugins arrive whole and in order, or somebody is told: real supervisor, workers and Decky support."""

import asyncio
import re
import shutil
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

import fy_proto
import fy_sdk
import fy_worker
import test_decky_backend_limits as limits
from supervisor_fixture import SupCase

DECKY = """
import decky
class Plugin:
    async def backup(self, count):
        files = {"/saves/slot-%05d.sav" % n: {"bytes": 1024, "change": "New"} for n in range(count)}
        try:
            await decky.emit("backup_done", {"files": files})
        except Exception as error:
            await decky.emit("backup_done", {"errors": str(error)})
    async def many(self, count):
        for number in range(count):
            await decky.emit("line#1", number)
"""
TELLS_BY_ITSELF = """
import asyncio, decky
class Plugin:
    async def _main(self):
        await decky.emit("all", "x" * 800000)
        await decky.emit("small", 1)
        await asyncio.sleep(60)
    async def ping(self):
        return "pong"
"""


class Taker:
    """Takes events as Framey does while its page is open."""

    def __init__(self, hub):
        self.hub, self.got = hub, []

    async def until(self, count, seconds=30):
        end = asyncio.get_running_loop().time() + seconds
        while len(self.got) < count and asyncio.get_running_loop().time() < end:
            self.got += self.hub.take(50)
            await asyncio.sleep(0.05)
        self.got += self.hub.take(1000)
        return self.got


class DeckyEvents(limits.ImportedCase):
    async def test_the_answer_of_a_large_backup_arrives_whole(self):
        self.install("saves", DECKY)
        await self.call("saves", "backup", 400)
        (event,) = await Taker(self.supervisor.events).until(1, 10)
        self.assertEqual(len(event["payload"][0]["files"]), 400)
        self.assertEqual(event["dropped"], 0)

    async def test_what_is_still_too_large_is_an_error_the_plugin_can_show(self):
        self.install("saves", DECKY)
        await self.call("saves", "backup", 20000)
        (event,) = await Taker(self.supervisor.events).until(1, 10)
        self.assertIn("768 KB", event["payload"][0]["errors"])

    async def test_too_large_an_event_from_the_plugins_own_work_does_not_end_that_work(self):
        """No call waits for an error there, and a `_main` that has failed answers no call any more."""
        self.install("teller", TELLS_BY_ITSELF)
        for _ in range(3):
            self.assertEqual(await self.call("teller", "ping"), "pong")
        (event,) = await Taker(self.supervisor.events).until(1, 10)
        self.assertEqual((event["name"], event["dropped"]), ("small", 1))

    async def test_a_thousand_at_once_wait_for_their_turn_and_none_is_lost(self):
        self.install("lines", DECKY)
        asking = asyncio.create_task(self.call("lines", "many", 1000))
        got = await Taker(self.supervisor.events).until(1000)
        await asking
        self.assertEqual([event["payload"]["args"][0] for event in got], list(range(1000)))
        self.assertEqual(sum(event["dropped"] for event in got), 0)


class OwnEvents(SupCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        for name in ("fy_sdk.py", "fy_store.py"):
            shutil.copy(HERE.parent / name, self.root / name)

    async def test_a_burst_waits_and_arrives_in_order(self):
        self.reg("a", "emit_flood")
        self.assertEqual(await self.sup.call("a", "flood", 400), 400)
        got = await Taker(self.sup.events).until(400)
        self.assertEqual([event["payload"]["i"] for event in got], list(range(400)))

    async def test_far_too_many_are_refused_counted_and_named_once_in_the_log(self):
        self.reg("a", "emit_flood")
        sent = await self.sup.call("a", "flood", 20000)
        self.assertLess(sent, 20000)
        got = await Taker(self.sup.events).until(sent)
        self.assertEqual([event["payload"]["i"] for event in got], list(range(sent)))
        self.assertEqual(
            sum(event["dropped"] for event in got),
            20000 - sent,
            "the page hears how many are missing",
        )
        (log,) = self.host.HOME.rglob("plugin.log")
        self.assertEqual(log.read_text().count("was not sent"), 1)
        # On a slow computer the flood still goes on when the log names it. It names the rest at the end.
        await self.sup.stop("a", "test")
        named = re.findall(r" (\d+) events were dropped", log.read_text())
        self.assertLessEqual(len(named), 2)
        self.assertEqual(sum(map(int, named)), 20000 - sent)

    async def test_a_flood_right_before_the_end_is_still_said(self):
        self.reg("a", "emit_flood")
        sent = await self.sup.call("a", "flood", 2000)
        await self.sup.stop("a", "test")
        (log,) = self.host.HOME.rglob("plugin.log")
        self.assertIn(" %d events were dropped" % (2000 - sent), log.read_text())

    async def test_the_limits_of_both_sides_are_the_same(self):
        self.assertEqual(fy_sdk.EVENT_MAX, fy_proto.EVENT_MAX)
        self.assertEqual(
            (fy_sdk.EVENTS_A_SECOND, fy_sdk.EVENT_BYTES_A_SECOND),
            (fy_worker.EMIT_RATE, fy_worker.EMIT_BYTES),
        )

    async def test_what_nobody_takes_does_not_fill_the_service(self):
        hub = self.sup.events
        for number in range(10):
            self.assertTrue(hub.put("a", "e", "%d" % number + "x" * 700000))
        got = hub.take(50)
        self.assertLessEqual(sum(len(e["payload"]) for e in got), 3 * fy_proto.PAYLOAD_MAX)
        self.assertEqual(got[-1]["payload"][0], "9", "the newest is kept")
        self.assertEqual(sum(e["dropped"] for e in got) + len(got), 10)


class OutboxTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for name, value in (("EMIT_RATE", 3), ("WAIT_MAX", 4)):
            patch = mock.patch.object(fy_worker, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.sent = []

    def outbox(self, loop=None):
        return fy_worker.Outbox(
            loop, threading.RLock(), lambda data: self.sent.append(fy_proto.decode(data)) or True
        )

    def got(self):
        return [one["payload"] for one in self.sent]

    async def test_who_can_wait_loses_nothing_and_keeps_the_order(self):
        box = self.outbox(asyncio.get_running_loop())
        with mock.patch.object(fy_worker, "EMIT_RATE", 20):
            answers = await asyncio.gather(*(box.put_in_turn("e", number) for number in range(60)))
            self.assertTrue(all(answers[:28]))
            self.assertEqual(answers.count(False), 60 - 20 - 4 - 4, "no more may ask than may wait")
            await asyncio.sleep(1.2)
        self.assertEqual(self.got(), sorted(self.got()))
        self.assertFalse(box.timed, "nothing runs once all are sent")

    async def test_a_cancelled_wait_sends_nothing_and_blocks_nobody(self):
        box = self.outbox(asyncio.get_running_loop())
        waits = [asyncio.create_task(box.put_in_turn("e", number)) for number in range(10)]
        await asyncio.sleep(0.05)
        waits[8].cancel()
        await asyncio.wait(waits, timeout=10)
        self.assertEqual(self.got(), [0, 1, 2, 3, 4, 5, 6, 7, 9][: len(self.got())])
        self.assertTrue(waits[9].result())

    async def test_large_events_share_the_second(self):
        box = self.outbox(asyncio.get_running_loop())
        for number in range(3):
            self.assertTrue(box.put("e", str(number) * 700000))
        self.assertEqual(len(self.sent), 1, "not all at once")
        self.assertFalse(box.put("e", "3" * 700000), "over what may wait")
        box.flush()
        self.assertEqual([text[0] for text in self.got()], ["0", "1", "2"])

    async def test_threads_may_emit_too(self):
        box = self.outbox(asyncio.get_running_loop())
        self.assertTrue(
            await asyncio.to_thread(lambda: all(box.put("e", number) for number in range(6)))
        )
        await asyncio.sleep(1.3)
        self.assertEqual(self.got(), list(range(6)))


if __name__ == "__main__":
    unittest.main()
