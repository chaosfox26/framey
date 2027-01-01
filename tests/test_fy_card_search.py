"""The search for the plugin behind an error of Steam's: who stays off, who comes back, and what the card says.

Steam's page is made up here: `bad` says with which plugins it fails when it is drawn. test_rooms_error_card.py searches on a
real page."""

import asyncio
import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "fixtures" / "j"), str(HERE.parent)]

import fy_rooms
from test_fy_error_card_rooms import HERE_NOW, RoomCase
from test_fy_steam_error import SteamPage
import jharness as H


class DrawnPage(SteamPage):
    """Steam draws its page again after its Refresh, and when Framey asks for that."""

    bad, drew = None, 0

    def draws(self):
        self.drew += 1
        self.box = self.bad()

    async def send(self, obj):
        text = obj["params"].get("expression", "")
        if self.bad and "ErrorBoundary" in text and ".click()" in text:
            self.draws()
            self.heals = not self.box
        await super().send(obj)


class SearchCase(RoomCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.main = await self.attach("main", DrawnPage())
        self.main.probe = "object"
        await self.look()

        async def draw_anew():
            self.main.draws()
            return True

        self.rooms.draw_anew = draw_anew
        self.search = self.fy.use("fy_card_search")
        self.did = []
        real = self.fy.host.core

        async def core(method, arg=None):
            if method in ("enable", "disable"):
                self.did.append((method, arg if isinstance(arg, str) else arg["id"]))
            return await real(method, arg)

        self.fy.core = core

    def file(self):
        path = self.host.CONF.parent / self.search.FILE
        return json.loads(path.read_text()) if path.exists() else None

    async def open(self, *pids, bad):
        """All of them change the page that Steam shows, and it fails with these."""
        await self.in_steam(**{pid: HERE_NOW for pid in pids})
        self.did.clear()
        self.main.bad = lambda: bad({pid for pid in pids if self.host.enabled(pid)})
        self.main.box = True
        await self.look(2)
        self.assertEqual(self.card()["steam"]["name"], "")
        self.assertTrue(self.card()["steam"]["search"])

    async def searched(self):
        await self.pressed("suspect_search")
        self.assertTrue(await H.settle(lambda: not self.part.state(self.host).acting, 60))
        self.assertTrue(await H.settle(lambda: "busy" not in self.card()["steam"]))
        self.assertIsNone(self.file())


class Finds(SearchCase):
    async def test_the_one_that_brings_the_error_back_stays_off_and_the_others_come_back(self):
        await self.open("ant", "bee", "cat", bad=lambda on: "bee" in on)
        await self.searched()
        self.assertEqual((self.off(), self.rooms.on()), (["bee"], ["cat", "ant"]))
        self.assertEqual(
            self.did,
            [("disable", "ant"), ("disable", "bee"), ("enable", "bee"), ("disable", "bee")]
            + [("enable", "ant")],
        )
        self.assertEqual(self.card()["problem"], "Bee was the cause and is off now.")
        steam = self.card()["steam"]
        self.assertEqual((steam["name"], steam["done"], steam["over"]), ("Bee", "off", True))
        self.assertNotIn("search", steam)
        await self.look(3)
        self.assertTrue(self.shows(), "until somebody has read it")

    async def test_it_searches_too_when_no_plugin_has_code_of_its_own_in_steam_s_windows(self):
        """Framey loads that part only for a plugin that needs it. Seen in the headset: the search gave up at once."""
        await self.open("ant", "bee", bad=lambda on: "bee" in on)
        vars(self.fy).pop("targets", None)
        self.assertFalse(hasattr(self.host, "targets"))
        await self.searched()
        self.assertEqual((self.off(), self.rooms.on()), (["bee"], ["ant"]))

    async def test_two_at_once_are_both_found(self):
        await self.open("ant", "bee", "cat", bad=lambda on: on & {"ant", "cat"})
        self.main.bad = lambda: bool({"ant", "cat"} - set(self.off()))
        await self.searched()
        self.assertEqual(self.off(), ["ant", "cat"])
        self.assertEqual(
            self.card()["problem"], "These plugins were the cause and are off now: Cat, Ant."
        )
        self.assertEqual((self.card()["steam"]["name"], self.main.box), ("", False))

    async def test_an_error_of_steam_s_own_blames_nobody_and_all_come_back(self):
        await self.open("ant", "bee", bad=lambda on: True)
        await self.searched()
        self.assertEqual((self.off(), sorted(self.rooms.on())), ([], ["ant", "bee"]))
        said = "Steam's error stays, also without the plugins in this part of Steam. All of them are on again."
        self.assertEqual(self.card()["problem"], said)
        self.assertEqual(self.card()["steam"]["title"], "Steam ran into an error")
        await self.look(3)
        self.assertEqual(self.card()["problem"], said, "it stays while the error does")
        self.assertNotIn("search", self.card()["steam"])
        self.main.box = False
        await self.look()
        self.assertEqual(self.card(), {"close": 1})

    async def test_an_error_that_goes_by_steam_s_refresh_turns_nobody_off(self):
        await self.open("ant", "bee", bad=lambda on: False)
        await self.searched()
        self.assertEqual(self.did, [])
        self.assertEqual(self.card()["problem"], "Your plugins are on as before.")

    async def test_an_error_that_goes_by_itself_blames_nobody(self):
        """For example because the person went to another page of Steam's."""
        await self.open("ant", "bee", bad=lambda on: True)
        self.main.bad = lambda: not self.did  # Until the first plugin is touched.
        await self.searched()
        self.assertEqual(self.did, [("disable", "ant"), ("enable", "ant")])
        self.assertEqual(self.off(), [])
        self.assertEqual(self.card()["problem"], "Your plugins are on as before.")

    async def test_after_the_named_one_was_turned_off_in_vain_it_comes_back(self):
        await self.in_steam(ant=HERE_NOW, bee=HERE_NOW)
        self.fy.use("fy_way_out").state(self.fy).changed = ["bee"]
        self.main.bad = lambda: "ant" not in self.off()
        self.main.box = True
        await self.look(2)
        self.assertEqual(self.card()["steam"]["name"], "Bee")
        self.assertNotIn("search", self.card()["steam"])
        await self.pressed("suspect_off")
        self.assertIn("still there", self.card()["problem"])
        self.assertTrue(self.card()["steam"]["search"])
        await self.searched()
        self.assertEqual((self.off(), self.card()["steam"]["name"]), (["ant"], "Ant"))

    async def scripts_searched(self):
        self.main.bad = lambda: "lamp" not in self.off()
        await self.error("clock", "lamp")
        real = self.host.targets.add

        async def window():
            for pid in ("clock", "lamp"):
                if self.host.enabled(pid):
                    await real(pid, "main", "js", "one", "1")

        with mock.patch.object(self.part, "load_window_anew", lambda host: window()):
            await self.searched()
        self.assertEqual(self.off(), ["lamp"])
        self.assertEqual(self.card()["problem"], "Lamp is off now.")

    async def test_scripts_in_steam_s_page_are_searched_too(self):
        """Nothing can have the page drawn anew then, so the card says less: it is off, and the error is gone."""
        await self.scripts_searched()

    async def test_when_the_disk_is_full_in_the_middle_the_found_one_is_named_all_the_same(self):
        """Otherwise it would stay off without a word."""
        store, wrote = self.fy.use("fy_store"), []
        real = store.write_json_atomic

        def write(path, what, *more, **also):
            if path.name == self.search.FILE:
                wrote.append(list(what))
                if len(wrote) > 2:
                    raise OSError("full")
            return real(path, what, *more, **also)

        with mock.patch.object(store, "write_json_atomic", write):
            await self.scripts_searched()
        self.assertEqual(wrote, [["clock"], ["clock", "lamp"], ["clock"]])


class Middle(SearchCase):
    async def stops_at(self, pid):
        """The search goes on until this one is off, and hangs there."""
        self.gate = asyncio.get_running_loop().create_future()
        real = self.part.refreshed

        async def refreshed(*arg):
            if pid in self.off() and not self.gate.done():
                await self.gate
            return await real(*arg)

        change = mock.patch.object(self.part, "refreshed", refreshed)
        change.start()
        self.addCleanup(change.stop)
        await self.pressed("suspect_search")
        self.assertTrue(await H.settle(lambda: pid in self.off()))

    async def test_the_card_says_that_it_is_looking_and_can_be_hidden(self):
        await self.open("ant", "bee", bad=lambda on: "bee" in on)
        await self.stops_at("ant")
        card = self.card()
        self.assertEqual(
            (card["steam"]["title"], card["steam"]["busy"]), ("Looking for the plugin", True)
        )
        self.assertIn("This card says when it is done.", card["problem"])
        self.press(self.main, "card_later", card["token"])
        self.assertTrue(await H.settle(lambda: self.card() == {"close": 1}))
        self.gate.set_result(None)
        self.assertTrue(await H.settle(self.shows, 60))
        self.assertEqual(self.card()["steam"]["name"], "Bee")

    async def test_framey_ends_in_the_middle_and_the_next_one_turns_them_on_again(self):
        await self.open("ant", "bee", bad=lambda on: "bee" in on)
        await self.stops_at("bee")
        self.assertEqual((self.off(), self.file()), (["ant", "bee"], ["ant", "bee"]))
        # The next Framey: nothing of the first one's memory, only what is on disk.
        self.fy.STEAM_ERROR = None
        self.did.clear()
        await self.part.settle(self.host)
        self.assertEqual((self.off(), self.file()), ([], None))
        await self.jobs()
        self.assertEqual(sorted(self.rooms.on()), ["ant", "bee"])

    async def test_one_that_was_found_stays_off_when_framey_ends_after_that(self):
        await self.open("ant", "bee", bad=lambda on: "bee" in on)
        real, kept = self.search._keep, []
        with mock.patch.object(
            self.search,
            "_keep",
            lambda host, pids: (kept.append((list(pids), self.off())), real(host, pids)),
        ):
            await self.searched()
        self.assertEqual(
            kept,
            [
                (["ant"], []),
                (["ant", "bee"], ["ant"]),
                (["ant"], ["ant", "bee"]),
                ([], ["bee"]),
                ([], ["bee"]),
            ],
            "each stands there before it goes, and the found one until it is sure",
        )

    async def test_whoever_was_removed_or_turned_on_meanwhile_is_left_alone(self):
        for path, said in (("made", '["gone", "clock", 5, "../x"]'), ("bad", "{")):
            with self.subTest(path):
                (self.host.CONF.parent / self.search.FILE).write_text(said)
                self.fy.STEAM_ERROR = None
                self.did.clear()
                await self.part.settle(self.host)
                self.assertEqual((self.did, self.file()), ([], None))

    async def test_a_person_s_own_press_counts(self):
        await self.open("ant", "bee", "cat", bad=lambda on: "cat" in on)
        await self.stops_at("ant")
        # Not loader.core: that one takes Framey's lock away, and the search is waiting in the same line.
        await self.fy.core("disable", "bee")
        await self.fy.core("enable", "ant")
        self.gate.set_result(None)
        self.assertTrue(await H.settle(lambda: not self.part.state(self.host).acting, 60))
        self.assertEqual(
            self.off(), ["bee", "cat"], "Bee was turned off by hand, and Cat was found"
        )

    async def test_a_page_that_loads_anew_ends_it_and_all_come_back(self):
        await self.open("ant", "bee", bad=lambda on: "bee" in on)
        await self.stops_at("ant")
        self.part.loaded_again(self.host, "main")
        self.gate.set_result(None)
        self.assertTrue(await H.settle(lambda: not self.part.state(self.host).acting, 60))
        self.assertEqual(self.off(), [])
        self.assertEqual(self.card()["problem"], "Framey could not find out which plugin it is.")

    async def test_one_that_was_found_is_named_also_when_the_page_goes_away_after_that(self):
        """It stays off, so the card must say so."""
        await self.open("ant", "bee", bad=lambda on: "bee" in on)
        real = self.part.refreshed

        async def refreshed(*arg):
            if self.did.count(("disable", "bee")) == 2:
                self.part.loaded_again(self.host, "main")
            return await real(*arg)

        with mock.patch.object(self.part, "refreshed", refreshed):
            await self.searched()
        self.assertEqual((self.off(), self.card()["steam"]["name"]), (["bee"], "Bee"))
        self.assertEqual(
            self.card()["problem"], "Bee is off. Press Refresh in Steam to see whether that helped."
        )

    async def test_many_that_were_found_are_not_all_listed(self):
        """The card has to fit a small window."""
        pids = ["ant", "bee", "cat", "dog", "elk"]
        await self.open(*pids, bad=lambda on: bool(on))
        await self.searched()
        self.assertEqual(self.off(), pids)
        self.assertIn("are off now: Elk, Dog, Cat and 2 more.", self.card()["problem"])

    async def test_when_nothing_can_be_kept_nothing_is_turned_off(self):
        await self.open("ant", "bee", bad=lambda on: "bee" in on)
        with mock.patch.object(
            self.fy.use("fy_store"), "write_json_atomic", side_effect=OSError("full")
        ):
            await self.searched()
        self.assertEqual((self.off(), self.did), ([], []))
        self.assertEqual(self.card()["problem"], "Framey could not find out which plugin it is.")

    async def test_one_that_does_not_come_back_is_said(self):
        await self.open("ant", "bee", bad=lambda on: "bee" in on)
        real = self.fy.core

        async def core(method, arg=None):
            return (
                {"error": "made up"}
                if (method, arg) == ("enable", "ant")
                else await real(method, arg)
            )

        self.fy.core = core
        await self.searched()
        self.assertEqual(self.off(), ["ant", "bee"])
        self.assertIn("Bee was the cause and is off now.", self.card()["problem"])
        self.assertIn("Could not be turned on again: Ant.", self.card()["problem"])

    async def ends_without_ant(self, bad):
        """Ant can be turned off, but not on again. From the first turn on, the error is there or not as `bad` says."""
        await self.open("ant", "bee", bad=lambda on: True)
        self.main.bad = lambda: bad or not self.did
        real = self.fy.core

        async def core(method, arg=None):
            return (
                {"error": "made up"}
                if (method, arg) == ("enable", "ant")
                else await real(method, arg)
            )

        self.fy.core = core
        await self.searched()
        self.assertEqual(self.off(), ["ant"])
        return self.card()["problem"]

    async def test_with_one_still_off_it_does_not_say_that_all_are_on(self):
        self.assertEqual(
            await self.ends_without_ant(bad=True),
            "Steam's error stays, also without the plugins in this part of Steam. Could not be turned on again: Ant.",
        )

    async def test_nor_when_the_error_is_gone(self):
        self.assertEqual(
            await self.ends_without_ant(bad=False),
            "Could not be turned on again: Ant.",
        )

    async def test_without_that_part_the_card_is_as_before(self):
        self.fy.MODS["fy_card_search"] = None
        await self.in_steam(ant=HERE_NOW, bee=HERE_NOW)
        self.main.box = True
        await self.look(2)
        self.assertTrue(self.shows())
        self.assertNotIn("search", self.card()["steam"])
        self.press(self.main, "suspect_search")
        await asyncio.sleep(0.2)
        self.assertEqual(self.off(), [])

    async def test_the_name_of_its_file_is_the_same_in_both_places(self):
        self.assertEqual(self.part.SEARCH_NOTE, self.search.FILE)


class LanguageTests(unittest.TestCase):
    def test_all_that_the_card_says_about_a_search_is_german_too(self):
        import fy_language
        import fy_steam_error as card

        two = "Clock, Lamp"
        texts = {
            card.LOOKING: "Das Plugin wird gesucht",
            card.CAUSE % "Clock": "Es lag an Clock, das ist jetzt aus.",
            card.CAUSES % (two + " and 2 more"): "Es lag an diesen Plugins, sie sind jetzt aus: "
            "Clock, Lamp und 2 weitere.",
            " ".join(
                [card.CAUSE % "Clock", card.STILL_OFF % two]
            ): "Es lag an Clock, das ist jetzt aus. Ließ sich nicht wieder einschalten: Clock, Lamp.",
            card.how_it_is("Clock", "off", True): "Clock ist jetzt aus.",
            card.how_it_is("Clock", "removed", True): "Clock wurde entfernt.",
            card.HERE
            % "Clock": "Vielleicht liegt es an einem Plugin. Framey weiß nicht, an welchem. "
            "Nur Clock ändert diese Seite von Steam.",
        }
        plain = [card.ONE_BY_ONE, card.NOT_THEM, card.ALL_ON, card.PASSED, card.NOT_FOUND]
        host = types.SimpleNamespace(ROOT=HERE.parent, pref=lambda key, default: "de", log=print)
        said = fy_language.said(host, [*texts, *plain])
        self.assertEqual({text: said.get(text) for text in texts}, texts)
        for text in plain:
            self.assertIn(text, said)

    def test_a_card_whose_title_says_that_the_error_is_gone_does_not_say_it_again(self):
        """Seen in the headset: the title said it, and the end of the text did too."""
        import fy_card_search as search
        import fy_steam_error as card

        meta = {"name": "Clock"}
        host = types.SimpleNamespace(manifest=lambda folder: meta, plugin_dir=lambda pid: pid)
        ends = [
            search.Ended(search.FOUND, ["ant"], sure=True),
            search.Ended(search.FOUND, ["ant"], sure=False),
            search.Ended(search.FOUND, ["ant", "bee"], sure=True),
            search.Ended(search.PASSED),
            search.Ended(search.PASSED, left=["ant"]),
        ]
        with mock.patch.object(card, "name", lambda host, pid: pid.title()):
            texts = [
                card.found_out(host, search, card.Case("main", [], "", "", ""), e) for e in ends
            ]
        texts += [card.how_it_is("Clock", done, True) for done in ("off", "removed")]
        for text in texts:
            self.assertTrue(text)
            self.assertNotIn("error", text.lower(), text)

    def test_a_search_after_which_the_error_is_there_does_not_say_that_it_is_gone(self):
        import fy_card_search as search
        import fy_steam_error as card

        ended = search.Ended(search.PASSED, gone=False)
        case = card.Case("main", [], "", "", "")
        self.assertEqual(
            card.found_out(None, search, case, ended),
            "The error is still there. Your plugins are on as before.",
        )


if __name__ == "__main__":
    unittest.main()
