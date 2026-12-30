"""Framey's other languages: every file in words/ is whole, and a made-up language shows what was forgotten."""

import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import fy_language
import words
from fy_core_layout import safe_file

ENGLISH = {
    "a.off": "{name} was not turned on",
    "a.n_one": "{count} plugin",
    "a.n_other": "{count} plugins",
    "a.back": "Back",
}


class CheckTests(unittest.TestCase):
    def wrong(self, **texts):
        return words.problems({k.replace("__", "."): v for k, v in texts.items()}, ENGLISH)

    def test_a_good_language_has_no_problem(self):
        self.assertEqual(self.wrong(a__off="{name} blieb aus", a__back="Zurück"), [])

    def test_a_text_that_nobody_can_see(self):
        for nothing in ("", " ", "\u200b"):
            self.assertIn("nothing to read", self.wrong(a__back=nothing)[0])

    def test_a_gap_must_not_be_lost_or_made_up(self):
        self.assertIn("{name} is missing", self.wrong(a__off="Blieb aus")[0])
        self.assertIn("{nme} is not", self.wrong(a__off="{name}{nme} blieb aus")[0])

    def test_other_languages_have_other_forms_for_numbers(self):
        self.assertEqual(
            self.wrong(a__n_one="Ein Plugin", a__n_few="{count} a", a__n_many="{count} b"), []
        )
        self.assertIn("{count} is missing", self.wrong(a__n_many="Plugins")[0])
        self.assertIn("not in the English list", self.wrong(a__back_few="Zurück")[0])

    def test_a_key_that_english_does_not_have(self):
        self.assertIn("not in the English list", self.wrong(a__gone="Weg")[0])

    def test_what_is_still_missing(self):
        self.assertEqual(
            words.missing({"a.off": "x", "a.n_other": "y"}, ENGLISH), {"a.back": "Back"}
        )


class PretendTests(unittest.TestCase):
    def test_a_text_becomes_longer_and_keeps_its_gaps(self):
        text = words.pretend("Turn {name} off")
        self.assertTrue(text.startswith("[") and text.endswith("]"))
        self.assertIn("{name}", text)
        self.assertNotIn("Turn", text)
        self.assertGreaterEqual(len(text), len("Turn {name} off") * 1.3)

    def test_the_whole_made_up_language_is_one_that_framey_reads(self):
        with tempfile.TemporaryDirectory() as folder:
            file = pathlib.Path(folder) / "en-XA.json"
            words.write_pretend(file)
            found = fy_language.read(file)
        english = words.english()
        self.assertEqual(set(found["words"]), set(english))
        self.assertEqual(words.problems(found["words"], english), [])


class ShippedTests(unittest.TestCase):
    def test_every_language_is_whole_and_part_of_the_download(self):
        listed = (ROOT / "core-files.txt").read_text().splitlines()
        for file in sorted((ROOT / "words").glob("*")):
            with self.subTest(file.name):
                self.assertNotEqual(
                    file.name, "en-XA.json", "the made-up language is for tests only"
                )
                self.assertRegex(file.stem, fy_language.CODE)
                self.assertIn("words/" + file.name, listed)
                self.assertEqual(
                    words.problems(fy_language.read(file)["words"], words.english()), []
                )

    def test_the_code_still_says_every_sentence(self):
        code = words.written()
        for file in sorted((ROOT / "words").glob("*.json")):
            with self.subTest(file.name):
                self.assertEqual(words.unsaid(fy_language.read(file)["said"], code), [])

    def test_a_sentence_that_the_code_no_longer_says_is_found(self):
        code = 'title = name + " was here"'
        self.assertEqual(words.unsaid({"{name} was here": "{name} war hier"}, code), [])
        self.assertEqual(len(words.unsaid({"{name} was there": "{name} war dort"}, code)), 1)
        self.assertEqual(len(words.unsaid({"{name} was here": "Hier"}, code)), 1)

    def test_a_language_may_be_in_the_list_of_files(self):
        self.assertTrue(safe_file("words/pt-BR.json"))


if __name__ == "__main__":
    unittest.main()
