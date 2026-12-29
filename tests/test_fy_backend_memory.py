"""Sharing memory between plugin backends: made-up processes first, then real ones."""

import os
import random
import resource
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fy_backend_memory as memory

MB = 1 << 20
FREE = memory.SERVICE_MB - memory.FRAMEY_MB  # What all plugins together may use.


def worker(pid, os_pid=None, ceiling=64):
    return SimpleNamespace(pid=pid, os_pid=os_pid, lim={"memory_mb": ceiling})


class Shares(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root, self.limits, self.now = Path(temporary.name), {}, 1000.0
        self.shares = memory.MemoryShares(
            proc=str(self.root / "proc"),
            cgroups=str(self.root / "cgroup"),
            limit=lambda os_pid, size: self.limits.__setitem__(os_pid, size / MB),
            clock=lambda: self.now,
        )
        self.service("/user.slice/other.service")

    def service(self, path, anon=0, shmem=0):
        (self.root / "proc/self").mkdir(parents=True, exist_ok=True)
        (self.root / "proc/self/cgroup").write_text(f"0::{path}\n")
        folder = self.root / ("cgroup" + path)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "memory.stat").write_text(
            f"anon {int(anon * MB)}\nfile 99999999999\nkernel 5\nshmem {int(shmem * MB)}\nzswap 7\n"
        )

    def uses(self, os_pid, data, anon=None, parent=None):
        folder = self.root / f"proc/{os_pid}"
        folder.mkdir(parents=True, exist_ok=True)
        anon = data if anon is None else anon
        (folder / "status").write_text(
            f"PPid:\t{parent or os.getpid()}\nVmData:\t{int(data * 1024)} kB\nRssAnon:\t{int(anon * 1024)} kB\n"
        )
        return os_pid

    def idle(self, *names, **details):
        """Plugins that have been running for a while, the longest unused one first."""
        found = []
        for number, name in enumerate(names, 1):
            one = worker(name, self.uses(number, 21))
            one.used, one.meta = number, {"name": name.title()}
            for key, value in details.get(name, {}).items():
                setattr(one, key, value)
            found.append(one)
        self.shares.share(found)
        self.now += memory.WORK_FIRST
        return found

    def split_off(self, *held):
        """Backends made for 1.0: each shows 90 MB, most of it shared, and holds this many MB of its own."""
        found = []
        for number, own in enumerate(held, 1):
            one = worker("old%d" % number, self.uses(number, 90, 20))
            (self.root / f"proc/{number}/smaps_rollup").write_text(
                f"Pss_Anon:  {int(own * 1024)} kB\n"
            )
            one.lim.update(old=True, claim_mb=1, start_mb=4)
            found.append(one)
        return found

    def test_split_off_backends_count_with_their_own_part_and_leave_room_for_a_new_plugin(self):
        self.service("/user.slice/framey.service", anon=36 + 5 + 6 * 6)
        self.assertEqual(self.shares._framey(self.split_off(6, 6, 6, 6, 6, 6)), 36 + 5)
        self.assertTrue(self.shares.fits(self.split_off(6, 6, 6, 6, 6, 6), worker("new")))

    def growth(self, workers):
        return [
            self.limits[one.os_pid] - 90 for one in workers
        ]  # Linux applies the limit to all that it shows

    def held(self, number):
        self.uses(number, self.shows[number], 20)
        (self.root / f"proc/{number}/smaps_rollup").write_text(
            f"Pss_Anon:  {int(self.owns[number] * 1024)} kB\n"
        )

    def grow(self, one, by):
        """It takes this much, or all that Linux lets it. Gives how much that was."""
        number = one.os_pid
        shown = self.shows.setdefault(number, 90)
        got = max(0, min(by, self.limits[number] - shown))
        self.shows[number] += got
        self.owns[number] += got
        self.held(number)
        return got

    def old(self, *held):
        self.shows, self.owns = {}, dict(enumerate(held, 1))
        found = self.split_off(*held)
        self.shares.share(found)
        return found

    def test_a_job_of_its_own_has_room_also_after_another_was_called(self):
        """One that runs out of memory outside a call tells nobody."""
        for others, needs in ((1, 16), (2, 12), (5, 8)):
            mine, *rest = old = self.old(*[6] * (others + 1))
            rest[0].inflight = 1
            self.shares.lend(old)
            rest[0].inflight = 0
            self.shares.lend(old)
            self.assertEqual(self.grow(mine, needs), needs, others)

    def test_whatever_they_do_together_they_never_reach_the_end_of_the_service(self):
        """All at once, one after the other, in calls or not, with and without a look in between: it is ended at 150."""
        chance = random.Random(7)
        for _ in range(300):
            old = self.old(*(chance.uniform(2, 20) for _ in range(chance.randint(1, 8))))
            most = max(145, memory.FRAMEY_MB + sum(self.owns.values())) + 0.1
            for _ in range(30):
                one = chance.choice(old)
                what = chance.randrange(5)
                if what == 0:
                    one.inflight = not getattr(one, "inflight", 0)
                    self.shares.lend(old)
                elif what == 1:
                    self.shares.look([one], old)
                elif what == 2:
                    self.shares.look(old, old)
                elif what == 3:
                    self.grow(one, chance.uniform(0, 40))
                else:
                    for each in old:
                        self.grow(each, 64)
                self.assertLessEqual(memory.FRAMEY_MB + sum(self.owns.values()), most)

    def test_starts_crashes_and_new_plugins_beside_them_do_not_get_past_it_either(self):
        """Every one takes all that it may at any moment, also between two limits that are being set."""
        chance = random.Random(11)
        given = self.shares.limit
        for _ in range(1000):
            self.shows, self.owns, self.limits = {}, {}, {}
            running, ready, numbers = [], [], iter(range(1, 99))
            kinds = {"p%d" % n for n in range(8) if chance.random() < 0.7}
            for number in range(8):
                self.shares.forget("p%d" % number)

            def limit(os_pid, size):
                self.assertIsNotNone(os_pid)
                if ready and chance.random() < 0.3:
                    self.grow(chance.choice(ready), 64)
                given(os_pid, size)

            self.shares.limit = limit
            for _ in range(40):
                what = chance.randrange(6)
                waiting = [one for one in running if one.os_pid is None]
                if what == 0 and len(running) < 7 and not waiting:
                    there = {each.pid for each in running}
                    one = worker(min({"p%d" % n for n in range(8)} - there))
                    if one.pid in kinds:
                        one.lim.update(old=True, claim_mb=1, start_mb=4)
                    if self.shares.fits([*running, one], one):
                        one.state = "starting"
                        running.append(one)
                        self.shares.share(running)
                        if not self.shares.fits(running, one):  # another has just taken it
                            running.remove(one)
                            self.shares.share(running)
                elif what == 1 and waiting:
                    one = waiting[0]
                    one.os_pid = number = next(numbers)
                    old = one.lim.get("old")
                    self.shows[number], self.owns[number] = (90, 4) if old else (18, 18)
                    self.limits[number] = self.shows[number]  # it loads its plugin once it has a limit
                    self.held(number)
                    self.shares.share(running)
                    one.state = "ready"
                    ready.append(one)
                elif what == 2 and ready and chance.random() < 0.3:
                    one = ready.pop(chance.randrange(len(ready)))
                    del self.owns[one.os_pid]
                    one.os_pid = None
                    self.shares.look([one], running)  # the call that it answered has ended
                    self.shares.lend(running)
                    running.remove(one)  # it starts again like a new one, if it fits
                    self.shares.share(running)
                elif what == 3 and ready:
                    one = chance.choice(ready)
                    one.inflight = not getattr(one, "inflight", 0)
                    self.shares.lend(running)
                elif what == 4:
                    self.shares.look([one for one in running if one.lim.get("old")], running)
                else:
                    for one in ready:
                        self.grow(one, 64)
                self.assertLessEqual(memory.FRAMEY_MB + sum(self.owns.values()), 145.1)

    def test_what_linux_has_counted_but_nobody_has_used_yet_does_not_get_past_it_either(self):
        """Seen with real processes: the first MB a quiet one takes costs 0.9 more than its limit counts."""
        for many in (2, 4, 6):
            old = self.old(*[6] * many)
            for one in old:
                self.owns[one.os_pid] += 0.9
                self.grow(one, 64)
            self.assertLessEqual(memory.FRAMEY_MB + sum(self.owns.values()), 145.1, many)

    def test_growing_while_memory_is_shared_does_not_get_past_it_either(self):
        old = self.old(6, 6, 6)
        given, late = self.shares.limit, []

        def limit(os_pid, size):
            if not late:  # just before its limit comes down, this one takes all it had
                late.append(self.grow(old[0], 64))
            given(os_pid, size)

        self.shares.limit = limit
        old[1].inflight = 1
        self.shares.lend(old)
        for one in old:
            self.grow(one, 64)
        self.assertGreater(late[0], 20)
        self.assertLessEqual(memory.FRAMEY_MB + sum(self.owns.values()), 145.1)

    def test_a_call_may_borrow_what_the_others_do_not_use(self):
        """As measured with the six known ones, every page opened, and the program one of them starts by itself."""
        self.service("/user.slice/framey.service", anon=117)
        old = self.old(9, 9, 9, 9, 8, 8)
        old[2].inflight = 1
        self.shares.lend(old)
        growth = self.growth(old)
        self.assertGreater(growth.pop(2), 11.9)  # room for a large picture
        self.assertGreaterEqual(min(growth), 1.9)  # the others go on with their own work
        old[2].inflight = 0
        self.shares.lend(old)
        self.assertLess(max(self.growth(old)) - min(self.growth(old)), 0.1)

    def swap(self, free):
        (self.root / "proc/meminfo").write_text(f"MemTotal: 9 kB\nSwapFree: {free * 1024} kB\n")

    def six(self, swap=8000):
        self.service("/user.slice/framey.service", anon=95)
        self.swap(swap)
        old = self.old(6, 6, 6, 6, 6, 6)
        self.shares.share(old)
        return old

    def test_all_of_them_may_go_on_in_swap_as_in_1_0(self):
        """In 1.0 Linux moved what did not fit to swap: 8 covers of 4 MB arrived, slowly. Nobody knows a call's size.
        And while one had a call open that only waited, the own work of the others ran out after 2 MB."""
        old = self.six()
        for calls in (0, 1, 0):
            old[0].inflight = calls
            self.shares.lend(old)
            self.assertGreater(min(self.growth(old)), 200)
            self.assertLessEqual(sum(self.shares.given.values()), memory.ALMOST_MB - 95, "still promised once")

    def test_without_swap_a_call_that_only_waits_leaves_the_others_room_for_their_own_work(self):
        self.service("/user.slice/framey.service", anon=71)
        old = self.old(6, 6, 6, 6, 6, 6)
        old[0].inflight = 1
        self.shares.lend(old)
        self.assertGreater(min(self.growth(old)), 6)  # 2 while the call got all that is free

    def test_sharing_again_during_a_call_does_not_stop_it(self):
        old = self.six()
        old[0].inflight = 1
        self.shares.lend(old)
        self.shares.share(old)
        self.assertGreater(self.growth(old)[0], 200)

    def test_without_much_free_swap_or_outside_the_real_service_a_call_gets_only_what_is_free(self):
        for place, swap in (("/user.slice/framey.service", 300), ("/user.slice/other.service", 8000)):
            with self.subTest(place, swap=swap):
                self.setUp()
                self.service(place, anon=95)
                self.swap(swap)
                old = self.old(6, 6, 6)
                self.shares.share(old)
                old[0].inflight = 1
                self.shares.lend(old)
                self.assertLessEqual(sum(self.growth(old)), memory.ALMOST_MB - memory.FRAMEY_MB)

    def test_one_alone_that_keeps_much_after_its_call_can_go_on_working(self):
        self.service("/user.slice/framey.service", anon=50)
        self.swap(8000)
        old = self.old(6)
        self.shares.share(old)
        old[0].inflight = 1
        self.shares.lend(old)
        self.assertEqual(self.grow(old[0], 120), 120)
        old[0].inflight = 0
        self.shares.lend(old)
        self.assertGreater(self.limits[1], self.shows[1] + 10)

    def test_calls_that_begin_together_leave_some_swap_free(self):
        old = self.six(1100)
        for one in old:
            one.inflight = 1
            self.shares.lend(old)
        self.assertLess(sum(self.growth(old)), 700)  # 1580 when each counted on the same swap

    def test_scarce_swap_is_divided_evenly(self):
        """The first one took 256 MB and the others got none, also when the first only rested."""
        growth = self.growth(self.six(1624))
        self.assertGreater(min(growth), 100)
        self.assertLess(max(growth) - min(growth), 1)

    def test_no_sentence_names_less_memory_than_none(self):
        old = self.six(0)
        self.shares.alone[old[0].pid], self.shares.outside = -38, memory.FRAMEY_MB
        self.assertNotIn("-", self.shares.ran_out(old[0], "MemoryError: ")[0])

    def test_when_swap_runs_low_during_a_call_it_gets_no_more_of_it(self):
        old = self.six()
        old[0].inflight = old[1].inflight = 1
        self.shares.lend(old)
        self.assertGreater(min(self.growth(old)), 200)
        self.swap(200)
        self.shares.look(old, old)
        self.assertLessEqual(sum(self.growth(old)), memory.ALMOST_MB - 95)

    def test_plugins_for_the_new_guide_keep_their_least_during_a_large_call(self):
        """They run out and start again otherwise. Linux moves something else to swap for so little."""
        old = self.six()
        new = [worker(name, self.uses(number, 24)) for number, name in ((8, "n8"), (9, "n9"))]
        self.service("/user.slice/framey.service", anon=149)
        old[0].inflight = 1
        self.shares.share([*old, *new])
        for one in new:
            self.assertGreaterEqual(self.limits[one.os_pid] - 24, 1)

    def test_a_call_that_needed_more_than_there_was_says_how_much_was_free_if_that_was_the_limit(self):
        for swap, words in ((0, r"more than the \d\d MB of memory that were free"), (8000, "than there is for one plugin")):
            old = self.six(swap)
            old[0].inflight = 1
            self.shares.lend(old)
            self.assertRegex(self.shares.call_ran_out(old[0]), words + ".* The plugin goes on.")

    def test_one_that_ran_before_comes_back_with_what_there_is(self):
        """What it asked for once must not keep it away. A plugin that is new waits, as before."""
        old = self.old(12, 12, 12, 12, 12)
        for one in old:
            one.state = "ready"
        self.shares.share(old)
        gone = old.pop()
        gone.os_pid = None
        self.shares.ran_out(gone, "MemoryError")
        for one in old:
            self.grow(one, 5)
        self.assertTrue(self.shares.fits(old, gone))
        other = worker("other")
        other.lim.update(old=True, claim_mb=20, start_mb=12)
        self.assertFalse(self.shares.fits(old, other))

    def test_a_look_shares_again_only_when_much_has_changed(self):
        """A look takes 0.1 ms, sharing 6 ms."""
        self.service("/user.slice/framey.service", anon=60)
        old = self.old(6, 6, 6)
        with mock.patch.object(self.shares, "share", wraps=self.shares.share) as share:
            for shows, times in ((90, 0), (90.5, 0), (95, 1), (95, 1), (93, 1), (80, 2)):
                self.uses(1, shows, 20)
                self.shares.look(old, old)
                self.assertEqual(share.call_count, times, shows)
            self.service("/user.slice/framey.service", anon=63)
            self.shares.look(old, old)
            self.assertEqual(share.call_count, 2)
            self.service("/user.slice/framey.service", anon=75)  # Framey's own window has opened
            self.shares.look(old, old)
            self.assertEqual(share.call_count, 3)

    def test_new_plugins_beside_them_are_part_of_the_same_sum(self):
        old, new = self.split_off(8, 8, 8, 8), worker("new", self.uses(9, 21))
        self.shares.share([*old, new])
        self.assertGreaterEqual(self.limits[9] - 21, memory.GROWTH_MB)
        together = memory.FRAMEY_MB + 4 * 8 + sum(self.growth(old)) + self.limits[9]
        self.assertLessEqual(together, 145.1)

    def test_one_that_ran_out_gets_the_room_it_turned_out_to_need(self):
        old = self.old(6, 6, 6, 6, 6, 6)
        had = self.growth(old)[0]
        self.shares.ran_out(old[0], "MemoryError")
        self.shares.share(old)
        self.assertGreater(self.growth(old)[0], had * 1.5)

    def test_one_split_off_backend_never_gets_more_than_its_ceiling(self):
        (one,) = self.split_off(6)
        one.lim["memory_mb"] = 20
        self.shares.share([one])
        self.assertAlmostEqual(self.limits[1], 90 + 20, delta=0.1)

    def test_the_plugin_unused_for_longest_rests_first(self):
        one, two = self.idle("one", "two")
        self.assertEqual(self.shares.rests_first([two, one]), (one, None))
        self.assertEqual(self.shares.rests_first([]), (None, None))

    def test_plugins_with_jobs_of_their_own_rest_last(self):
        timer, program, thread, quiet = self.idle(
            "timer", "program", "thread", "quiet", timer={"jobs": 1}
        )
        for os_pid, tasks in ((2, {2: "77 "}), (3, {3: "", 31: "", 32: ""}), (4, {4: "", 41: ""})):
            for task, children in tasks.items():
                folder = self.root / f"proc/{os_pid}/task/{task}"
                folder.mkdir(parents=True)
                (folder / "children").write_text(children)
        self.assertEqual(self.shares.rests_first([timer, program, thread, quiet]), (quiet, None))
        self.assertEqual(self.shares.rests_first([program, thread, timer]), (timer, None))

    def test_a_plugin_that_is_always_on_rests_after_one_that_is_not(self):
        on, off = self.idle("on", "off")
        on.lim["keepalive"], off.lim["keepalive"] = True, False
        self.assertEqual(self.shares.rests_first([on, off]), (off, None))

    def test_a_plugin_that_has_just_started_is_left_to_work_and_the_refusal_says_so(self):
        (old,) = self.idle("old")
        old.used = 9
        new = worker("new", self.uses(5, 21))
        new.used, new.meta = 1, {"name": "Night Clock"}
        self.shares.share([old, new])
        self.now += 10
        self.assertEqual(self.shares.rests_first([new, old]), (old, None))
        nobody, why = self.shares.rests_first([new])
        self.assertIsNone(nobody)
        self.assertIn("Night Clock", why)
        self.assertIn("20 seconds", why)
        self.assertNotIn("Old", why)
        self.now += 20
        self.assertEqual(self.shares.rests_first([new]), (new, None))

    def just_started(self, *names, **details):
        found = self.idle(*names, **details)
        self.now -= memory.WORK_FIRST - 10
        return found

    def test_after_the_wait_one_that_has_just_started_may_be_cut_short(self):
        one, two = self.just_started("one", "two")
        self.assertIsNone(self.shares.rests_first([two, one])[0])
        self.assertEqual(self.shares.rests_first([two, one], waited=True), (one, None))
        self.now += 20
        self.assertEqual(self.shares.rests_first([two, one], waited=True), (one, None))

    def test_one_with_a_job_of_its_own_is_never_cut_short(self):
        timer, quiet = self.just_started("timer", "quiet", timer={"jobs": 1})
        self.assertEqual(self.shares.rests_first([timer, quiet], waited=True), (quiet, None))
        nobody, why = self.shares.rests_first([timer], waited=True)
        self.assertIsNone(nobody)
        self.assertIn("Timer", why)

    def test_one_that_was_cut_short_gets_a_full_turn_next(self):
        cut, other = self.just_started("cut", "other", cut={"cut_short": True})
        self.assertEqual(self.shares.rests_first([cut, other], waited=True), (other, None))
        self.assertIsNone(self.shares.rests_first([cut], waited=True)[0])
        self.now += 20
        self.assertEqual(self.shares.rests_first([cut], waited=True), (cut, None))

    def test_the_refusal_names_who_is_at_work_and_what_to_do(self):
        busy = self.just_started("music", "clock", music={"jobs": 1}, clock={"jobs": 2})
        _, why = self.shares.rests_first(busy, waited=True)
        self.assertEqual(
            why,
            "There is no room to start this plugin yet. Still at work: Music, Clock. "
            "Turn one of them off, or try again in 20 seconds.",
        )
        self.assertEqual(self.shares.rests_first([], waited=True), (None, None))

    def test_two_plugins_asked_for_in_turn_never_keep_pushing_each_other_out(self):
        """Both pages ask every second, only one fits, and a start waits five seconds first."""
        a, b = (worker(name, ceiling=64) for name in "ab")
        starts, turns = {"a": 0, "b": 0}, []
        for w in (a, b):
            w.used, w.meta, w.cut_short = 0, {"name": w.pid}, False

        def start(w):
            starts[w.pid] += 1
            w.os_pid = self.uses(100 + sum(starts.values()), 60)
            self.shares.share([w])
            return self.now

        running, other = a, b
        since = start(running)
        waiting = self.now
        while self.now < 1000 + 600:
            self.now += 1
            waited = self.now - waiting >= 5
            victim, _ = self.shares.rests_first([running], waited=waited)
            if victim:
                turns.append((running.pid, self.now - since))
                running.cut_short, running.os_pid = waited and self.now - since < 30, None
                running, other = other, running
                since = start(running)
            if victim or waited:
                waiting = self.now
        for pid in "ab":
            mine = [length for name, length in turns if name == pid]
            self.assertTrue(all(max(two) >= 30 for two in zip(mine, mine[1:])), mine)
        self.assertLess(sum(starts.values()), 40)  # In ten minutes. It was one for every call.

    def test_a_restart_counts_as_a_new_start(self):
        (one,) = self.idle("one")
        one.os_pid = self.uses(8, 21)
        self.shares.share([one])
        self.assertIsNone(self.shares.rests_first([one])[0])

    def test_one_plugin_alone_gets_nearly_everything(self):
        one = worker("one", self.uses(11, 21))
        self.assertIs(self.shares.fits([], worker("one")), True)
        self.shares.share([one])
        self.assertEqual(self.limits, {11: FREE})

    def test_everything_together_never_passes_the_service_budget(self):
        three = [worker(str(n), self.uses(n, 17 + n)) for n in (1, 2, 3)]
        self.shares.share(three)
        self.assertLessEqual(sum(self.limits.values()) + memory.FRAMEY_MB, memory.SERVICE_MB)
        self.assertEqual(len({round(self.limits[n] - 17 - n, 3) for n in (1, 2, 3)}), 1)

    def test_a_plugin_never_gets_more_than_it_asked_for_and_others_use_the_rest(self):
        self.shares.share([worker("small", self.uses(1, 20), 16), worker("big", self.uses(2, 20))])
        self.assertEqual(self.limits, {1: 36, 2: FREE - 36})

    def test_a_newcomer_fits_only_while_everyone_keeps_room_to_work(self):
        light = [worker(str(n), self.uses(n, 17)) for n in (1, 2)]
        self.assertIs(self.shares.fits(light, worker("new")), True)
        heavy = [worker("heavy", self.uses(3, 60))]
        self.assertIs(self.shares.fits(heavy, worker("new")), False)

    def test_a_starting_backend_is_given_room_to_load_first(self):
        new = worker("new", self.uses(3, 4))
        new.state = "starting"
        self.shares.share([worker("a", self.uses(1, 17)), worker("b", self.uses(2, 17)), new])
        self.assertGreaterEqual(self.limits[3], memory.START_MB + memory.GROWTH_MB)
        self.assertLessEqual(sum(self.limits.values()), FREE)

    def test_framey_and_the_programs_plugins_start_are_counted(self):
        one = worker("one", self.uses(1, 21, 20))
        self.service("/user.slice/app.slice/framey.service", anon=30 + 20)
        self.shares.share([one])
        self.assertEqual(self.limits[1], FREE)
        self.service("/user.slice/app.slice/framey.service", anon=60 + 20)
        self.shares.share([one])
        self.assertEqual(self.limits[1], memory.SERVICE_MB - 60)

    def test_shared_memory_and_files_in_a_memory_folder_are_counted(self):
        one = worker("one", self.uses(1, 21, 20))
        self.service("/user.slice/app.slice/framey.service", anon=30 + 20, shmem=60)
        self.shares.share([one])
        self.assertEqual(self.limits[1], memory.SERVICE_MB - 30 - 60)
        self.assertIs(self.shares.fits([one], worker("new")), False)

    def test_unknown_use_is_said_and_limits_nothing(self):
        unread = worker("unread", 99)
        (self.root / "proc/99").mkdir()
        (self.root / "proc/99/status").write_text("nothing Framey knows\n")
        self.assertIsNone(self.shares.fits([unread], worker("new")))
        self.shares.share([unread])
        self.assertEqual(self.limits, {})

    def test_without_a_process_list_use_is_unknown(self):
        self.shares.proc = str(self.root / "missing")
        self.assertIsNone(self.shares.fits([worker("one", 1)], worker("new")))

    def test_a_process_linux_has_already_cleared_away_holds_nothing(self):
        # The supervisor still has its number while it ends what the plugin left behind.
        gone = worker("gone", 99)
        gone.state = "ready"
        self.assertIs(self.shares.fits([gone], worker("new")), True)
        self.shares.share([gone, worker("one", self.uses(1, 21))])
        self.assertGreaterEqual(self.limits[1], 21 + memory.GROWTH_MB)
        self.assertEqual(self.shares.start, {}, "Its start says nothing about the next one")

    def test_a_backend_that_has_just_ended_holds_nothing(self):
        ended = worker("ended", 7)
        (self.root / "proc/7").mkdir()
        (self.root / "proc/7/status").write_text(f"State:\tZ (zombie)\nPPid:\t{os.getpid()}\n")
        self.shares.share([ended, worker("one", self.uses(1, 21))])
        self.assertEqual(self.limits[1], FREE - memory.GROWTH_MB - (FREE - 21 - 12) / 2)
        self.assertIs(self.shares.fits([ended], worker("new")), True)

    def test_a_process_that_is_not_our_own_is_never_limited(self):
        other = worker("other", self.uses(5, 21, parent=1))
        self.shares.share([other])
        self.assertIsNone(self.shares.fits([other], worker("new")))
        self.assertEqual(self.limits, {})

    def test_a_plugin_that_ran_out_is_promised_more_the_next_time(self):
        one, two = worker("one", self.uses(1, 21)), worker("two", self.uses(2, 21))
        self.shares.share([one, two])
        self.assertEqual(self.limits, {1: FREE / 2, 2: FREE / 2})
        for trace in ("MemoryError", "RuntimeError: can't start new thread"):
            words, again = self.shares.ran_out(one, trace)
            self.assertIn("memory", words)
            self.assertTrue(again)
        self.assertIs(self.shares.fits([two], worker("one")), False)
        self.assertIs(self.shares.fits([], worker("one")), True)

    def test_one_that_ran_out_and_is_being_replaced_takes_nothing_from_the_others(self):
        for leaving in ({"renew": True}, {"state": "stopping"}):
            with self.subTest(leaving):
                full, two, three = self.idle("full", "two", "three")
                self.uses(1, self.limits[1])  # It has filled its share and asks for more.
                had = self.limits[1]
                self.assertTrue(self.shares.ran_out(full, "MemoryError")[1])
                vars(full).update(leaving)
                self.shares.share([full, two, three])
                self.assertEqual(self.limits[1], had)
                for os_pid in (2, 3):
                    self.assertGreaterEqual(self.limits[os_pid] - 21, memory.GROWTH_MB)
                self.assertLessEqual(sum(self.limits.values()), FREE + 0.01)
                self.shares.forget("full")

    def test_one_started_beside_a_plugin_that_is_ending_gets_room_to_load(self):
        for leaving in ({"state": "stopping"}, {"renew": True}):
            with self.subTest(leaving):
                (ending,) = self.idle("ending")  # Alone, so it may hold nearly everything.
                vars(ending).update(leaving)
                new = worker("new", self.uses(2, 2))
                new.state = "starting"
                self.assertIs(self.shares.fits([ending], new), True)
                self.shares.share([ending, new])
                self.assertGreaterEqual(self.limits[2], memory.START_MB + 5 * memory.GROWTH_MB)
                self.assertGreaterEqual(self.limits[1], 21 + memory.GROWTH_MB)
                self.assertLessEqual(self.limits[1] + self.limits[2], FREE + 0.01)
                self.shares.forget("ending")

    def test_a_shortage_is_never_taken_from_one_that_is_starting(self):
        one, two = self.idle("one", "two")
        new = worker("new", self.uses(3, 2))
        new.state = "starting"
        self.uses(1, 30)  # Both have grown since `new` was let in.
        self.uses(2, 30)
        self.shares.share([one, two, new])
        self.assertGreaterEqual(self.limits[3], memory.START_MB + memory.GROWTH_MB)

    def test_a_new_plugin_is_held_to_a_small_share_while_another_cannot_be_read(self):
        unread, new = worker("unread", 98), worker("new", self.uses(3, 2))
        (self.root / "proc/98").mkdir()
        (self.root / "proc/98/status").write_text("nothing Framey knows\n")
        self.shares.share([unread, new])
        self.assertEqual(self.limits, {3: memory.START_MB + memory.GROWTH_MB})

    def full(self, shmem):
        """The real service, where Framey holds 30 MB and files in memory `shmem` MB."""
        (self.root / "proc/self/status").write_text(f"RssAnon:\t{30 * 1024} kB\n")
        self.service("/user.slice/framey.service", anon=30, shmem=shmem)

    def test_files_in_memory_refuse_a_plugin_with_the_reason_and_rest_nobody_in_vain(self):
        self.full(70)
        new = worker("new")
        self.assertIs(self.shares.fits([], new), False)
        victim, why = self.shares.rests_first([])
        self.assertIsNone(victim)
        self.assertRegex(why, "such as files in /tmp, use 100 of 120 MB")
        (one,) = self.idle("one")
        self.assertIs(self.shares.fits([one], new), False)
        self.assertEqual(self.shares.rests_first([one]), (None, why), "Resting it would not help")
        self.full(5)
        self.assertIs(self.shares.fits([], new), True)
        self.assertEqual(self.shares.rests_first([one]), (one, None))

    def test_a_plugin_short_of_memory_because_of_files_is_not_blamed_and_may_try_again(self):
        one = worker("one", self.uses(1, 21, anon=0))
        one.state = "starting"  # It runs out while loading, so it would do so again.
        for files in (40, 80, 90):
            with self.subTest(files):
                self.full(files)
                self.shares.share([one])
                words, again = self.shares.ran_out(one, "MemoryError")
                self.assertTrue(again)
                self.assertRegex(words, f"use {30 + files} of 120 MB")
                self.assertIs(self.shares.fits([], one), False, "It would only run out again")
        self.full(5)
        self.assertIs(self.shares.fits([], one), True)

    def test_asking_for_too_much_once_never_locks_a_running_plugin_out(self):
        for framey in (36.4, 39, 45):  # 36.4 MB is what the real service was measured at.
            with self.subTest(framey):
                self.full(framey - 30)
                one = worker("one", self.uses(1, 21, anon=0))
                one.state = "ready"
                self.shares.share([one])
                self.assertFalse(self.shares.ran_out(one, "MemoryError")[1])
                self.assertIs(self.shares.fits([], one), True)

    def test_a_need_from_while_it_ran_never_refuses_a_start(self):
        one = worker("one", self.uses(1, 21, anon=0))
        one.state = "ready"
        self.shares.needs["one"] = 63  # It asked for more a few times while others ran.
        self.full(50)
        self.assertIs(self.shares.fits([], one), True)

    def test_one_that_loads_after_all_is_no_longer_held_back(self):
        one = worker("one", self.uses(1, 21, anon=0))
        one.state = "starting"
        self.full(50)
        self.shares.share([one])
        self.shares.ran_out(one, "MemoryError")
        self.assertIs(self.shares.fits([], one), False)
        self.full(5)
        self.assertIs(self.shares.fits([], one), True)
        one.state = "ready"
        self.shares.share([one])
        self.full(50)
        self.assertIs(self.shares.fits([], one), True)

    def test_files_are_not_blamed_when_framey_uses_what_it_always_does(self):
        self.full(6.4)
        one = worker("one", self.uses(1, 21, anon=0))
        one.state = "starting"
        self.shares.share([one])
        words, again = self.shares.ran_out(one, "MemoryError")
        self.assertFalse(again)
        self.assertRegex(words, "needs more memory than the 6[0-9] MB")

    def test_shared_memory_of_a_plugin_that_runs_goes_when_it_rests(self):
        (one,) = self.idle("one")
        self.full(70)
        status = self.root / "proc/1/status"
        status.write_text(status.read_text() + f"RssShmem:\t{70 * 1024} kB\n")
        self.assertIs(self.shares.fits([one], worker("new")), False)
        self.assertEqual(self.shares.rests_first([one]), (one, None))

    def test_a_plugin_that_can_never_fit_is_told_so(self):
        one = worker("one", self.uses(1, 21), ceiling=16)
        self.shares.share([one])
        words, again = self.shares.ran_out(one, "MemoryError")
        self.assertFalse(again)
        self.assertIn("16 MB", words)

    def test_trying_again_ends_once_a_plugin_has_had_everything(self):
        one, tries = worker("one", self.uses(1, 21.5)), 0
        others = [worker("two", self.uses(2, 21)), worker("three", self.uses(3, 21))]
        again = True
        while again:
            tries += 1
            if tries > 1:
                others = [w for w in others if self.shares.fits([one, w], one)]
            self.shares.share([one, *others])
            _, again = self.shares.ran_out(one, "MemoryError")
            self.assertLess(tries, 6)
        self.assertEqual(others, [])

    def test_three_small_decky_plugins_fit_together(self):
        two = [worker(str(n), self.uses(n, 21.5)) for n in (1, 2)]
        self.assertIs(self.shares.fits(two, worker("new")), True)
        third = worker("new", self.uses(3, 21.5))
        self.shares.share([*two, third])
        self.assertGreaterEqual(min(self.limits.values()) - 21.5, memory.GROWTH_MB)

    def test_other_failures_are_left_alone(self):
        self.assertIsNone(self.shares.ran_out(worker("one"), "ValueError: no memory of that"))

    def test_a_forgotten_plugin_starts_afresh(self):
        one = worker("one", self.uses(1, 21))
        self.shares.share([one, worker("two", self.uses(2, 21))])
        self.shares.ran_out(one, "MemoryError")
        self.shares.forget("one")
        self.assertIs(self.shares.fits([worker("two", 2)], worker("one")), True)


@unittest.skipUnless(sys.platform.startswith("linux"), "needs Linux process limits")
class RealProcess(unittest.TestCase):
    def test_a_running_process_is_held_to_its_share_and_can_be_given_more(self):
        code = "\n".join(
            (
                "import sys",
                "for line in sys.stdin:",
                "    try:",
                "        x = bytearray(int(line) << 20); print('ok', flush=True)",
                "    except MemoryError:",
                "        print('full', flush=True)",
                "    x = None",
            )
        )
        with subprocess.Popen(
            [sys.executable, "-I", "-c", code],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        ) as child:

            def ask(megabytes):
                child.stdin.write(f"{megabytes}\n")
                child.stdin.flush()
                return child.stdout.readline().strip()

            self.assertEqual(ask(1), "ok")
            one = worker("one", child.pid, ceiling=16)
            shares = memory.MemoryShares()
            with mock.patch.object(shares, "_framey", return_value=memory.FRAMEY_MB):
                shares.share([one])
                self.assertEqual(ask(30), "full")
                self.assertEqual(ask(8), "ok")
                one.lim["memory_mb"] = 64
                shares.share([one])
                self.assertEqual(ask(30), "ok")
            hard = resource.prlimit(child.pid, resource.RLIMIT_DATA)[1]
            self.assertEqual(hard, resource.RLIM_INFINITY)
            child.stdin.close()


if __name__ == "__main__":
    unittest.main()
