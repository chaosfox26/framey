"""The plugin log: format, size, rate and rotation."""

import re
import shutil
import threading
import unittest

from store_fixture import Base
import fy_store


class LogTest(Base):
    def setUp(self):
        super().setUp()
        self.clock = [100.0]

    def make(self, **kw):
        log = fy_store.Log("demo", self.dirs.logs, **kw)
        log._clock = lambda: self.clock[0]
        return log

    def files(self):
        if not self.dirs.logs.exists():
            return []
        return self.names(self.dirs.logs)

    def lines(self, name="plugin.log"):
        return (self.dirs.logs / name).read_text(encoding="utf-8").splitlines()

    def test_line_format_and_levels(self):
        log = self.make()
        log.debug("d")
        log.info("hello %s %d", "w", 3)
        log.warning("w")
        log.error("e")
        got = self.lines()
        self.assertEqual(len(got), 4)
        pat = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ (DEBUG|INFO|WARNING|ERROR) ")
        for line in got:
            self.assertRegex(line, pat)
        self.assertTrue(got[1].endswith(" INFO hello w 3"))
        self.assertIn(" DEBUG d", got[0])
        self.assertIn(" ERROR e", got[3])

    def test_stream_gets_only_warning_and_error(self):
        import io

        stream = io.StringIO()
        log = self.make(stream=stream)
        log.debug("a")
        log.info("b")
        log.warning("c %s", 1)
        log.error("d")
        self.assertEqual(stream.getvalue(), "[demo] c 1\n[demo] d\n")

    def test_a_flood_of_other_lines_does_not_push_out_an_error(self):
        log = self.make(per_second=3)
        for number in range(9):
            log.warning("line %d", number)
            log.error("error %d", number)
        got = [line.split("Z ")[1] for line in self.lines()]
        self.assertEqual(sum(line.startswith("WARNING") for line in got), 3)
        self.assertEqual(got[-1], "ERROR error 2", "errors have the same limit of their own")
        self.assertEqual((len(got), log.dropped), (6, 12))
        self.clock[0] += 1
        log.info("a new second")
        self.assertEqual(len(self.lines()), 7)

    def test_bad_format_and_odd_values_never_raise(self):
        log = self.make()
        log.info("%d", "notanumber")
        log.info("100% done")
        log.info("%s %s", 1)
        log.info(None)
        log.info(b"bytes")
        log.info("x", object())
        self.assertEqual(len(self.lines()), 6)

    def test_newlines_cannot_forge_lines(self):
        log = self.make()
        log.info("a\nERROR forged\r\nmore")
        self.assertEqual(len(self.lines()), 1)
        self.assertIn("a\\nERROR forged\\r\\nmore", self.lines()[0])

    def test_line_cap(self):
        log = self.make()
        log.info("x" * 5000)
        log.info("é" * 5000)
        for line in self.lines():
            self.assertLessEqual(len(line), 2048)
        self.assertEqual(len(self.lines()), 2)

    def test_rotation_caps(self):
        log = self.make(max_bytes=1000, keep=3, per_second=10**9)
        for i in range(200):
            log.info("line %03d %s", i, "p" * 40)
        self.assertEqual(self.files(), ["plugin.log", "plugin.log.1", "plugin.log.2"])
        for name in self.files():
            self.assertLessEqual((self.dirs.logs / name).stat().st_size, 1000)
        self.assertIn("line 199", self.lines()[-1])
        first_old = int(self.lines("plugin.log.1")[0].split("line ")[1][:3])
        first_new = int(self.lines()[0].split("line ")[1][:3])
        self.assertLess(first_old, first_new)
        total = sum((self.dirs.logs / n).stat().st_size for n in self.files())
        self.assertLessEqual(total, 3000)

    def test_rotation_keep_one_and_two(self):
        for keep, expect in ((1, ["plugin.log"]), (2, ["plugin.log", "plugin.log.1"])):
            shutil.rmtree(self.dirs.logs, ignore_errors=True)
            log = self.make(max_bytes=300, keep=keep, per_second=10**9)
            for i in range(60):
                log.info("line %d %s", i, "p" * 40)
            self.assertEqual(self.files(), expect)

    def test_single_huge_line_still_bounded(self):
        log = self.make(max_bytes=100, per_second=10**9)
        log.info("x" * 500)
        self.assertLessEqual((self.dirs.logs / "plugin.log").stat().st_size, 100)

    def test_rate_limit(self):
        log = self.make()
        for i in range(50):
            log.info("n%d", i)
        self.assertEqual(len(self.lines()), 20)
        self.assertEqual(log.dropped, 30)
        self.clock[0] += 0.5
        log.info("still same window")
        self.assertEqual(len(self.lines()), 20)
        self.clock[0] += 1.0
        log.info("new window")
        self.assertEqual(len(self.lines()), 21)
        self.assertTrue(self.lines()[-1].endswith("new window"))

    def test_rate_limit_also_gates_stream(self):
        import io

        stream = io.StringIO()
        log = self.make(stream=stream, per_second=3)
        for i in range(10):
            log.error("e%d", i)
        self.assertEqual(stream.getvalue().count("\n"), 3)

    def test_clock_going_backwards_resets_window(self):
        log = self.make(per_second=2)
        log.info("a")
        log.info("b")
        log.info("c")
        self.clock[0] -= 50
        log.info("d")
        self.assertEqual(len(self.lines()), 3)

    def test_concurrent_writers_produce_whole_lines(self):
        log = fy_store.Log("demo", self.dirs.logs, per_second=10**9)

        def work(tag):
            for i in range(60):
                log.info("%s %d %s", tag, i, "z" * 30)

        threads = [threading.Thread(target=work, args=(t,)) for t in "abcd"]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        got = self.lines()
        self.assertEqual(len(got), 240)
        for line in got:
            self.assertRegex(line, r"INFO [abcd] \d+ z{30}$")

    def test_concurrent_writers_with_rotation_stay_bounded(self):
        log = fy_store.Log("demo", self.dirs.logs, max_bytes=2000, keep=3, per_second=10**9)

        def work():
            for i in range(100):
                log.info("%d %s", i, "z" * 40)

        threads = [threading.Thread(target=work) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        self.assertLessEqual(len(self.files()), 3)
        for n in self.files():
            self.assertLessEqual((self.dirs.logs / n).stat().st_size, 2000)

    def test_close_stops_writing(self):
        log = self.make()
        log.info("a")
        log.close()
        log.info("b")
        log.close()
        self.assertEqual(len(self.lines()), 1)

    def test_unwritable_location_never_raises(self):
        blocker = self.tmp / "blocker"
        blocker.write_text("x")
        log = fy_store.Log("demo", blocker / "sub")
        log.error("still fine")
        self.assertTrue(blocker.is_file())


if __name__ == "__main__":
    unittest.main()
