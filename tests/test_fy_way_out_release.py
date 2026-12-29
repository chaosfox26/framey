"""A release must not go out with fy_way_out only counting, because nobody would notice.

In development this is skipped. It counts when FRAMEY_RELEASE is 1, on the branch main, and once
README.md no longer says that this is the version in development, as in test_release_addresses.py.
To see it beforehand: FRAMEY_RELEASE=1 python3 tests/test_fy_way_out_release.py
"""

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fy_way_out

IN_DEVELOPMENT = "This is the version in development"
WHAT_TO_DO = (
    "ACTS in fy_way_out.py is still False: when a plugin breaks Steam's page again and again, Framey"
    " only counts and turns nothing off. Do headset check 2 of design/way-out.md. If an ordinary"
    " start counts nothing, set ACTS = True. If it does count, or the check was not made, do not set"
    " it: whoever decides about the release decides about this test too, and the notes promise nothing."
)


def releasing(readme, env):
    branches = (env.get("GITHUB_REF_NAME"), env.get("GITHUB_BASE_REF"))
    return env.get("FRAMEY_RELEASE") == "1" or "main" in branches or IN_DEVELOPMENT not in readme


class ReleaseTests(unittest.TestCase):
    def test_a_release_turns_plugins_off_when_steam_keeps_breaking(self):
        if not releasing((ROOT / "README.md").read_text(encoding="utf-8"), os.environ):
            self.skipTest("in development, as README.md says")
        self.assertIs(fy_way_out.ACTS, True, WHAT_TO_DO)

    def test_what_makes_it_a_release(self):
        readme = "Framey adds plugins. %s, on a branch." % IN_DEVELOPMENT
        self.assertFalse(releasing(readme, {}))
        self.assertFalse(releasing(readme, {"GITHUB_REF_NAME": "experimental"}))
        self.assertTrue(releasing("Framey adds plugins.", {}))
        for env in (
            {"FRAMEY_RELEASE": "1"},
            {"GITHUB_REF_NAME": "main"},
            {"GITHUB_BASE_REF": "main"},
        ):
            self.assertTrue(releasing(readme, env))


if __name__ == "__main__":
    unittest.main()
