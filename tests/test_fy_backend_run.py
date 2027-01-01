"""Functions that a plugin's page runs by name, as the supervisor sees them: fy_backend_run, with real programs."""

import asyncio
import shutil
import time
import unittest
from unittest import mock

from supervisor_fixture import LINUX, SupCase  # isort: skip
import fy_backend_run
import harness
from fy_backend_run import FunctionFailed
from fy_supervisor import BackendError

PARTS = "fy_give_back.py fy_sdk.py fy_store.py fy_worker_run.py".split()


class One:
    """What asks for a function, and hears how far it is."""

    def __init__(self):
        self.heard = []

    def hear(self, state, part, text):
        self.heard.append((state, part, text))


@LINUX
class RunTests(SupCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        for name in PARTS:
            shutil.copy(harness.REPO / name, self.root / name)

    def begin(self, pid, name, *args):
        one = One()
        one.task = asyncio.ensure_future(self.sup.runs.run(pid, name, list(args), one))
        return one

    async def said(self, one, words):
        await self.until(lambda: any(it[2] == words for it in one.heard) or one.task.done())
        self.assertFalse(one.task.done(), one.task)

    async def ended(self, one, code):
        with self.assertRaises(BackendError) as problem:
            await one.task
        self.assertEqual(problem.exception.code, code)
        return problem.exception

    async def test_it_starts_the_program_and_gives_the_result(self):
        self.reg("a", "runs")
        self.assertEqual((await self.begin("a", "add", 2, 3).task)["sum"], 5)
        self.assertEqual(self.sup.status()["a"]["calls"], 1)
        self.assertEqual((await self.begin("a", "add", 2).task)["sum"], 3)

    async def test_as_many_as_may_run_can_begin_while_its_program_rests(self):
        self.reg("a", "runs")
        ones = [self.begin("a", "add", number) for number in range(32)]
        said = await asyncio.gather(*(one.task for one in ones))
        self.assertEqual([it["sum"] for it in said], list(range(1, 33)))

    async def test_its_own_mistake_is_told_apart_from_a_program_that_ended(self):
        self.reg("a", "runs")
        failed = await self.ended(self.begin("a", "fails"), "exception")
        self.assertIsInstance(failed, FunctionFailed)
        self.assertIsInstance(
            await self.ended(self.begin("a", "Nothing"), "no_function"), FunctionFailed
        )
        one = self.begin("a", "copies")
        await self.said(one, "Copying")
        self.worker("a").proc.kill()
        self.assertNotIsInstance(await self.ended(one, "exit"), FunctionFailed)

    async def test_progress_and_a_stop(self):
        self.reg("a", "runs")
        one = self.begin("a", "copies_soon")
        await self.said(one, "Copying")
        self.assertIn(("running", 0.5, "Copying"), one.heard)
        self.assertTrue(self.sup.runs.stop(one))
        await self.ended(one, "stopped")
        self.assertFalse(self.sup.runs.stop(one))
        self.assertEqual(self.state("a"), "ready")

    async def test_it_takes_no_place_from_calls_and_has_no_time_limit(self):
        self.reg("a", "runs", concurrency=1, timeout=0.2)
        some = [self.begin("a", "copies") for _ in range(3)]
        for one in some:
            await self.said(one, "Copying")
        await asyncio.sleep(0.4)  # Longer than a call may take.
        self.assertEqual(await self.sup.call("a", "x", None), {"told": False})
        for one in some:
            self.assertFalse(one.task.done())
            self.sup.runs.stop(one)
            await self.ended(one, "stopped")

    async def test_its_plugin_does_not_rest_until_it_is_over(self):
        self.reg("a", "runs", idle=0.2)
        one = self.begin("a", "copies")
        await self.said(one, "Copying")
        self.assertFalse(self.sup._quiet(self.worker("a")))
        await asyncio.sleep(0.5)
        self.assertEqual(self.state("a"), "ready")
        self.assertEqual(self.worker("a").jobs, 1)
        self.sup.runs.stop(one)
        await self.ended(one, "stopped")
        await self.until(lambda: self.state("a") == "stopped")

    async def test_another_plugin_gets_its_room_only_when_it_is_silent_for_long(self):
        self.opened_minutes_apart()
        self.host.prefs["workers_max"] = 1
        self.reg("a", "runs")
        self.reg("b", "runs")
        one = self.begin("a", "deaf")
        await self.said(one, "Started")
        with self.assertRaises(BackendError):
            await self.begin("b", "add", 1).task
        self.assertFalse(one.task.done())
        silent = mock.patch.object(fy_backend_run, "SILENT", 0)
        silent.start()
        self.addCleanup(silent.stop)
        self.assertEqual((await self.begin("b", "add", 1).task)["sum"], 2)
        await self.ended(one, "exit")

    async def test_nobody_packs_a_plugin_at_work(self):
        self.reg("a", "runs")
        one = self.begin("a", "copies")
        await self.said(one, "Copying")
        w = self.worker("a")
        w.split, w.called = True, time.monotonic()
        packs = self.sup.places.packs
        self.assertEqual(packs._could(None), [])
        self.sup.runs.stop(one)
        await self.ended(one, "stopped")
        self.assertEqual([it[1] for it in packs._could(None)], ["a"])

    async def test_one_that_does_not_listen_is_ended_with_its_program(self):
        self.reg("a", "runs")
        one = self.begin("a", "deaf")
        await self.said(one, "Started")
        self.assertTrue(self.sup.runs.stop(one))
        self.sup.runs.end_program(one)
        await self.ended(one, "exit")
        self.assertEqual((await self.begin("a", "add", 1).task)["sum"], 2, "it starts again")
        self.assertEqual(self.sup.status()["a"]["crashes"], 0)

    async def test_one_whose_plugin_is_turned_off_ends(self):
        self.reg("a", "runs")
        one = self.begin("a", "copies")
        await self.said(one, "Copying")
        await self.sup.stop("a", "disable")
        self.assertIn((await self.failure(one)).code, ("stopped", "exit"))
        self.assertEqual((self.data_dir("a") / "unloaded.txt").read_text(), "after")

    async def failure(self, one):
        with self.assertRaises(BackendError) as problem:
            await one.task
        return problem.exception

    async def test_one_that_asks_while_its_program_starts_can_be_given_up(self):
        self.reg("a", "runs")
        one = self.begin("a", "copies")
        await asyncio.sleep(0)
        self.assertFalse(self.sup.runs.stop(one), "it has not begun")
        one.task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await one.task
        self.assertEqual((await self.begin("a", "add", 1).task)["sum"], 2)
        self.assertEqual(self.worker("a").work, {})

    async def test_odd_news_from_a_plugin_changes_nothing(self):
        self.reg("a", "runs")
        one = self.begin("a", "copies")
        await self.said(one, "Copying")
        for said in (None, 5, [None], [[1]], [["x", 1, 2, 3]], [[[], "running", 1, ""]]):
            self.assertTrue(self.sup.talk.take(self.worker("a"), {"ev": "work", "said": said}))
        self.sup.runs.stop(one)
        await self.ended(one, "stopped")

    async def test_without_that_part_calls_go_on(self):
        self.reg("a", "runs")
        self.sup.runs = None
        self.assertEqual(await self.sup.call("a", "x", None), {"told": False})


if __name__ == "__main__":
    unittest.main()
