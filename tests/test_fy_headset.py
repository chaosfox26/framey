"""Plugins hear of sleep, waking, power and the network: real plugin programs, a page and a room, with a made-up bus."""

import asyncio
import pathlib
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

import bus_fixture as made_up
import fy_access
import fy_calls
import fy_headset
import fy_names
from fy_backend_rules import BackendError
from supervisor_fixture import LINUX, SupCase

DIARY = """
import asyncio, framey_api as fy

def note(*words):
    with open(fy.dirs.data / "diary", "a") as f:
        print(*words, file=f)

"""
HEARS = (
    DIARY
    + """
def headset_sleeps():
    note("sleeps")

async def headset_wakes(slept):
    note("wakes", slept)

def headset_power(now):
    note("power", now["plugged"], now["charge"])

def headset_network(online):
    note("network", online)

async def call(method, arg):
    return await fy.headset_state()
"""
)
SLOW = DIARY + "\nasync def headset_sleeps():\n    note('began')\n    await asyncio.sleep(30)\n"
STUCK = "import time\ndef headset_sleeps():\n    time.sleep(3)\n"
WRONG = "def headset_sleeps():\n    raise ValueError('my own mistake')\n"
BAD_START = "def startup():\n    raise ValueError('made up')\n"
GONE_AT_START = "import os\ndef startup():\n    os._exit(3)\n"
GONE_AT_NIGHT = "import os\ndef headset_sleeps():\n    os._exit(3)\n"
SILENT = DIARY + "\ndef startup():\n    note('started')\n"


@LINUX
class Case(SupCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        for name in ("fy_sdk.py", "fy_store.py", "fy_state.py"):  # The real ones, not the stand-in of the harness.
            shutil.copy(HERE.parent / name, self.root / name)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.bus = made_up.MadeUpBus(folder.name)
        await self.bus.start()
        self.addAsyncCleanup(self.leave)
        address = mock.patch.dict("os.environ", DBUS_SYSTEM_BUS_ADDRESS="unix:path=" + self.bus.path)
        address.start()
        self.addCleanup(address.stop)
        host = self.host
        host.supervisor, host.TOKS, host.MODS, self.page = self.sup, {}, {}, []
        host.sender = mock.Mock(core="core-1")
        host.ui_sender = lambda: host.sender
        host.guest = lambda pid: pid == "mine"
        host.headset_changed = lambda: fy_headset.headset_changed(host)
        host.mono = time.monotonic
        host.hostcalls["headset"] = lambda pid, arg: fy_headset.hostcall(host, pid, arg)

        async def notify_page(plugin, name, payload):
            self.page.append((plugin, name, payload))

        host.notify_page = notify_page

    async def leave(self):
        await fy_headset.shutdown(self.host)
        await self.bus.end()
        self.bus.close_locks()

    def write(self, pid, text, **backend):
        self.reg(pid, "ok", **backend)
        (self.root / "plugins" / pid / "backend.py").write_text(text)

    async def run_plugin(self, pid, text, **backend):
        self.write(pid, text, **backend)
        self.assertTrue(await self.sup.early(pid))

    def diary(self, pid):
        path = self.data_dir(pid) / "diary"
        return path.read_text().splitlines() if path.exists() else []

    @property
    def headset(self):
        return fy_headset._of(self.host)

    async def listens(self, rules=2):
        await self.until(lambda: len(self.bus.rules) >= rules and self.headset.ear.facts["sleep"])
        await self.until(lambda: "sleep" not in self.headset.ear.wanted or self.bus.held())

    async def ask(self, method, pid, **arg):
        return await fy_headset.METHODS[method](self.host, {**arg, "pid": pid})


class ProgramTests(Case):
    async def test_nobody_asks_and_no_connection_is_there(self):
        await self.run_plugin("silent", SILENT)
        await asyncio.sleep(0.1)
        self.assertEqual(self.bus.opened, 0)
        self.assertNotIn(self.host, fy_headset._HOSTS)

    async def test_a_running_plugin_hears_everything_it_has_a_function_for(self):
        await self.run_plugin("all", HEARS)
        await self.listens(6)
        await self.bus.sleep(True)
        await self.until(lambda: self.diary("all") == ["sleeps"])
        await self.bus.sleep(False)
        await self.until(lambda: self.diary("all") == ["sleeps", "wakes 0"])
        await self.bus.power(OnBattery=0)
        await self.until(lambda: "power True 71" in self.diary("all"))
        await self.bus.network(20)
        await self.until(lambda: "network False" in self.diary("all"))
        self.assertEqual(
            await self.sup.call("all", "ask", None),
            {"sleep": True, "plugged": True, "charge": 71, "online": False},
        )

    async def test_the_connection_ends_with_the_plugin(self):
        await self.run_plugin("all", HEARS)
        await self.listens(6)
        await self.sup.stop("all", "disable")
        self.sup.forget("all")
        await self.until(lambda: not self.bus.lines and self.bus.held() == 0)
        self.assertIsNone(self.headset.ear.task)

    async def test_a_plugin_that_takes_too_long_holds_up_nobody(self):
        await self.run_plugin("slow", SLOW)
        await self.run_plugin("all", HEARS)
        await self.listens(6)
        await self.bus.sleep(True)
        await self.until(lambda: self.bus.held() == 0)  # Long before the slow one is done, which takes 30 seconds.
        self.assertLess(fy_headset.IN_TIME, fy_headset.fy_headset_ear.HOLD)
        self.assertEqual((self.diary("slow"), self.diary("all")), (["began"], ["sleeps"]))
        self.assertEqual(self.state("slow"), "ready")

    async def test_a_plugin_that_blocks_or_fails_holds_up_nobody(self):
        await self.run_plugin("stuck", STUCK)
        await self.run_plugin("wrong", WRONG)
        await self.listens()
        await self.bus.sleep(True)
        await self.until(lambda: self.bus.held() == 0)
        await self.bus.sleep(False)
        await self.until(lambda: self.bus.held() == 1)
        self.assertEqual(self.state("wrong"), "ready")

    async def test_a_plugin_turned_off_in_the_middle_ends_the_waiting(self):
        await self.run_plugin("slow", SLOW)
        await self.listens()
        self.headset.ear.hold = 1000
        limit = mock.patch.object(fy_headset, "IN_TIME", 1000)
        limit.start()
        self.addCleanup(limit.stop)
        await self.bus.sleep(True)
        await self.until(lambda: self.diary("slow") == ["began"])
        self.sup.forget("slow", "disable")
        await self.until(lambda: self.bus.held() == 0)

    async def test_ten_plugins_share_one_connection_and_one_lock(self):
        for number in range(2):  # Two programs and eight pages.
            await self.run_plugin("all%d" % number, HEARS)
        for number in range(8):
            self.host.TOKS["t%d" % number] = "page%d" % number
            await self.ask("headset_listen", "page%d" % number, kinds=["sleep", "wake"])
        await self.listens(6)
        await self.until(lambda: self.bus.held() == 1)
        self.assertEqual(self.bus.opened, 1)
        self.headset.ear.hold = 1000
        with mock.patch.object(fy_headset, "IN_TIME", 1000):
            await self.bus.sleep(True)
            await self.until(lambda: len(self.page) == 8)
        for _, _, news in self.page:
            await self.ask("headset_heard", news["to"], number=news["number"])
        await self.until(lambda: self.bus.held() == 0)
        for number in range(2):
            self.assertEqual(self.diary("all%d" % number), ["sleeps"])

    async def test_a_resting_plugin_is_started_when_the_headset_wakes(self):
        self.write("rests", HEARS, start_on_wake=True)
        self.write("stays", HEARS)
        await self.listens()
        await self.bus.sleep(True)
        await self.bus.sleep(False)
        await self.until(lambda: self.diary("rests") == ["wakes 0"])
        self.assertEqual((self.state("rests"), self.state("stays")), ("ready", "stopped"))

    async def test_without_room_a_resting_plugin_is_not_started(self):
        self.write("rests", HEARS, start_on_wake=True)
        await self.listens()
        with mock.patch.object(self.sup, "holders", return_value=["others"]):
            await self.bus.sleep(True)
            await self.bus.sleep(False)
            await asyncio.sleep(0.3)
        self.assertEqual(self.state("rests"), "stopped")

    async def test_the_log_does_not_say_when_somebody_slept(self):
        await self.run_plugin("wrong", WRONG)
        await self.listens()
        before = list(self.host.logged)
        await self.bus.sleep(True)
        await self.bus.sleep(False)
        await self.until(lambda: self.bus.held() == 1)
        self.assertEqual(self.host.logged, before)

    async def test_nor_when_a_plugin_fails_at_that_moment(self):
        self.write("bad", BAD_START, start_on_wake=True)
        self.write("gone", GONE_AT_START, start_on_wake=True)
        await self.run_plugin("night", GONE_AT_NIGHT)
        await self.listens()
        before = list(self.host.logged)
        await self.bus.sleep(True)
        await self.until(lambda: self.state("night") == "crashed")
        await self.bus.sleep(False)
        await self.until(lambda: self.state("bad") == "failed" and self.state("gone") == "crashed")
        self.assertEqual(self.host.logged, before)
        # Whoever looks at the plugin still sees what went wrong,
        self.assertIn("made up", self.sup.status()["bad"]["last_error"]["message"])
        self.assertIn("code 3", self.sup.status()["gone"]["last_error"]["message"])
        # and at every other time the log says it, as before.
        self.write("another", GONE_AT_START)
        with self.assertRaises(BackendError):
            await self.sup.early("another")
        self.assertEqual(len(self.host.logged), len(before) + 1)

    async def test_nor_does_the_report(self):
        self.write("rests", HEARS, start_on_wake=True)
        await self.listens()
        await self.bus.sleep(True)
        await self.bus.sleep(False)
        await self.until(lambda: self.diary("rests") == ["wakes 0"])
        self.assertIsNone(self.sup.status()["rests"]["last_used"])
        await self.sup.call("rests", "ask", None)
        self.assertIsNotNone(self.sup.status()["rests"]["last_used"])

    async def test_without_the_part_a_plugin_still_starts(self):
        def gone():
            raise AttributeError("fy_headset unavailable")

        self.host.headset_changed = gone
        await self.run_plugin("all", HEARS)
        self.assertEqual(self.state("all"), "ready")


class PageTests(Case):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.host.TOKS["token"] = "lamp"

    async def test_a_page_hears_and_sleep_waits_for_its_answer(self):
        self.assertEqual(await self.ask("headset_listen", "lamp", kinds=["sleep"]), {"ok": True})
        await self.listens()
        await self.until(lambda: self.bus.held() == 1)
        await self.bus.sleep(True)
        await self.until(lambda: self.page)
        plugin, name, news = self.page[0]
        self.assertEqual(
            (plugin, name, news["to"], news["kind"]), ("_core", "headset", "lamp", "sleep")
        )
        await self.ask("headset_heard", "clock", number=news["number"])  # Somebody else's word.
        await asyncio.sleep(0.05)
        self.assertEqual(self.bus.held(), 1)
        await self.ask("headset_heard", "lamp", number=news["number"])
        await self.until(lambda: self.bus.held() == 0)

    async def test_a_page_that_wants_nothing_more_or_is_gone(self):
        async def listen():
            await self.ask("headset_listen", "lamp", kinds=["wake"])
            await self.until(lambda: self.bus.lines)

        async def ended():
            await self.until(lambda: not self.bus.lines)

        await listen()
        await self.ask("headset_listen", "lamp", kinds=[])
        await ended()
        await listen()
        self.host.sender = None  # The window closed.
        fy_headset.invalidate(self.host)
        await ended()
        self.host.sender = mock.Mock(core="core-2")
        await listen()
        del self.host.TOKS["token"]  # It was turned off.
        fy_headset.invalidate(self.host, "lamp")
        await ended()

    async def test_a_grant_that_is_renewed_does_not_deafen_a_page_that_is_still_there(self):
        await self.ask("headset_listen", "lamp", kinds=["wake"])
        await self.until(lambda: self.bus.lines)
        for only in (None, "lamp"):  # The second: its program is started anew, and its page stays as it is.
            fy_headset.invalidate(self.host, only)
            await asyncio.sleep(0.1)
            self.assertTrue(self.bus.lines)

    async def test_a_room_hears_while_it_is_open(self):
        said, open_rooms = [], ["lamp"]
        self.host.MODS["fy_rooms"] = mock.Mock(
            there=lambda host: open_rooms, tell=lambda host, *what: said.append(what)
        )
        await self.ask("headset_listen", "lamp", kinds=["wake"], room=True)
        await self.listens()
        await self.bus.sleep(True)
        await self.bus.sleep(False)
        await self.until(lambda: said)
        self.assertEqual(said[0][:2], ("lamp", "framey headset"))
        self.assertEqual(said[0][2]["value"], 0)
        open_rooms.clear()
        fy_headset.invalidate(self.host, "lamp")
        await self.until(lambda: not self.bus.lines)

    async def test_wrong_wishes_are_refused(self):
        for kinds in (None, "sleep", ["dreams"], [["sleep"]]):
            out = await self.ask("headset_listen", "lamp", kinds=kinds)
            self.assertEqual(out["code"], "invalid_arguments")
        self.assertEqual(self.bus.opened, 0)

    async def test_the_state_is_asked_once_for_many(self):
        answers = await asyncio.gather(*(self.ask("headset_state", "lamp") for _ in range(9)))
        self.assertEqual(answers[0]["charge"], 71)
        self.assertEqual(self.bus.opened, 1)

    async def test_an_answer_from_before_the_news_is_not_given_again(self):
        await self.ask("headset_state", "lamp")
        await fy_headset._of(self.host).news("wake", None)  # Its clock stood still in the night.
        await self.ask("headset_state", "lamp")
        self.assertEqual(self.bus.opened, 2)

    async def test_the_state_without_a_bus(self):
        nowhere = "unix:path=" + self.bus.path + "-nowhere"
        with mock.patch.dict("os.environ", DBUS_SYSTEM_BUS_ADDRESS=nowhere):
            state = await self.ask("headset_state", "lamp")
        self.assertEqual(state, {"sleep": False, "plugged": None, "charge": None, "online": None})


class PlayTests(Case):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        night = mock.patch.object(fy_headset, "NIGHT", 0)
        night.start()
        self.addCleanup(night.stop)

    async def play(self, pid):
        return await fy_headset.headset_play(self.host, pid)

    async def test_only_the_plugin_in_the_test_room_hears_the_play(self):
        await self.run_plugin("mine", HEARS)
        await self.run_plugin("other", HEARS)
        out = await self.play("mine")
        self.assertEqual((out["ok"], out["sleep"]["heard"], out["sleep"]["error"]), (True, 1, ""))
        self.assertEqual(self.diary("mine"), ["sleeps", "wakes 3600"])
        self.assertEqual(self.diary("other"), [])

    async def test_a_mistake_and_slowness_are_said(self):
        await self.run_plugin("mine", WRONG)
        self.assertIn("my own mistake", (await self.play("mine"))["sleep"]["error"])
        await self.sup.stop("mine")
        await self.run_plugin("mine", SLOW)
        out = (await self.play("mine"))["sleep"]
        self.assertEqual((out["error"], out["late"]), ("It took longer than 0.8 seconds", True))

    async def test_nothing_to_play(self):
        await self.run_plugin("mine", SILENT)
        self.assertEqual((await self.play("mine"))["code"], "nothing_there")
        self.assertEqual((await self.play("other"))["code"], "not_open")
        self.assertEqual((await self.play(None))["code"], "not_open")


class PlaceTests(unittest.TestCase):
    def test_who_may_ask(self):
        asked = {"headset_state", "headset_listen", "headset_heard"}
        self.assertLessEqual(asked, fy_access.SCOPED)
        self.assertNotIn("headset_play", fy_access.SCOPED)
        for name in fy_headset.METHODS:
            self.assertEqual(fy_calls.OWNER[name], "fy_headset")
        self.assertEqual(fy_names.LENT["headset_changed"], "fy_headset")


if __name__ == "__main__":
    unittest.main()
