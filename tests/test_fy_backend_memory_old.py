"""Sharing memory between plugins made for Framey 1.0, which are split off from one program: made-up processes."""

import random
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1])]
import fy_backend_memory as memory
from backend_memory_fixture import SharesCase, worker


class OldShares(SharesCase):
    def test_split_off_backends_count_with_their_own_part_and_leave_room_for_a_new_plugin(self):
        self.service("/user.slice/framey.service", anon=36 + 5 + 6 * 6)
        self.assertEqual(self.shares._framey(self.split_off(6, 6, 6, 6, 6, 6)), 36 + 5)
        self.assertTrue(self.shares.fits(self.split_off(6, 6, 6, 6, 6, 6), worker("new")))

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

    def test_what_grew_while_it_was_counted_is_not_lost_for_good(self):
        """It counts twice then, which is safe. Each grew too little to be noticed later, but together it was much."""
        old = self.old(6, 6, 6)
        count, there = self.shares._parts, 145 - 3 * memory.UNUSED_MB

        def late(number):
            if self.owns[number] == 6:
                self.grow(old[number - 1], 0.9)
            return count(number)

        def all_there_is():
            free = sum(self.limits[number] - self.shows[number] for number in self.owns)
            return memory.FRAMEY_MB + sum(self.owns.values()) + free

        with mock.patch.object(self.shares, "_parts", late):
            self.shares.share(old)
        self.assertLess(all_there_is(), there - 2)
        self.shares.look(old, old)
        self.assertAlmostEqual(all_there_is(), there, delta=0.1)
        with mock.patch.object(self.shares, "share") as share:
            self.shares.look(old, old)
        share.assert_not_called()

    def test_what_is_given_back_while_it_is_counted_is_promised_only_once(self):
        old = self.old(16, 6, 6)
        self.shows.update({1: 100, 2: 90, 3: 90})
        self.held(1)
        count = self.shares._parts

        def less(number):
            if number == 1 and self.shows[1] == 100:
                self.shows[1], self.owns[1] = 96.1, 12.1
                self.held(1)
            return count(number)

        with mock.patch.object(self.shares, "_parts", less):
            self.shares.share(old)
        for _ in range(3):
            for one in old:
                self.grow(one, 64)
            self.assertLessEqual(memory.FRAMEY_MB + sum(self.owns.values()), 145 - 3 * memory.UNUSED_MB + 0.1)
            self.shares.look(old, old)

    def test_a_large_fetch_that_is_never_used_takes_little_from_the_others_and_not_for_long(self):
        old = self.old(6, 6, 6)

        def shown(more):
            for number in (1, 2, 3):
                size = 90 + (more if number == 1 else 0)
                self.uses(number, size, 20)
                (self.root / f"proc/{number}/smaps_rollup").write_text("Pss_Anon: 6144 kB\nAnonymous: 87040 kB\n")
            return {1: 90 + more, 2: 90, 3: 90}

        def promised():
            return {number: self.limits[number] - size for number, size in shows.items()}

        shows = shown(0)
        self.shares.share(old)
        before = promised()
        shows = shown(40)
        self.shares.look(old, old)
        self.assertAlmostEqual(sum(promised().values()), sum(before.values()) - memory.FETCHED_MB, delta=0.1)
        self.assertGreater(promised()[1], before[1] - memory.FETCHED_MB, "who fetched it is refused nothing")
        self.now += memory.USED_BY + 1
        self.shares.look(old, old)
        self.assertAlmostEqual(sum(promised().values()), sum(before.values()), delta=0.1)
        with mock.patch.object(self.shares, "share") as share:
            self.shares.look(old, old)
        share.assert_not_called()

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

    def test_all_of_them_may_go_on_in_swap_as_in_1_0(self):
        """In 1.0 Linux moved what did not fit to swap: 8 covers of 4 MB arrived, slowly. Nobody knows a call's size.
        And while one had a call open that only waited, the own work of the others ran out after 2 MB."""
        old = self.six()
        for calls in (0, 1, 0):
            old[0].inflight = calls
            self.shares.lend(old)
            self.assertGreater(min(self.growth(old)), 200)
            self.assertLessEqual(sum(self.shares.given.values()), memory.ALMOST_MB - 95, "still promised once")


if __name__ == "__main__":
    unittest.main()
