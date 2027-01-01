"""Long functions of a plugin, from the question of its page to the line that the person sees: fy_work, with real programs."""

import asyncio
import importlib
import json
import shutil
import types
import unittest
from unittest import mock

from supervisor_fixture import LINUX, SupCase  # isort: skip
import fy_access
import fy_backend_run
import fy_calls
import fy_progress
import fy_work
import harness

PARTS = "fy_give_back.py fy_sdk.py fy_store.py fy_worker_run.py".split()


class Case(SupCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        for name in PARTS:
            shutil.copy(harness.REPO / name, self.root / name)
        host = self.host
        host.supervisor, host.FAILS, host.told, host.parts = self.sup, {}, [], []
        host.window = types.SimpleNamespace(core="1")
        host.ok_id = lambda pid: pid in self.sup._ws
        host.plugin_dir = lambda pid: self.root / "plugins" / pid
        host.runtime_allows = lambda meta: True
        host.for_1_0 = lambda meta: False
        host.mark = lambda pid, what, problem, stage: host.FAILS.update(
            {pid: {"what": what, "msg": str(problem)}}
        )
        host.use = lambda name: (
            importlib.import_module(name) if name in ("fy_backends", "fy_supervisor") else None
        )
        host.ui_sender = lambda: host.window
        host.spawn = asyncio.ensure_future

        async def call_core(_, function, what):
            host.told.append((function, what[0]))

        async def send_family(name):
            host.parts.append(name)

        host.call_core, host.send_family = call_core, send_family
        self.change(fy_progress, "SHOW", 0.1)
        self.reg("a", "runs")
        self.works = fy_work.of(host)

    def change(self, module, name, value):
        change = mock.patch.object(module, name, value)
        change.start()
        self.addCleanup(change.stop)

    async def ask(self, do, pid="a", **what):
        out = await fy_work.work(self.host, {"do": do, "pid": pid, **what})
        json.dumps(out)
        return out

    async def begin(self, name, *args, pid="a"):
        return await self.ask("run", pid, name=name, args=list(args))

    async def follow(self, said, ready, page="p"):
        """What a page does: it asks for news until that is so."""
        while not ready(said):
            jobs = {said["job"]: said["turn"]}
            for said in (await self.ask("watch", page=page, jobs=jobs))["jobs"]:
                pass
        return said

    async def over(self, said, page="p"):
        return await self.follow(
            said, lambda it: it["state"] in ("done", "failed", "stopped", "gone"), page
        )

    async def says(self, said, words):
        return await self.follow(said, lambda it: it["text"] == words)

    def lines(self):
        return [what for function, what in self.host.told if "work.now(" in function]


@LINUX
class Page(Case):
    async def test_the_result_and_then_nothing_is_left(self):
        said = await self.over(await self.begin("add", 2, 3))
        self.assertEqual(json.loads(said["result"])["sum"], 5)
        await self.ask("heard", jobs=[said["job"]])
        self.assertEqual(self.works.jobs, {})

    async def test_a_quick_one_is_answered_at_once(self):
        self.change(fy_work, "FIRST", 30)
        said = await self.begin("add", 1)
        self.assertEqual((said["state"], said["job"] in self.works.jobs), ("done", False))
        self.assertEqual((await self.begin("fails"))["error"], "The folder is gone")
        self.assertEqual(self.host.FAILS, {}, "its card does not say that it stopped working")

    async def test_progress_reaches_the_page_and_its_stop_ends_it(self):
        said = await self.says(await self.begin("copies_soon"), "Copying")
        self.assertEqual((said["state"], said["part"]), ("running", 0.5))
        self.assertEqual(await self.ask("end", job=said["job"]), {"ok": True})
        said = await self.over(said)
        self.assertEqual((said["state"], said["code"]), ("stopped", "stopped"))

    async def test_a_page_that_opens_again_finds_what_runs_and_what_ended(self):
        runs = await self.says(await self.begin("copies"), "Copying")
        ended = await self.begin("behind_the_gate", 7)
        await self.begin("open_gate")
        await self.until(lambda: self.works.jobs[ended["job"]].over)
        listed = (await self.ask("jobs"))["jobs"]
        self.assertEqual({it["name"] for it in listed}, {"copies", "behind_the_gate"})
        news = await self.ask("watch", page="q", jobs={it["job"]: -1 for it in listed})
        states = {it["name"]: it["state"] for it in news["jobs"]}
        self.assertEqual(states, {"copies": "running", "behind_the_gate": "done"})
        await self.ask("heard", jobs=[ended["job"], runs["job"]])
        self.assertEqual([it["name"] for it in (await self.ask("jobs"))["jobs"]], ["copies"])
        await self.ask("end", job=runs["job"])
        await self.over(runs)

    async def test_one_question_for_a_page_and_none_of_another_plugin(self):
        one = await self.says(await self.begin("copies"), "Copying")
        first = asyncio.ensure_future(self.ask("watch", page="p", jobs={one["job"]: one["turn"]}))
        await asyncio.sleep(0)
        second = asyncio.ensure_future(self.ask("watch", page="p", jobs={one["job"]: one["turn"]}))
        self.assertEqual(await first, {"jobs": []})
        self.assertEqual(len(self.works.pages), 1)
        self.reg("b", "runs")
        strange = await self.ask("watch", "b", page="p", jobs={one["job"]: -1})
        self.assertEqual(strange["jobs"][0]["state"], "gone")
        await self.ask("end", "b", job=one["job"])
        await self.ask("heard", "b", jobs=[one["job"]])
        self.assertFalse(self.works.jobs[one["job"]].stopping)
        await self.ask("end", job=one["job"])
        await self.over(one, "q")
        self.assertTrue((await second)["jobs"])

    async def test_more_pages_than_allowed_push_out_the_oldest(self):
        one = await self.says(await self.begin("copies"), "Copying")
        pages = [
            asyncio.ensure_future(self.ask("watch", page=str(n), jobs={one["job"]: one["turn"]}))
            for n in range(fy_work.PAGES + 2)
        ]
        await self.until(lambda: sum(it.done() for it in pages) == 2)
        self.assertEqual([it.done() for it in pages[:3]], [True, True, False])
        await self.ask("end", job=one["job"])
        await asyncio.gather(*pages)
        self.assertEqual(self.works.pages, {})

    async def test_ends_that_nobody_hears_do_not_pile_up(self):
        self.change(fy_work, "FIRST", 0)
        self.change(fy_work, "KEPT", 3)
        self.change(fy_work, "FRESH", 0)
        for number in range(6):
            said = await self.begin("add", number)
            await self.until(lambda said=said: self.works.jobs[said["job"]].over)
        left = [json.loads(it.result)["sum"] for it in self.works.jobs.values()]
        self.assertEqual(left, [4, 5, 6])
        self.change(fy_work, "KEPT_BYTES", 10)
        self.works._tidy("a")
        self.assertEqual(self.works.jobs, {})

    async def test_many_that_end_together_wait_for_the_page_and_go_later(self):
        self.change(fy_work, "FIRST", 0)
        self.change(fy_work, "KEPT", 3)
        self.change(fy_work, "FRESH", 60)
        said = [await self.begin("add", number) for number in range(6)]
        await self.until(lambda: all(it.over for it in self.works.jobs.values()))
        found = await self.ask("watch", page="p", jobs={it["job"]: it["turn"] for it in said})
        self.assertEqual([it["state"] for it in found["jobs"]], ["done"] * 6)
        self.assertEqual(self.works.later, {"a"}, "one look for all of them")
        self.change(fy_work, "FRESH", 0)
        self.works._look_again("a")
        self.assertEqual((len(self.works.jobs), self.works.later), (3, set()))

    async def test_too_many_are_refused_and_nonsense_too(self):
        self.change(fy_work, "MOST", 2)
        two = [await self.says(await self.begin("copies"), "Copying") for _ in range(2)]
        for code, do, what in (
            ("busy", "run", {"name": "add", "args": [1]}),
            ("bad_request", "run", {"name": ""}),
            ("bad_request", "run", {}),
            ("bad_request", "watch", {"jobs": [1]}),
            ("bad_request", "other", {}),
            ("bad_request", None, {}),
        ):
            with self.assertRaises(fy_work.WorkError) as problem:
                await self.ask(do, **what)
            self.assertEqual(problem.exception.code, code)
        for one in two:
            await self.ask("end", job=one["job"])
            await self.over(one)

    async def test_a_program_that_crashes_ends_all_of_them_and_its_card_says_so(self):
        both = [await self.says(await self.begin("copies"), "Copying") for _ in range(2)]
        self.worker("a").proc.kill()
        for one in both:
            self.assertEqual((await self.over(one))["code"], "exit")
        self.assertIn("exited", self.host.FAILS["a"]["msg"])

    async def test_a_plugin_that_is_turned_off_leaves_nothing(self):
        one = await self.says(await self.begin("copies"), "Copying")
        await self.sup.stop("a", "disable")
        await self.until(lambda: self.works.jobs[one["job"]].over)
        self.works.forget("a")
        self.assertEqual((self.works.jobs, self.works.news, self.host.FAILS), ({}, {}, {}))

    def test_a_plugin_may_ask_for_its_own_and_only_framey_for_the_persons_stop(self):
        self.assertIn("work", fy_access.SCOPED)
        self.assertNotIn("work_stop", fy_access.SCOPED)
        self.assertEqual(fy_calls.OWNER["work"], fy_calls.OWNER["work_stop"])


@LINUX
class Person(Case):
    async def test_the_window_shows_how_far_it_is_and_then_nothing(self):
        said = await self.says(await self.begin("copies_soon"), "Copying")
        await self.until(lambda: self.lines() and self.lines()[-1][0]["text"] == "Copying")
        line = {"job": said["job"], "plugin": "a", "kind": "work"}
        self.assertEqual(
            self.lines()[-1], [{**line, "state": "running", "part": 0.5, "text": "Copying"}]
        )
        told = len(self.lines())
        await asyncio.sleep(0.4)
        self.assertEqual(len(self.lines()), told, "nothing changes, so nothing is sent")
        await fy_work.stop(self.host, {"job": said["job"]})
        await self.over(said)
        await self.until(lambda: self.lines()[-1] == [])
        self.assertEqual(self.host.parts, ["work"])

    async def test_one_without_any_news_is_shown_too_and_a_quick_one_is_not(self):
        await self.over(await self.begin("add", 1))  # The start of its program is not measured.
        self.change(fy_progress, "SHOW", 1.0)
        self.host.told.clear()
        await self.begin("add", 1)
        said = await self.begin("behind_the_gate", 1)
        await self.until(lambda: any(self.lines()))
        shown = next(it for it in self.lines() if it)
        self.assertEqual([it["job"] for it in shown], [said["job"]])
        self.assertIsNone(shown[0]["part"])
        await self.begin("open_gate")
        await self.over(said)

    async def test_a_window_that_opens_later_hears_of_it(self):
        self.host.window = None
        said = await self.says(await self.begin("copies"), "Copying")
        self.assertEqual(self.lines(), [])
        self.host.window = types.SimpleNamespace(core="2")
        self.host.shown.look()  # As fy_calls.list_plugins does for the list.
        await self.until(self.lines)
        self.assertEqual(self.lines()[-1][0]["job"], said["job"])
        await self.ask("end", job=said["job"])
        await self.over(said)

    async def test_what_does_not_listen_ends_with_its_program_after_the_persons_stop_only(self):
        self.change(fy_work, "GRACE", 0.3)
        said = await self.says(await self.begin("deaf"), "Started")
        await self.ask("end", job=said["job"])
        said = await self.follow(said, lambda it: it["state"] == "stopping")
        await asyncio.sleep(0.6)
        self.assertFalse(
            self.works.jobs[said["job"]].over, "the page itself cannot end the program"
        )
        await fy_work.stop(self.host, {"job": said["job"]})
        said = await self.over(said)
        self.assertEqual((said["state"], self.host.FAILS), ("stopped", {}))
        self.assertEqual(
            json.loads((await self.over(await self.begin("add", 1)))["result"])["sum"], 2
        )

    async def test_stop_while_its_program_still_starts(self):
        self.change(fy_work, "FIRST", 0)
        said = await self.begin("copies")
        self.assertEqual(said["state"], "waiting")
        await fy_work.stop(self.host, {"job": said["job"]})
        self.assertEqual((await self.over(said))["state"], "stopped")
        for odd in (None, {}, {"job": 5}, {"job": "x"}):
            self.assertEqual(await fy_work.stop(self.host, odd), {"ok": True})

    async def test_without_the_part_for_it_the_page_hears_that(self):
        self.sup.runs = None
        said = await self.over(await self.begin("add", 1))
        self.assertIn("fy_backend_run", said["error"])
        self.assertIsNotNone(fy_backend_run)


if __name__ == "__main__":
    unittest.main()
