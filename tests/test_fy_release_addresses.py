"""A released Framey must not read anything from the branch where it is developed.

While README.md says that this is the version in development, the check only looks at itself.
The commit for main takes that sentence out, and from then on no address may name experimental.
To see beforehand what is left: FRAMEY_RELEASE=1 python3 tests/test_fy_release_addresses.py
"""

import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fy_catalog

IN_DEVELOPMENT = "This is the version in development"
ADDRESS = re.compile(
    r"https?://[^\s\"'`<>)]*\bexperimental\b|/experimental/|\brefs/heads/experimental\b|\bbranch[\s=]+[`\"']?experimental\b"
)
NOT_SHIPPED = {"tests", "test-results", "node_modules", "__pycache__", "plugins", "store"}
LIST = "https://raw.githubusercontent.com/chaosfox26/framey/%s/catalog/index.json"


def shipped(root):
    """The files people download, and a few more: whatever is not a test, a hidden file or a developer's tool."""
    for folder, folders, names in os.walk(root):
        here = Path(folder).relative_to(root)
        folders[:] = [x for x in folders if x not in NOT_SHIPPED and not x.startswith(".")]
        for name in names:
            tool = here.parts[:1] == ("tools",) and not name.startswith("framey_")
            if not name.startswith(".") and not tool:
                yield Path(folder, name)


def named(root):
    """["file:line: address"] for everything that points to the branch experimental."""
    found = []
    for path in shipped(root):
        text = path.read_text(encoding="utf-8", errors="replace")
        for number, line in enumerate(text.splitlines(), 1):
            found += ["%s:%d: %s" % (path.relative_to(root).as_posix(), number, m[0]) for m in ADDRESS.finditer(line)]
    return sorted(found)


def releasing(readme, env):
    branches = (env.get("GITHUB_REF_NAME"), env.get("GITHUB_BASE_REF"))
    return env.get("FRAMEY_RELEASE") == "1" or "main" in branches or IN_DEVELOPMENT not in readme


class Addresses(unittest.TestCase):
    def test_a_release_names_no_address_on_experimental(self):
        if not releasing((ROOT / "README.md").read_text(encoding="utf-8"), os.environ):
            self.skipTest("in development, as README.md says")
        self.assertEqual(named(ROOT), [])

    def test_the_store_s_list_is_on_one_of_our_two_branches(self):
        self.assertIn(fy_catalog.DEFAULT_URL, (LIST % "experimental", LIST % "main"))

    def test_while_the_store_reads_from_experimental_the_check_sees_it(self):
        """So the check cannot have gone blind on the day it is needed."""
        seen = any(line.startswith("fy_catalog.py:") for line in named(ROOT))
        self.assertEqual(seen, fy_catalog.DEFAULT_URL == LIST % "experimental")

    def test_what_makes_it_a_release(self):
        readme = "Framey adds plugins. %s, on a branch." % IN_DEVELOPMENT
        self.assertFalse(releasing(readme, {"GITHUB_REF_NAME": "experimental"}))
        self.assertTrue(releasing("Framey adds plugins.", {}))
        for env in ({"FRAMEY_RELEASE": "1"}, {"GITHUB_REF_NAME": "main"}, {"GITHUB_BASE_REF": "main"}):
            self.assertTrue(releasing(readme, env))

    def test_addresses_are_told_from_the_ordinary_word(self):
        for text in (
            LIST % "experimental",
            "https://github.com/example/framey/tree/experimental",
            "git clone --branch experimental https://github.com/example/framey.git",
            "from this repository's branch `experimental`",
            'url = base + "/experimental/index.json"',
        ):
            self.assertTrue(ADDRESS.search(text), text)
        for text in ("an experimental import", '"experimental": True', "0.1.0-framey-experimental", LIST % "main"):
            self.assertFalse(ADDRESS.search(text), text)


if __name__ == "__main__":
    unittest.main()
