"""Framey in another language: what is offered, what is chosen, and that English costs nothing."""

import json
import pathlib
import sys
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

GERMAN = {"name": "Deutsch", "read_by": "", "words": {"c.back": "Zurück", "c.close": "Schließen"}}


class LanguageCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.fy = self.loader.fy
        self.addAsyncCleanup(self.loader.close)
        self.root = self.loader.root
        # Each test says itself which languages there are. What Framey ships is set aside.
        self.shipped = {f.stem: f.read_text() for f in (self.root / "words").glob("*.json")}
        for code in self.shipped:
            (self.root / "words" / (code + ".json")).unlink()

    def file(self, code, value):
        text = value if isinstance(value, str) else json.dumps(value)
        (self.root / "words" / (code + ".json")).write_text(text)

    def window(self):
        return self.fy.main_code()[0][0]


class EnglishTests(LanguageCase):
    async def test_the_window_is_the_same_and_the_part_is_not_even_loaded(self):
        self.file("de", GERMAN)
        for lang in ("", "en"):
            with self.subTest(lang):
                await self.loader.core("prefs_set", {"lang": lang})
                self.fy.MODS.pop("fy_language", None)
                self.assertNotIn("words/", self.window())
                self.assertNotIn("fy_language", self.fy.MODS)


class ChosenTests(LanguageCase):
    async def test_only_the_chosen_language_is_in_the_window(self):
        self.file("de", GERMAN)
        self.file("fr", {**GERMAN, "name": "Français", "words": {"c.back": "Retour"}})
        self.assertEqual(await self.loader.core("language_set", {"code": "de"}), {"ok": True})
        self.assertIn(json.dumps("Zurück"), self.window())
        self.assertNotIn("Retour", self.window())
        self.assertIn('"lang": "de"', self.window())

    async def test_a_language_of_one_country_uses_the_common_one(self):
        self.file("de", GERMAN)
        await self.loader.core("prefs_set", {"lang": "de-AT"})
        self.assertIn(json.dumps("Zurück"), self.window())
        self.assertEqual((await self.loader.core("language_list"))["chosen"], "de")

    async def test_what_a_country_does_not_have_comes_from_the_common_one(self):
        self.file("de", GERMAN)
        self.file("de-AT", {"name": "Österreich", "words": {"c.back": "Retour"}})
        await self.loader.core("prefs_set", {"lang": "de-AT"})
        window = self.window()
        self.assertIn(json.dumps("Retour"), window)
        self.assertIn(json.dumps("Schließen"), window)
        found = await self.loader.core("language_list")
        self.assertEqual(found["chosen"], "de-AT")
        austria = next(x for x in found["languages"] if x["code"] == "de-AT")
        self.assertEqual(austria["keys"], ["c.back", "c.close"])
        self.file("de-AT", "{")
        self.assertIn(json.dumps("Zurück"), self.window())
        self.assertEqual((await self.loader.core("language_list"))["chosen"], "de")

    async def test_a_text_that_nobody_can_see_is_no_word(self):
        for nothing in (" ", "\u200b", "\u3164", "\u00a0\u2060"):
            with self.subTest(repr(nothing)):
                self.file("de", {**GERMAN, "words": {"c.back": nothing, "c.close": "Schließen"}})
                await self.loader.core("prefs_set", {"lang": "de"})
                self.assertNotIn('"c.back": ' + json.dumps(nothing), self.window())
                (german,) = (await self.loader.core("language_list"))["languages"]
                self.assertEqual(german["keys"], ["c.close"])
                self.file("de", {**GERMAN, "name": nothing})
                self.assertEqual((await self.loader.core("language_list"))["damaged"], ["de"])

    async def test_half_a_part_is_named_as_damaged(self):
        path = self.root / "fy_language.py"
        whole = path.read_text()
        startup = self.fy.use("fy_startup")
        self.assertTrue(startup.reads_whole(self.fy, "fy_language.py"))
        path.write_text(whole[: whole.index("\nMETHODS = ")] + "\n")
        self.assertFalse(startup.reads_whole(self.fy, "fy_language.py"))

    async def test_a_language_that_went_away_leaves_english(self):
        await self.loader.core("prefs_set", {"lang": "de"})
        self.assertNotIn("words/", self.window())
        self.assertEqual((await self.loader.core("language_list"))["chosen"], "")

    async def test_a_damaged_file_leaves_english_and_is_named(self):
        for what, bad in {
            "no JSON": "{",
            "a list": "[]",
            "no name": {**GERMAN, "name": ""},
            "words that are no texts": {**GERMAN, "words": {"c.back": 5}},
            "too much": {**GERMAN, "words": {"k.%d" % i: "x" for i in range(6001)}},
            "a text that is too long": {**GERMAN, "words": {"c.back": "x" * 1025}},
        }.items():
            with self.subTest(what):
                self.file("de", bad)
                await self.loader.core("prefs_set", {"lang": "de"})
                self.assertNotIn("words/", self.window())
                found = await self.loader.core("language_list")
                self.assertEqual((found["chosen"], found["languages"]), ("", []))
                self.assertEqual(found["damaged"], ["de"])

    async def test_a_broken_part_still_leaves_a_window_in_english(self):
        self.file("de", GERMAN)
        await self.loader.core("prefs_set", {"lang": "de"})
        with mock.patch.object(
            self.fy.use("fy_language"), "script", side_effect=RuntimeError("made-up")
        ):
            self.assertIn("c.back", self.window())
        with mock.patch.dict(self.fy.MODS, {"fy_language": None}):
            self.assertIn("c.back", self.window())

    async def test_a_link_is_not_followed(self):
        outside = self.loader.base / "elsewhere.json"
        outside.write_text(json.dumps(GERMAN))
        (self.root / "words" / "de.json").symlink_to(outside)
        self.assertEqual((await self.loader.core("language_list"))["languages"], [])

    async def test_words_cannot_run_anything(self):
        self.file("de", {**GERMAN, "words": {"c.back": "</script>\u2028'\");alert(1)//"}})
        await self.loader.core("prefs_set", {"lang": "de"})
        self.assertIn(json.dumps("</script>\u2028'\");alert(1)//"), self.window())
        self.assertNotIn("\u2028", self.window())


class SaidTests(LanguageCase):
    """Sentences that are written where they are used, and what Steam's bar says."""

    SAID = {
        "Press again.": "Drück nochmal.",
        "SteamVR did not answer.": "SteamVR hat nicht geantwortet.",
        "Opening Framey": "Framey geht auf",
    }

    async def test_they_come_with_the_chosen_language_and_never_with_english(self):
        self.file("de", {**GERMAN, "said": self.SAID})
        self.assertNotIn("core.saying = ", self.window())
        await self.loader.core("language_set", {"code": "de"})
        self.assertIn("core.saying = ", self.window())
        self.assertIn(json.dumps("Drück nochmal."), self.window())

    async def test_their_reader_is_a_file_of_the_window_and_comes_before_the_words(self):
        """So a damaged one is found, as every other file is. The words bring no code of their own."""
        self.file("de", {**GERMAN, "said": self.SAID})
        self.assertNotIn("fy-said.js", self.fy.wanted_parts())
        await self.loader.core("prefs_set", {"lang": "de"})
        self.assertIn("fy-said.js", self.fy.wanted_parts())
        window = self.window()
        order = ['.str("en",', "core.saying = ", '.str("de",', ".saying?.("]
        self.assertEqual(order, sorted(order, key=window.index))
        _, words = self.fy.use("fy_language").script(self.fy, "de")
        self.assertNotIn("core.saying = ", words)

    async def test_a_language_without_them_sends_none(self):
        self.file("de", GERMAN)
        await self.loader.core("prefs_set", {"lang": "de"})
        self.assertNotIn(".saying?.(", self.window())
        self.assertIn(json.dumps("Zurück"), self.window())

    async def test_no_file_of_words_can_make_the_script_unreadable(self):
        """What is sent is calls with JSON in plain ASCII and nothing else, whatever is in the file."""
        odd = ["</script>", "\u2028\u2029", "'\");alert(1)//", "\\", "`${1}`", "*/ (( /*", "a\nb\r", "\x00", "\ud800", "{n"]
        whole = json.dumps(
            {**GERMAN, "said": {**{x: x for x in odd}, "__proto__": "x", "Yes": "Größe"}}
        )
        cut = [whole[:n] for n in range(0, len(whole), 7)]
        swapped = [whole.replace('"', c, 3) for c in "'\\{\u2028"]
        language, read_in = self.fy.use("fy_language"), 0
        for text in [whole, *cut, *swapped, self.shipped["de"], self.shipped["de"][:-9]]:
            self.file("de", text)
            found = language.script(self.fy, "de")
            if not found:
                continue
            read_in += 1
            rest = found[1]
            self.assertTrue(rest.isascii() and rest.isprintable())
            for start in ('__FY._k(__fyt).str("de",', "__FY._k(__fyt).saying?.("):
                self.assertTrue(rest.startswith(start), rest[:60])
                texts, end = json.JSONDecoder().raw_decode(rest, len(start))
                self.assertTrue(all(isinstance(x, str) for x in texts.values()))
                self.assertEqual(rest[end : end + 2], ");")
                rest = rest[end + 2 :]
            self.assertEqual(rest, "")
        self.assertEqual(read_in, 2, "only the two whole files are used")
        (self.root / "words" / "de.json").write_bytes(b"\xff\xfe{")
        self.assertIsNone(language.script(self.fy, "de"))

    async def test_a_damaged_sentence_leaves_english(self):
        for bad in ([], {"Yes": 5}, {"": "Ja"}, {"Yes": "x" * 1025}):
            with self.subTest(str(bad)[:20]):
                self.file("de", {**GERMAN, "said": bad})
                self.assertEqual((await self.loader.core("language_list"))["damaged"], ["de"])

    async def test_the_bar_speaks_it_whole_or_by_its_sentences(self):
        self.file("de", {**GERMAN, "said": self.SAID})
        why = "SteamVR did not answer. Press again."
        self.fy.MODS.pop("fy_language", None)
        self.assertEqual(self.fy.spoken(why), why)
        self.assertNotIn("fy_language", self.fy.MODS)
        await self.loader.core("prefs_set", {"lang": "de"})
        self.assertEqual(self.fy.spoken(why), "SteamVR hat nicht geantwortet. Drück nochmal.")
        self.assertEqual(self.fy.spoken("Nobody knows this."), "Nobody knows this.")
        self.assertIn(json.dumps("Framey geht auf"), self.fy.bar_code()[0][0])

    async def test_what_stands_in_a_gap_stays_and_a_name_ends_with_its_sentence(self):
        said = {
            "{name} was removed": "{name} wurde entfernt",
            "Lost: {list}.": "Weg: {list}.",
            "It stopped: {why}": "Es hielt an: {why}",
            " and ": " und ",
            "Turn off {name}": "{name} ausschalten",
            **self.SAID,
        }
        self.file("de", {**GERMAN, "said": said})
        await self.loader.core("prefs_set", {"lang": "de"})
        for text, chosen in {
            "Night (Clock) {n} was removed": "Night (Clock) {n} wurde entfernt",
            "Lost: Press again., a.js and b.js.": "Weg: Drück nochmal., a.js und b.js.",
            "It stopped: SteamVR did not answer. Error 5": "Es hielt an: SteamVR hat nicht geantwortet. Error 5",
            "Turn off the light. Nobody knows this.": "Turn off the light. Nobody knows this.",
        }.items():
            self.assertEqual(self.fy.spoken(text), chosen)

    async def test_a_line_to_the_bar_that_drops_does_not_undo_the_choice(self):
        """The window is drawn again on "ok", so an error here left it in the old language with the new one saved."""
        self.file("de", {**GERMAN, "said": self.SAID})
        gone = mock.AsyncMock(side_effect=ConnectionError("made-up"))
        with mock.patch.object(self.fy.use("fy_surface"), "send", gone):
            self.assertEqual(await self.loader.core("language_set", {"code": "de"}), {"ok": True})
        gone.assert_awaited()
        self.assertEqual(self.fy.pref("lang", ""), "de")

    async def test_a_broken_part_leaves_the_bar_in_english(self):
        self.file("de", {**GERMAN, "said": self.SAID})
        await self.loader.core("prefs_set", {"lang": "de"})
        with mock.patch.object(self.fy.use("fy_language"), "said", side_effect=OSError("made-up")):
            self.assertEqual(self.fy.spoken("Press again."), "Press again.")
            self.assertIn("window.FY_SAID={}", self.fy.bar_code()[0][0])

    async def test_a_new_choice_reaches_the_bar_at_once(self):
        self.file("de", {**GERMAN, "said": self.SAID})
        with mock.patch.object(self.fy.use("fy_surface"), "send", mock.AsyncMock()) as send:
            await self.loader.core("language_set", {"code": "de"})
        told = [call.args[-1] for call in send.await_args_list if "FY_SAID" in str(call.args)]
        self.assertIn(json.dumps("Framey geht auf"), told[-1])


class ShippedTests(LanguageCase):
    async def test_german_comes_with_framey_and_says_that_nobody_has_read_it(self):
        self.file("de", self.shipped["de"])
        self.assertIn({"ok": True}, [await self.loader.core("language_set", {"code": "de"})])
        self.assertIn("words/de.json", self.window())
        reply = await self.loader.core("language_list")
        self.assertEqual([(x["code"], x["read_by"]) for x in reply["languages"]], [("de", "")])
        self.assertEqual((reply["chosen"], reply["damaged"]), ("de", []))


class ListTests(LanguageCase):
    async def test_each_language_says_whether_somebody_has_read_it(self):
        self.file("fr", {**GERMAN, "name": "Français", "read_by": "Example Reader"})
        self.file("de", GERMAN)
        found = await self.loader.core("language_list")
        self.assertEqual(
            [(x["code"], x["name"], x["read_by"], x["keys"]) for x in found["languages"]],
            [
                ("de", "Deutsch", "", ["c.back", "c.close"]),
                ("fr", "Français", "Example Reader", ["c.back", "c.close"]),
            ],
        )
        self.assertEqual((found["chosen"], found["damaged"]), ("", []))

    async def test_only_a_language_that_is_there_can_be_chosen(self):
        self.file("de", GERMAN)
        for code in ("xx", "../de", "", None, 5):
            with self.subTest(code):
                self.assertEqual(
                    (await self.loader.core("language_set", {"code": code}))["code"], "no_language"
                )
        self.assertEqual(self.fy.pref("lang", ""), "")

    async def test_the_window_is_drawn_again_only_after_a_change(self):
        self.file("de", GERMAN)
        self.assertIn("language_set", self.fy.RELOAD)
        self.assertEqual(await self.loader.core("language_set", {"code": "de"}), {"ok": True})
        self.assertEqual(await self.loader.core("language_set", {"code": "de"}), {"same": True})
        self.assertEqual(await self.loader.core("language_set", {"code": "en"}), {"ok": True})
        self.assertEqual(self.fy.pref("lang", ""), "en")

    async def test_the_page_comes_with_the_list(self):
        page, task = await H.attach(self.loader, "main")
        self.addCleanup(task.cancel)
        await self.loader.core("language_list", {"page": True})
        self.assertIn("core.homeLanguage = ", str(page.sent))
        self.assertNotIn("core.homeLanguage = ", self.window())

    async def test_a_plugin_may_not_choose(self):
        self.assertFalse({"language_list", "language_set"} & set(self.fy.use("fy_access").SCOPED))


if __name__ == "__main__":
    unittest.main()
