"""Sharing memory between plugin backends: made-up processes first, then real ones."""

import os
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
