"""When Steam's page breaks, nobody is held back who had run well for two minutes, or who can have had no part in it."""

import json
import unittest
from unittest import mock

from test_fy_way_out_held import HeldCase


class InnocentTests(HeldCase):
    def inside(self, pid, name="steam.js"):
        """A plugin that has a part inside Steam and no page in Framey's window."""
        self.loader.plugin(pid, {"name": pid.title(), "api": 1, "steam": name})
        folder = self.loader.plugins / pid
        (folder / "main.js").unlink(missing_ok=True)
        (folder / name).write_text("1")
        return folder / name

    def runs(self, *pids):
        self.part().starting(self.fy, list(pids))

    async def test_of_several_added_one_after_the_other_those_that_ran_for_two_minutes_stay(self):
        """Somebody fills a new Framey from the Store, one plugin a minute. The last one breaks Steam's page."""
        page = await self.good_start(without=["clock", "lamp"])
        self.loader.plugin("sun", {"name": "Sun"})
        await self.loader.core("disable", "sun")
        for pid in ("clock", "lamp", "sun"):
            await self.turn_on(pid)
            await self.five_seconds(14 if pid != "sun" else 2)
        self.assertEqual(await self.reload(page), 1)
        self.assertEqual(self.off(), ["lamp", "sun"], "clock had run for over two minutes")

    async def test_one_inside_steam_is_known_after_framey_s_window_loaded_anew(self):
        """It does not start with the window, so the window's list of all plugins is not all that run."""
        page = await self.good_start()
        self.inside("shelf")
        self.runs("shelf")
        await self.five_seconds(25)
        await self.shown()  # The window loads anew, with clock and lamp in it.
        await self.five_seconds(25)
        self.assertEqual(await self.reload(page), 2)
        self.runs("shelf")
        self.assertEqual(await self.reload(page), 2)
        self.assertEqual((self.off(), self.bad()), ([], 1), "it had been on all the time")

    async def test_one_inside_steam_that_is_new_is_held_also_when_the_window_loaded_anew_meanwhile(
        self,
    ):
        page = await self.good_start()
        self.inside("shelf")
        self.runs("shelf")
        await self.shown()
        self.assertEqual(await self.reload(page), 2)
        self.assertEqual((self.off(), self.bad()), (["shelf"], 0))

    async def test_a_new_part_inside_steam_is_new_code(self):
        """Its maker works on it and leaves the version as it is."""
        page = await self.good_start()
        file = self.inside("shelf")
        self.runs("shelf")
        await self.five_seconds(25)
        file.write_text("for (;;);")
        self.runs("shelf")
        await self.reload(page)
        self.assertEqual((self.off(), self.bad()), (["shelf"], 0))

    async def test_a_new_plugin_in_framey_s_window_is_not_held_for_a_freeze_inside_steam(self):
        """The watcher cannot say who froze Steam, but it knows who had code there."""
        await self.good_start()
        self.inside("shelf")
        self.runs("shelf")
        await self.five_seconds(25)
        await self.update("lamp")
        self.part().ended(self.fy, "frozen", None, ["shelf"])
        self.assertEqual((self.off(), self.bad()), ([], 1))
        page = self.steam.page
        await self.five_seconds(13)
        await self.reload(page)
        self.assertEqual(self.off(), ["lamp"], "it is still new, and watched")

    async def test_tried_again_right_after_a_freeze_it_has_one_chance_and_not_two(self):
        page = await self.good_start(without=["clock"])
        await self.turn_on("clock")
        self.part().ended(self.fy, "frozen", "clock")
        await self.five_seconds(2)
        await self.turn_on("clock")
        self.assertEqual(await self.reload(page), 1)
        self.assertEqual(self.off(), ["clock"])

    async def test_switched_off_by_force_the_words_do_not_speak_of_steam_s_page(self):
        await self.good_start(without=["clock"])
        await self.turn_on("clock")
        await self.stop_watching()
        file = self.fy.CONF.parent / "steam-page.json"
        file.write_text(json.dumps({**self.file(), "trying": "an-earlier-start-of-the-headset"}))
        self.framey_starts_again()
        await self.start()
        why = self.part().why_off(self.fy, "clock")
        self.assertIn("The headset was switched off soon after it started", why)
        self.framey_starts_again()
        self.assertEqual(self.part().why_off(self.fy, "clock"), why, "also after the next start")

    async def test_one_that_is_off_already_is_not_turned_off_again(self):
        """The person was quicker."""
        page = await self.good_start(without=["clock"])
        await self.turn_on("clock")
        await self.loader.core("disable", "clock")
        await self.reload(page)
        self.assertEqual((self.part().why_off(self.fy, "clock"), self.bad()), ("", 1))

    async def test_nothing_of_the_one_that_is_held_goes_into_the_new_page(self):
        """Its backend had put a script into Steam's page. Framey puts those back by itself after each reload."""
        page = await self.closed_window()
        targets = self.fy.use("fy_targets").get(self.fy)
        await targets.add_js("clock", "main", "face", "CLOCK_CODE()")
        await self.five_seconds(25)
        await targets.add_js("lamp", "main", "light", "LAMP_CODE()")
        await targets.add_css("lamp", "main", "look", "b{}")
        before = page.exprs()
        for way in (page.load_again, page.crash):
            way()
            await self.five_seconds(2)
            await self.until(lambda: page.has_framey)
        self.assertEqual(self.off(), ["lamp"])
        came = "".join(page.exprs()[len(before) :])
        self.assertEqual(("CLOCK_CODE()" in came, "LAMP_CODE()" in came), (True, False))

    async def test_many_that_are_held_together_are_all_remembered(self):
        """The notes about them are longer than a small file."""
        await self.good_start(without=["clock"])
        many = ["plugin-with-a-long-name-%03d" % number for number in range(70)]
        for pid in many:
            self.loader.plugin(pid, {"name": pid})
        self.assertTrue(self.part().hold(self.fy, self.fy.WAY_OUT, many, "soon"))
        self.framey_starts_again()
        self.assertIn("67 more", self.part().why_off(self.fy, many[0]))

    async def test_nobody_is_held_when_the_person_started_steam_again(self):
        """Steam's program goes on when only its page breaks. So it is another one after a restart by hand."""
        self.instead("fy_platform", steam_started=lambda: self.steam_program)
        self.steam_program = "7-7"
        page = await self.good_start(without=["clock"])
        await self.turn_on("clock")
        self.steam_program = "9-9"
        page = await self.crash(page)
        self.assertEqual((page.plugins(), self.off(), self.bad()), (2, [], 1))
        page = await self.crash(page)
        self.assertEqual((page.plugins(), self.off()), (1, ["clock"]), "the same Steam: now it is a break")

    async def test_nobody_is_held_when_the_headset_slept_and_steam_s_page_came_anew(self):
        slept = [100.0]
        self.instead("fy_way_out", slept=lambda: slept[0])
        page = await self.good_start(without=["clock"])
        await self.turn_on("clock")
        slept[0] += 3600
        page = await self.crash(page)
        self.assertEqual((page.plugins(), self.off(), self.bad()), (2, [], 0))

    async def test_the_words_after_a_forced_end_are_in_german_too(self):
        await self.good_start(without=["clock"])
        for pids in (["clock"], ["clock", "lamp"]):
            self.assertTrue(self.part().hold(self.fy, self.fy.WAY_OUT, pids, "forced"))
            why = self.part().why_off(self.fy, "clock")
            with mock.patch.object(self.fy, "pref", lambda name, other=None: "de"):
                german = self.fy.use("fy_language").said(self.fy, [why])
            self.assertIn("Headset", german.get(why, ""), why)
            self.assertNotIn("switched", german[why])

    async def test_a_sleep_long_ago_excuses_no_break_of_today(self):
        slept = [100.0]
        self.instead("fy_way_out", slept=lambda: slept[0])
        page = await self.good_start()
        slept[0] += 3600
        await self.five_seconds(2)
        await self.crash(page)
        self.assertEqual(len(self.fy.WAY_OUT.broken), 1)


if __name__ == "__main__":
    unittest.main()
