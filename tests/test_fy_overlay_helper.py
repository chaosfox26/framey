"""SteamVR runs in a helper: when a call hangs or SteamVR ends its programs, Framey lives on."""

import os
import select
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fy_overlay
import fy_overlay_helper as helper


def running(pid):
    try:
        return Path("/proc/%d/stat" % pid).read_text().rpartition(")")[2].split()[0] != "Z"
    except OSError:
        return False


class HelperTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.notes = Path(folder.name) / "notes"
        self.notes.touch()

    def adapter(self, mood="", enabled=True):
        fixture = str(ROOT / "tests/fixtures/overlay_helper.py")
        adapter = helper.Helper(enabled, (sys.executable, "-B", fixture, str(self.notes), mood))
        self.addCleanup(adapter.close)
        return adapter

    def told(self, word):
        lines = (line.split() for line in self.notes.read_text().splitlines())
        return [int(pid) for said, pid in lines if said == word]

    def test_answers_are_the_same_as_without_a_helper(self):
        adapter = self.adapter()
        self.assertEqual(self.told("started"), [], "nothing runs before it is needed")
        self.assertEqual(adapter.probe(), {"available": True, "error": None})
        self.assertEqual(adapter.find_own(), 201)
        self.assertEqual(adapter.position_right(fy_overlay.STEAM_KEY), {"ok": True, "error": None})
        self.assertEqual(adapter.show_own(), {"ok": True, "error": None})
        self.assertIs(adapter.own_visible(), True)
        self.assertIs(adapter.dashboard_visible(), True)
        self.assertEqual(adapter.interactive(True), {"ok": True, "error": None})
        self.assertIsNone(adapter.problem)
        self.assertFalse(adapter.position_above_bar(0.5, 5000)["ok"])
        self.assertEqual(len(self.told("started")), 1)

    def test_it_takes_its_memory_in_small_steps_and_keeps_the_rest_of_the_environment(self):
        for had, wanted in ((None, ""), ("glibc.malloc.top_pad=65536", "glibc.malloc.top_pad=65536:")):
            told = {"FRAMEY_MADE_UP": "yes", **({"GLIBC_TUNABLES": had} if had else {})}
            with mock.patch.dict(os.environ, told):
                adapter = self.adapter()
                adapter.probe()
            pid = self.told("started")[-1]
            lines = Path("/proc/%d/environ" % pid).read_text().split("\0")
            self.assertIn("GLIBC_TUNABLES=" + wanted + "glibc.malloc.hugetlb=0", lines)
            self.assertIn("FRAMEY_MADE_UP=yes", lines)

    def test_a_failure_keeps_its_code(self):
        adapter = self.adapter("barless")
        for place in (adapter.window_above_bar, lambda: adapter.position_above_bar(0.5)):
            self.assertFalse(place()["ok"])
            self.assertEqual(adapter.problem, "steam_window_unavailable")
        self.assertTrue(adapter.last_error)
        self.assertTrue(adapter.show_own()["ok"])
        self.assertIsNone(adapter.problem)
        self.assertIsNone(adapter.last_error)

    def test_a_call_that_hangs_costs_the_helper_only(self):
        adapter = self.adapter("hangs")
        self.assertTrue(adapter.probe()["available"])
        with mock.patch.object(helper, "REPLY", 0.2):
            before = time.monotonic()
            self.assertFalse(adapter.show_own()["ok"])
            self.assertEqual(adapter.problem, "steamvr_silent")
            self.assertFalse(adapter.own_visible())
            self.assertTrue(adapter.last_error)
            self.assertLess(time.monotonic() - before, 3)
        self.assertFalse(running(self.told("started")[0]))
        self.assertEqual(len(self.told("started")), 1, "a failed adapter is not started again")
        fresh = self.adapter()
        self.assertTrue(fresh.probe()["available"], "the next press can use SteamVR again")

    def test_steamvr_ending_its_programs_ends_the_helper_only(self):
        adapter = self.adapter("ends")
        self.assertTrue(adapter.probe()["available"])
        self.assertFalse(adapter.show_own()["ok"])
        self.assertEqual(adapter.problem, "steamvr_unavailable")
        self.assertTrue(self.adapter().probe()["available"])

    def test_at_rest_there_is_no_helper_and_no_connection(self):
        adapter = self.adapter()
        adapter.show_own()
        first = self.told("started")
        self.assertTrue(adapter.rest()["ok"])
        self.assertFalse(running(first[0]))
        self.assertEqual(self.told("disconnected"), first, "it said goodbye to SteamVR")
        self.assertTrue(adapter.hide_own()["ok"], "already hidden, so nothing needs to start")
        self.assertTrue(adapter.interactive(False)["ok"])
        self.assertEqual(self.told("started"), first)
        self.assertTrue(adapter.dashboard_visible(), "the next opening starts it again")
        self.assertEqual(len(self.told("started")), 2)

    def test_closing_is_final_and_leaves_nothing(self):
        adapter = self.adapter()
        adapter.probe()
        adapter.close()
        self.assertFalse(running(self.told("started")[0]))
        self.assertFalse(adapter.probe()["available"])
        self.assertFalse(adapter.show_own()["ok"])
        self.assertEqual(len(self.told("started")), 1)
        self.assertFalse(self.adapter(enabled=False).probe()["available"])
        self.assertEqual(len(self.told("started")), 1)

    def test_watching_says_once_that_something_changed(self):
        adapter = self.adapter()
        adapter.probe()
        with adapter.watch(True, False) as news:
            self.assertFalse(select.select([news], [], [], 0.6)[0], "nothing is new")
            self.notes.with_name("now").write_text("closed")
            self.assertTrue(select.select([news], [], [], 2)[0])
        self.assertIs(adapter.dashboard_visible(), False, "the next answer is no old news")
        self.assertIs(adapter.own_visible(), False)
        self.assertEqual(len(self.told("started")), 1)

    def test_news_that_comes_together_with_the_answer_is_not_lost(self):
        lines = (
            "import sys; sys.stdin.readline();"
            "print('\"looks itself\"\\n[true, null, null]', flush=True); sys.stdin.readline();"
            "print('[true, null, null]\\n\"changed\"', flush=True); sys.stdin.readline();"
            "print('[true, null, null]', flush=True)"
        )
        adapter = helper.Helper(True, (sys.executable, "-c", lines))
        self.addCleanup(adapter.close)
        self.assertIs(adapter.own_visible(), True)
        self.assertIsNone(adapter.watch(False, False), "nothing would wake Framey any more")
        self.assertIs(adapter.dashboard_visible(), True)

    def test_the_helper_ends_when_framey_does(self):
        adapter = self.adapter()
        adapter.probe()
        process = adapter._process
        process.stdin.close()
        self.assertEqual(process.wait(3), 0)

    def test_a_helper_that_cannot_start_is_a_plain_failure(self):
        adapter = helper.Helper(True, ("/made-up/python",))
        self.assertFalse(adapter.probe()["available"])
        self.assertEqual(adapter.problem, "unexpected")

    def test_the_real_command_starts_the_real_loop(self):
        command = helper.COMMAND
        self.assertEqual(command[0], sys.executable)
        self.assertEqual(os.path.basename(command[-1]), "fy_overlay_helper.py")


if __name__ == "__main__":
    unittest.main()
