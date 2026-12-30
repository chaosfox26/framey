"""The developer pages are loaded only in developer mode, and in the order they need each other."""

import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import fy_frontend  # noqa: E402


def host(developer):
    return types.SimpleNamespace(
        PANEL_JS=("inject.js", "fy-pages.js", "fy-window-kit.js"),
        safe=lambda: False,
        pref=lambda key, default=None: default,
        conf_file=lambda name: ROOT / name if developer and name == "developer" else None,
    )


class DeveloperPartsTests(unittest.TestCase):
    def test_developer_mode_loads_the_window_page_just_before_the_page_that_uses_it(self):
        self.assertEqual(
            fy_frontend.wanted_parts(host(True))[-2:], ["fy-dev-window.js", "fy-dev.js"]
        )

    def test_without_developer_mode_neither_is_loaded(self):
        parts = fy_frontend.wanted_parts(host(False))
        self.assertEqual(parts, ["inject.js", "fy-pages.js", "fy-window-kit.js"])


if __name__ == "__main__":
    unittest.main()
