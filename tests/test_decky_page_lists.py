"""Every part that a page file of Decky support makes is brought by the same list. Reads files only, in a moment.

There are two lists: runtime.py joins one for Framey's window, steam/decky_plugins.py one for Steam. A new file that is
missing in one of them stops every Decky plugin there, and otherwise only the tests with a real browser notice."""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from decky_runtime import runtime  # noqa: E402
from decky_runtime.steam import decky_plugins  # noqa: E402

PART = r"\bcreateFramey\w+"
# decky-host.js makes this one only where it was given no `steamClient`, and Steam gives one.
ONLY_IN_THE_WINDOW = {"createFrameyDeckySleep"}


class PageLists(unittest.TestCase):
    def test_each_list_brings_all_that_its_files_make(self):
        for where, text, left_out in (
            ("Framey's window", runtime.frontend_bundle(), set()),
            ("Steam", decky_plugins.script(), ONLY_IN_THE_WINDOW),
        ):
            with self.subTest(where):
                made = {*re.findall(r"(?:const|function) (%s)" % PART, text)}
                used = {*re.findall(r"(?<!typeof )(%s)\(" % PART, text)}
                self.assertIn("createFrameyDeckyHost", made)
                self.assertEqual(used - made, left_out)


if __name__ == "__main__":
    unittest.main()
