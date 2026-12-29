"""Hot reload driven by inotify."""

import asyncio
import os
import tempfile
import types
import unittest
from unittest import mock

from dev_fixture import BASE, Base, FakeLibc, LINUX, tree
import fy_dev
import fy_update_base


class InotifyTests(Base):
    def test_enable_watches_only_listed_directories(self):
        hot = self.hot()
        self.assertEqual(hot.enable("p"), {"mode": "inotify", "truncated": False})
        self.assertEqual(self.libc.flags, fy_dev.IN_NONBLOCK | fy_dev.IN_CLOEXEC)
        paths = {p for p, _ in self.libc.watches.values()}
        root = self.host.roots["p"]
        self.assertEqual(paths, {root, os.path.join(root, "sub")})
        self.assertTrue(all(m == fy_dev.WATCH_MASK for _, m in self.libc.watches.values()))
        self.assertEqual(fy_dev.WATCH_MASK, 0x8 | 0x80 | 0x100 | 0x200 | 0x400 | 0x800)
        self.assertIn(self.libc.r, self.loop.readers)

    def test_idle_costs_only_the_ttl_timer(self):
        hot = self.hot()
        hot.enable("p")
        self.assertEqual(len(self.loop.live()), 1)
        self.loop.advance(1800)
        self.assertEqual(len(self.loop.live()), 1)
        self.assertEqual(self.host.reloaded, [])

    def test_state_is_saved_and_listed(self):
        hot = self.hot()
        hot.enable("p")
        self.assertEqual(self.host.hot_state["hot"], ["p"])
        self.assertEqual(self.host.hot_state["hot_until"], BASE + 3600)
        self.assertEqual(self.host.hot_state["enabled"], True)
        self.assertEqual(hot.active(), ["p"])
        self.assertEqual(hot.status(), [{"id": "p", "mode": "inotify", "truncated": False, "remaining_s": 3600}])
        self.loop.advance(60)
        self.assertEqual(hot.status()[0]["remaining_s"], 3540)

    def test_burst_is_collapsed_by_the_debounce(self):
        hot = self.hot(debounce=0.4)
        hot.enable("p")
        wd = self.libc.wd_for(self.host.roots["p"])
        for _ in range(10):
            self.fire(hot, wd, fy_dev.IN_CLOSE_WRITE, b"main.js")
            self.loop.advance(0.1)
        self.settle(0.25)
        self.assertEqual(self.host.reloaded, [])
        self.settle(0.1)
        self.assertEqual(self.host.reloaded, ["p"])
        self.settle(5)
        self.assertEqual(self.host.reloaded, ["p"])
        self.assertEqual(len(self.loop.live()), 1)

    def test_two_events_in_one_read_make_one_reload(self):
        hot = self.hot()
        hot.enable("p")
        wd = self.libc.wd_for(self.host.roots["p"])
        self.libc.emit(wd, fy_dev.IN_CLOSE_WRITE, b"a.js")
        self.libc.emit(wd, fy_dev.IN_MOVED_TO, b"b.js")
        self.loop.readers[hot._fd]()
        self.settle()
        self.assertEqual(self.host.reloaded, ["p"])

    def test_ignored_names_do_not_schedule_anything(self):
        hot = self.hot()
        hot.enable("p")
        wd = self.libc.wd_for(self.host.roots["p"])
        before = hot.status()
        for name in (b".stage-abc", b".old-x", b".git", b".gitignore", b"__pycache__", b"x.swp", b"file~"):
            self.fire(hot, wd, fy_dev.IN_CREATE, name)
        self.loop.advance(1)
        self.loop.drain()
        self.assertEqual(self.host.reloaded, [])
        self.assertEqual(len(self.loop.live()), 1)
        self.assertEqual(hot.status()[0]["remaining_s"], before[0]["remaining_s"] - 1)
        self.fire(hot, wd, fy_dev.IN_CLOSE_WRITE, b"main.js")
        self.settle()
        self.assertEqual(self.host.reloaded, ["p"])

    def test_ignore_rules(self):
        for name in (".stage-1", ".old-1", ".git", ".gitattributes", "__pycache__", "a.swp", "a.py~"):
            self.assertTrue(fy_dev.ignored(name), name)
        for name in ("main.js", "stage", "old", "git", "a.py", "__init__.py", "swp"):
            self.assertFalse(fy_dev.ignored(name), name)

    def test_ttl_stops_the_watcher_after_idle(self):
        hot = self.hot()
        hot.enable("p")
        fd = hot._fd
        self.loop.advance(3599)
        self.assertEqual(hot.active(), ["p"])
        self.loop.advance(2)
        self.assertEqual(hot.active(), [])
        self.assertEqual(self.loop.live(), [])
        self.assertEqual(self.loop.readers, {})
        self.assertEqual(self.libc.watches, {})
        self.assertIsNone(hot._fd)
        with self.assertRaises(OSError):
            os.fstat(fd)
        self.assertEqual(self.host.hot_state["hot"], [])
        self.assertEqual(self.host.hot_state["hot_until"], 0)

    def test_a_change_rearms_the_ttl(self):
        hot = self.hot()
        hot.enable("p")
        wd = self.libc.wd_for(self.host.roots["p"])
        self.loop.advance(3000)
        self.fire(hot, wd, fy_dev.IN_CLOSE_WRITE, b"main.js")
        self.settle()
        self.loop.advance(3000)
        self.assertEqual(hot.active(), ["p"])
        self.loop.advance(601)
        self.assertEqual(hot.active(), [])

    def test_disable_all_stops_everything_but_keeps_the_saved_choice(self):
        hot = self.hot()
        hot.enable("p")
        hot.enable("q")
        fd = hot._fd
        hot.disable_all()
        self.assertEqual(hot.active(), [])
        self.assertEqual(self.loop.live(), [])
        self.assertEqual(self.loop.readers, {})
        with self.assertRaises(OSError):
            os.fstat(fd)
        self.assertEqual(self.host.hot_state["hot"], ["p", "q"])

    def test_one_descriptor_is_shared_and_closed_with_the_last_module(self):
        hot = self.hot()
        hot.enable("p")
        hot.enable("q")
        self.assertEqual(self.libc.inits, 1)
        hot.disable("p")
        self.assertIn(self.libc.r, self.loop.readers)
        self.assertEqual(self.host.hot_state["hot"], ["q"])
        hot.disable("q")
        self.assertEqual(self.loop.readers, {})
        self.assertEqual(self.host.hot_state["hot"], [])
        hot.disable("q")
        hot.disable("zzz")

    def test_events_are_attributed_to_the_right_module(self):
        hot = self.hot()
        hot.enable("p")
        hot.enable("q")
        self.fire(hot, self.libc.wd_for(self.host.roots["q"]), fy_dev.IN_CLOSE_WRITE, b"q.js")
        self.settle()
        self.assertEqual(self.host.reloaded, ["q"])

    def test_new_directory_gets_a_watch_up_to_the_cap(self):
        hot = self.hot(max_dirs=3)
        hot.enable("p")
        root = self.host.roots["p"]
        wd = self.libc.wd_for(root)
        self.fire(hot, wd, fy_dev.IN_CREATE | fy_dev.IN_ISDIR, b"fresh")
        self.assertIn(os.path.join(root, "fresh"), {p for p, _ in self.libc.watches.values()})
        self.fire(hot, wd, fy_dev.IN_CREATE | fy_dev.IN_ISDIR, b"more")
        self.assertNotIn(os.path.join(root, "more"), {p for p, _ in self.libc.watches.values()})
        self.fire(hot, wd, fy_dev.IN_CREATE | fy_dev.IN_ISDIR, b".stage-9")
        self.assertNotIn(os.path.join(root, ".stage-9"), {p for p, _ in self.libc.watches.values()})
        self.settle()
        self.assertEqual(self.host.reloaded, ["p"])

    def test_directories_over_the_cap_are_reported_truncated(self):
        for i in range(10):
            os.makedirs(os.path.join(self.host.roots["p"], "d%d" % i))
        hot = self.hot(max_dirs=4)
        self.assertEqual(hot.enable("p"), {"mode": "inotify", "truncated": True})
        self.assertEqual(len(self.libc.watches), 4)

    def test_queue_overflow_reloads_every_module(self):
        hot = self.hot()
        hot.enable("p")
        hot.enable("q")
        self.fire(hot, -1, fy_dev.IN_Q_OVERFLOW)
        self.settle()
        self.assertEqual(sorted(self.host.reloaded), ["p", "q"])

    def test_unknown_watch_and_removed_watch_are_ignored(self):
        hot = self.hot()
        hot.enable("p")
        wd = self.libc.wd_for(self.host.roots["p"])
        self.libc.emit(999, fy_dev.IN_CLOSE_WRITE, b"main.js")
        self.libc.emit(wd, fy_dev.IN_IGNORED)
        self.libc.emit(wd, fy_dev.IN_CLOSE_WRITE, b"main.js")
        self.loop.readers[hot._fd]()
        self.settle()
        self.assertEqual(self.host.reloaded, [])

    def test_removed_watch_falls_back_to_polling_and_detects_later_edits(self):
        hot = self.hot(interval=1)
        hot.enable("p")
        wd = self.libc.wd_for(self.host.roots["p"])
        self.fire(hot, wd, fy_dev.IN_IGNORED)
        self.assertEqual(hot.status()[0]["mode"], "mtime")
        self.assertEqual(self.loop.readers, {})
        with open(os.path.join(self.host.roots["p"], "main.js"), "a") as f:
            f.write("changed")
        self.settle(1.5)
        self.assertEqual(self.host.reloaded, ["p"])

    def test_moved_root_falls_back_and_reloads_replacement(self):
        hot = self.hot()
        hot.enable("p")
        wd = self.libc.wd_for(self.host.roots["p"])
        self.fire(hot, wd, fy_dev.IN_MOVE_SELF)
        self.assertEqual(hot.status()[0]["mode"], "mtime")
        self.settle()
        self.assertEqual(self.host.reloaded, ["p"])

    def test_new_directory_tree_gets_descendant_watches(self):
        hot = self.hot(max_dirs=8)
        hot.enable("p")
        root = self.host.roots["p"]
        fresh = os.path.join(root, "fresh", "nested")
        os.makedirs(fresh)
        self.fire(hot, self.libc.wd_for(root), fy_dev.IN_MOVED_TO | fy_dev.IN_ISDIR, b"fresh")
        self.assertIn(fresh, {p for p, _ in self.libc.watches.values()})

    def test_new_directories_over_watch_cap_mark_status_truncated(self):
        hot = self.hot(max_dirs=2)
        hot.enable("p")
        self.assertFalse(hot.status()[0]["truncated"])
        self.fire(hot, self.libc.wd_for(self.host.roots["p"]), fy_dev.IN_CREATE | fy_dev.IN_ISDIR, b"fresh")
        self.assertTrue(hot.status()[0]["truncated"])

    def test_disable_and_reenable_does_not_run_stale_queued_reload(self):
        hot = self.hot()
        hot.enable("p")
        self.fire(hot, self.libc.wd_for(self.host.roots["p"]), fy_dev.IN_CLOSE_WRITE, b"main.js")
        self.loop.advance(0.5)
        hot.disable("p")
        hot.enable("p")
        self.fire(hot, self.libc.wd_for(self.host.roots["p"]), fy_dev.IN_CLOSE_WRITE, b"main.js")
        self.loop.advance(0.5)
        self.assertEqual(len(self.loop.tasks), 1)
        self.loop.drain()
        self.assertEqual(self.host.reloaded, [])
        self.settle()
        self.assertEqual(self.host.reloaded, ["p"])

    def test_reenable_waits_for_in_progress_reload(self):
        hot = self.hot()
        hot.enable("p")

        async def scenario():
            started, finish = asyncio.Event(), asyncio.Event()
            running = []

            async def reload(pid):
                running.append(pid)
                started.set()
                await finish.wait()

            hot.reload_one = reload
            self.fire(hot, self.libc.wd_for(self.host.roots["p"]), fy_dev.IN_CLOSE_WRITE, b"main.js")
            self.loop.advance(0.5)
            task = asyncio.create_task(self.loop.tasks.pop(0).coro)
            await started.wait()
            hot.disable("p")
            hot.enable("p")
            self.fire(hot, self.libc.wd_for(self.host.roots["p"]), fy_dev.IN_CLOSE_WRITE, b"main.js")
            self.loop.advance(1)
            self.assertEqual(self.loop.tasks, [])
            self.assertEqual(running, ["p"])
            finish.set()
            await task
            self.loop.advance(0.5)
            self.assertEqual(len(self.loop.tasks), 1)
            await self.loop.tasks.pop(0).coro
            self.assertEqual(running, ["p", "p"])

        asyncio.run(scenario())

    def edited(self, hot):
        self.fire(hot, self.libc.wd_for(self.host.roots["p"]), fy_dev.IN_CLOSE_WRITE, b"main.js")

    def test_a_plugin_is_not_reloaded_while_plugins_are_being_changed(self):
        """An update replaces the folder and then looks whether the plugin starts. Nothing may start it meanwhile."""
        hot = self.hot()
        hot.enable("p")

        async def scenario():
            async with fy_update_base.changing(self.host):
                self.edited(hot)
                for _ in range(100):
                    self.loop.advance(1)
                    self.edited(hot)
                self.assertEqual(self.loop.tasks, [])
            self.loop.advance(1)
            await self.loop.tasks.pop(0).coro
            self.assertEqual(self.host.reloaded, ["p"])
            self.loop.advance(1)
            self.assertEqual(self.loop.tasks, [], "one reload is enough for all of it")
            self.assertNotIn("reload_error", hot.status()[0])

        asyncio.run(scenario())

    def test_a_reload_and_a_change_that_begin_together_take_turns(self):
        hot = self.hot()
        hot.enable("p")
        order = []

        async def reload(pid):
            order.append("reload begins")
            await asyncio.sleep(0.01)
            order.append("reload ends")

        async def change(name):
            async with fy_update_base.changing(self.host):
                order.append(name + " begins")
                await asyncio.sleep(0.05)
                order.append(name + " ends")

        async def scenario():
            hot.reload_one = reload
            self.edited(hot)
            self.loop.advance(1)
            first = asyncio.create_task(change("first"))
            await asyncio.sleep(0)
            # The time spent waiting for the first change is not the plugin's fault.
            with mock.patch.object(fy_dev, "RELOAD_TIMEOUT", 0.03):
                task = asyncio.create_task(self.loop.tasks.pop(0).coro)
                await asyncio.sleep(0)
                await asyncio.gather(first, task, change("second"))

        asyncio.run(scenario())
        self.assertEqual(order, ["first begins", "first ends", "reload begins", "reload ends", "second begins", "second ends"])
        self.assertNotIn("reload_error", hot.status()[0])

    def test_a_plugin_that_is_no_longer_watched_after_the_wait_is_left_alone(self):
        hot = self.hot()
        hot.enable("p")

        async def scenario():
            self.edited(hot)
            self.loop.advance(1)
            async with fy_update_base.changing(self.host):
                task = asyncio.create_task(self.loop.tasks.pop(0).coro)
                await asyncio.sleep(0)
                hot.disable("p")
            await task

        asyncio.run(scenario())
        self.assertEqual(self.host.reloaded, [])
        self.assertEqual(hot._busy, set())

    def test_changed_activity_persists_extended_expiry_after_debounce(self):
        hot = self.hot()
        hot.enable("p")
        self.loop.advance(3000)
        self.fire(hot, self.libc.wd_for(self.host.roots["p"]), fy_dev.IN_CLOSE_WRITE, b"main.js")
        self.settle()
        self.assertEqual(self.host.hot_state["hot_until"], BASE + 6600)

    def test_removed_developer_mode_stops_changes_before_reload(self):
        hot = self.hot()
        hot.enable("p")
        self.host.hot_state["enabled"] = False
        self.fire(hot, self.libc.wd_for(self.host.roots["p"]), fy_dev.IN_CLOSE_WRITE, b"main.js")
        self.settle()
        self.assertEqual(self.host.reloaded, [])
        self.assertEqual(hot.active(), [])

    def test_reload_in_progress_is_never_run_twice_at_once(self):
        hot = self.hot()
        hot.enable("p")
        wd = self.libc.wd_for(self.host.roots["p"])
        self.fire(hot, wd, fy_dev.IN_CLOSE_WRITE, b"main.js")
        self.loop.advance(0.5)
        self.assertEqual(len(self.loop.tasks), 1)
        self.fire(hot, wd, fy_dev.IN_CLOSE_WRITE, b"main.js")
        self.loop.advance(0.5)
        self.assertEqual(len(self.loop.tasks), 1)
        self.loop.advance(0.5)
        self.assertEqual(len(self.loop.tasks), 1)
        self.loop.drain()
        self.assertEqual(self.host.reloaded, ["p"])
        self.loop.advance(0.5)
        self.loop.drain()
        self.assertEqual(self.host.reloaded, ["p", "p"])

    def test_failing_reload_is_logged_and_does_not_block_the_next(self):
        calls = []

        async def bad(pid):
            calls.append(pid)
            if len(calls) == 1:
                raise RuntimeError("boom")

        hot = fy_dev.HotReload(self.host, bad, libc=self.libc)
        self.addCleanup(hot.disable_all)
        hot.enable("p")
        wd = self.libc.wd_for(self.host.roots["p"])
        self.fire(hot, wd, fy_dev.IN_CLOSE_WRITE, b"a")
        self.settle()
        self.assertTrue(any("boom" in str(x) for a in self.host.logs for x in a))
        self.fire(hot, wd, fy_dev.IN_CLOSE_WRITE, b"a")
        self.settle()
        self.assertEqual(calls, ["p", "p"])

    def test_structured_reload_failure_is_visible_until_a_successful_reload(self):
        async def failed(pid):
            return {"error": "unknown plugin"}

        hot = self.hot()
        self.host.hot = hot
        hot.reload_one = failed
        hot.enable("p")
        wd = self.libc.wd_for(self.host.roots["p"])
        self.fire(hot, wd, fy_dev.IN_CLOSE_WRITE, b"main.js")
        self.settle()
        self.assertIn("could not be reloaded", hot.status()[0]["reload_error"])
        self.assertIn("Hot reload failed for p", fy_dev.status(self.host)["warning"])
        self.assertTrue(any("unknown plugin" in str(line) for line in self.host.logs))
        hot.reload_one = self.host.reload_one
        self.fire(hot, wd, fy_dev.IN_CLOSE_WRITE, b"main.js")
        self.settle()
        self.assertNotIn("reload_error", hot.status()[0])
        self.assertIsNone(fy_dev.status(self.host)["warning"])

    def test_reload_timeout_cancels_the_call_and_releases_the_plugin_slot(self):
        cancelled = []

        async def hung(pid):
            try:
                await asyncio.Future()
            finally:
                cancelled.append(pid)

        hot = self.hot()
        self.host.hot = hot
        hot.reload_one = hung
        hot.enable("p")
        wd = self.libc.wd_for(self.host.roots["p"])
        self.fire(hot, wd, fy_dev.IN_CLOSE_WRITE, b"main.js")
        with mock.patch.object(fy_dev, "RELOAD_TIMEOUT", 0.02):
            self.settle()
        self.assertEqual(cancelled, ["p"])
        self.assertEqual(hot._busy, set())
        self.assertIsNone(hot._w["p"]["task"])
        self.assertIn("took too long", fy_dev.status(self.host)["warning"])
        hot.reload_one = self.host.reload_one
        self.fire(hot, wd, fy_dev.IN_CLOSE_WRITE, b"main.js")
        self.settle()
        self.assertEqual(self.host.reloaded, ["p"])

    def test_read_error_stops_all_watching(self):
        hot = self.hot()
        hot.enable("p")
        fd = hot._fd
        os.close(self.libc.w)
        self.libc.w = None
        os.close(fd)
        self.loop.readers[fd]()
        self.assertEqual(hot.active(), [])
        self.assertEqual(self.loop.readers, {})
        self.libc.r = None


class RefusalTests(Base):
    def test_developer_mode_must_be_on(self):
        self.host.state["prefs"]["dev"]["enabled"] = False
        with self.assertRaises(fy_dev.DevError) as c:
            self.hot().enable("p")
        self.assertEqual(c.exception.code, "dev_off")
        self.assertEqual(self.loop.live(), [])
        self.host.state["prefs"] = {}
        with self.assertRaises(fy_dev.DevError):
            self.hot().enable("p")

    def test_bad_ids_and_missing_folders(self):
        hot = self.hot()
        for pid in ("../x", "", "A", None, 5, "x" * 33):
            with self.assertRaises(fy_dev.DevError) as c:
                hot.enable(pid)
            self.assertEqual(c.exception.code, "bad_plugin")
        with self.assertRaises(fy_dev.DevError) as c:
            hot.enable("nope")
        self.assertEqual(c.exception.code, "not_found")
        self.host.roots["gone"] = os.path.join(self.tmp, "missing")
        with self.assertRaises(fy_dev.DevError):
            hot.enable("gone")
        self.assertEqual(hot.active(), [])

    def test_at_most_eight_modules(self):
        hot = self.hot()
        for i in range(8):
            self.host.roots["m%d" % i] = tree(self.tmp, "m%d" % i, ("f.js",))
            hot.enable("m%d" % i)
        self.host.roots["m8"] = tree(self.tmp, "m8", ("f.js",))
        with self.assertRaises(fy_dev.DevError) as c:
            hot.enable("m8")
        self.assertEqual(c.exception.code, "too_many")
        hot.enable("m3")
        self.assertEqual(len(hot.active()), 8)

    def test_enabling_twice_replaces_the_watch(self):
        hot = self.hot()
        hot.enable("p")
        hot.enable("p")
        self.assertEqual(len(self.libc.watches), 2)
        self.assertEqual(len(self.loop.live()), 1)
        self.assertEqual(hot.active(), ["p"])

    def test_save_failure_does_not_break_enable(self):
        def broken(s):
            raise OSError("disk full")

        self.host.save = broken
        hot = self.hot()
        self.assertEqual(hot.enable("p")["mode"], "inotify")
        self.assertTrue(any("could not save" in str(a) for a in self.host.logs))
        self.assertIn("could not be saved", hot.warning)


class FallbackTests(Base):
    def test_no_libc_uses_mtime(self):
        with mock.patch.object(fy_dev, "load_libc", return_value=None):
            hot = fy_dev.HotReload(self.host, self.host.reload_one)
            self.addCleanup(hot.disable_all)
            self.assertEqual(hot.enable("p"), {"mode": "mtime", "truncated": False})
        self.assertEqual(self.loop.readers, {})

    def test_inotify_flag_off_uses_mtime(self):
        hot = self.hot(inotify=False)
        self.assertEqual(hot.enable("p")["mode"], "mtime")
        self.assertEqual(self.libc.inits, 0)

    def test_init_failure_uses_mtime(self):
        hot = self.hot(libc=FakeLibc(init_fails=True))
        self.assertEqual(hot.enable("p")["mode"], "mtime")
        self.assertIsNone(hot._fd)

    def test_watch_limit_undoes_partial_watches(self):
        hot = self.hot(libc=self.libc)
        self.libc.watch_limit = 1
        self.assertEqual(hot.enable("p")["mode"], "mtime")
        self.assertEqual(self.libc.watches, {})
        self.assertIsNone(hot._fd)
        self.assertEqual(self.loop.readers, {})

    def test_reader_registration_failure_uses_mtime(self):
        def refuse(fd, cb):
            raise NotImplementedError

        self.loop.add_reader = refuse
        hot = self.hot()
        self.assertEqual(hot.enable("p")["mode"], "mtime")
        self.assertIsNone(hot._fd)

    def test_other_modules_keep_inotify_when_one_falls_back(self):
        hot = self.hot()
        hot.enable("q")
        self.libc.watch_limit = len(self.libc.watches)
        self.assertEqual(hot.enable("p")["mode"], "mtime")
        self.assertEqual(hot.status()[0]["mode"], "mtime")
        self.assertIn(self.libc.r, self.loop.readers)
        self.assertEqual(len(self.libc.watches), 1)


@unittest.skipUnless(LINUX, "needs real inotify on Linux (pending Linux run)")
class RealInotifyTests(unittest.IsolatedAsyncioTestCase):
    async def test_replacing_watched_root_reloads_and_keeps_detecting_edits(self):
        with tempfile.TemporaryDirectory() as d:
            root = tree(d, "p", ("main.js",))
            seen, done = [], asyncio.Event()
            loop = asyncio.get_running_loop()

            async def reload_one(pid):
                with open(os.path.join(root, "main.js")) as f:
                    seen.append(f.read())
                done.set()

            host = types.SimpleNamespace(
                settings=lambda: {"prefs": {"dev": {"enabled": True}}},
                save=lambda s: None, real=lambda pid: root,
                mono=loop.time, now=loop.time, loop=lambda: loop, log=lambda *a: None,
            )
            hot = fy_dev.HotReload(host, reload_one, debounce=0.02, interval=0.05, ttl=30)
            self.addCleanup(hot.disable_all)
            self.assertEqual(hot.enable("p")["mode"], "inotify")
            os.rename(root, root + "-previous")
            os.mkdir(root)
            with open(os.path.join(root, "main.js"), "w") as f:
                f.write("replacement")
            await asyncio.wait_for(done.wait(), 2)
            self.assertEqual(seen, ["replacement"])
            self.assertEqual(hot.status()[0]["mode"], "mtime")
            done.clear()
            with open(os.path.join(root, "main.js"), "w") as f:
                f.write("later edit")
            await asyncio.wait_for(done.wait(), 2)
            self.assertEqual(seen, ["replacement", "later edit"])

    async def test_writes_collapse_into_one_reload(self):
        with tempfile.TemporaryDirectory() as d:
            root = tree(d, "p", ("main.js",))
            seen = []
            done = asyncio.Event()
            loop = asyncio.get_running_loop()

            async def reload_one(pid):
                seen.append(pid)
                done.set()

            host = types.SimpleNamespace(
                settings=lambda: {"prefs": {"dev": {"enabled": True}}},
                save=lambda s: None,
                real=lambda pid: root,
                mono=loop.time,
                now=loop.time,
                loop=lambda: loop,
                log=lambda *a: None,
            )
            hot = fy_dev.HotReload(host, reload_one, debounce=0.05, ttl=30)
            self.addCleanup(hot.disable_all)
            self.assertEqual(hot.enable("p")["mode"], "inotify")
            os.mkdir(os.path.join(root, ".stage-x"))
            with open(os.path.join(root, ".stage-x", "f"), "w") as f:
                f.write("x")
            await asyncio.sleep(0.2)
            self.assertEqual(seen, [])
            for i in range(5):
                with open(os.path.join(root, "main.js"), "w") as f:
                    f.write(str(i))
            await asyncio.wait_for(done.wait(), 2)
            await asyncio.sleep(0.3)
            self.assertEqual(seen, ["p"])
            hot.disable_all()
            self.assertIsNone(hot._fd)


if __name__ == "__main__":
    unittest.main()
