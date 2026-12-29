"""Holds a note: a listed plugin that has to be read again before Framey offers more of Steam to plugins.

The other way to Steam, through Framey's window, is held by tests/js/decky-look-again.test.js.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from decky_runtime.compat import decky_flags
from decky_runtime.steam import ready

NAME = "Quick Launch"


class LookAgainTests(unittest.TestCase):
    def test_it_is_read_again_before_plugins_run_inside_steam(self):
        packages = json.loads(decky_flags.LIST.read_text(encoding="utf-8"))["packages"]
        if all(entry["name"] != NAME for entry in packages.values()):
            self.skipTest("It is not on the list")
        self.assertFalse(
            ready.READY,
            "Plugins get all of Steam's functions now. Look at %s again first." % NAME,
        )


if __name__ == "__main__":
    unittest.main()
