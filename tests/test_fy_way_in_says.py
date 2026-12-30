"""A press that cannot open Framey anywhere is answered at the button too."""

import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
WAY_IN = (HERE.parent / "fy_way_in.py").is_file()


@unittest.skipUnless(WAY_IN, "fy_way_in.py comes with the loader's own branch")
class WayInSaysTests(unittest.IsolatedAsyncioTestCase):
    async def test_without_a_window_and_without_steams_page_the_button_says_so(self):
        import fy_way_in

        said = []

        class Host:
            PANEL, LIVE, NOTED = False, {}, set()

            def use(self, name):
                return None

            def ui_name(self):
                return "main"

            def ui_sender(self):
                return None

            def spoken(self, words):
                return words

            def log(self, *words):
                pass

            async def send(self, page, script):
                said.append((page, script))

        reply = await fy_way_in.launcher(Host(), 0.5)
        self.assertEqual([page for page, _ in said], ["bar"], "the button is all there is to say it")
        words = json.loads(re.search(r"FYBar\.say\((\".*\")\)$", said[0][1])[1])
        self.assertEqual(words, reply["error"])
        self.assertRegex(words, "again")
        self.assertLessEqual(len(words), 62)


if __name__ == "__main__":
    unittest.main()
