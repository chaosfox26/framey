"""Whose Steam account a Decky plugin's own Python part works with, when its page was told the made-up number."""

import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_decky_backend as backend_tests

ROOT = Path(__file__).resolve().parents[1]
# Made up, in the form of a real one.
REAL, OTHER = 76561198000000123, 76561198000000456
SHORT = str(REAL & 0xFFFFFFFF)
ACCOUNTS = """"users"
{
    "%d" { "AccountName" "made_up_b" "MostRecent" "0" }
    "%d" { "AccountName" "made_up_a" "MostRecent" "1" }
}
"""
SAYS = """
class Plugin:
    async def said(self, *given):
        return list(given)
"""
FOLDER = SAYS + "\nPLACE = '.local/share/Steam/' + 'userdata'\n"


def page_number():
    """The number that a page gets, from the file that hands it out."""
    text = (ROOT / "inside_steam/steam-data.js").read_text()
    return re.search(r'NUMBER = "(\d+)"', text).group(1)


class Account(unittest.IsolatedAsyncioTestCase):
    plugin = backend_tests.DeckyBackendTests.plugin
    backend = backend_tests.DeckyBackendTests.backend
    asyncTearDown = backend_tests.DeckyBackendTests.asyncTearDown

    def setUp(self):
        backend_tests.DeckyBackendTests.setUp(self)
        home = tempfile.TemporaryDirectory(prefix="framey-decky-account-")
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        self.enterContext(mock.patch.dict("os.environ", {"HOME": home.name}))
        self.accounts = self.home / ".local/share/Steam/config/loginusers.vdf"
        self.accounts.parent.mkdir(parents=True)
        self.accounts.write_text(ACCOUNTS % (OTHER, REAL))
        self.number = page_number()
        self.short = str(int(self.number) & 0xFFFFFFFF)

    async def said(self, source, *given, name="fixture"):
        backend = self.backend(self.plugin(source, name=name))
        await backend.start()
        return await backend.call("said", list(given))

    def test_the_made_up_number_has_a_short_form_that_plugins_take(self):
        # PlayTime takes 0 for "nobody", and then writes nothing down.
        self.assertNotEqual(self.short, "0")
        self.assertEqual(int(self.number) >> 32, REAL >> 32, "a person's account, as the real ones")
        text = (ROOT / "decky_runtime/compat/decky_backend.py").read_text()
        self.assertIn("STEAM_NUMBER = " + self.number, text)

    async def test_a_plugin_that_works_in_steams_folder_of_the_person_finds_it(self):
        given = [self.number, self.short, int(self.short), {"id": [self.short]}, "other", 5, True]
        real = [str(REAL), SHORT, int(SHORT), {"id": [SHORT]}, "other", 5, True]
        self.assertEqual(await self.said(FOLDER, *given), real)

    async def test_a_plugin_that_only_keeps_its_settings_by_it_never_learns_it(self):
        self.assertEqual(await self.said(SAYS, self.number, self.short), [self.number, self.short])

    async def test_two_plugins_ask_elsewhere_with_it(self):
        self.assertEqual(await self.said(SAYS, self.number, name="MoonDeck"), [str(REAL)])

    async def test_the_only_folder_counts_when_steam_does_not_say_who_it_is(self):
        self.accounts.unlink()
        data = self.home / ".local/share/Steam/userdata"
        for name in ("0", SHORT, "anonymous"):
            (data / name).mkdir(parents=True)
        self.assertEqual(await self.said(FOLDER, self.short), [SHORT])

    async def test_without_an_answer_the_call_goes_on_with_the_made_up_one(self):
        self.accounts.write_bytes(b"\xff\x00 not what Steam writes")
        self.assertEqual(await self.said(FOLDER, self.short), [self.short])


if __name__ == "__main__":
    unittest.main()
