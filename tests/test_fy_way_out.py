"""Steam's page breaks again and again once the plugins run: Framey starts without them, and says so."""

import asyncio
import json
import os
import pathlib
import sys
import time
import types
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

ADDRESS = "https://steamloopback.host/x?vrOverlayKey=valve.steam.gamepadui.main"


class SteamPage(H.PluginPage):
    """One load of Steam's main page. It remembers what Framey put in, as a real page does."""

    def __init__(self):
        super().__init__()
        self.frozen, self.asked, self.waiting = False, 0, []

    @property
    def probe(self):
        self.asked += 1
        return "object" if self.has_framey else "undefined"

    @probe.setter
    def probe(self, _):
        self.has_framey = False

    async def send(self, obj):
        text = obj["params"].get("expression", "")
        if self.frozen:
            self.waiting.append(obj)
            return
        if "querySelector" in text and obj["params"].get("returnByValue"):
            self.sent.append(obj)
            self.reply(obj, {"value": self.has_framey})
            return
        await super().send(obj)
        if text.startswith(("(function(__fyt){", "window.__framey_targets=")):
            self.has_framey = True
        elif text.endswith("delete window.Framey"):
            self.has_framey = False

    def plugins(self):
        """Plugins that were loaded: by the present way, and by the one for plugins made for Framey 1.0."""
        ways = ("(function(Framey){", "if(!(window.Framey&&Framey._run))")
        return sum(text.startswith(ways) for text in self.exprs())

    def load_again(self):
        self.has_framey = False

    def connect(self):
        self.q, self.waiting = asyncio.Queue(), []
        return self

    async def wake(self):
        """What was asked meanwhile is answered now, in the same order."""
        self.frozen, waiting, self.waiting = False, self.waiting, []
        for obj in waiting:
            await self.send(obj)

    def crash(self):
        self.q.put_nowait(None)

    def abort(self):
        self.crash()


class Steam:
    """A stand-in for Steam's list of pages. Framey finds and opens them with its own code."""

    def __init__(self, loader):
        self.fy, self.page, self.number, self.steamvr = loader.fy, None, 0, "7-1"
        self.versions = {"steam": "100", "steamos": "3.8"}
        loader.fy.WS.open = classmethod(lambda cls, url: self.connect())
        loader.fy.tabs = self.tabs

    async def connect(self):
        return self.page.connect()

    async def tabs(self):
        if not self.page:
            return []
        return [
            {"id": "page-%d" % self.number, "url": ADDRESS, "webSocketDebuggerUrl": "ws://x/main"}
        ]

    def new_page(self):
        self.number += 1
        self.page = SteamPage()
        self.page.fy = self.fy
        return self.page


def stand_in_switch(host, name, on):
    """What fy_switches.switch promises, without its care for files that hold something."""
    file = host.CONF.parent / name
    if file.is_file() == on:
        return False, {"ok": True, "on": on}
    try:
        file.touch() if on else file.unlink()
    except OSError:
        return False, {"error": "This could not be saved.", "code": "not_saved"}
    return True, {"ok": True, "on": on}


class Case(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy, self.clock, self.restarts = self.loader.fy, 1000.0, 0
        self.fy.mono = lambda: self.clock
        self.fy.restart = self.count_restart
        self.fy.MODS["fy_switches"] = types.SimpleNamespace(switch=stand_in_switch)
        session = self.fy.use("fy_session")
        self.addCleanup(setattr, session.asyncio, "sleep", asyncio.sleep)
        self.naps, real = [], asyncio.sleep

        async def sleep(seconds, *rest):
            """The five seconds between two questions pass when the test says so."""
            if seconds != 5:
                return await real(seconds, *rest)
            nap = asyncio.get_running_loop().create_future()
            self.naps.append(nap)
            await nap

        session.asyncio.sleep = sleep
        self.loader.plugin("clock", {"name": "Clock", "api": 1})
        self.loader.plugin("lamp", {"name": "Lamp"})
        self.steam = Steam(self.loader)
        self.watching = None
        self.instead("fy_way_out", ACTS=True)
        self.instead("fy_platform", steamvr_started=lambda: self.steam.steamvr)
        self.instead("fy_platform", versions=lambda: dict(self.steam.versions))

    def instead(self, module, **names):
        """Every test shares the loaded modules, so what one changes is put back."""
        patch = mock.patch.multiple(self.fy.use(module), **names)
        patch.start()
        self.addCleanup(patch.stop)

    def count_restart(self):
        self.restarts += 1

    async def five_seconds(self, times=1):
        for _ in range(times):
            self.clock += 5
            naps, self.naps = self.naps, []
            for nap in naps:
                if not nap.done():
                    nap.set_result(None)
            await asyncio.sleep(0.01)

    async def until(self, condition, times=40):
        for _ in range(times):
            if condition():
                return
            await self.five_seconds()
        self.assertTrue(condition())

    async def start(self):
        """Framey finds Steam's page and loads the plugins that are on."""
        page = self.steam.new_page()
        if not self.watching:
            self.watch("typeof window.Framey")
        await self.until(lambda: page.has_framey)
        await asyncio.sleep(0.02)
        return page

    def watch(self, probe):
        def is_main(url):
            return "gamepadui.main" in url

        code = self.fy.watch("main", is_main, lambda: self.fy.main_code("main"), probe)
        self.watching = asyncio.create_task(code)
        self.addAsyncCleanup(self.stop_watching)

    async def stop_watching(self):
        if self.watching:
            self.watching.cancel()
            await asyncio.gather(self.watching, return_exceptions=True)
            self.watching = None

    async def reload(self, page):
        before = page.plugins()
        page.load_again()
        await self.until(lambda: page.has_framey)
        await asyncio.sleep(0.02)
        return page.plugins() - before

    async def crash(self, page):
        page.crash()
        return await self.start()

    async def freeze(self, page):
        page.frozen = True
        opened = self.steam.number
        await self.five_seconds(9)
        self.assertEqual(self.steam.number, opened)
        return await self.start()

    async def turned_off(self):
        self.assertTrue(await H.settle(lambda: self.restarts, 3))
        self.assertEqual(self.restarts, 1)
        self.assertTrue(self.fy.safe())

    def bad(self):
        return self.fy.WAY_OUT.bad

    async def closed_window(self):
        """Framey's own window holds the plugins. Closed, it leaves only their code in Steam's page."""
        self.fy.UI_SURFACE = "panel"
        page = self.steam.new_page()
        self.watch("typeof window.__framey_targets")
        await self.until(lambda: page.has_framey)
        return page

    def codes(self, page):
        return sum("CLOCK_CODE()" in text for text in page.exprs())

    def on(self):
        self.assertFalse(self.fy.safe())
        self.assertEqual(self.restarts, 0)


class LoopTests(Case):
    async def test_after_three_reloads_no_plugin_is_loaded(self):
        page = await self.start()
        self.assertEqual(page.plugins(), 2)
        for _ in range(2):
            self.assertEqual(await self.reload(page), 2)
        self.on()
        self.assertEqual(await self.reload(page), 0)
        await self.turned_off()

    async def test_after_three_crashes_no_plugin_is_loaded(self):
        page = await self.start()
        for _ in range(2):
            page = await self.crash(page)
            self.assertEqual(page.plugins(), 2)
        self.on()
        page = await self.crash(page)
        self.assertEqual(page.plugins(), 0)
        await self.turned_off()

    async def test_a_page_that_stops_answering_counts_as_well(self):
        page = await self.start()
        page = await self.freeze(page)
        page = await self.crash(page)
        self.on()
        page = await self.freeze(page)
        self.assertEqual(page.plugins(), 0)
        await self.turned_off()

    async def test_a_frozen_page_is_counted_once_and_only_when_it_is_gone(self):
        page = await self.start()
        page.frozen = True
        await self.five_seconds(60)
        self.assertEqual(self.bad(), 0)
        await self.crash(page)
        self.assertEqual(self.bad(), 1)

    async def test_a_page_that_crashed_unannounced_and_loaded_again_under_its_number(self):
        page = await self.start()
        page.frozen = True
        await self.five_seconds(20)
        page.load_again()
        await page.wake()
        await self.until(lambda: page.has_framey)
        self.assertEqual(self.bad(), 1)

    async def test_ninety_seconds_are_not_a_good_start(self):
        """SteamOS itself takes Steam ending within 120 seconds for a failure, and resets it after five."""
        page = await self.start()
        for _ in range(3):
            await self.five_seconds(18)
            page = await self.crash(page)
        self.assertEqual(page.plugins(), 0)
        await self.turned_off()

    async def test_it_is_calm_until_a_start_goes_badly_and_after_the_next_good_one(self):
        part = self.fy.use("fy_way_out")
        self.assertIs(part.calm(self.fy), False, "Steam's page is not there yet")
        page = await self.start()
        self.assertIs(part.calm(self.fy), True)
        page = await self.crash(page)
        self.assertIs(part.calm(self.fy), False)
        await self.five_seconds(26)
        self.assertIs(part.calm(self.fy), True)

    async def test_a_freeze_that_another_part_ended_counts_though_the_page_lives(self):
        await self.start()
        part = self.fy.use("fy_way_out")
        part.ended(self.fy, "frozen")
        self.assertEqual(self.bad(), 1)
        self.assertEqual(part.breaks(self.fy, 0), 1)

    async def test_after_an_ended_freeze_the_other_plugins_are_still_watched(self):
        page = await self.start()
        part = self.fy.use("fy_way_out")
        part.ended(self.fy, "frozen")
        self.assertTrue(json.loads((self.fy.CONF.parent / part.FILE).read_text())["trying"])
        await self.five_seconds(13)  # Sooner, it would be the same break: test_fy_way_out_held.
        self.assertEqual(await self.reload(page), 2)
        self.assertEqual(self.bad(), 2)
        part.ended(self.fy, "frozen")
        await self.turned_off()
        self.assertIsNone(self.fy.WAY_OUT.life)

    async def test_a_page_replaced_while_framey_was_not_looking_counts(self):
        """Framey renews its connection when its window opens or closes. Nobody reports an end then."""
        await self.start()
        part = self.fy.use("fy_way_out")
        for number in range(1, 4):
            part.opened(self.fy, "new-%d" % number)
            self.assertEqual(len(self.fy.WAY_OUT.broken), number)
            if number < 3:
                self.on()
                part.starting(self.fy, ["clock"], every=True)
        await self.turned_off()

    async def test_plugin_code_in_steam_s_page_counts_with_the_window_closed(self):
        """Such code goes in again after each reload, also when no window of Framey is open."""
        page = await self.closed_window()
        targets = self.fy.use("fy_targets").get(self.fy)
        await targets.add_js("clock", "main", "face", "CLOCK_CODE()")
        self.assertEqual(self.codes(page), 1)
        for number in range(2, 4):
            page.load_again()
            await self.five_seconds(2)
            self.assertEqual(self.codes(page), number)
        self.on()
        page.load_again()
        await self.five_seconds(2)
        self.assertEqual(self.codes(page), 3)
        await self.turned_off()
        self.assertEqual(self.fy.WAY_OUT.off, {"only": "Clock"}, "nobody would be told why")
        self.fy.WAY_OUT = None  # Framey has started again.
        self.assertIn("Your plugins are off", self.fy.use("fy_way_out").on_icon(self.fy)[0])

    async def test_code_that_comes_later_is_a_start_and_the_same_code_again_is_not(self):
        page = await self.closed_window()
        targets = self.fy.use("fy_targets").get(self.fy)
        await targets.add_js("clock", "main", "face", "CLOCK_CODE()")
        await self.five_seconds(25)
        life = self.fy.WAY_OUT.life
        self.assertFalse(life.trying)
        await targets.add_js("clock", "main", "face", "CLOCK_CODE(2)")
        await targets.add_css("clock", "main", "look", "b{}")
        self.assertIs(self.fy.WAY_OUT.life, life)
        await targets.add_js("lamp", "main", "light", "LAMP_CODE()")
        self.assertTrue(self.fy.WAY_OUT.life.trying)
        page.load_again()
        await self.five_seconds(2)
        self.assertEqual(self.fy.settings()["disabled"], ["lamp"], "it is new, so it is held back")
        self.assertEqual(self.bad(), 0)

    async def test_a_loop_seen_from_framey_s_own_window(self):
        """There the plugins run in another page, so Steam's own page holds nothing of them."""
        self.fy.UI_SURFACE = "panel"
        part = self.fy.use("fy_way_out")
        for number in range(3):
            part.opened(self.fy, "page-%d" % number)
            self.assertEqual(
                sum(pid in ("clock", "lamp") for _, pid in self.fy.main_code("panel")), 2
            )
            part.ended(self.fy, "closed")
        part.opened(self.fy, "page-3")
        self.assertEqual(sum(pid in ("clock", "lamp") for _, pid in self.fy.main_code("panel")), 0)
        await self.turned_off()


class NoFalseAlarmTests(Case):
    async def test_the_first_page_framey_sees_is_no_new_one(self):
        """Plugins in Framey's own window may start before Steam's page is there."""
        part = self.fy.use("fy_way_out")
        part.starting(self.fy, ["clock"], every=True)
        for page in ("page-1", "page-1", None, "page-1"):
            self.assertFalse(part.opened(self.fy, page))
        self.assertEqual(self.bad(), 0)
        self.assertIsNotNone(self.fy.WAY_OUT.life)

    async def test_a_page_that_is_only_slow_does_not_count(self):
        """A large library can keep Steam busy for a while after it started."""
        page = await self.start()
        for _ in range(4):
            page.frozen = True
            await self.five_seconds(9)
            await page.wake()
            await self.five_seconds(2)
        self.assertEqual(self.bad(), 0)
        self.assertEqual(self.fy.use("fy_way_out").breaks(self.fy, 0), 0)
        self.on()

    async def test_a_page_that_lives_two_minutes_starts_the_count_again(self):
        page = await self.start()
        for _ in range(2):
            await self.reload(page)
        await self.five_seconds(25)
        for _ in range(2):
            self.assertEqual(await self.reload(page), 2)
        self.on()

    async def test_a_page_that_went_silent_did_not_live_two_minutes(self):
        page = await self.start()
        await self.reload(page)
        await self.reload(page)
        await self.five_seconds(6)
        page = await self.freeze(page)
        self.assertEqual(page.plugins(), 0)
        await self.turned_off()

    async def test_steam_breaking_without_plugins_blames_none(self):
        for pid in ("clock", "lamp"):
            await self.loader.core("disable", pid)
        page = await self.start()
        for _ in range(5):
            page = await self.crash(page)
        self.on()

    async def test_framey_loading_its_own_window_again_does_not_count(self):
        page = await self.start()
        for _ in range(5):
            await self.fy.refresh()
            await self.until(lambda: page.has_framey)
        self.on()

    async def test_a_lost_connection_to_the_same_page_does_not_count(self):
        await self.start()
        for _ in range(5):
            self.steam.page.crash()
            await self.five_seconds(2)
        self.assertEqual(self.bad(), 0)
        self.on()

    async def test_steamvr_starting_again_does_not_count(self):
        page = await self.start()
        for number in range(5):
            self.steam.steamvr = "8-%d" % number
            page = await self.crash(page)
        self.on()

    async def test_updates_do_not_count(self):
        """Steam closes and opens again for its own update, sometimes more than once."""
        page = await self.start()
        for number in range(5):
            self.steam.versions["steam"] = str(101 + number)
            page = await self.crash(page)
        self.on()

    async def test_taking_the_headset_off_and_on_does_not_count(self):
        """Asleep, nobody asks and Framey's clock stands still. Awake, the page may need a while."""
        page = await self.start()
        for _ in range(5):
            page.frozen = True
            await self.five_seconds(4)
            page.frozen = False
            await self.five_seconds()
        self.assertEqual(page.plugins(), 2)
        self.on()
        self.assertEqual(self.fy.use("fy_way_out").breaks(self.fy, 0), 0)

    async def test_switching_the_headset_off_the_normal_way_does_not_count(self):
        """Steam may be gone before Framey is asked to stop."""
        for number in range(5):
            page = await self.start()
            page.crash()
            self.steam.page = None
            await asyncio.sleep(0.02)
            self.fy.stopping = True
            await self.stop_watching()
            self.fy.stopping = False
            self.assertIsNone(
                json.loads((self.fy.CONF.parent / "steam-page.json").read_text())["trying"]
            )
            self.fy.WAY_OUT = None
        self.on()

    async def test_framey_stopping_does_not_count(self):
        for _ in range(5):
            await self.start()
            self.fy.stopping = True
            await self.stop_watching()
            self.fy.stopping = False
        self.on()


class DiskTests(Case):
    def file(self):
        return self.fy.CONF.parent / "steam-page.json"

    async def test_a_frozen_headset_switched_off_by_force_counts_once(self):
        page = await self.start()
        page.frozen = True
        await self.five_seconds(20)
        saved = json.loads(self.file().read_text())
        self.assertEqual(saved["bad"], 0)
        await self.stop_watching()
        self.file().write_text(json.dumps({**saved, "trying": "an-earlier-start-of-the-headset"}))
        self.assertTrue(saved["trying"])
        self.fy.WAY_OUT = None
        await self.start()
        self.assertEqual(self.bad(), 1)

    async def test_switching_the_headset_off_by_force_counts(self):
        page = await self.start()
        await self.reload(page)
        await self.reload(page)
        saved = json.loads(self.file().read_text())
        self.assertEqual(saved["bad"], 2)
        saved["trying"] = "an-earlier-start-of-the-headset"
        await self.stop_watching()
        self.file().write_text(json.dumps(saved))
        self.fy.WAY_OUT = None
        page = await self.start()
        self.assertEqual(page.plugins(), 0)
        await self.turned_off()

    async def test_a_damaged_file_is_as_good_as_none(self):
        for text in (
            "",
            "[]",
            '{"bad": "many", "good": 3, "trying": {}, "off": [], "broken": ["x"], "changed": [4]}',
            '{"bad": 1e999}',
            "\x00" * 50,
        ):
            with self.subTest(text=text):
                self.file().write_text(text)
                self.fy.WAY_OUT = None
                page = await self.start()
                self.assertEqual(page.plugins(), 2)
                self.on()
                await self.stop_watching()

    async def test_a_folder_that_cannot_be_written_stops_nothing(self):
        self.file().parent.chmod(0o500)
        self.addCleanup(os.chmod, self.file().parent, 0o700)
        page = await self.start()
        for _ in range(4):
            self.assertEqual(await self.reload(page), 2)
        self.on()

    async def test_without_the_switch_plugins_stay_on(self):
        self.fy.MODS["fy_switches"] = None
        page = await self.start()
        for _ in range(4):
            self.assertEqual(await self.reload(page), 2)
        self.on()

    async def test_while_it_only_counts_nothing_is_turned_off_and_the_log_says_what_would_be(self):
        self.instead("fy_way_out", ACTS=False)
        page = await self.start()
        await self.five_seconds(25)
        self.loader.plugin("lamp", {"name": "Lamp", "version": "1.1.0"})
        lines, log = [], self.fy.log
        with mock.patch.object(
            self.fy, "log", lambda *a: (lines.append(" ".join(map(str, a))), log(*a))
        ):
            for _ in range(8):
                self.assertEqual(await self.reload(page), 2)
        self.on()
        would = [line for line in lines if "would" in line]
        self.assertEqual(len(would), 2, "once for each three bad starts in a row")
        self.assertIn("plugins stay on", would[0])
        self.assertIn("Lamp", would[0])
        self.assertIsNone(self.fy.WAY_OUT.off)
        self.assertEqual([text for text, _ in self.fy.bar_code() if "FYBar.news(" in text], [])

    async def test_without_this_part_plugins_load_as_before(self):
        self.fy.MODS["fy_way_out"] = None
        page = await self.start()
        for _ in range(5):
            self.assertEqual(await self.reload(page), 2)
        self.on()


class BreaksTests(Case):
    """What the rooms for Decky plugins ask for."""

    def breaks(self, since):
        return self.fy.use("fy_way_out").breaks(self.fy, since)

    async def test_late_breaks_are_counted_too_and_kept_after_a_good_start(self):
        before = time.time()
        page = await self.start()
        self.assertEqual(self.breaks(before), 0)
        for number in range(1, 5):
            await self.five_seconds(25)
            await self.reload(page)
            self.assertEqual(self.breaks(before), number)
        self.fy.WAY_OUT = None
        self.assertEqual(self.breaks(before), 4)
        self.assertEqual(self.breaks(time.time() + 1), 0)
        self.on()

    async def test_old_ones_are_forgotten(self):
        page = await self.start()
        part = self.fy.use("fy_way_out")
        part.state(self.fy).broken = [time.time() - 601, time.time() - 500]
        await self.reload(page)
        self.assertEqual(self.breaks(0), 2)

    async def test_a_page_without_plugins_has_none(self):
        self.fy.MODS["fy_switches"].switch(self.fy, "safe", True)
        page = await self.start()
        await self.crash(page)
        self.assertEqual(self.breaks(0), 0)


class CostTests(Case):
    async def test_plugins_that_start_one_by_one_share_one_look_and_one_save(self):
        await self.start()
        part, looks, saves = self.fy.use("fy_way_out"), [], []
        write = self.fy.use("fy_store").write_json_atomic
        self.instead("fy_platform", steamvr_started=lambda: looks.append(1))
        self.instead("fy_store", write_json_atomic=lambda *a: (saves.append(1), write(*a)))
        self.fy.WAY_OUT.look = None
        for _ in range(20):
            part.starting(self.fy, ["clock"])
        self.assertEqual(len(looks), 1)
        self.assertEqual(saves, [])
        part.ended(self.fy, "reloaded")
        self.assertEqual(len(looks), 2, "a break always looks afresh")


class WordsTests(Case):
    async def three_reloads(self, page):
        """After a good minute the first break ends that good start, so it takes one more. Nobody can be held back here, as
        when the settings cannot be saved: that has its tests in test_fy_way_out_held.py."""
        self.instead("fy_way_out", hold=lambda *_: False)
        for _ in range(4):
            if not self.fy.safe():
                await self.reload(page)
        await self.turned_off()

    def said(self, page):
        return [event[2] for event in page.events() if event[1] == "notice"]

    async def opened(self, page):
        await self.fy.panel(True)
        self.assertTrue(await H.settle(lambda: self.said(page), 2))
        await self.fy.panel(False)
        self.assertFalse(self.fy.WAY_OUT.off.get("told"), "sent is not read")
        await self.fy.panel(True)
        self.assertTrue(await H.settle(lambda: len(self.said(page)) == 2, 2), "until it is read")
        await self.fy.note_read(self.said(page)[0]["note"])
        await self.fy.panel(False)
        await self.fy.panel(True)
        await asyncio.sleep(0.05)
        self.assertEqual(len(self.said(page)), 2)
        return self.said(page)[0]

    async def test_the_window_names_the_plugin_changed_last(self):
        page = await self.start()
        await self.five_seconds(25)
        self.loader.plugin("lamp", {"name": "Lamp", "version": "1.1.0"})
        await self.three_reloads(page)
        note = await self.opened(page)
        self.assertIn("The last one you changed is Lamp.", note["body"])
        self.assertNotIn("Clock", note["body"])
        self.assertIn("Nothing was deleted", note["body"])
        self.assertLessEqual(len(note["body"]), 400)
        self.assertEqual(note["duration"], 0)

    async def test_one_that_was_turned_on_counts_as_changed(self):
        await self.loader.core("disable", "clock")
        page = await self.start()
        await self.five_seconds(25)
        await self.loader.core("enable", "clock")
        await self.three_reloads(page)
        self.assertIn("The last one you changed is Clock.", (await self.opened(page))["body"])

    async def test_of_two_that_changed_nobody_is_named(self):
        """After a restart, their order is only the order in which they started. It says nothing about the cause."""
        page = await self.start()
        await self.five_seconds(25)
        for pid in ("clock", "lamp"):
            self.loader.plugin(pid, {"name": pid.title(), "version": "1.1.0"})
        await self.three_reloads(page)
        body = (await self.opened(page))["body"]
        self.assertIn("Framey cannot tell which plugin was the cause.", body)
        for name in ("Clock", "Lamp", "last one"):
            self.assertNotIn(name, body)

    async def test_the_only_plugin_is_named_also_after_a_good_start(self):
        await self.loader.core("disable", "clock")
        page = await self.start()
        await self.five_seconds(25)
        await self.three_reloads(page)
        self.assertIn("Only Lamp was on.", (await self.opened(page))["body"])

    async def test_whom_the_rule_names(self):
        """The one place that decides it, for everything in Framey that names a plugin after a fault."""
        await self.start()
        whom = self.fy.use("fy_way_out").whom
        for changed, among, named in (
            ([], ["clock"], ("only", "clock")),
            (["clock"], ["clock"], ("only", "clock")),
            (["lamp"], ["clock"], ("only", "clock")),
            (["lamp"], ["clock", "lamp"], ("changed", "lamp")),
            (["lamp", "elsewhere"], ["clock", "lamp"], ("changed", "lamp")),
            (["clock", "lamp"], ["clock", "lamp"], ("", "")),
            (["elsewhere"], ["clock", "lamp"], ("", "")),
            ([], ["clock", "lamp"], ("", "")),
            (["clock"], [], ("", "")),
        ):
            with self.subTest(changed=changed, among=among):
                self.fy.WAY_OUT.changed = changed
                self.assertEqual(whom(self.fy, among), named)

    async def test_nobody_is_named_when_nothing_changed(self):
        page = await self.start()
        await self.five_seconds(25)
        await self.three_reloads(page)
        body = (await self.opened(page))["body"]
        self.assertIn("Framey cannot tell which plugin was the cause.", body)
        for name in ("Clock", "Lamp", "last one"):
            self.assertNotIn(name, body)

    async def test_the_only_plugin_is_named_though_no_start_was_good_yet(self):
        await self.loader.core("disable", "clock")
        page = await self.start()
        await self.three_reloads(page)
        self.assertIn("Only Lamp was on.", (await self.opened(page))["body"])

    async def test_an_update_of_framey_changes_no_plugin(self):
        """It may copy the plugins to a new folder. Their code stays the same."""
        page = await self.start()
        await self.five_seconds(25)
        for file in self.loader.plugins.glob("*/*"):
            text = file.read_bytes()
            file.unlink()
            file.write_bytes(text)
            os.utime(file, (1, 1))
        await self.three_reloads(page)
        self.assertNotIn("last one", (await self.opened(page))["body"])

    async def test_right_after_the_first_update_nobody_is_named(self):
        """Then Framey does not know yet what ran well before."""
        page = await self.start()
        await self.three_reloads(page)
        body = (await self.opened(page))["body"]
        self.assertNotIn("Clock", body)
        self.assertNotIn("Lamp", body)

    async def test_the_icon_says_it_until_the_window_has(self):
        def on_icon():
            return [text for text, _ in self.fy.bar_code() if "FYBar.news(" in text]

        page = await self.start()
        self.assertEqual(on_icon(), [])
        await self.three_reloads(page)
        self.fy.WAY_OUT = None  # Framey has started again.
        for _ in range(2):
            self.assertIn("Your plugins are off", on_icon()[0])
        await self.opened(page)
        self.assertEqual(on_icon(), [])

    async def test_a_very_long_name_leaves_room_for_the_rest(self):
        page = await self.start()
        await self.five_seconds(25)
        self.loader.plugin("lamp", {"name": "L" * 60, "version": "2.0.0"})
        await self.three_reloads(page)
        body = (await self.opened(page))["body"]
        self.assertLessEqual(len(body), 400)
        self.assertIn("Start plugins", body)

    async def test_the_words_wait_until_the_window_can_show_them(self):
        page = await self.start()
        await self.three_reloads(page)
        sender = self.fy.LIVE["main"]
        core, sender.core = sender.core, None
        await self.fy.panel(True)
        await asyncio.sleep(0.05)
        sender.core = core
        await self.opened(page)

    async def test_words_that_could_not_be_sent_are_said_the_next_time(self):
        page = await self.start()
        await self.three_reloads(page)

        async def lost(*_):
            raise ConnectionError("the window has gone")

        with mock.patch.object(self.fy, "notify_page", lost):
            await self.fy.panel(True)
            await asyncio.sleep(0.05)
        self.assertEqual(self.said(page), [])
        await self.fy.panel(False)
        await self.opened(page)

    async def test_nothing_is_said_when_the_person_turned_them_off(self):
        self.fy.MODS["fy_switches"].switch(self.fy, "safe", True)
        page = await self.start()
        await self.fy.panel(True)
        await asyncio.sleep(0.05)
        self.assertEqual(self.said(page), [])

    async def test_after_the_way_back_the_count_starts_at_nothing(self):
        page = await self.start()
        await self.three_reloads(page)
        self.fy.MODS["fy_switches"].switch(self.fy, "safe", False)
        self.restarts = 0
        self.fy.WAY_OUT = None
        for expected in (2, 2, 2):
            self.assertEqual(await self.reload(page), expected)
        self.on()
        self.assertEqual(await self.reload(page), 0)
        await self.turned_off()

    async def test_the_restart_waits_for_an_install_that_is_running(self):
        self.fy.LOCK = asyncio.Lock()
        page = await self.start()
        async with self.fy.LOCK:
            for _ in range(3):
                await self.reload(page)
            self.assertTrue(self.fy.safe())
            await asyncio.sleep(0.6)
            self.assertEqual(self.restarts, 0)
        await self.turned_off()

    async def test_an_update_that_only_waits_for_the_window_does_not_hold_up_the_restart(self):
        moving = {"pending": True}
        self.fy.panel_controller = type("Moving", (), {"status": lambda self: moving})()
        self.addCleanup(setattr, self.fy, "panel_controller", None)
        self.fy.LOCK = asyncio.Lock()

        async def update():
            async with self.fy.LOCK:
                return await self.fy.use("fy_calls").window_still(self.fy)

        waiting = asyncio.create_task(update())
        await asyncio.sleep(0)
        restart = asyncio.create_task(self.fy.use("fy_way_out").restart(self.fy))
        self.assertEqual(await asyncio.wait_for(waiting, 3), "restarting")
        await asyncio.wait_for(restart, 3)
        self.assertEqual(self.restarts, 1)

    async def test_when_the_restart_fails_plugins_can_be_changed_again(self):
        def fails():
            raise OSError("no systemctl")

        self.fy.restart = fails
        await self.fy.use("fy_way_out").restart(self.fy)
        self.assertIsNone(self.fy.RESTART_AT)


if __name__ == "__main__":
    unittest.main()
