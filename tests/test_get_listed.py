"""What docs/get-listed.md promises to makers, held against the checker, the Store and the form it leads to."""

import json
import os
import re
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(Path(__file__).resolve().parent), str(ROOT), str(ROOT / "tools")]

import framey_plugin
import fy_catalog_format
import fy_catalog_notes
import fy_pkg
import fy_starters
from test_fy_release_addresses import releasing

GUIDE = (ROOT / "docs" / "get-listed.md").read_text(encoding="utf-8")
REVIEW = (ROOT / "docs" / "review-a-plugin.md").read_text(encoding="utf-8")
FORM = (ROOT / ".github" / "ISSUE_TEMPLATE" / "list-my-plugin.yml").read_text(encoding="utf-8")
NOT_YET = "**Not open yet.**"
COMMIT = "0123456789abcdef0123456789abcdef01234567"


def made(folder, card="slider"):
    """What "Make a plugin" in the headset writes."""
    host = types.SimpleNamespace(ROOT=ROOT, API_GENERATION=fy_pkg.API_GENERATION, VERSION="1.1.0")
    fy_starters.write(host, folder, card, folder.name, "My lamp")


class Page(unittest.TestCase):
    def test_it_says_that_it_is_not_open_until_the_release(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        lines = [line for line in GUIDE.splitlines() if NOT_YET in line]
        self.assertEqual(len(lines), 0 if releasing(readme, os.environ) else 1)

    def test_a_plugin_made_in_the_headset_needs_nothing_more_than_a_licence(self):
        with tempfile.TemporaryDirectory() as temporary:
            for row in json.loads((ROOT / "starters" / "index.json").read_text(encoding="utf-8")):
                with self.subTest(card=row["id"]):
                    folder = Path(temporary, "my-" + row["id"])
                    folder.mkdir()
                    made(folder, row["id"])
                    (folder / "LICENSE").write_text("Made up.\n")
                    report = framey_plugin.validate(folder)
                    self.assertEqual((report["warnings"], report["omitted"]), ([], []))
                    self.assertTrue(report["id"] and report["name"] and report["version"])
                    shutil.rmtree(folder)

    def test_the_limits_it_names_are_the_ones_of_the_store(self):
        words = re.search(r"up to (\d+) MB, (\d+) files, and (\d+) MB for one file", GUIDE)
        self.assertTrue(words)
        self.assertEqual([int(x) for x in words.groups()], [fy_pkg.TOTAL_MAX // 10**6, fy_pkg.ENTRIES, fy_pkg.ENTRY_MAX // 10**6])

    def test_the_command_in_it_is_one_the_checker_has(self):
        for command in re.findall(r"framey_plugin\.py (\w+)", GUIDE + REVIEW):
            self.assertIn(command, ("validate", "pack"))

    def test_install_anyway_is_promised_only_when_framey_has_it(self):
        """The part for administrator rights is being built elsewhere. A release may not promise it without having it."""
        if not releasing((ROOT / "README.md").read_text(encoding="utf-8"), os.environ):
            self.skipTest("in development, as README.md says")
        window = "".join(p.read_text(encoding="utf-8") for p in ROOT.glob("fy-*.js"))
        self.assertTrue("Install anyway" in window or "Install anyway" not in GUIDE)


class Form(unittest.TestCase):
    def test_it_asks_only_what_nobody_else_can_know(self):
        self.assertEqual(re.findall(r"^    id: (\S+)$", FORM, re.M), ["link", "about", "tried"])
        self.assertEqual(FORM.count("required: true"), 3)

    def test_it_is_a_form_that_github_reads(self):
        self.assertNotIn("\t", FORM)
        for key in ("name", "description", "title", "body"):
            self.assertEqual(len(re.findall("^%s:" % key, FORM, re.M)), 1, key)
        kinds = re.findall(r"^  - type: (\w+)$", FORM, re.M)
        self.assertEqual(kinds, ["markdown", "input", "input", "textarea"])
        self.assertEqual(FORM.count("    attributes:"), len(kinds))

    def test_a_report_about_a_problem_can_still_be_written(self):
        """The window opens an empty issue for that, which a config.yml can switch off."""
        for config in (ROOT / ".github" / "ISSUE_TEMPLATE").glob("config.y*ml"):
            self.assertNotRegex(config.read_text(encoding="utf-8"), r"blank_issues_enabled:\s*false")


class Review(unittest.TestCase):
    def examples(self):
        return [json.loads(x) for x in re.findall(r"```json\n(.*?)```", REVIEW, re.S)]

    def test_the_entry_it_shows_is_one_that_framey_lists(self):
        entry = self.examples()[0]
        found = fy_catalog_format.normalize_catalog({"schema": 1, "plugins": [entry]})["plugins"][0]
        self.assertEqual((found["id"], found["source"]["commit"]), ("my-lamp", COMMIT))

    def test_the_test_report_it_shows_is_one_that_framey_reads(self):
        entry, test = self.examples()
        notes, refused = fy_catalog_notes.read_notes({"schema": 1, "tests": [test]})
        self.assertEqual((len(notes), refused), (1, 0))
        self.assertEqual([test[k] for k in ("id", "version", "commit")], [entry["id"], entry["version"], entry["source"]["commit"]])


if __name__ == "__main__":
    unittest.main()
