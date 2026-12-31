"""A plugin's event that cannot be sent says so at once, in the plugin's own log."""

import contextlib
import io
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fy_proto
import fy_sdk
import fy_store
import fy_worker


class Rpc:
    def __init__(self):
        self.sent = []

    def emit(self, name, payload):
        self.sent.append(name)
        return True

    async def host(self, op, arg):
        raise AssertionError("no host call expected")


class WithALog(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="fyevents-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.dirs = fy_store.dirs("demo", home=self.tmp / "home", runtime_base=self.tmp / "run")
        self.rpc = Rpc()
        self.api = self.make()

    def make(self, **more):
        with contextlib.redirect_stderr(io.StringIO()):
            return fy_sdk.build("demo", {"id": "demo"}, self.dirs._asdict(), {}, self.rpc, **more)

    def lines(self):
        path = Path(self.dirs.logs) / "plugin.log"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


class SaidAtOnce(WithALog):
    def test_a_wrong_name_is_named_with_the_rule(self):
        self.assertFalse(self.api.events.emit("fan speed", 1))
        (line,) = self.lines()
        self.assertIn(" WARNING ", line)
        self.assertIn('"fan speed"', line)
        self.assertIn("not sent", line)
        self.assertIn("40 characters", line)

    def test_every_reason_has_its_own_words(self):
        self.api.events.emit("a", object())
        self.api.events.emit("a", "x" * fy_sdk.EVENT_MAX)
        self.rpc.emit = lambda name, payload: (
            False
        )  # What the worker answers when its queue is full.
        for _ in range(3):
            self.assertFalse(self.api.events.emit("b"))
        said = self.lines()
        self.assertEqual(len(said), 3)
        self.assertIn("JSON", said[0])
        self.assertIn("768 KB", said[1])
        self.assertIn("too many wait", said[2])

    def test_the_same_mistake_is_said_once(self):
        for _ in range(30):
            self.api.events.emit("fan speed")
        self.assertEqual(len(self.lines()), 1)

    def test_a_loop_of_new_names_cannot_fill_the_log(self):
        with mock.patch.object(self.api.log, "per_second", 1000):
            for number in range(200):
                self.api.events.emit("bad name %d" % number)
        self.assertEqual(len(self.lines()), fy_sdk.EVENT_WORDS_MAX)

    def test_long_and_odd_names_stay_one_short_line(self):
        for name in ("x" * 5000, "two\nlines", None, 5, b"bytes"):
            self.assertFalse(self.api.events.emit(name))
        said = self.lines()
        self.assertEqual(len(said), 5)
        self.assertTrue(all(len(line) < 300 for line in said), said)

    def test_a_log_that_cannot_be_written_changes_nothing(self):
        with mock.patch.object(self.api.log, "warning", side_effect=OSError("disk full")):
            self.assertFalse(self.api.events.emit("fan speed"))
        self.assertTrue(self.api.events.emit("fan_speed"))

    def test_an_event_that_is_sent_says_nothing(self):
        self.assertTrue(self.api.events.emit("FanSpeed", {"rpm": 1}))
        self.assertEqual(self.lines(), [])


class Clock:
    """The time, and what the worker offers for later. Both are moved by hand."""

    def __init__(self):
        self.now, self.waiting = 1000.0, []

    def later(self, seconds, act):
        self.waiting.append((self.now + seconds, act))

    def pass_time(self, seconds):
        self.now += seconds
        due = [act for when, act in self.waiting if when <= self.now]
        self.waiting = [it for it in self.waiting if it[0] > self.now]
        for act in due:
            act()


class TooMany(WithALog):
    def setUp(self):
        super().setUp()
        self.clock = Clock()
        self.rpc.later = self.clock.later
        self.rpc.emit = lambda name, payload: False
        patched = mock.patch.object(fy_sdk, "monotonic", lambda: self.clock.now)
        patched.start()
        self.addCleanup(patched.stop)

    def test_one_line_says_how_many_were_dropped_and_what_is_allowed(self):
        for _ in range(300):
            self.assertFalse(self.api.events.emit("tick"))
        self.assertEqual(self.lines(), [])
        self.clock.pass_time(1)
        (line,) = self.lines()
        self.assertIn('"tick"', line)
        self.assertIn(" 300 events ", line)
        self.assertIn("%d a second" % fy_worker.EMIT_RATE, line)
        self.assertIn("%d MB" % (fy_worker.EMIT_BYTES >> 20), line)

    def test_a_flood_that_goes_on_is_one_line_a_minute_and_none_is_forgotten(self):
        for _ in range(1500):
            self.api.events.emit("tick")
            self.clock.pass_time(0.1)
        self.api._last_words()
        counts = [int(line.split(" events were")[0].split()[-1]) for line in self.lines()]
        self.assertEqual(sum(counts), 1500)
        self.assertEqual(len(counts), 4, "after 1, 61 and 121 seconds, and at the end")

    def test_no_timer_of_ours_waits_once_the_line_is_written(self):
        self.api.events.emit("tick")
        self.clock.pass_time(1)
        self.api.events.emit("tick")
        self.assertEqual(self.clock.waiting, [], "a plugin that is told to stop would wait for it")
        self.clock.pass_time(100)
        self.api.events.emit("tick")
        self.assertIn(" 2 events ", self.lines()[-1])
        self.assertEqual((len(self.lines()), self.clock.waiting), (2, []))

    def test_a_plugin_that_never_pauses_is_told_without_a_timer(self):
        self.rpc.later = lambda seconds, act: None
        for _ in range(30):
            self.api.events.emit("tick")
            self.clock.now += 0.1
        self.assertEqual(len(self.lines()), 1)

    def test_what_was_not_said_yet_is_said_when_the_plugin_ends(self):
        self.api.events.emit("tick")
        self.api._last_words()
        self.assertEqual(len(self.lines()), 1)
        self.api._last_words()
        self.assertEqual(len(self.lines()), 1)

    def test_wrong_names_before_do_not_hide_it(self):
        with mock.patch.object(self.api.log, "per_second", 1000):
            for number in range(50):
                self.api.events.emit("bad name %d" % number)
            self.api.events.emit("tick")
            self.clock.pass_time(1)
        self.assertIn('"tick"', self.lines()[-1])


class OneRule(unittest.TestCase):
    def test_the_sdk_the_wire_and_the_page_have_the_same_rule(self):
        page = re.search(
            r"const NAME = /\^(.+?)\$/;", (ROOT / "fy-api.js").read_text(encoding="utf-8")
        )[1]
        self.assertEqual(fy_sdk.EVENT_NAME.pattern, page)
        self.assertEqual(fy_proto.EVENT_NAME.pattern, page + r"\Z")

    def test_decky_names_keep_their_own_rule_on_both_sides(self):
        """They travel in an envelope. The two halves must agree with each other, not with Framey."""
        runtime = ROOT / "decky_runtime" / "compat"
        page = re.search(
            r"plainEventName = /\^(.+?)\$/;",
            (runtime / "decky-bridge.js").read_text(encoding="utf-8"),
        )[1]
        service = re.search(
            r'_PLAIN_EVENT = re.compile\(r"(.+?)\\Z"\)',
            (runtime / "decky_backend.py").read_text(encoding="utf-8"),
        )[1]
        self.assertEqual(page, service)
        plain = re.compile(page)
        for name in ("status", "fan.speed", "x" * 40):
            self.assertTrue(plain.fullmatch(name))
            self.assertTrue(fy_proto.event_ok(name, None), "what Decky sends plainly must pass")


if __name__ == "__main__":
    unittest.main()
