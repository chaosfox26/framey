"""Rooms with their watcher, from the front door, on the stand-in for Steam in a real browser.

Every row of part 4 of the design has its test here, with made-up plugins that freeze and break on purpose. The
waits are shortened (QUICK); their real lengths are checked in test_decky_rooms_service.py."""

import asyncio
import json
import sys
import time
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rooms_case import CALM, RoomsCase, health, loops, rooms  # noqa: E402


class Watched(RoomsCase):
    # ---------- a freeze with a plugin's name ----------

    async def test_a_plugin_that_loops_is_stopped_and_named_and_the_others_stay(self):
        self.assertEqual(await self.on("calm", CALM), {"on": True})
        self.assertEqual(
            await self.on("looper", loops("setTimeout(() => { for (;;); }, 300);")), {"on": True}
        )
        await self.gone("looper")
        self.assertEqual((self.off("looper"), self.off("calm")), ("froze", None))
        self.assertEqual(self.rooms.state()["open"], ["calm"])
        self.assertEqual(
            self.told,
            [["calm"], ["looper"], "frozen", ["calm"]],
            "fy_way_out hears of both, of the freeze, and that one is still in",
        )
        self.assertEqual(
            await self.ask("[document.querySelectorAll('iframe').length, steam.said]"),
            [1, []],
            "no goodbye of a frozen plugin",
        )
        self.assertEqual(
            self.rooms.why_off(self.plugin("looper", "")),
            "Looper froze Steam, so Framey turned it off.",
        )
        self.assertEqual(self.rooms.state()["steam"], "")

    async def test_a_plugin_that_freezes_as_it_starts(self):
        said = await self.on("early", loops("for (;;);"))
        self.assertEqual((said["on"], said["code"]), (False, "froze"))
        await self.until(lambda: self.rooms._line is None)
        self.assertEqual(
            await self.ask(
                "[!!window.__frameyRooms, document.querySelectorAll('[data-framey-room]').length]"
            ),
            [False, 0],
        )

    async def test_steam_starts_the_call(self):
        await self.on("called", loops("steam.make = () => { for (;;); };"))
        await self.start_calling("steam.tick = __frameyRooms.room('called').lend(steam.make)")
        await self.gone("called")
        self.assertEqual(self.off("called"), "froze")
        before = await self.ask("steam.calls")
        await asyncio.sleep(0.5)
        self.assertGreater(
            await self.ask("steam.calls"), before, "Steam's own timer goes on, and meets nothing"
        )

    async def test_a_change_wrapped_around_another_plugins(self):
        """Inner loops while outer waits for it. That looks the same as outer calling inner without end, so nobody is
        named and both go."""
        await self.on("inner", loops("steam.inner = () => { for (;;); };"))
        await self.on("outer", loops("steam.outer = () => { steam.within(); };"))
        await self.start_calling(
            "steam.within = __frameyRooms.room('inner').lend(steam.inner); steam.tick = __frameyRooms.room('outer').lend(steam.outer)"
        )
        await self.gone("inner")
        self.assertEqual((self.off("inner"), self.off("outer")), ("stuck", "stuck"))
        self.assertEqual(self.rooms.state()["open"], [])

    async def test_code_made_from_text(self):
        await self.on("text", loops("setTimeout(new Function('for (;;);'), 300);"))
        await self.gone("text")
        self.assertEqual(self.off("text"), "froze")

    async def test_two_plugins_frozen_one_after_the_other(self):
        await self.on("first", loops("setTimeout(() => { for (;;); }, 800);"))
        await self.on("second", loops("setTimeout(() => { for (;;); }, 500);"))
        await self.gone("first")
        await self.gone("second")
        self.assertEqual((self.off("first"), self.off("second")), ("froze", "froze"))

    # ---------- only Steam's code ----------

    async def test_steam_busy_with_itself_is_left_alone(self):
        await self.on("calm", CALM)
        await self.ask("setTimeout(() => steam.busyFor(2000), 50); 1")
        await asyncio.sleep(3.5)
        self.assertEqual(self.rooms.state(), {"open": ["calm"], "waiting": [], "steam": ""})
        self.assertTrue(await self.ask("steam.worked"), "its work was finished, not ended")
        self.assertEqual(await self.ask("steam.heard"), [])

    async def test_a_loop_in_the_code_of_another_window_is_not_seen_and_nobody_is_blamed(self):
        """All windows share one thread, but a line sees only the scripts of its own page."""
        await self.on("calm", CALM)
        await self.ask(
            "SteamUIStore.WindowStore.VRGamepadUIMainWindowInstance.BrowserWindow.eval("
            "'setTimeout(() => { const end = Date.now() + 6000; while (Date.now() < end); }, 50)'); 1"
        )
        await self.until(lambda: "stopped nothing" in self.rooms.state()["steam"])
        await self.until(lambda: self.rooms.state()["steam"] == "", 15)
        self.assertEqual((self.rooms.state()["open"], self.off("calm")), (["calm"], None))

    async def test_the_last_resort_when_steams_own_list_is_damaged(self):
        """A plugin made Steam's list go round in circles. Only Steam's code runs, for ever."""
        await self.on("calm", CALM)
        await self.on(
            "damager",
            loops("setTimeout(() => { steam.walk.next = steam.walk; steam.go = true; }, 300);"),
        )
        await self.until(lambda: self.rooms.state()["steam"], 25)
        self.assertEqual(
            (self.off("damager"), self.off("calm")), ("stuck", "stuck"), "nobody is named"
        )
        self.assertIn("could not tell why", self.rooms.why_off(self.plugin("calm", "")))
        self.assertEqual(
            self.rooms.state(),
            {"open": [], "waiting": [], "steam": "Steam needs a restart to recover."},
        )
        await self.until(lambda: self.rooms._line is None)
        self.assertEqual(
            (await self.on("calm", CALM))["on"], False, "not into a page that cannot recover"
        )

    # ---------- after a stop ----------

    async def test_steam_that_cannot_draw_any_more_is_said(self):
        """The loop is inside a drawing of Steam's React: it was ended half way."""
        await self.on("drawer", loops("steam.badge = () => h(function Badge() { for (;;); });"))
        await self.ask(
            "(async () => { steam.way.push('/library/app/700101'); await new Promise(e => setTimeout(e, 300));"
            " setTimeout(() => { steam.draw = steam.badge; steam.redraw(); }, 50); })()"
        )
        await self.gone("drawer")
        await self.until(lambda: self.rooms._line is None)
        self.assertEqual(self.off("drawer"), "froze")
        drew = await self.ask(
            "(async () => { steam.draw = () => 'AGAIN'; steam.redraw(); await new Promise(e => setTimeout(e, 300)); return steam.text().includes('AGAIN'); })()"
        )
        self.assertFalse(drew, "Steam's own page no longer draws either")
        self.assertEqual(self.rooms.state()["steam"], "Steam needs a restart to recover.")

    # ---------- Steam's page goes away ----------

    async def test_a_reload_brings_the_rooms_back_and_the_second_takes_the_changes(self):
        await self.on("calm", CALM)
        await self.on("other", CALM)
        for changes in (True, False):
            told = []
            self.rooms._news = lambda pid: told.append((pid, pid in self.rooms.hearing()))
            await self.ask("setTimeout(() => location.reload(), 50); 1")
            self.broke.append(time.time())
            await asyncio.sleep(1)
            await self.until(lambda: self.rooms.state()["open"] == ["calm", "other"], 20)
            await asyncio.sleep(0.5)
            state = await self.ask("__frameyRooms.state().rooms")
            self.assertEqual([it["changes"] for it in state], [changes, changes])
            self.assertLessEqual(
                {("calm", True), ("other", True)}, {*told}, "their events waited meanwhile"
            )
        self.assertIn("twice", self.rooms.state()["steam"])
        self.assertTrue(
            json.loads(self.file.read_text())["changes_off"],
            "on disk, so that a restart of Framey keeps it",
        )

    async def test_plugins_turned_off_meanwhile_do_not_come_back(self):
        await self.on("calm", CALM)
        self.safe = True
        await self.ask("setTimeout(() => location.reload(), 50); 1")
        await self.until(
            lambda: not self.rooms.state()["open"] and not self.rooms.state()["waiting"]
        )
        self.assertFalse(await self.ask("!!window.__frameyRooms"))

    async def test_a_crash_of_the_page(self):
        await self.on("calm", CALM)
        host = self.steam.host()
        page = next(p for p in await host.tabs() if self.steam.is_page(p))
        ws = await host.WS.open(page["webSocketDebuggerUrl"])
        await ws.send({"id": 1, "method": "Page.crash"})
        await self.until(lambda: not self.rooms.state()["open"], 15)
        ws.abort()
        self.assertEqual(self.rooms.state()["waiting"], ["calm"])
        self.assertIsNone(self.off("calm"), "nobody is blamed")

    async def test_framey_killed_and_started_again_leaves_one_host(self):
        await self.on("calm", CALM)
        self.rooms._watching.cancel()  # As a crash: no goodbye, only the line is gone.
        self.rooms._line._ws.abort()
        self.assertTrue(await self.ask("!!window.__frameyRooms"))
        second = self.framey()
        self.assertEqual(await self.on("other", CALM, second), {"on": True})
        self.assertEqual(
            await self.ask(
                "[__frameyRooms.state().rooms.map(r => r.id), document.querySelectorAll('iframe').length, document.querySelectorAll('[data-framey-room]').length]"
            ),
            [["other"], 1, 2],
        )
        await second.close()
        self.assertIsNone(json.loads(self.file.read_text())["in_page"])

    async def test_leftovers_are_cleared_without_opening_anything(self):
        await self.on("calm", CALM)
        self.rooms._watching.cancel()
        self.rooms._line._ws.abort()
        await self.framey().clear_left()
        self.assertEqual(
            await self.ask(
                "[!!window.__frameyRooms, document.querySelectorAll('[data-framey-room]').length, steam.said]"
            ),
            [False, 0, ["bye"]],
        )

    # ---------- the ways out ----------

    async def test_turning_the_last_one_off_leaves_no_host_no_line_and_no_question(self):
        """The plugin goes at once. The watch over what it may have left ends by itself."""
        await self.on("calm", CALM)
        await self.rooms.turn_off("calm")
        self.assertEqual(
            await self.ask("[document.querySelectorAll('iframe').length, steam.said]"), [0, ["bye"]]
        )
        await self.until(lambda: self.rooms._line is None)
        self.assertEqual(
            await self.ask(
                "[!!window.__frameyRooms, document.querySelectorAll('[data-framey-room]').length, steam.said]"
            ),
            [False, 0, ["bye"]],
        )
        self.assertEqual(
            [
                t
                for t in asyncio.all_tasks()
                if t is not asyncio.current_task() and "_call" not in repr(t)
            ],
            [],
        )

    async def test_turning_off_a_plugin_that_is_frozen_just_then(self):
        await self.on("calm", CALM)
        await self.on("looper", loops("setTimeout(() => { for (;;); }, 200);"))
        await asyncio.sleep(0.3)
        await self.rooms.turn_off("looper")
        await self.gone("looper")
        self.assertEqual(self.rooms.state()["open"], ["calm"])
        self.assertEqual(await self.ask("__frameyRooms.state().rooms.map(r => r.id)"), ["calm"])

    async def test_closing_framey_takes_everything_out(self):
        await self.on("calm", CALM)
        began = time.monotonic()
        await self.rooms.close()
        self.assertLess(time.monotonic() - began, 2)
        self.assertEqual(
            await self.ask(
                "[!!window.__frameyRooms, document.querySelectorAll('iframe').length, steam.said]"
            ),
            [False, 0, ["bye"]],
        )

    async def test_start_without_plugins_works_when_the_page_is_stuck(self):
        """Framey closes for it. Slow times, so that the watcher has not found the freeze yet."""
        for how in (
            "setTimeout(() => { for (;;); }, 200);",
            "setTimeout(() => { steam.walk.next = steam.walk; steam.go = true; }, 200);",
        ):
            with self.subTest(how):
                framey = self.framey(health.Times(quiet=0))
                self.assertEqual(await self.on("stuck", loops(how), framey), {"on": True})
                await asyncio.sleep(0.5)
                began = time.monotonic()
                await framey.close()
                self.assertLess(time.monotonic() - began, 5.5)
                if "walk" not in how:
                    self.assertEqual(
                        await self.ask(
                            "[!!window.__frameyRooms, document.querySelectorAll('iframe').length]"
                        ),
                        [False, 0],
                    )
                    self.safe = True
                    self.assertEqual(
                        (await self.on("stuck", CALM, self.framey()))["code"], "without plugins"
                    )
                    self.safe = False

    async def test_a_halt_nobody_asked_for_is_ended_at_once(self):
        await self.on("halts", loops("setTimeout(() => { debugger; steam.after = 1; }, 200);"))
        await asyncio.sleep(1)
        self.assertEqual(await self.ask("steam.after"), 1)
        self.assertEqual(self.rooms.state()["open"], ["halts"])

    async def test_a_plugin_that_keeps_failing_loses_its_changes_also_after_a_restart(self):
        await self.on("fails", loops("steam.bad = () => { throw new Error('x'); };"))
        await self.ask(
            "const lent = __frameyRooms.room('fails').lend(steam.bad); lent(); lent(); lent();"
        )
        await self.until(lambda: not self.rooms.answers.may_change_pages("fails"))
        self.assertEqual(self.rooms.state()["open"], ["fails"])

    # ---------- without the debugger ----------

    async def test_without_the_debugger_no_room_opens(self):
        """It could not see whose code is stuck, and would have to cut blindly."""
        real = rooms.Line.open

        async def blind(*how):
            line = await real(*how)
            line.sees = False
            return line

        with mock.patch.object(rooms.Line, "open", blind):
            self.assertEqual((await self.on("calm", CALM))["code"], "unwatched")
        self.assertIsNone(self.rooms._line)
        self.assertEqual(await self.ask("[!!window.__frameyRooms, steam.calm || 0]"), [False, 0])


if __name__ == "__main__":
    unittest.main()
