"""One plugin was turned on, changed or updated, and Steam's page breaks soon after: only that one is turned off."""

import asyncio
import json
import unittest
from unittest import mock

from test_fy_way_out import Case, H

HELD = "Clock was turned off"


class HeldCase(Case):
    def part(self):
        return self.fy.use("fy_way_out")

    def off(self):
        return self.fy.settings()["disabled"]

    def file(self):
        return json.loads((self.fy.CONF.parent / "steam-page.json").read_text())

    async def good_start(self, without=()):
        """Two calm minutes. So it is known what runs well."""
        for pid in without:
            await self.loader.core("disable", pid)
        page = await self.start()
        await self.five_seconds(25)
        self.assertIsNotNone(self.fy.WAY_OUT.good)
        return page

    def change(self, pid, version="1.1.0"):
        self.loader.plugin(pid, {"name": pid.title(), "version": version})

    async def turn_on(self, pid):
        await self.loader.core("enable", pid)
        await self.shown()

    async def update(self, *pids):
        for pid in pids:
            self.change(pid)
            await self.fy.reload(pid, "update")
        await self.shown()

    async def shown(self):
        """Framey's window loads anew, and with it the plugin that is new in it."""
        await self.fy.refresh()
        await self.until(lambda: self.steam.page.has_framey)

    def framey_starts_again(self):
        self.fy.WAY_OUT = None


class HeldTests(HeldCase):
    async def test_the_one_that_was_turned_on_is_off_after_the_first_break_and_the_other_comes_back(
        self,
    ):
        page = await self.good_start(without=["clock"])
        await self.turn_on("clock")
        self.assertEqual(await self.reload(page), 1)
        self.assertEqual((self.off(), self.bad()), (["clock"], 0))
        self.on()

    async def test_the_one_that_was_updated(self):
        page = await self.good_start()
        await self.update("lamp")
        page = await self.crash(page)
        self.assertEqual((page.plugins(), self.off()), (1, ["lamp"]))
        self.on()

    async def test_all_that_were_changed_when_nobody_knows_which(self):
        page = await self.good_start()
        self.loader.plugin("sun", {"name": "Sun"})
        await self.update("clock", "sun")
        self.assertEqual(await self.reload(page), 1)
        self.assertEqual(self.off(), ["clock", "sun"])
        why = self.part().why_off(self.fy, "clock")
        self.assertIn("Sun", why)
        self.assertIn("cannot tell", why)

    async def test_the_first_plugin_somebody_ever_adds(self):
        """Nothing ran before, and Steam's page was fine for two minutes."""
        page = await self.good_start(without=["clock", "lamp"])
        await self.turn_on("clock")
        self.assertEqual(await self.reload(page), 0)
        self.assertEqual(self.off(), ["clock", "lamp"])
        self.on()

    async def test_after_that_it_goes_on_without_it_and_three_breaks_turn_all_off(self):
        page = await self.good_start(without=["clock"])
        await self.turn_on("clock")
        for left in (1, 1, 1):
            self.assertEqual(await self.reload(page), left)
        self.assertEqual(self.bad(), 2)
        self.on()
        self.assertEqual(await self.reload(page), 0)
        await self.turned_off()

    async def test_on_again_by_the_person_it_has_one_new_chance(self):
        page = await self.good_start(without=["clock"])
        for _ in range(5):
            await self.turn_on("clock")
            self.assertEqual(self.part().why_off(self.fy, "clock"), "")
            self.assertEqual(await self.reload(page), 1)
            self.assertEqual((self.off(), self.bad()), (["clock"], 0))
        self.on()

    async def test_on_again_and_fine_it_counts_like_any_other(self):
        page = await self.good_start(without=["clock"])
        await self.turn_on("clock")
        await self.reload(page)
        await self.turn_on("clock")
        await self.five_seconds(25)
        self.assertEqual(self.file()["held"], {})
        self.assertEqual(await self.reload(page), 2)
        self.assertEqual(await self.reload(page), 2)
        self.assertEqual((self.off(), self.bad()), ([], 1))

    async def test_one_that_was_there_before_and_did_not_start_in_this_page_is_left_alone(self):
        page = await self.good_start(without=["clock"])
        part = self.part()
        part.state(self.fy).changed = ["clock"]
        self.assertEqual(await self.reload(page), 1)
        self.assertEqual(await self.reload(page), 1)
        self.assertEqual((self.off(), self.bad()), (["clock"], 1))

    async def test_the_watcher_knows_who_froze_steam(self):
        await self.good_start()
        await self.update("lamp")
        self.part().ended(self.fy, "frozen", "clock")
        self.assertEqual((self.off(), self.bad()), (["clock"], 0))
        self.assertIn("froze", self.part().why_off(self.fy, "clock"))
        self.assertIsNotNone(self.fy.WAY_OUT.life, "the page lives on with the others")
        self.on()

    async def test_the_rooms_do_not_hear_of_a_break_somebody_is_held_for(self):
        """They would take the changes of all the others to Steam's pages away."""
        page = await self.good_start(without=["clock"])
        await self.turn_on("clock")
        await self.reload(page)
        self.assertEqual(self.part().breaks(self.fy, 0), 0)


class OneFreezeTests(HeldCase):
    """The page is damaged when a freeze was ended, and may go away soon after. That is the same break."""

    async def frozen(self, *pid):
        page = await self.start()
        self.part().ended(self.fy, "frozen", *pid)
        return page

    async def test_the_end_of_the_page_soon_after_is_not_a_second_break(self):
        page = await self.frozen()
        self.assertEqual(self.bad(), 1)
        self.assertEqual(await self.reload(page), 2)
        self.assertEqual((self.off(), self.bad()), ([], 1))

    async def test_nor_when_somebody_is_held_for_the_freeze(self):
        page = await self.frozen("clock")
        self.assertEqual(await self.reload(page), 1)
        self.assertEqual((self.off(), self.bad()), (["clock"], 0))

    async def test_another_freeze_is(self):
        await self.frozen()
        self.part().ended(self.fy, "frozen")
        self.assertEqual(self.bad(), 2)

    async def test_an_end_much_later_is(self):
        page = await self.frozen()
        await self.five_seconds(13)
        await self.reload(page)
        self.assertEqual(self.bad(), 2)


class NobodyTests(HeldCase):
    """The same start, and nobody is held."""

    async def new(self):
        page = await self.good_start(without=["clock"])
        await self.turn_on("clock")
        return page

    async def nobody(self, page):
        self.assertEqual((page.plugins() > 0, self.off(), self.bad()), (True, [], 0))
        self.on()

    async def test_when_steamvr_started_again(self):
        page = await self.new()
        self.steam.steamvr = "8-1"
        await self.nobody(await self.crash(page))

    async def test_when_steam_was_updated(self):
        page = await self.new()
        self.steam.versions["steam"] = "101"
        await self.nobody(await self.crash(page))

    async def test_when_the_headset_slept(self):
        page = await self.new()
        page.frozen = True
        await self.five_seconds(4)
        page.frozen = False
        await self.five_seconds()
        await self.nobody(page)

    async def test_when_it_ran_well_for_two_minutes(self):
        page = await self.new()
        await self.five_seconds(25)
        await self.reload(page)
        self.assertEqual((self.off(), self.bad()), ([], 0))

    async def test_when_no_good_start_is_known_yet(self):
        """Right after an update from Framey 1.0 every plugin is new to it. None of them was changed."""
        page = await self.start()
        self.assertEqual(await self.reload(page), 2)
        self.assertEqual((self.off(), self.bad()), ([], 1))

    async def test_when_the_settings_cannot_be_read_it_counts_as_before(self):
        page = await self.new()
        with mock.patch.object(self.fy, "unreadable", lambda: True):
            await self.reload(page) if page.has_framey else None
        self.assertEqual((self.off(), self.bad()), ([], 1))

    async def test_when_the_settings_cannot_be_saved_it_counts_as_before(self):
        page = await self.new()

        def full(_):
            raise OSError("no space")

        with mock.patch.object(self.fy, "save", full):
            await self.reload(page)
        self.assertEqual((self.off(), self.bad()), ([], 1))


class RestartTests(HeldCase):
    async def test_framey_starts_again_in_the_middle(self):
        page = await self.good_start(without=["clock"])
        await self.turn_on("clock")
        await self.stop_watching()
        self.framey_starts_again()
        page = await self.start()
        self.assertEqual(page.plugins(), 2)
        self.assertEqual(await self.reload(page), 1)
        self.assertEqual(self.off(), ["clock"])

    async def test_the_headset_was_switched_off_by_force(self):
        """A frozen headset leaves nothing else to do. The plugin must not freeze it again."""
        await self.good_start(without=["clock"])
        await self.turn_on("clock")
        await self.stop_watching()
        file = self.fy.CONF.parent / "steam-page.json"
        file.write_text(json.dumps({**self.file(), "trying": "an-earlier-start-of-the-headset"}))
        self.framey_starts_again()
        page = await self.start()
        self.assertEqual((page.plugins(), self.off(), self.bad()), (1, ["clock"], 0))

    async def test_what_is_held_is_still_known_after_a_restart(self):
        page = await self.good_start(without=["clock"])
        await self.turn_on("clock")
        await self.reload(page)
        self.framey_starts_again()
        self.assertIn("broke soon", self.part().why_off(self.fy, "clock"))
        await self.turn_on("clock")
        self.assertEqual(await self.reload(page), 1)
        self.assertEqual(self.off(), ["clock"])

    async def test_a_damaged_note_of_it_is_as_good_as_none(self):
        for held in ("x", [], {"clock": 3}, {"clock": {"why": "nonsense", "with": 4}}, {"../x": {}}):
            with self.subTest(held=held):
                (self.fy.CONF.parent / "steam-page.json").write_text(json.dumps({"held": held}))
                self.framey_starts_again()
                self.assertEqual(self.part().why_off(self.fy, "clock"), "")


class WordsTests(HeldCase):
    def said(self, page):
        return [event[2] for event in page.events() if event[1] == "notice"]

    async def held(self):
        page = await self.good_start(without=["clock"])
        await self.turn_on("clock")
        await self.reload(page)
        return page

    async def test_the_window_says_who_and_what_and_leads_to_its_card(self):
        page = await self.held()
        await self.fy.panel(True)
        self.assertTrue(await H.settle(lambda: self.said(page), 2))
        note = self.said(page)[0]
        self.assertEqual(note["title"], HELD)
        self.assertIn("Steam's page broke soon after it started", note["body"])
        self.assertEqual([it["id"] for it in note["actions"]], ["open:modules"])
        self.assertEqual(note["duration"], 0)
        await self.fy.note_read(note["note"])
        await self.fy.panel(False)
        await self.fy.panel(True)
        await asyncio.sleep(0.05)
        self.assertEqual(len(self.said(page)), 1, "read is read")
        self.assertIn("Steam's page broke", self.part().why_off(self.fy, "clock"), "on its card")

    async def test_the_icon_says_it_until_the_window_has(self):
        await self.held()
        [text] = [text for text, _ in self.fy.bar_code() if "FYBar.news(" in text]
        self.assertIn(HELD, text)

    async def test_a_window_that_is_open_hears_of_it_at_once(self):
        page = await self.good_start(without=["clock"])
        await self.fy.panel(True)
        await self.turn_on("clock")
        await self.reload(page)
        self.assertTrue(await H.settle(lambda: self.said(page), 2))

    async def test_all_of_it_is_in_german_too(self):
        page = await self.good_start(without=["clock", "lamp"])
        for pids in (["clock"], ["clock", "lamp"]):
            self.assertTrue(self.part().hold(self.fy, self.fy.WAY_OUT, pids, "soon"))
            await self.fy.panel(True)
            await H.settle(lambda: self.said(page), 2)
            note = self.said(page)[-1]
            texts = [note["title"], note["body"], note["title"] + ". Press to see why."]
            with mock.patch.object(self.fy, "pref", lambda name, other=None: "de"):
                german = self.fy.use("fy_language").said(self.fy, texts)
            self.assertEqual(len(german), 3, german)
            for text in german.values():
                for english in ("Steam's", "turned", "again", "more"):
                    self.assertNotIn(english, text)
            self.fy.WAY_OUT.held["clock"]["told"] = True
            await self.fy.panel(False)

    async def test_off_by_the_person_nothing_is_said(self):
        page = await self.held()
        await self.turn_on("clock")
        await self.fy.panel(True)
        await asyncio.sleep(0.05)
        self.assertEqual(self.said(page), [])

    async def test_a_removed_one_is_not_named(self):
        page = await self.held()
        await self.loader.core("uninstall", {"id": "clock"})
        self.assertEqual(self.part().why_off(self.fy, "clock"), "")
        await self.fy.panel(True)
        await asyncio.sleep(0.05)
        self.assertEqual([it for it in self.said(page) if "Clock was turned off" in it["title"]], [])


if __name__ == "__main__":
    unittest.main()
