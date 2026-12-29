"""Long Decky backend calls: tickets nobody else can use, and saying when work is going on."""

import asyncio
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from decky_runtime.compat import decky_calls

PENDING, RESULT = decky_calls.PENDING, decky_calls.RESULT


class LongCalls(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for name, seconds in (("REPLY_WITHIN", 0.01), ("ANSWER_WAITS", 0.03)):
            quick = mock.patch.object(decky_calls, name, seconds)
            quick.start()
            self.addCleanup(quick.stop)
        self.finish = asyncio.Event()
        self.reports = []

    async def work(self, method, args, legacy):
        if method == "slow":
            await self.finish.wait()
        return method

    def calls(self):
        return decky_calls.DeckyCalls(self.work, self.reports.append)

    async def test_a_ticket_from_before_a_restart_never_collects_another_calls_answer(self):
        before, after = self.calls(), self.calls()
        old = [(await before.start("slow", [], False))[PENDING] for _ in range(8)]
        new = [(await after.start("slow", [], False))[PENDING] for _ in range(8)]
        self.finish.set()
        for ticket in old:
            with self.assertRaisesRegex(ValueError, "no longer available"):
                await after.collect(ticket)
        for ticket in new:
            self.assertEqual(await after.collect(ticket), {RESULT: 1, "value": "slow"})

    async def test_a_page_can_carry_every_ticket_exactly(self):
        calls = self.calls()
        for _ in range(20):
            ticket = (await calls.start("slow", [], False))[PENDING]
            self.assertTrue(0 < ticket <= 2**53 - 1)
            self.assertEqual(json.loads(json.dumps(ticket)), ticket)
        self.finish.set()
        await calls.stop()

    async def test_work_is_reported_from_the_first_ticket_until_it_ends(self):
        calls = self.calls()
        self.assertEqual((await calls.start("quick", [], False))["value"], "quick")
        self.assertEqual(self.reports, [], "A quick call needs no report")
        ticket = (await calls.start("slow", [], False))[PENDING]
        await calls.collect(ticket)
        self.assertEqual(self.reports, [1])
        await calls.start("slow", [], False)
        self.assertEqual(self.reports, [1, 2])
        self.finish.set()  # Nobody asks any more: the page is closed.
        await asyncio.sleep(0.1)
        self.assertEqual(self.reports, [1, 2, 1, 0])

    async def test_an_answer_that_waits_for_its_page_counts_as_work(self):
        # Framey could rest the plugin otherwise, and the answer would be lost.
        with mock.patch.object(decky_calls, "ANSWER_WAITS", 30):
            calls = self.calls()
            ticket = (await calls.start("slow", [], False))[PENDING]
            self.finish.set()
            await asyncio.sleep(0.05)
            self.assertEqual(self.reports, [1])
            self.assertEqual((await calls.collect(ticket))["value"], "slow")
            self.assertEqual(self.reports, [1, 0])
            await calls.start("slow", [], False)
            await calls.stop()
        self.assertEqual(self.reports, [1, 0], "Done at once: no ticket, no report")

    async def test_work_is_reported_when_the_page_closes_before_the_first_ticket(self):
        with mock.patch.object(decky_calls, "REPLY_WITHIN", 30):
            calls = self.calls()
            asking = asyncio.create_task(calls.start("slow", [], False))
            await asyncio.sleep(0.01)
            asking.cancel()
            await asyncio.wait((asking,))
        self.assertEqual(self.reports, [1])
        self.finish.set()
        await asyncio.sleep(0.1)
        self.assertEqual(self.reports, [1, 0])

    async def test_stopping_ends_the_report_and_a_missing_or_broken_listener_is_harmless(self):
        calls = self.calls()
        await calls.start("slow", [], False)
        await calls.stop()
        self.assertEqual(self.reports, [1, 0])
        for listener in (None, mock.Mock(side_effect=OSError("synthetic"))):
            calls = decky_calls.DeckyCalls(self.work, listener)
            self.assertIn(PENDING, await calls.start("slow", [], False))
            await calls.stop()


class Work(unittest.TestCase):
    def test_framey_hears_the_sum_of_all_parts(self):
        told = []
        work = decky_calls.Work(told.append)
        calls, streams = work.part("calls"), work.part("streams")
        calls(1)
        streams(2)
        calls(0)
        streams(0)
        self.assertEqual(told, [1, 3, 2, 0])

    def test_a_core_that_cannot_hear_it_changes_nothing(self):
        decky_calls.Work().part("calls")(1)
        decky_calls.Work(mock.Mock(side_effect=OSError("gone"))).part("calls")(1)


class OwnJobs(unittest.IsolatedAsyncioTestCase):
    """Jobs a plugin starts by itself, as Decky's own template does with its timer."""

    async def asyncSetUp(self):
        self.running, self.told = set(), []
        self.jobs = decky_calls.OwnJobs(lambda: self.running, self.told.append)

    def begin(self):
        done = asyncio.Event()
        task = asyncio.create_task(done.wait())
        self.running.add(task)
        task.add_done_callback(self.running.discard)
        return done

    async def settle(self):
        for _ in range(3):
            await asyncio.sleep(0)

    async def test_framey_hears_when_the_number_changes_and_only_then(self):
        self.jobs.look()
        self.assertEqual(self.told, [])
        first, second = self.begin(), self.begin()
        self.jobs.look()
        self.jobs.look()
        self.assertEqual(self.told, [2])
        first.set()
        await self.settle()
        self.assertEqual(self.told, [2, 1])
        second.set()
        await self.settle()
        self.assertEqual(self.told, [2, 1, 0])

    async def test_a_job_started_by_a_job_is_seen_when_the_first_one_ends(self):
        first = self.begin()
        self.jobs.look()
        self.begin()
        first.set()
        await self.settle()
        self.jobs.look()
        self.assertEqual(self.told, [1])

    async def test_a_core_that_cannot_hear_it_changes_nothing(self):
        self.begin()
        decky_calls.OwnJobs(lambda: self.running, None).look()
        broken = mock.Mock(side_effect=OSError("gone"))
        decky_calls.OwnJobs(lambda: self.running, broken).look()
        broken.assert_called_once()


if __name__ == "__main__":
    unittest.main()
