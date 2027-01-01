"""The service's half of rooms, without a browser: the watcher's real waits, what is kept on disk, and refusals.

The watcher runs here on a clock that jumps, so a minute costs nothing. How a real page behaves is tested in
test_decky_rooms_watcher.py."""

import asyncio
import json
import os
import selectors
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import steam_standin as standin  # noqa: E402
import fy_rooms  # noqa: E402
from decky_runtime import runtime  # noqa: E402
from decky_runtime.steam import decky_plugins  # noqa: E402
from inside_steam import answers, health, line, ready, rooms, words  # noqa: E402


class Jumping(selectors.DefaultSelector):
    """Where a loop would wait, its clock jumps."""

    now = 1000.0

    def select(self, timeout=None):
        found = super().select(0)
        if not found and timeout:
            self.now += timeout
        return found


def jump(test):
    """Run a test on a clock that jumps instead of waiting."""

    def run(self):
        clock = Jumping()
        loop = asyncio.SelectorEventLoop(clock)
        loop.time = lambda: clock.now
        try:
            loop.run_until_complete(asyncio.wait_for(test(self, clock), 5000))
        finally:
            for task in asyncio.all_tasks(loop):
                task.cancel()
            loop.run_until_complete(asyncio.sleep(0))
            loop.close()

    return run


class FakeClock:
    def __init__(self, clock):
        self._clock, self.sleeps = clock, []  # Moments at which the headset sleeps

    def now(self):
        return round(self._clock.now, 3)

    async def wait(self, seconds, early):
        try:
            await asyncio.wait_for(early.wait(), seconds)
        except asyncio.TimeoutError:
            pass
        return bool(self.sleeps) and self.now() >= self.sleeps[0] and bool(self.sleeps.pop(0))


class FakeLine:
    """Steam's page: stuck between two moments, in the code that `running` names, the newest first. A name with
    a "+" is of a function that comes back at once when it is told to finish."""

    def __init__(self, clock, running=(), stuck=(1e18, 1e18), obeys=True, draws=True, mends=True):
        self.clock, self.running, self.stuck, self.obeys = clock, list(running), stuck, obeys
        self.draws, self.mends, self.sees, self.did, self.asked = draws, mends, True, [], []
        self.open, self.replaced = [], 1e18  # When a new page took this one's place, unseen
        self.halted = None

    def busy(self):
        return self.stuck[0] <= self.clock.now < self.stuck[1]

    async def start(self, code, **more):
        future = asyncio.get_running_loop().create_future()
        kind = (
            "drop" if ".drop(" in code else "pulse" if ".pulse()" in code else code.split(".")[-1]
        )
        self.did.append((kind, round(self.clock.now - 1000)))
        if kind == "drop":
            self.dropped = code
            future.set_result(1)
        else:
            self.open.append(
                (future, {"pulse": 7, "draws()": self.draws}.get(kind), self.clock.now)
            )
            asyncio.ensure_future(self.settle())
        return future

    async def settle(self):
        while self.busy():
            await asyncio.sleep(0.1)
        for future, value, asked in self.open:
            if not future.done() and not asked < self.replaced <= self.clock.now:
                future.set_result(value if self.clock.now < self.replaced else 0)
        self.open = [it for it in self.open if not it[0].done()]

    async def send(self, method, params=None):
        self.did.append((method.split(".")[1], round(self.clock.now - 1000)))
        if method == "Runtime.terminateExecution" and self.mends:
            self.stuck = (1e18, 1e18)

    async def go_on(self):
        self.halted = None
        self.did.append(("go on", round(self.clock.now - 1000)))

    async def halt(self, limit):
        if self.halted is None:
            self.did.append(("halt", round(self.clock.now - 1000)))
            if not self.obeys:
                await asyncio.sleep(limit)
                return None
            self.halted = self.running if self.busy() else ["steam"]
        return self.halted

    async def finish_newest(self, asked, limit):
        running, self.halted = self.halted, None
        if self.busy() and running[0].endswith("+") and len(running) > 1:
            self.halted = running[1:]
        elif self.busy():
            await asyncio.wait([asked], timeout=limit)
        elif not asked.done():
            self.halted = ["steam"]
        return self.halted

    async def comes_to_end(self, asked, limit):
        self.halted = None
        await asyncio.wait([asked], timeout=limit)
        return False

    def owners(self):
        return [None if it == "steam" else it.rstrip("+") for it in self.halted or ()]

    def began(self):
        return self.owners()[-1]


class SlowToHalt(FakeLine):
    """Busy with its own work. The halt takes hold only after that, in the first code that runs: a plugin's timer."""

    async def halt(self, limit):
        if self.halted is None:
            self.did.append(("halt", round(self.clock.now - 1000)))
            while self.busy():
                await asyncio.sleep(0.1)
            await asyncio.sleep(0.2)
            self.halted = ["innocent"]
        return self.halted


class Watcher(unittest.TestCase):
    def watch(self, clock, page, age=1e9, seconds=300, sleeps=(), left=False):
        async def run():
            heard = []

            async def told(what, plugin):
                heard.append((what, plugin, round(clock.now - 1000)) if what != "news" else None)
                self.empty |= what in ("stopped", "all")

            self.empty = False
            mine = FakeClock(clock)
            mine.sleeps = [1000 + at for at in sleeps]
            watcher = health.Watcher(
                page, '"x"', told, empty=lambda: self.empty, clock=mine, page_age=age
            )
            watcher.left = left
            job = asyncio.ensure_future(watcher.watch())
            await asyncio.wait([job], timeout=seconds)
            if not job.done():
                job.cancel()
                await asyncio.wait([job])
                return [it for it in heard if it], None
            return [it for it in heard if it], job.result()

        return run()

    @jump
    async def test_at_rest_one_question_every_30_seconds_and_nothing_else(self, clock):
        page = FakeLine(clock)
        self.assertEqual(await self.watch(clock, page, seconds=100), ([], None))
        self.assertEqual(page.did, [("pulse", 0), ("pulse", 30), ("pulse", 60), ("pulse", 90)])

    @jump
    async def test_a_plugins_freeze_ends_within_37_seconds_and_in_the_right_order(self, clock):
        page = FakeLine(clock, ["steam+", "guilty"], (1001, 1e17))
        heard, _ = await self.watch(clock, page, seconds=50)
        self.assertEqual(heard, [("stopped", "guilty", 37)])
        self.assertEqual(
            [it for it, _ in page.did],
            ["pulse", "pulse", "halt", "halt", "halt", "drop", "terminateExecution", "go on"]
            + ["pulse", "raise()", "draws()"],
        )
        self.assertIn('drop(["guilty"], false)', page.dropped)

    @jump
    async def test_after_a_freeze_it_keeps_watch_for_five_minutes(self, clock):
        page = FakeLine(clock, ["guilty"], (1001, 1e17))
        _, ended = await self.watch(clock, page, seconds=1000)
        self.assertEqual(ended, "emptied")
        self.assertEqual([page.did[-1][0], page.did[-1][1] // 10], ["pulse", 33])

    @jump
    async def test_an_answer_that_came_before_the_halt_took_hold_blames_nobody(self, clock):
        page = SlowToHalt(clock, (), (1029, 1036.5))
        self.assertEqual(await self.watch(clock, page, seconds=100), ([], None))
        self.assertNotIn("terminateExecution", [it for it, _ in page.did])

    @jump
    async def test_two_plugins_in_question_name_nobody(self, clock):
        for running, said in (
            (["called+", "guilty"], ("stopped", "guilty", 37)),
            (["inner", "outer"], ("all", None, 37)),
        ):
            clock.now = 1000.0
            page = FakeLine(clock, running, (1001, 1e17))
            self.assertEqual((await self.watch(clock, page, seconds=60))[0], [said])

    @jump
    async def test_steams_work_that_a_plugin_asked_for_is_not_cut(self, clock):
        page = FakeLine(clock, ["steam", "asker"], (1001, 1060))
        self.assertEqual(await self.watch(clock, page, seconds=100), ([], None))
        self.assertNotIn("terminateExecution", [it for it, _ in page.did])

    @jump
    async def test_the_blunt_stop_only_when_a_room_was_closed_before(self, clock):
        for left, said in ((False, ["silent"]), (True, ["silent", "all"])):
            clock.now = 1000.0
            page = FakeLine(clock, (), (1001, 1e17), obeys=False)
            heard, _ = await self.watch(clock, page, seconds=250, left=left)
            self.assertEqual([it for it, _, _ in heard], said)

    @jump
    async def test_steam_busy_for_40_seconds_is_never_stopped(self, clock):
        page = FakeLine(clock, ["steam"], (1001, 1070))
        self.assertEqual(await self.watch(clock, page, seconds=100), ([], None))
        self.assertNotIn("terminateExecution", [it for it, _ in page.did])
        self.assertEqual([at for it, at in page.did if it == "halt"], [35, 45, 55, 65])

    @jump
    async def test_the_last_resort_comes_a_minute_after_the_first_halt(self, clock):
        page = FakeLine(clock, ["steam"], (1001, 1e17))
        heard, ended = await self.watch(clock, page, seconds=500)
        self.assertEqual((heard, ended), ([("all", None, 95)], "emptied"))
        self.assertTrue(page.dropped.endswith(".drop(undefined, false)"))

    @jump
    async def test_still_stuck_after_the_last_resort(self, clock):
        page = FakeLine(clock, ["steam"], (1001, 1e17), mends=False)
        heard, _ = await self.watch(clock, page)
        self.assertEqual([it for it, _, _ in heard], ["all", "stuck"])

    @jump
    async def test_a_page_that_does_not_even_halt_is_left_alone(self, clock):
        page = FakeLine(clock, (), (1001, 1200), obeys=False)
        heard, _ = await self.watch(clock, page, seconds=250)
        self.assertEqual([it for it, _, _ in heard], ["silent", "answers"])
        self.assertNotIn("terminateExecution", [it for it, _ in page.did])

    @jump
    async def test_a_page_that_was_replaced_unseen_is_gone_and_nobody_is_blamed(self, clock):
        page = FakeLine(clock, (), (1001, 1050), obeys=False)
        page.replaced = 1050
        heard, ended = await self.watch(clock, page)
        self.assertEqual(([it for it, _, _ in heard], ended), (["silent"], "gone"))

    @jump
    async def test_steam_that_no_longer_draws(self, clock):
        page = FakeLine(clock, ["guilty"], (1001, 1e17), draws=False)
        self.assertEqual(
            [it for it, _, _ in (await self.watch(clock, page))[0]], ["stopped", "no drawing"]
        )

    @jump
    async def test_steam_that_answers_only_long_after_the_stop_is_asked_the_same(self, clock):
        page = FakeLine(clock, ["guilty"], (1001, 1042), draws=False, mends=False)
        heard = [it for it, _, _ in (await self.watch(clock, page))[0]]
        self.assertEqual((heard[0], heard[-1]), ("stopped", "no drawing"))

    @jump
    async def test_after_waking_and_loading_the_answer_may_take_15_seconds(self, clock):
        for age, sleeps, at in ((0, (), 17), (1e9, (30,), 77)):
            clock.now = 1000.0
            page = FakeLine(clock, ["guilty"], (1000 if not sleeps else 1031, 1e17))
            heard, _ = await self.watch(clock, page, age=age, sleeps=sleeps)
            self.assertEqual(heard, [("stopped", "guilty", at if not sleeps else heard[0][2])])
            if sleeps:  # Asked right on waking at 30, which was fine; the next, at 60, waits 15. Being certain takes two.
                self.assertEqual(heard[0][2], at)

    @jump
    async def test_the_last_resort_waits_until_the_first_minute_is_over(self, clock):
        page = FakeLine(clock, ["steam"], (1000, 1e17))
        heard, _ = await self.watch(clock, page, age=0)
        self.assertGreaterEqual(heard[0][2], 75)


class TheClock(unittest.TestCase):
    def test_it_waits_wakes_early_and_notices_sleep(self):
        async def run():
            clock, early = health.Clock(), asyncio.Event()
            began = time.monotonic()
            self.assertFalse(await clock.wait(0.2, early))
            self.assertGreater(time.monotonic() - began, 0.19)
            early.set()
            await clock.wait(30, early)
            self.assertLess(time.monotonic() - began, 5)
            with mock.patch.object(clock, "slept", side_effect=(10.0, 400.0)):
                self.assertTrue(await clock.wait(0.01, asyncio.Event()))
            files = len(os.listdir("/proc/self/fd"))
            for _ in range(20):
                await clock.wait(0.001, asyncio.Event())
            self.assertEqual(len(os.listdir("/proc/self/fd")), files)

        asyncio.run(run())


def plugin(pid="clock", uses=("Your games",), helper=False):
    return rooms.Plugin(pid, "Clock", uses, helper, None)


class Answers(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "decky-rooms.json"

    def kept(self):
        return answers.Answers(self.file)

    def test_nobody_said_yes_until_somebody_did_and_only_to_what_was_asked(self):
        self.assertFalse(self.kept().agreed(plugin()))
        self.kept().agree(plugin())
        self.assertTrue(self.kept().agreed(plugin()))
        self.assertFalse(self.kept().agreed(plugin("other")))
        self.assertFalse(
            self.kept().agreed(plugin(uses=("Your games", "Your friends"))), "it asks for more now"
        )
        self.assertFalse(self.kept().agreed(plugin(helper=True)))
        self.kept().forget("clock")
        self.assertFalse(self.kept().agreed(plugin()))

    def test_a_damaged_file_means_nobody_said_yes(self):
        for text in (
            "{",
            "[]",
            '{"plugins": 5, "changes_off": "x", "in_page": []}',
            '{"plugins": {"clock": 1}}',
        ):
            with self.subTest(text):
                self.file.write_text(text)
                self.assertFalse(self.kept().agreed(plugin()))
                self.assertTrue(self.kept().may_change_pages("clock"))
        self.file.write_text("{")
        self.assertEqual(self.kept().in_page, 0, "something may still be in Steam's page")

    def test_a_full_disk_does_not_end_the_watcher(self):
        said, mine = [], answers.Answers(self.file, lambda *it: said.append(it))
        with mock.patch.object(
            answers.fy_store, "write_json_atomic", side_effect=OSError(28, "full")
        ):
            mine.agree(plugin())
        self.assertTrue(mine.agreed(plugin()))
        self.assertEqual(len(said), 1)

    def test_lost_pages(self):
        broke, mine = [], self.kept()
        mine.set_in_page(5000)
        count = lambda since: sum(at > since for at in broke)  # noqa: E731
        broke += [4990, 5100]
        mine.lost_page(count, 5160)
        self.assertTrue(mine.may_change_pages("x"), "one break, and one before any room was open")
        broke.append(5900)
        mine.lost_page(count, 5960)
        self.assertTrue(mine.may_change_pages("x"), "two, but not within ten minutes")
        broke.append(6000)
        mine.lost_page(count, 6060)
        self.assertEqual((self.kept().may_change_pages("x"), self.kept().rooms_off), (False, False))
        broke.append(6100)
        mine.lost_page(count, 6160)
        self.assertFalse(self.kept().rooms_off, "counted anew since the changes went")
        broke.append(6200)
        mine.lost_page(count, 6260)
        self.assertTrue(self.kept().rooms_off)
        mine.allow_again()
        self.assertEqual((self.kept().may_change_pages("x"), self.kept().rooms_off), (True, False))

    def test_when_nobody_counts_it_gets_more_careful(self):
        mine = self.kept()
        mine.set_in_page(5000)
        mine.lost_page(lambda since: None, 5100)
        self.assertFalse(mine.may_change_pages("x"))
        mine.lost_page(lambda since: None, 5200)
        self.assertTrue(mine.rooms_off)


class Refusals(unittest.IsolatedAsyncioTestCase):
    def framey(self, **more):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.log, self.dialled = [], 0

        async def tabs():
            self.dialled += 1
            return []

        host = standin.Host(
            CONF=Path(folder.name) / "framey.json",
            safe=lambda: False,
            MODS={},
            tabs=tabs,
            log=lambda *it: self.log.append(it),
        )
        return rooms.Rooms(host, kinds=lambda name: decky_plugins, **more)

    async def test_no_room_opens_for_anybody_in_this_version(self):
        self.assertIs(ready.READY, False)
        framey = self.framey()
        framey.agree(plugin())
        said = await framey.turn_on(plugin())
        self.assertEqual((said["on"], said["code"], self.dialled), (False, "not ready", 0))

    async def test_the_question_comes_first(self):
        framey = self.framey(ready=True)
        ask = (await framey.turn_on(plugin(helper=True)))["ask"]
        self.assertEqual(
            (ask["title"], ask["may"]), ("Clock", "It may use Your games and your files.")
        )
        self.assertEqual(self.dialled, 0, "nothing touched Steam before the yes")

    async def test_safe_mode_and_a_missing_page(self):
        framey = self.framey(ready=True)
        framey.agree(plugin())
        self.assertEqual((await framey.turn_on(plugin()))["code"], "no page")
        framey.host.safe = lambda: True
        self.assertEqual((await framey.turn_on(plugin()))["code"], "without plugins")

    async def test_what_froze_steam_is_not_turned_on_by_itself(self):
        framey = self.framey(ready=True)
        framey.agree(plugin())
        framey.answers.turned_off(["clock"], "froze")
        self.assertEqual((await framey.turn_on(plugin(), person=False))["code"], "froze")
        self.assertEqual(
            (await framey.turn_on(plugin()))["code"], "no page", "a person may try again"
        )

    async def test_a_watcher_that_fails_takes_every_room_along(self):
        framey = self.framey(ready=True)
        framey.agree(plugin())
        framey._wanted["clock"] = plugin()
        did = []

        async def close():
            did.append("line closed")

        async def fail():
            raise RuntimeError("a mistake of ours")

        async def start(code, **more):
            did.append(code)
            answer = asyncio.get_running_loop().create_future()
            answer.set_result(True)
            return answer

        framey._line = types.SimpleNamespace(start=start, close=close, halted=None)
        framey._watcher = types.SimpleNamespace(watch=fail)
        await framey._watch(framey._watcher)
        self.assertEqual(
            did, ["window.__frameyRooms?.close()", "!window.__frameyRooms", "line closed"]
        )
        self.assertIn("could not keep watch", framey.why_off(plugin()))
        self.assertNotIn("a mistake of ours", str(self.log))

    async def test_every_reason_has_words(self):
        for code in words.WHY:
            said = words.why(code, "Clock", "hydrateRoot")
            self.assertNotIn("{", said)


class Bare:
    """The little of Framey that fy_rooms and Decky's part ask for."""

    MODS = {"fy_rooms": fy_rooms}

    def use(self, name):
        decky = types.SimpleNamespace(handle_of=lambda host: types.SimpleNamespace(entry=runtime))
        return {**self.MODS, "fy_decky_runtime": decky}.get(name)

    def manifests(self):
        return []


class TheWayIn(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)

        class Host(Bare):
            CONF, log = Path(folder.name) / "framey.json", mock.Mock()

        self.host, self.file = Host(), Path(folder.name) / "decky-rooms.json"

    async def test_without_rooms_nothing_of_this_is_loaded(self):
        code = (
            "import asyncio, pathlib, sys, types\n"
            "import fy_rooms\n"
            "from decky_runtime import runtime\n"
            "decky = types.SimpleNamespace(handle_of=lambda host: types.SimpleNamespace(entry=runtime))\n"
            "class H:\n"
            "    CONF, MODS = pathlib.Path('/nowhere/framey.json'), {'fy_rooms': fy_rooms}\n"
            "    use = lambda self, name: {'fy_rooms': fy_rooms, 'fy_decky_runtime': decky}.get(name)\n"
            "    manifests = lambda self: []\n"
            "async def main():\n"
            "    h = H()\n"
            "    await fy_rooms.startup(h); await runtime.startup(h); await fy_rooms.follow(h)\n"
            "    await runtime.shutdown(h); await fy_rooms.shutdown(h)\n"
            "asyncio.run(main())\n"
            "print([m for m in sys.modules if 'steam.' in m and not m.startswith('fy_')])"
        )
        done = await asyncio.create_subprocess_exec(
            sys.executable, "-B", "-c", code, cwd=ROOT, stdout=asyncio.subprocess.PIPE
        )
        self.assertEqual(
            (await done.communicate())[0].decode().strip(), "['inside_steam.ready']"
        )

    async def test_the_end_of_framey_closes_the_rooms_and_goes_on_if_that_fails(self):
        mine = fy_rooms.rooms(self.host)
        self.assertIs(fy_rooms.rooms(self.host), mine)
        with mock.patch.object(type(mine), "close", side_effect=OSError) as close:
            await fy_rooms.shutdown(self.host)
        close.assert_called_once()
        self.host.log.assert_called_once()

    async def test_the_end_of_decky_support_takes_only_decky_plugins_out(self):
        mine = fy_rooms.rooms(self.host)
        for pid, kind in (("clock", "decky"), ("lamp", "framey")):
            mine._wanted[pid] = rooms.Plugin(pid, pid, (), False, kind=kind)
        with mock.patch.object(mine, "turn_off", new=mock.AsyncMock()) as off:
            await runtime.shutdown(self.host)
            off.assert_awaited_once_with("clock")
        await fy_rooms.shutdown(self.host)

    async def test_a_crash_before_is_cleared_up_at_the_start_without_waiting(self):
        self.file.write_text('{"in_page": 5}')
        with mock.patch.object(rooms.Rooms, "clear_left", new=mock.AsyncMock()) as clear:
            await fy_rooms.startup(self.host)
            await asyncio.sleep(0)
            clear.assert_awaited_once()
        await fy_rooms.shutdown(self.host)


class ALine(unittest.IsolatedAsyncioTestCase):
    """What the browser says, played from a list."""

    async def asyncSetUp(self):
        self.said, self.sent = asyncio.Queue(), []

        async def send(message):
            self.sent.append(message["method"])

        async def shut(_):
            pass

        ws = types.SimpleNamespace(recv=self.said.get, send=send, abort=lambda: None, w=None)
        self.line = line.Line(ws, shut)
        self.addAsyncCleanup(self.line.close)

    async def tell(self, method, **params):
        self.said.put_nowait(json.dumps({"method": method, "params": params}))
        await asyncio.sleep(0.01)

    async def script(self, number, frame, url=""):
        await self.tell(
            "Debugger.scriptParsed",
            scriptId=number,
            url=url,
            executionContextAuxData={"frameId": frame},
        )

    async def test_whose_code_it_is(self):
        await self.script("1", "STEAM", "library.js")
        await self.script("2", "A", "framey-room/clock/start.js")
        await self.script("3", "A")
        await self.script("4", "A", "framey-room/other/start.js")
        self.assertEqual(self.line.owners(), [])
        self.line.halted = list("1234")
        self.assertEqual(self.line.owners(), [None, "clock", "clock", "clock"])
        await self.script("3", "STEAM")
        self.assertEqual(self.line.owners()[2], None, "a new page used the number again")

    async def test_finishing_a_function_says_what_runs_after_it_or_that_it_did_not_end(self):
        asked = asyncio.get_running_loop().create_future()
        wait = asyncio.ensure_future(self.line.finish_newest(asked, 5))
        await asyncio.sleep(0.01)
        await self.tell("Debugger.resumed")
        await self.tell("Debugger.paused", callFrames=[{"location": {"scriptId": "9"}}])
        self.assertEqual((await wait, self.line.halted), (["9"], ["9"]))
        self.assertIsNone(await self.line.finish_newest(asked, 0.01))
        self.assertIsNone(self.line.halted)
        await self.tell("Debugger.paused", callFrames=[])
        self.assertEqual(
            self.sent, ["Debugger.stepOut"] * 2 + ["Debugger.resume"], "too late: ended at once"
        )

    async def test_a_late_halt_is_ended_and_a_lost_line_ends_every_wait(self):
        await self.tell("Debugger.paused", callFrames=[])
        self.assertEqual(self.sent, ["Debugger.resume"])
        waits = [asyncio.ensure_future(it) for it in (self.line.run("1"), self.line.halt(5))]
        await asyncio.sleep(0.01)
        self.said.put_nowait(None)
        for wait in waits:
            with self.assertRaises(line.Closed):
                await asyncio.wait_for(wait, 1)

    async def test_what_the_page_says_when_it_fails_is_not_passed_on(self):
        wait = asyncio.ensure_future(self.line.run("1"))
        await asyncio.sleep(0.01)
        self.said.put_nowait(
            json.dumps({"id": 1, "result": {"exceptionDetails": {"text": "Invented Game"}}})
        )
        with self.assertRaises(ValueError) as caught:
            await wait
        self.assertNotIn("Invented", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
