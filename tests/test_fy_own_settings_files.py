"""A typing mistake in one of the files only the person can edit is said once, not swallowed."""

import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures" / "j"))
sys.path.insert(0, str(HERE.parent))

import jharness as H

GOOD = '{"isolation": true, "trusted_input": "require"}'
TYPO = '{"isolation": true, "trusted_input": "require",}'


class OwnSettingsFileTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.loader = H.Loader()
        self.addAsyncCleanup(self.loader.close)
        self.fy = self.loader.fy
        self.path = self.fy.CONF.parent / "loader.json"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def told(self):
        return self.loader.errors.getvalue().count("loader.json could not be read")

    async def test_a_mistake_is_logged_once_and_again_only_after_it_was_put_right(self):
        self.path.write_text(TYPO)
        for _ in range(3):
            self.assertEqual(self.fy.conf_file("loader.json"), {})
        self.assertEqual(self.told(), 1)
        self.path.write_text(GOOD)
        self.assertEqual(self.fy.conf_file("loader.json")["trusted_input"], "require")
        self.path.write_text(TYPO)
        self.fy.conf_file("loader.json")
        self.assertEqual(self.told(), 2)

    async def test_the_wrong_kind_or_size_is_a_mistake_too(self):
        for text in ("[1]", '{"a": "' + "x" * 5000 + '"}'):
            with self.subTest(size=len(text)):
                self.fy.NOTED.clear()
                before = self.told()
                self.path.write_text(text)
                self.assertEqual(self.fy.conf_file("loader.json"), {})
                self.assertEqual(self.told(), before + 1)

    async def test_an_absent_or_empty_file_is_not_a_mistake(self):
        self.assertIsNone(self.fy.conf_file("loader.json"))
        self.path.write_text("")
        self.assertEqual(self.fy.conf_file("loader.json"), {})
        self.assertEqual(self.told(), 0)


if __name__ == "__main__":
    unittest.main()
