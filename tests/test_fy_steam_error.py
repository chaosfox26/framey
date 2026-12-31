"""Steam shows an error of its own while plugins have code in that page: the card names a likely cause and helps."""

import asyncio
import json
import pathlib
import re
import sys
import types
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import jharness as H
from test_fy_card_in_use import CardCase, cards
from test_fy_panel_parts import FIRST, ParsingPage

DAMAGE = "The made-up part is damaged."


class SteamPage(ParsingPage):
    """A page of Steam's that can show Steam's error box. It answers Framey's looks as a browser would."""

    def __init__(self):
        super().__init__(FIRST)
        self.box, self.heals, self.silent, self.looks, self.refreshed = False, True, False, 0, 0

    async def send(self, obj):
        text = obj["params"].get("expression", "")
        if "ErrorBoundary" not in text:
            return await super().send(obj)
        self.sent.append(obj)
        if self.silent:
            return
        if ".click()" in text:
            self.refreshed += 1
            self.box = self.box and not self.heals
            value = 1
        else:
            self.looks += 1
            value = self.box
        reply = {"id": obj["id"], "result": {"result": {"value": value}}}
        self.q.put_nowait(json.dumps(reply))


class Case(CardCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.part = self.fy.use("fy_steam_error")
        self.part.STEAM_DRAWS = 0.01
        self.fy.UI_SURFACE = "panel"  # Framey in its own window, as nearly always.
        self.clock = 1000.0
        self.fy.mono = lambda: self.clock
        for pid, name in (("clock", "Clock"), ("lamp", "Lamp")):
            self.loader.plugin(pid, {"name": name})
        self.fy.use("fy_targets").get(self.fy)
        self.main = await self.attach("main", SteamPage())
        self.bar = await self.attach("bar", SteamPage())
        # Framey's scripts are there whenever it asks. Otherwise a test that takes 15 seconds gets a card about damage.
        self.main.probe = self.bar.probe = "object"
        await self.look()

    async def puts_code(self, *pids, page="main", kind="js"):
        for pid in pids:
            await self.fy.targets.add(pid, page, kind, "one", "1")

    async def look(self, times=1, page="main"):
        for _ in range(times):
            await self.part.look(self.fy, page)

    async def error(self, *pids, page="main"):
        """These plugins have code in the page, and then Steam shows an error there."""
        await self.puts_code(*pids, page=page)
        await self.look(page=page)
        (self.main if page == "main" else self.bar).box = True
        await self.look(2, page)

    def card(self, page=None):
        return (cards(page or self.main) or [{}])[-1]

    def shows(self):
        return "steam" in self.card()

    def status(self):
        said = [c["status"] for c in cards(self.main) if "status" in c]
        return said[-1] if said else ""

    async def pressed(self, button):
        key = next(c["token"] for c in reversed(cards(self.main)) if "token" in c)
        told = len(cards(self.main))
        self.press(self.main, button, key)
        self.assertTrue(await H.settle(lambda: len(cards(self.main)) > told), self.status())
        self.assertTrue(await H.settle(lambda: "repairing" not in self.fy.NOTED))

    def off(self):
        return self.fy.settings()["disabled"]


class ComesTests(Case):
    async def test_an_error_seen_twice_brings_the_card_and_once_does_not(self):
        await self.puts_code("clock")
        await self.look()
        self.main.box = True
        await self.look()
        self.assertFalse(self.shows(), "it may already be going away")
        await self.look()
        self.assertTrue(self.shows())
        self.assertEqual(self.card()["steam"]["title"], "Steam ran into an error")
        self.assertIsNone(self.fy.CARD, "Framey itself is not damaged")

    async def test_it_is_found_in_steam_s_bar_and_shown_in_steam_s_main_page(self):
        await self.error("clock", page="bar")
        self.assertTrue(self.shows())
        self.assertFalse(cards(self.bar))

    async def test_an_error_from_before_the_plugins_is_steam_s_own(self):
        self.main.box = True
        await self.look(2)
        await self.puts_code("clock")
        await self.look(3)
        self.assertFalse(self.shows())
        self.main.box = False
        await self.look()
        self.main.box = True
        await self.look(2)
        self.assertTrue(self.shows(), "that one is a new error")

    async def test_the_first_look_blames_nobody_for_what_is_already_there(self):
        """Framey itself has just started, and its plugins were quicker than the first look."""
        self.fy.use("fy_steam_error").state(self.fy).pages.clear()
        await self.puts_code("clock")
        self.main.box = True
        await self.look(3)
        self.assertFalse(self.shows())

    async def test_a_page_that_loaded_again_starts_afresh(self):
        await self.error("clock")
        self.part.loaded_again(self.fy, "main")
        await self.look()
        self.assertTrue(await H.settle(lambda: self.card() == {"close": 1}))
        await self.look()
        self.assertTrue(
            self.shows(), "code of a plugin went in with the page, so this is not Steam's own"
        )

    async def test_without_code_in_that_page_no_plugin_is_blamed(self):
        await self.puts_code("clock", page="bar")
        await self.puts_code("lamp", kind="css")
        await self.look()
        self.main.box = True
        await self.look(3)
        self.assertFalse(self.shows())

    async def test_it_goes_by_itself_with_the_error(self):
        await self.error("clock")
        self.main.box = False
        await self.look()
        self.assertEqual(self.card(), {"close": 1})
        self.assertIsNone(self.fy.DOUBT)

    async def test_later_lasts_when_the_error_goes_and_comes_back(self):
        """The page itself remembers it, until it loads again. See tests/js/rescue.test.js."""
        await self.error("clock")
        told = len(self.main.exprs())
        self.main.box = False
        await self.look()
        self.assertEqual(self.card(), {"close": 1})
        self.assertNotIn("FYRescueLater", self.main.exprs()[told:][-1])

    async def test_a_question_left_open_by_a_frozen_page_does_not_hold_up_the_next_page(self):
        """An answer that never comes is waited for up to five seconds. Meanwhile the page may be a new one."""
        await self.puts_code("clock")
        self.main.silent = True
        old = asyncio.ensure_future(self.look())
        self.addCleanup(old.cancel)
        await asyncio.sleep(0.05)
        new = self.main = await self.attach("main", SteamPage())
        await self.look()
        self.assertGreaterEqual(new.looks, 1, "the new page was not asked")
        await self.puts_code("clock")
        new.box = True
        await self.look(2)
        self.assertTrue(self.shows())

    async def test_a_card_does_not_outlive_its_page(self):
        await self.error("clock")
        self.fy.LIVE["main"].target_id = "another-page"
        await self.look(2)
        self.assertFalse(self.shows(), "the new page had its error at the first look")

    async def test_nor_does_one_that_says_the_error_is_still_there(self):
        self.main.heals = False
        await self.error("clock")
        await self.pressed("suspect_off")
        self.assertIn("still there", self.card()["problem"])
        self.fy.LIVE["main"].target_id = "another-page"
        await self.look()
        self.assertEqual(self.card(), {"close": 1})

    async def test_an_answer_that_comes_after_its_page_is_gone_counts_for_nothing(self):
        await self.puts_code("clock")
        old, answer = self.fy.LIVE["main"], asyncio.get_running_loop().create_future()
        with mock.patch.object(self.part, "ask", new=lambda *question: answer):
            late = asyncio.ensure_future(self.look())
            await asyncio.sleep(0)
        self.main = await self.attach("main", SteamPage())
        self.assertIsNot(self.fy.LIVE["main"], old)
        await self.look()
        answer.set_result(True)
        await late
        self.assertEqual(self.part.state(self.fy).pages["main"].seen, 0)

    async def test_a_plugin_turned_on_after_the_error_is_never_the_cause(self):
        await self.error("clock")
        await self.pressed("suspect_off")
        self.assertTrue(self.card()["steam"]["over"])
        self.main.box = True
        await self.look()
        await self.puts_code("lamp")
        await self.look(3)
        self.assertFalse(self.shows(), "that error was there before Lamp")

    async def test_a_plugin_that_joins_while_the_card_is_there_changes_nothing(self):
        await self.error("clock")
        await self.puts_code("lamp")
        await self.look(2)
        self.assertEqual(self.card()["steam"]["name"], "Clock")

    async def test_when_one_of_two_is_turned_off_elsewhere_the_other_is_not_blamed(self):
        """Steam's box stays until somebody presses Refresh. So it says nothing about the one that is left."""
        await self.error("clock", "lamp")
        await self.loader.core("disable", "clock")
        await self.look(3)
        self.assertFalse(self.shows())

    async def test_code_that_leaves_for_a_moment_does_not_end_it(self):
        """Framey's window takes the code out and puts it back whenever it loads anew. The plugin is on all the time."""
        await self.error("clock")
        await self.fy.targets.remove("clock", "main", "one")
        await self.look()
        self.assertTrue(self.shows())
        await self.puts_code("clock")
        await self.look(2)
        self.assertEqual(self.card()["steam"]["name"], "Clock")

    async def test_good_news_stays_when_the_page_is_a_new_one(self):
        await self.error("clock")
        await self.pressed("suspect_off")
        self.fy.LIVE["main"].target_id = "another-page"
        await self.look(2)
        self.assertTrue(self.card()["steam"]["over"], "nobody may have read it yet")

    async def test_it_goes_when_the_named_plugin_is_turned_off_elsewhere(self):
        await self.error("clock")
        await self.loader.core("disable", "clock")
        await self.look(3)
        self.assertEqual(self.card(), {"close": 1})

    async def test_a_look_at_a_healthy_steam_reads_no_file(self):
        """It comes every five seconds, for as long as the headset is on."""
        await self.puts_code("clock")
        with mock.patch("builtins.open", side_effect=AssertionError("a file was read")):
            with mock.patch.object(
                pathlib.Path, "stat", side_effect=AssertionError("a file was looked at")
            ):
                await self.look(3)
        self.assertEqual(self.loader.errors.getvalue().count("could not be judged"), 0)
        self.assertTrue(self.part.state(self.fy).pages["main"].watched)

    async def test_a_page_that_does_not_answer_changes_nothing(self):
        await self.error("clock")
        self.main.silent, told = True, len(cards(self.main))
        with mock.patch.object(asyncio, "wait_for", side_effect=asyncio.TimeoutError):
            await self.look(2)
        self.assertEqual(len(cards(self.main)), told)
        self.assertTrue(self.fy.DOUBT)

    async def test_an_answer_that_is_no_answer_changes_nothing(self):
        await self.puts_code("clock")
        await self.look()
        self.main.box = "true"
        await self.look(3)
        self.assertFalse(self.shows())


class NamesTests(Case):
    async def test_the_only_one_in_that_page(self):
        await self.puts_code("lamp", page="bar")
        await self.error("clock")
        self.assertEqual(self.card()["steam"]["name"], "Clock")
        self.assertIn("Only Clock puts something into this part of Steam.", self.card()["problem"])

    async def test_of_several_the_only_one_that_changed(self):
        """A hint, not a proof: the card says both."""
        self.fy.use("fy_way_out").state(self.fy).changed = ["elsewhere", "lamp"]
        await self.error("clock", "lamp")
        self.assertEqual(self.card()["steam"]["name"], "Lamp")
        self.assertIn("Framey cannot tell which one.", self.card()["problem"])
        self.assertIn("Only Lamp has changed lately.", self.card()["problem"])

    async def test_of_several_that_changed_together_nobody_is_named(self):
        """After a restart, their order is only the order in which they started. It says nothing about the cause."""
        way_out = self.fy.use("fy_way_out")
        way_out.starting(self.fy, ["clock", "lamp"], every=True)
        way_out.opened(self.fy, "page-1")
        self.clock += way_out.GOOD_AFTER
        way_out.answered(self.fy)
        for pid in ("clock", "lamp"):
            self.loader.plugin(pid, {"name": pid.title(), "version": "1.0.1"}, main="2")
        way_out.starting(self.fy, ["clock", "lamp"], every=True)
        self.assertEqual(self.fy.WAY_OUT.changed, ["clock", "lamp"])
        await self.error("clock", "lamp")
        self.assertEqual(self.card()["steam"]["name"], "")
        self.assertIn("Framey cannot tell which one: Clock, Lamp.", self.card()["problem"])

    async def test_of_several_that_did_not_change_nobody_is_named(self):
        await self.error("clock", "lamp")
        self.assertEqual(self.card()["steam"]["name"], "")
        self.assertIn("Framey cannot tell which one: Clock, Lamp.", self.card()["problem"])

    async def test_of_many_only_three_are_listed(self):
        """All of them would make the card too tall for a small window."""
        more = ["m1", "m2", "m3"]
        for pid in more:
            self.loader.plugin(pid, {"name": pid.upper()}, main="1")
        await self.error("clock", "lamp", *more)
        self.assertIn("cannot tell which one: Clock, Lamp, M1 and 2 more.", self.card()["problem"])

    async def test_inside_steam_s_page_every_plugin_that_is_on_counts(self):
        self.fy.UI_SURFACE = "main"
        self.assertEqual(self.fy.ui_name(), "main")
        self.main.box = True
        await self.look(2)
        self.assertIn("Clock, Lamp", self.card()["problem"])

    async def test_inside_steam_s_page_a_plugin_that_is_off_does_not_count(self):
        self.fy.UI_SURFACE = "main"
        await self.loader.core("disable", "lamp")
        await self.look()
        self.main.box = True
        await self.look(2)
        self.assertEqual(self.card()["steam"]["name"], "Clock")

    async def test_a_long_name_is_cut(self):
        self.loader.plugin("clock", {"name": "A very long name " * 9})
        await self.error("clock")
        self.assertLessEqual(len(self.card()["steam"]["name"]), 40)

    async def test_what_changed_since_the_last_good_start(self):
        way_out = self.fy.use("fy_way_out")
        way_out.starting(self.fy, ["clock", "lamp"], every=True)
        way_out.opened(self.fy, "page-1")
        self.assertEqual(way_out.whom(self.fy, ["clock", "lamp"]), ("", ""))
        self.clock += way_out.GOOD_AFTER
        way_out.answered(self.fy)
        self.loader.plugin("clock", {"name": "Clock", "version": "1.0.1"}, main="2")
        way_out.starting(self.fy, ["clock"])
        self.assertEqual(way_out.whom(self.fy, ["clock", "lamp"]), ("changed", "clock"))


class ButtonTests(Case):
    async def test_turn_off_takes_its_code_out_presses_steam_s_refresh_and_says_that_it_helped(
        self,
    ):
        await self.error("clock")
        with mock.patch.object(self.fy, "refresh", wraps=self.fy.refresh) as refresh:
            await self.pressed("suspect_off")
        refresh.assert_called_once()  # Framey's own window must show that it is off.
        self.assertEqual(self.off(), ["clock"])
        self.assertEqual(self.main.refreshed, 1)
        self.assertEqual(self.card()["problem"], "Clock is off, and Steam's error is gone.")
        self.assertEqual(self.card()["steam"]["over"], True)
        self.assertEqual(self.card()["steam"]["done"], "off")
        await self.look(3)
        self.assertTrue(self.shows(), "it stays until somebody has read it")
        self.clock += self.part.KEEP + 1
        await self.look()
        self.assertEqual(self.card(), {"close": 1})

    async def in_both(self):
        """Framey's own window is open too, and has the card as well."""
        self.own = await self.attach("panel", ParsingPage(FIRST))
        await self.healthy("panel")

    async def test_one_done_ends_the_good_news_in_every_window(self):
        for page in ("main", "own"):
            with self.subTest(page):
                self.main.box, self.part.state(self.fy).case = False, None
                await self.loader.core("enable", "clock")
                await self.in_both()
                await self.error("clock")
                await self.pressed("suspect_off")
                self.assertTrue(self.card(self.own)["steam"]["over"])
                self.press(getattr(self, page), "card_done", self.card()["token"])
                for each in (self.main, self.own):
                    self.assertTrue(
                        await H.settle(lambda each=each: self.card(each) == {"close": 1})
                    )
                await self.fy.show_card(None)  # Framey's window loads again.
                self.assertEqual(self.card(self.own), {"close": 1})
                await self.look(3)
                self.assertFalse(self.shows())

    async def test_done_for_good_news_does_not_answer_a_new_error(self):
        await self.error("clock")
        self.press(self.main, "card_done", self.card()["token"])
        await asyncio.sleep(0.05)
        self.assertTrue(self.shows())

    async def test_later_is_for_every_window_and_for_ten_minutes(self):
        await self.in_both()
        await self.error("clock")
        key = self.card()["token"]
        self.press(self.main, "card_later", "no key")
        await asyncio.sleep(0.05)
        self.assertTrue(self.shows())
        self.press(self.main, "card_later", key)
        self.assertTrue(await H.settle(lambda: self.card(self.own) == {"close": 1}))
        await self.fy.show_card(None)
        self.assertEqual(self.card(self.own), {"close": 1}, "nor when it loads again")
        self.main.box = False
        await self.look()
        self.main.box = True
        await self.look(2)
        self.assertFalse(self.shows(), "the same error, gone and back within the ten minutes")
        self.clock += self.part.QUIET + 1
        await self.look()
        self.assertTrue(self.shows(), "it is still there")
        self.assertTrue("steam" in self.card(self.own))

    async def test_later_does_not_hide_another_error(self):
        await self.error("clock")
        self.press(self.main, "card_later", self.card()["token"])
        self.assertTrue(await H.settle(lambda: not self.shows()))
        self.main.box = False
        await self.look()
        await self.error("clock", "lamp")
        self.assertTrue(self.shows())

    async def test_five_presses_bring_it_back_after_later(self):
        self.fy.launcher = mock.AsyncMock()
        await self.error("clock")
        self.press(self.main, "card_later", self.card()["token"])
        self.assertTrue(await H.settle(lambda: not self.shows()))
        for _ in range(5):
            await self.loader.core("toggle", {"anchor_x": 0.5})
        self.assertTrue(await H.settle(self.shows))

    async def test_it_says_when_turning_off_did_not_help(self):
        self.main.heals = False
        await self.error("clock")
        await self.pressed("suspect_off")
        self.assertEqual(self.card()["problem"], "Clock is off, but Steam's error is still there.")
        self.assertEqual(self.card()["steam"]["over"], False)
        self.main.box = False
        await self.look()
        self.assertEqual(self.card(), {"close": 1})

    async def test_it_says_when_steam_gave_no_answer(self):
        await self.error("clock")
        with mock.patch.object(self.part, "ask", return_value=None):
            await self.pressed("suspect_off")
        self.assertEqual(self.off(), ["clock"])
        self.assertIn("Clock is off. Press Refresh in Steam", self.card()["problem"])

    async def test_remove_keeps_the_settings_also_after_turning_off(self):
        kept = self.fy.dirs("clock").data / "made-up.json"
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text("{}")
        await self.error("clock")
        await self.pressed("suspect_off")
        await self.pressed("suspect_remove")
        self.assertFalse((self.loader.plugins / "clock").exists())
        self.assertTrue(kept.is_file())
        self.assertIn("Clock is removed", self.card()["problem"])
        self.assertEqual(self.card()["steam"]["done"], "removed")

    async def test_try_again_only_presses_steam_s_refresh(self):
        self.main.heals = False
        await self.error("clock")
        await self.pressed("steam_again")
        self.assertEqual((self.main.refreshed, self.off()), (1, []))
        self.assertEqual(self.status(), "The error is still there.")
        self.main.heals = True
        await self.pressed("steam_again")
        self.assertEqual(self.card(), {"close": 1})
        self.main.box = True
        await self.look(2)
        self.assertTrue(self.shows(), "it came back")

    async def test_an_error_in_the_bar_is_refreshed_there(self):
        await self.error("clock", page="bar")
        await self.pressed("suspect_off")
        self.assertEqual((self.main.refreshed, self.bar.refreshed), (0, 1))

    async def test_the_page_cannot_choose_another_plugin(self):
        await self.error("clock")
        self.press(self.main, "suspect_off", arg="lamp")
        self.assertTrue(await H.settle(lambda: self.off()))
        self.assertEqual(self.off(), ["clock"])

    async def test_without_a_name_nothing_is_turned_off_or_removed(self):
        await self.error("clock", "lamp")
        for button in ("suspect_off", "suspect_remove"):
            self.press(self.main, button)
            await asyncio.sleep(0.2)
        self.assertEqual((self.off(), self.main.refreshed), ([], 0))
        self.assertTrue((self.loader.plugins / "clock").exists())

    async def test_a_wrong_key_or_a_card_that_is_gone_does_nothing(self):
        await self.error("clock")
        key = self.card()["token"]
        self.press(self.main, "suspect_off", token="made-up")
        self.main.box = False
        await self.look()
        self.press(self.main, "suspect_off", token=key)
        await asyncio.sleep(0.2)
        self.assertEqual(self.off(), [])

    async def test_the_key_of_a_card_about_damage_does_not_open_these_buttons(self):
        await self.error("clock")  # It waits behind the damage.
        await self.fy.show_card(DAMAGE)
        self.press(self.main, "suspect_off")
        await asyncio.sleep(0.2)
        self.assertEqual((self.off(), self.main.refreshed), ([], 0))

    async def test_it_waits_for_other_work(self):
        await self.error("clock")
        real, busy = self.fy.core, [self.fy.BUSY]

        async def core(method, arg=None):
            return busy.pop() if busy else await real(method, arg)

        self.fy.core = core
        await self.pressed("suspect_off")
        self.assertEqual(self.off(), ["clock"])

    async def test_a_framey_that_cannot_run_offers_none_of_them(self):
        rescue = self.fy.use("fy_rescue")
        for button in ("suspect_off", "suspect_remove", "steam_again"):
            self.assertIsNone(rescue.allowed({"method": button, "t": "k"}, "k"))


class RemovedTests(Case):
    """Whoever finds a plugin gone learns why, and how to get it back. Somebody else may have pressed, or a script."""

    async def removes(self, *pids):
        for pid in pids:
            await self.error(pid)
            await self.pressed("suspect_remove")
            self.main.box = False

    async def opens(self, reads=True):
        """Framey's window opens. What it was told since then. `reads`: and the person dismisses that."""
        page = getattr(self, "own", None)
        if not page:
            page = self.own = await self.attach("panel", ParsingPage(FIRST))
            await self.healthy("panel")
        before = len(page.events())
        await self.fy.panel(True)
        await asyncio.sleep(0.1)
        said = [e[2] for e in page.events()[before:] if e[1] == "notice"]
        for note in [it["note"] for it in said if reads]:
            page.bind(
                id=0, gen="g", plugin="_core", method="note_read", arg=note, t=self.fy.CORE_TOK
            )
        await asyncio.sleep(0.05)
        await self.fy.panel(False)
        return said

    async def test_it_is_said_again_until_somebody_has_read_it(self):
        """The window that was told may load again before anybody sees it, as it does after the strip of tiles."""
        await self.removes("clock")
        for _ in range(3):
            self.assertEqual(len(await self.opens(reads=False)), 1)
        self.assertTrue((self.fy.CONF.parent / self.part.FILE).exists())
        self.fy.STEAM_ERROR = None  # Also over a restart.
        self.assertEqual(len(await self.opens()), 1)
        self.assertEqual(await self.opens(), [])
        self.assertFalse((self.fy.CONF.parent / self.part.FILE).exists())

    async def test_the_window_says_once_what_was_removed(self):
        await self.removes("clock")
        (said,) = await self.opens()
        self.assertEqual((said["title"], said["duration"]), ("Clock was removed", 0))
        self.assertIn("Its settings are kept.", said["body"])
        self.assertIn("add its file or link in Settings, Advanced, Add a plugin.", said["body"])
        self.assertEqual(await self.opens(), [])
        self.assertFalse((self.fy.CONF.parent / self.part.FILE).exists())

    async def test_each_is_read_by_itself(self):
        those = [{"id": pid, "name": pid.title(), "back": "Made up."} for pid in ("one", "two")]
        self.part.keep(self.fy, those)
        first, _ = await self.opens(reads=False)
        await self.fy.note_read(first["note"])
        self.assertEqual([it["title"] for it in await self.opens()], ["Two was removed"])

    async def test_also_after_framey_has_started_again(self):
        await self.removes("clock")
        self.fy.STEAM_ERROR = None
        self.assertEqual([x["title"] for x in await self.opens()], ["Clock was removed"])

    async def test_the_way_back_is_the_one_it_came_by(self):
        (self.loader.plugins / "clock" / ".catalog.json").write_text("{}")
        self.assertIn("in the Store", self.part.way_back(self.fy, "clock"))
        (self.loader.plugins / "lamp" / ".source").write_text("https://github.com/made-up/lamp")
        self.assertIn(
            "its link https://github.com/made-up/lamp in Settings",
            self.part.way_back(self.fy, "lamp"),
        )

    async def test_one_that_is_there_again_is_not_mentioned(self):
        await self.removes("clock")
        self.loader.plugin("clock", {"name": "Clock"})
        self.assertEqual(await self.opens(), [])

    async def test_it_waits_for_a_window_that_can_show_it(self):
        await self.removes("clock")
        await self.part.say_removed(self.fy)
        with mock.patch.object(self.fy, "notify_page", side_effect=ConnectionError("made-up")):
            self.assertEqual(await self.opens(), [])
        self.assertEqual(len(await self.opens()), 1)

    async def test_a_damaged_file_is_as_good_as_none(self):
        whole = {"id": "../clock", "name": "Clock", "back": "Made up."}
        for text in ("{", "[1]", '{"id": "clock"}', '[{"id": "clock"}]', json.dumps([whole])):
            with self.subTest(text=text):
                (self.fy.CONF.parent / self.part.FILE).write_text(text)
                self.fy.STEAM_ERROR = None
                self.assertEqual(self.part.removed(self.fy), [])


class BesideTests(Case):
    async def test_damage_is_drawn_first_and_this_comes_back_after_it(self):
        await self.error("clock")
        await self.fy.show_card(DAMAGE)
        self.assertEqual(self.card()["problem"], DAMAGE)
        self.assertFalse(self.shows())
        await self.fy.show_card(None)
        self.assertTrue(self.shows())

    async def test_five_presses_bring_it_back_and_do_not_replace_it(self):
        self.fy.launcher = mock.AsyncMock()
        await self.error("clock")
        for _ in range(5):
            await self.loader.core("toggle", {"anchor_x": 0.5})
        await asyncio.sleep(0.05)
        self.assertIn("delete window.FYRescueLater", self.main.exprs())
        self.assertTrue(self.shows())

    async def test_an_offer_after_five_presses_is_not_taken_away_by_a_healthy_steam(self):
        self.fy.launcher = mock.AsyncMock()
        for _ in range(5):
            await self.loader.core("toggle", {"anchor_x": 0.5})
        await asyncio.sleep(0.05)
        await self.look(2)
        self.assertTrue(self.fy.DOUBT)

    async def test_any_other_part_may_be_missing(self):
        for lost in ("fy_way_out", "fy_doubt", "fy_rescue", "fy_platform", "fy_steam_error"):
            with self.subTest(lost=lost):
                await self.asyncSetUp()
                self.fy.MODS[lost] = None
                await self.error("clock", "lamp")
                self.assertEqual(self.shows(), lost == "fy_way_out")
                await self.look(2)

    async def test_without_targets_nobody_is_the_cause(self):
        self.fy.targets, self.main.box = None, True
        await self.look(3)
        self.assertFalse(self.shows())

    async def test_a_fault_is_logged_once_and_goes_no_further(self):
        await self.puts_code("clock")
        with mock.patch.object(self.part, "suspects", side_effect=RuntimeError("made-up")):
            self.main.box = True
            await self.look(3)
        self.assertEqual(self.loader.errors.getvalue().count("made-up"), 1)


class SessionTests(CardCase):
    """fy_session asks for a look when it connects and with each of its own questions."""

    async def test_each_question_brings_a_look_and_a_reload_is_told(self):
        heard = []
        stand_in = types.SimpleNamespace(
            look=mock.AsyncMock(side_effect=lambda host, name: heard.append(("look", name))),
            loaded_again=lambda host, name: heard.append(("loaded again", name)),
            card=lambda host: None,
        )
        self.fy.MODS["fy_steam_error"] = stand_in
        self.fy.UI_SURFACE = "panel"
        session, real, naps = self.fy.use("fy_session"), asyncio.sleep, []

        async def sleep(seconds, *rest):
            if seconds != 5:
                return await real(seconds, *rest)
            naps.append(asyncio.get_running_loop().create_future())
            await naps[-1]

        self.addCleanup(setattr, session.asyncio, "sleep", real)
        session.asyncio.sleep = sleep
        page = H.Page(probe="object")
        await self.attach("bar", page)
        self.assertEqual(heard, [("look", "bar")])
        await H.settle(lambda: naps)
        naps.pop().set_result(None)
        await H.settle(lambda: len(heard) > 1)
        self.assertEqual(heard, [("look", "bar")] * 2)
        page.probe = "undefined"
        await H.settle(lambda: naps)
        naps.pop().set_result(None)
        await H.settle(lambda: len(heard) > 3)
        self.assertIn(("loaded again", "bar"), heard)

    async def test_the_first_look_comes_before_anything_goes_into_the_page(self):
        for name in ("main", "bar"):
            page = await self.attach(name, SteamPage())
            sent = page.exprs()
            looks = [n for n, text in enumerate(sent) if "ErrorBoundary" in text]
            put_in = [n for n, text in enumerate(sent) if "FYBar" in text or "Framey" in text]
            self.assertLess(looks[0], put_in[0], sent)

    async def test_with_framey_apart_from_steam_s_scripts_a_look_stays_apart_too(self):
        """fy_iso keeps Framey's scripts in a world of their own, where the page's scripts cannot change them."""
        self.loader.trust(isolation=True)
        page = H.WorldPage()
        await self.attach("main", page)
        self.assertTrue(await H.settle(lambda: page.has("Framey")))
        self.assertIn("object", str(await self.fy.LIVE["main"].look("typeof window.Framey")))
        self.assertEqual(page.evaluates()[-1]["contextId"], page.iso().id)

    async def test_the_question_reads_no_text_and_the_name_comes_from_one_place(self):
        part = self.fy.use("fy_steam_error")
        look, refresh = part.scripts(self.fy)
        self.assertIn('"ErrorBoundary"', look)
        self.assertFalse(re.search(r"textContent|innerText|innerHTML", look + refresh))
        self.assertNotIn("reload", refresh)


if __name__ == "__main__":
    unittest.main()
