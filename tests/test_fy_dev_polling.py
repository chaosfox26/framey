"""Hot reload without inotify, and picking up again after a restart."""

import os
import types
import unittest
from unittest import mock

from dev_fixture import BASE, Base
import fy_dev


class MtimeTests(Base):
    def touch(self, rel, text=None, bump=10**9):
        p = os.path.join(self.host.roots["p"], *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if text is not None:
            with open(p, "w") as f:
                f.write(text)
        st = os.stat(p)
        os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + bump))

    def make(self, **kw):
        hot = self.hot(inotify=False, **kw)
        hot.enable("p")
        return hot

    def test_two_timers_while_enabled_and_none_after(self):
        hot = self.make()
        self.assertEqual(len(self.loop.live()), 2)
        for _ in range(100):
            self.loop.advance(2.0)
            self.assertLessEqual(len(self.loop.live()), 2)
        hot.disable("p")
        self.assertEqual(self.loop.live(), [])

    def test_no_change_no_reload(self):
        self.make()
        self.settle(60)
        self.assertEqual(self.host.reloaded, [])

    def test_modified_file_is_detected_once(self):
        self.make()
        self.touch("main.js")
        self.loop.advance(2.0)
        self.loop.advance(0.4)
        self.loop.drain()
        self.assertEqual(self.host.reloaded, ["p"])
        self.settle(30)
        self.assertEqual(self.host.reloaded, ["p"])

    def test_size_change_alone_is_detected(self):
        self.make()
        with open(os.path.join(self.host.roots["p"], "main.js"), "a") as f:
            f.write("more")
        st = os.stat(os.path.join(self.host.roots["p"], "main.js"))
        self.loop.advance(2.5)
        self.loop.drain()
        self.assertEqual(self.host.reloaded, ["p"], st)

    def test_new_and_deleted_files_are_detected(self):
        self.make()
        self.touch("sub/new.py", "x")
        self.settle(2.5)
        self.assertEqual(self.host.reloaded, ["p"])
        os.remove(os.path.join(self.host.roots["p"], "sub", "new.py"))
        self.settle(2.5)
        self.assertEqual(self.host.reloaded, ["p", "p"])

    def test_ignored_paths_are_not_scanned(self):
        self.make()
        self.touch("__pycache__/y.pyc")
        self.touch(".git/x")
        self.touch(".stage-1/z")
        self.touch("a.swp", "x")
        self.touch("b.py~", "x")
        self.settle(10)
        self.assertEqual(self.host.reloaded, [])

    def test_file_count_is_bounded(self):
        for i in range(250):
            self.touch("many/f%03d.txt" % i, "x", 0)
        hot = self.hot(inotify=False, max_files=200)
        self.assertEqual(hot.enable("p"), {"mode": "mtime", "truncated": True})
        self.assertEqual(len(hot._w["p"]["snap"]), 200)

    def test_directory_count_is_bounded(self):
        for i in range(40):
            os.makedirs(os.path.join(self.host.roots["p"], "d%02d" % i))
        dirs, files, cut = fy_dev.walk(self.host.roots["p"], 5, 200)
        self.assertEqual(len(dirs), 5)
        self.assertTrue(cut)

    def test_entries_per_directory_are_bounded(self):
        for i in range(30):
            self.touch("wide/f%02d" % i, "x", 0)
        with mock.patch.object(fy_dev, "ENTRIES_MAX", 10):
            dirs, files, cut = fy_dev.walk(os.path.join(self.host.roots["p"], "wide"), 32, 200)
        self.assertTrue(cut)
        self.assertLessEqual(len(files), 10)

    def test_ttl_ends_the_polling_chain(self):
        hot = self.hot(inotify=False, ttl=100)
        hot.enable("p")
        self.loop.advance(99)
        self.assertEqual(len(self.loop.live()), 2)
        self.loop.advance(2)
        self.assertEqual(self.loop.live(), [])
        self.assertEqual(hot.active(), [])

    def test_a_detected_change_extends_the_ttl(self):
        hot = self.hot(inotify=False, ttl=100)
        hot.enable("p")
        self.loop.advance(90)
        self.touch("main.js")
        self.settle(3)
        self.loop.advance(95)
        self.assertEqual(hot.active(), ["p"])
        self.loop.advance(10)
        self.assertEqual(hot.active(), [])

    def test_tick_after_disable_is_harmless(self):
        hot = self.make()
        h = hot._w["p"]["tick"]
        hot.disable("p")
        hot._tick("p")
        self.assertEqual(self.loop.live(), [])
        self.assertTrue(h.dead)


class ResumeTests(Base):
    def test_resume_re_enables_saved_modules_with_the_remaining_time(self):
        self.host.hot_state.update({"hot": ["p", "gone"], "hot_until": BASE + 600})
        hot = self.hot()
        self.assertEqual(hot.resume(), ["p"])
        self.assertEqual(hot.status()[0]["remaining_s"], 600)
        self.assertEqual(self.host.hot_state["hot"], ["p"])

    def test_resume_ignores_expired_or_missing_state(self):
        for bad in ({}, {"hot": ["p"]}, {"hot": ["p"], "hot_until": BASE - 1}, {"hot": "p", "hot_until": BASE + 5}, {"hot": ["p"], "hot_until": True}, {"hot": ["p"], "hot_until": float("nan")}, {"hot": ["p"], "hot_until": float("inf")}):
            self.host.state["prefs"]["dev"] = dict(bad, enabled=True)
            hot = self.hot()
            self.assertEqual(hot.resume(), [])
            self.assertEqual(hot.active(), [])

    def test_resume_needs_developer_mode(self):
        self.host.hot_state.update({"hot": ["p"], "hot_until": BASE + 600, "enabled": False})
        hot = self.hot()
        self.assertEqual(hot.resume(), [])

    def test_get_creates_one_instance_and_shutdown_stops_it(self):
        with mock.patch.object(fy_dev, "load_libc", return_value=None):
            a = fy_dev.get(self.host)
            self.assertIs(a, fy_dev.get(self.host))
            a.enable("p")
            fy_dev.shutdown(self.host)
        self.assertEqual(a.active(), [])
        fy_dev.shutdown(types.SimpleNamespace())


if __name__ == "__main__":
    unittest.main()
