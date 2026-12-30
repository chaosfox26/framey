import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import fy_update_auto
from updates_fixture import (
    Base,
    LOADER_NEW,
    LOADER_SHA,
    SHA_A,
    SHA_B,
    SHA_C,
    SHA_D,
    TimerLoop,
    http_error,
    rel_json,
)


class BadgeTests(Base):
    async def test_counts(self):
        h = self.host
        for p in ("a", "b", "c", "d", "e"):
            h.add(p, "1.0.0")
        h.state["updates"] = {"plugins": {"a": {"state": "update", "latest": "x"}, "b": {"state": "update", "latest": "x"}, "c": {"state": "update", "latest": "x"}, "d": {"state": "current", "latest": "x"}, "gone": {"state": "update", "latest": "x"}}, "loader": {"tag": "v2", "state": "update"}}
        h.state["disabled"] = ["b"]
        h.freeze("c")
        self.assertEqual(self.up.badge(), {"n": 2, "loader": True})
        h.state["updates"]["loader"]["state"] = "current"
        self.assertEqual(self.up.badge(), {"n": 1, "loader": False})
        self.assertEqual(self.up.badge(h.settings()), {"n": 1, "loader": False})
        self.assertEqual(self.up.badge({}), {"n": 0, "loader": False})
        self.assertEqual(await self.up.METHODS["badge"](h, None), {"n": 1, "loader": False})

    async def test_garbage_state(self):
        self.host.state["updates"] = "junk"
        self.assertEqual(self.up.badge(), {"n": 0, "loader": False})
        self.host.state["updates"] = {"plugins": [1], "loader": 5, "seen": []}
        self.assertEqual(self.up.badge(), {"n": 0, "loader": False})


class AutoCheckTests(Base):
    def setUp(self):
        super().setUp()
        h = self.host
        h.api["chaosfox26/framey/releases/latest"] = rel_json("v1.1.0")
        h.shas[("chaosfox26", "framey", "v1.1.0")] = LOADER_NEW
        h.add("one", "1.0.0", sha=SHA_A, source="https://github.com/o/one")
        h.add("two", "1.0.0", sha=SHA_A, source="https://github.com/o/two")
        h.shas[("o", "one", "HEAD")] = SHA_B
        h.shas[("o", "two", "HEAD")] = SHA_A

    def on(self, **kw):
        self.host.prefs(autocheck=True, **kw)

    async def test_off_means_no_timer_and_no_checks(self):
        self.host.timer_loop = TimerLoop()
        self.up.arm_autocheck()
        self.assertEqual(self.host.timer_loop.timers, [])
        self.assertIsNone(self.up.auto.timer)
        await self.up.on_panel_open()
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        self.assertEqual((self.host.api_calls, self.host.latest_calls), ([], []))
        self.assertFalse(self.up.auto.due(self.host.clock + 10 ** 9))
        self.assertEqual(self.host.state["updates"], {})

    async def test_an_opening_window_leaves_the_very_first_look_to_the_timer(self):
        """So whoever does not want it can turn it off before anything was asked."""
        self.on()
        await self.up.on_panel_open()
        self.assertEqual((self.host.api_calls, self.host.latest_calls), ([], []))
        self.host.state["updates"] = {"last": self.host.clock - fy_update_auto.DAY - 1}
        await self.up.on_panel_open()
        self.assertEqual(self.host.state["updates"]["last"], self.host.clock)

    async def test_without_internet_at_the_first_look_an_opening_window_tries_again(self):
        self.on()
        self.host.state["updates"] = {"last": 0, "fails": 1, "next_ok": self.host.clock - 1}
        await self.up.on_panel_open()
        self.assertEqual(self.host.state["updates"]["last"], self.host.clock)

    async def test_arm_schedules_single_jittered_one_shot(self):
        self.on()
        self.host.timer_loop = TimerLoop()
        for r, want in ((0.0, 90), (0.5, 240), (0.999999, 90 + 0.999999 * 300)):
            self.up.disarm()
            self.host.timer_loop.timers.clear()
            self.host.random = r
            self.up.arm_autocheck()
            self.up.arm_autocheck()
            self.assertEqual(len(self.host.timer_loop.timers), 1)
            self.assertAlmostEqual(self.host.timer_loop.timers[0].delay, want)
            self.assertTrue(90 <= self.host.timer_loop.timers[0].delay < 390)

    async def test_disarm_cancels(self):
        self.on()
        self.host.timer_loop = TimerLoop()
        self.up.arm_autocheck()
        t = self.host.timer_loop.timers[0]
        self.up.disarm()
        self.assertTrue(t.cancelled)
        self.assertIsNone(self.up.auto.timer)
        self.up.disarm()

    async def test_timer_fires_one_check_and_never_installs(self):
        self.on()
        self.host.timer_loop = TimerLoop()
        self.up.arm_autocheck()
        self.host.timer_loop.timers[0].cb()
        await self.up.auto.task
        u = self.host.state["updates"]
        self.assertEqual(u["last"], self.host.clock)
        self.assertEqual(u["plugins"]["one"], {"latest": SHA_B[:7], "state": "update"})
        self.assertEqual(u["plugins"]["two"]["state"], "current")
        self.assertEqual(u["loader"], {"tag": "v1.1.0", "state": "update"})
        self.assertEqual((u["fails"], u["next_ok"]), (0, 0))
        self.assertEqual((self.host.swaps, self.host.reloads), ([], []))
        self.assertEqual(len(self.host.timer_loop.timers), 2)
        self.assertEqual(self.host.timer_loop.timers[1].delay, fy_update_auto.DAY)
        self.assertIs(self.up.auto.timer, self.host.timer_loop.timers[1])
        self.up.disarm()

    async def test_due_with_fake_clock(self):
        self.on()
        now = 5_000_000.0
        self.host.state["updates"] = {"last": now - fy_update_auto.DAY + 1}
        self.assertFalse(self.up.auto.due(now))
        self.assertTrue(self.up.auto.due(now + 1))
        self.assertTrue(self.up.auto.due(now, fy_update_auto.FLOOR))
        self.host.state["updates"] = {"last": now - fy_update_auto.FLOOR + 1}
        self.assertFalse(self.up.auto.due(now, fy_update_auto.FLOOR))
        self.assertTrue(self.up.auto.due(now + 1, fy_update_auto.FLOOR))
        self.assertFalse(self.up.auto.due(now + 1))
        self.host.state["updates"] = {"last": 0}
        self.assertTrue(self.up.auto.due(now))
        self.host.state["updates"] = {"last": 0, "next_ok": now + 5}
        self.assertFalse(self.up.auto.due(now))
        self.assertTrue(self.up.auto.due(now + 5))

    async def test_six_hour_floor_on_restart_arm(self):
        self.on()
        self.host.state["updates"] = {"last": self.host.clock - fy_update_auto.FLOOR + 60}
        self.host.timer_loop = TimerLoop()
        self.up.arm_autocheck()
        self.host.timer_loop.timers[0].cb()
        await self.up.auto.task
        self.assertEqual((self.host.api_calls, self.host.latest_calls), ([], []))
        self.host.clock += 61
        self.up.arm_autocheck()
        self.host.timer_loop.timers[-1].cb()
        await self.up.auto.task
        self.assertTrue(self.host.latest_calls)

    async def test_panel_open_uses_24h(self):
        self.on()
        self.host.state["updates"] = {"last": self.host.clock - fy_update_auto.DAY + 60}
        await self.up.on_panel_open()
        self.assertEqual(self.host.latest_calls, [])
        self.host.clock += 61
        await self.up.on_panel_open()
        self.assertTrue(self.host.latest_calls)
        n = len(self.host.latest_calls)
        await self.up.on_panel_open()
        self.assertEqual(len(self.host.latest_calls), n)

    async def test_failure_backoff_doubles_to_six_hours(self):
        self.on()
        self.host.api["chaosfox26/framey/releases/latest"] = http_error(500)
        self.host.shas[("o", "one", "HEAD")] = http_error(500)
        self.host.shas[("o", "two", "HEAD")] = http_error(500)
        gaps = []
        for i in range(7):
            u0 = self.host.state["updates"].get("fails", 0)
            now = self.host.clock
            await self.up.auto.cycle(fy_update_auto.FLOOR)
            u = self.host.state["updates"]
            self.assertEqual(u["fails"], u0 + 1)
            self.assertEqual(u["last"] if "last" in u else 0, 0)
            gaps.append(u["next_ok"] - now)
            self.assertFalse(self.up.auto.due(self.host.clock))
            self.assertFalse(self.up.auto.due(self.host.clock, fy_update_auto.FLOOR))
            self.host.clock = u["next_ok"]
        self.assertEqual(gaps, [900, 1800, 3600, 7200, 14400, 21600, 21600])

    async def test_success_resets_backoff(self):
        self.on()
        self.host.state["updates"] = {"fails": 3, "next_ok": 0, "last": 0}
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        u = self.host.state["updates"]
        self.assertEqual((u["fails"], u["next_ok"], u["last"]), (0, 0, self.host.clock))

    async def test_rate_limit_backs_off_six_hours_and_stops(self):
        self.on()
        self.host.shas[("o", "one", "HEAD")] = http_error(429)
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        u = self.host.state["updates"]
        self.assertEqual(u["next_ok"] - self.host.clock, fy_update_auto.FLOOR)
        self.assertEqual(u["fails"], 1)
        self.assertEqual(u["last"], self.host.clock)
        self.assertNotIn(("o", "two", "HEAD"), self.host.latest_calls)

    async def test_rate_limit_on_loader_stops_everything(self):
        self.on()
        self.host.api["chaosfox26/framey/releases/latest"] = http_error(403, "0")
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        self.assertEqual(self.host.latest_calls, [])
        u = self.host.state["updates"]
        self.assertEqual((u["fails"], u["next_ok"] - self.host.clock), (1, fy_update_auto.FLOOR))
        self.assertEqual(u.get("last", 0), 0)

    async def test_partial_failure_keeps_old_record(self):
        self.on()
        self.host.state["updates"] = {"plugins": {"one": {"latest": "old1234", "state": "update"}}}
        self.host.shas[("o", "one", "HEAD")] = http_error(500)
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        u = self.host.state["updates"]
        self.assertEqual(u["plugins"]["one"], {"latest": "old1234", "state": "update"})
        self.assertEqual(u["plugins"]["two"]["state"], "current")
        self.assertEqual(u["fails"], 0)

    async def test_frozen_and_disabled_skipped(self):
        self.on()
        self.host.state["disabled"] = ["one"]
        self.host.freeze("two")
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        self.assertEqual([c for c in self.host.latest_calls if c[0] == "o"], [])

    async def test_at_most_twenty_plugins_per_cycle_unseen_first(self):
        self.on()
        for i in range(25):
            self.host.add("m%02d" % i, "1.0.0", sha=SHA_A, source="https://github.com/o/m%02d" % i)
            self.host.shas[("o", "m%02d" % i, "HEAD")] = SHA_A
        self.host.state["updates"] = {"plugins": {"one": {"latest": "x", "state": "current"}, "two": {"latest": "x", "state": "current"}}}
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        calls = [c for c in self.host.latest_calls if c[0] == "o"]
        self.assertEqual(len(calls), fy_update_auto.CYCLE_MAX)
        self.assertEqual(calls[0][1], "m00")
        self.assertNotIn(("o", "one", "HEAD"), calls)
        await self.up.auto.cycle(fy_update_auto.DAY)

    async def test_spacing_between_requests(self):
        self.on()
        self.up.auto.SPACING = 2.0
        waits = []
        real = asyncio.sleep

        async def sleep(d):
            waits.append(d)

        asyncio.sleep = sleep
        try:
            await self.up.auto.cycle(fy_update_auto.FLOOR)
        finally:
            asyncio.sleep = real
        self.assertEqual(waits, [2.0])

    async def test_no_overlapping_cycles(self):
        self.on()
        gate = asyncio.Event()
        orig = self.up.auto.check_all

        async def slow(now):
            await gate.wait()

        self.up.auto.check_all = slow
        t = asyncio.ensure_future(self.up.auto.cycle(fy_update_auto.FLOOR))
        await asyncio.sleep(0)
        self.assertTrue(self.up.auto.running)
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        gate.set()
        await t
        self.assertFalse(self.up.auto.running)

    async def test_status(self):
        self.on()
        self.host.state["updates"] = {"last": 12, "next_ok": 34, "fails": 2}
        self.assertEqual(self.up.autocheck_status(), {"enabled": True, "last": 12, "next_ok": 34, "fails": 2})
        self.host.prefs(autocheck=False)
        self.assertFalse((await self.up.METHODS["autocheck_status"](self.host, {}))["enabled"])

    async def test_pruned_removed_plugins_and_badge_push(self):
        self.on()
        pushed = []

        async def after(b):
            pushed.append(b)

        self.up.after = after
        self.host.state["updates"] = {"plugins": {"ghost": {"latest": "x", "state": "update"}}}
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        self.assertNotIn("ghost", self.host.state["updates"]["plugins"])
        self.assertEqual(pushed, [{"n": 2, "loader": True}])

    async def test_after_hook_error_is_contained(self):
        self.on()

        async def after(b):
            raise RuntimeError("bar gone")

        self.up.after = after
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        self.assertEqual(self.host.state["updates"]["last"], self.host.clock)

    async def test_other_settings_keys_survive(self):
        self.on()
        self.host.state["extra"] = {"keep": 1}
        self.host.state["modules"]["order"] = ["two", "one"]
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        self.assertEqual(self.host.state["extra"], {"keep": 1})
        self.assertEqual(self.host.state["modules"]["order"], ["two", "one"])


class NotificationTests(Base):
    def setUp(self):
        super().setUp()
        h = self.host
        h.api["chaosfox26/framey/releases/latest"] = rel_json("v1.1.0")
        h.shas[("chaosfox26", "framey", "v1.1.0")] = LOADER_NEW
        h.add("one", "1.0.0", sha=SHA_A, source="https://github.com/o/one")
        h.add("two", "1.0.0", sha=SHA_A, source="https://github.com/o/two")
        h.shas[("o", "one", "HEAD")] = SHA_B
        h.shas[("o", "two", "HEAD")] = SHA_C
        h.prefs(autocheck=True)

    async def test_loader_notice_once_per_candidate(self):
        self.host.prefs(notify_loader=True)
        await self.up.loader_check()
        self.assertEqual(len(self.host.notices), 1)
        plugin, name, p = self.host.notices[0]
        self.assertEqual((plugin, name), ("_core", "notice"))
        self.assertEqual(p["actions"], [{"id": "open:settings", "label": "Open Settings"}])
        self.assertIn("v1.1.0", p["body"])
        self.assertLessEqual(len(p["title"]), 80)
        self.assertLessEqual(len(p["body"]), 400)
        await self.up.loader_check()
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        self.assertEqual(len(self.host.notices), 1)
        self.host.api["chaosfox26/framey/releases/latest"] = rel_json("v1.2.0")
        self.host.shas[("chaosfox26", "framey", "v1.2.0")] = SHA_D
        await self.up.loader_check()
        self.assertEqual(len(self.host.notices), 2)
        self.assertEqual(self.host.state["updates"]["seen"]["loader"], "v1.2.0")

    async def test_pref_off_no_notice_and_not_consumed(self):
        await self.up.loader_check()
        self.assertEqual(self.host.notices, [])
        self.assertEqual(self.host.state["updates"]["seen"]["loader"], "")
        self.host.prefs(notify_loader=True)
        await self.up.loader_check()
        self.assertEqual(len(self.host.notices), 1)

    async def test_current_loader_never_notifies(self):
        self.host.prefs(notify_loader=True)
        self.host.shas[("chaosfox26", "framey", "v1.1.0")] = LOADER_SHA
        await self.up.loader_check()
        self.assertEqual(self.host.notices, [])

    async def test_plugin_notice_once_per_candidate(self):
        self.host.prefs(notify_plugins=True)
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        self.assertEqual(len(self.host.notices), 1)
        p = self.host.notices[0][2]
        self.assertEqual(p["actions"], [{"id": "open:modules", "label": "Open Plugins"}])
        self.assertIn("Plugin updates", p["title"])
        self.assertIn("One", p["body"])
        self.assertIn("Two", p["body"])
        self.assertIn("(2)", p["title"])
        self.host.clock += fy_update_auto.DAY + 1
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        self.assertEqual(len(self.host.notices), 1)
        self.host.shas[("o", "one", "HEAD")] = SHA_D
        self.host.clock += fy_update_auto.DAY + 1
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        self.assertEqual(len(self.host.notices), 2)
        self.assertIn("One", self.host.notices[1][2]["body"])
        self.assertNotIn("Two", self.host.notices[1][2]["body"])

    async def test_loader_and_plugin_prefs_are_independent(self):
        self.host.prefs(notify_loader=True)
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        self.assertEqual([n[2]["actions"][0]["id"] for n in self.host.notices], ["open:settings"])

    async def test_frozen_disabled_never_notify(self):
        self.host.prefs(notify_plugins=True)
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        self.host.notices.clear()
        self.host.state["updates"]["seen"] = {"loader": "", "plugins": {}}
        self.host.freeze("one")
        self.host.state["disabled"] = ["two"]
        await self.up.record_checked({"one": {"state": "update", "latest": "zzz1111"}, "two": {"state": "update", "latest": "zzz2222"}})
        self.assertEqual(self.host.notices, [])

    async def test_detached_page_drops_notice_without_consuming_it(self):
        self.host.prefs(notify_plugins=True, notify_loader=True)
        self.host.attached_main = False
        await self.up.auto.cycle(fy_update_auto.FLOOR)
        self.assertEqual(self.host.notices, [])
        self.assertEqual(self.up.badge()["n"], 3)
        self.host.attached_main = True
        await self.up.record_checked({})
        self.assertEqual(len(self.host.notices), 1, "one message for Framey and the plugins")

    async def test_notice_delivery_failure_does_not_consume(self):
        self.host.prefs(notify_loader=True)

        async def boom(*a):
            raise RuntimeError("no page")

        real = self.host.notify_page
        self.host.notify_page = boom
        await self.up.loader_check()
        self.assertEqual(self.host.state["updates"]["seen"]["loader"], "")
        self.host.notify_page = real
        await self.up.loader_check()
        self.assertEqual(len(self.host.notices), 1)

    async def test_a_notice_that_nobody_read_is_said_again_when_framey_opens(self):
        self.host.prefs(notify_loader=True)
        self.host.reads = False
        await self.up.loader_check()
        self.assertEqual(self.host.state["updates"]["seen"]["loader"], "")
        self.host.reads = True
        await self.up.on_panel_open()
        self.assertEqual(self.host.state["updates"]["seen"]["loader"], "v1.1.0")
        await self.up.on_panel_open()
        self.assertEqual(len(self.host.notices), 2)

    async def test_many_names_are_summarised(self):
        self.host.prefs(notify_plugins=True)
        for i in range(8):
            self.host.add("p%d" % i, "1.0.0")
        recs = {"p%d" % i: {"state": "update", "latest": "abcdef%d" % i} for i in range(8)}
        await self.up.record_checked(recs)
        body = self.host.notices[0][2]["body"]
        self.assertIn("and more", body)
        self.assertLessEqual(len(body), 400)

    async def test_a_full_disk_does_not_turn_a_finished_check_or_update_into_an_error(self):
        def full(_):
            raise OSError(28, "No space left on device")

        self.host.save = full
        await self.up.record_checked({"one": {"state": "current", "latest": "1.0.0"}})
        self.assertTrue(any("could not store" in str(x) for x in self.host.logs))

    async def test_manual_record_checked_ignores_garbage(self):
        await self.up.record_checked({"one": {"state": "boom"}, "../x": {"state": "update", "latest": "a"}, "two": "no", "ok": None})
        self.assertEqual(self.host.state["updates"]["plugins"], {})


if __name__ == "__main__":
    unittest.main()
