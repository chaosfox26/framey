"""The tool that keeps older versions on a Store list, with a made-up list of its own."""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fy_catalog_format import parse_entry
from fy_catalog_versions import read_versions

spec = importlib.util.spec_from_file_location("list_version", ROOT / "tools/list_version.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class ListVersion(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="fy-list-version-")
        self.addCleanup(folder.cleanup)
        self.list = Path(folder.name) / "index.json"
        self.file = self.list.parent / "versions/lamp.json"
        self.write("1.0.0", "a" * 40)

    def write(self, version, commit, **more):
        source = {"repository": "https://github.com/example/lamp", "commit": commit, "path": "lamp"}
        self.entry = {
            **{"id": "lamp", "name": "Lamp", "version": version, "updated": "2026-11-02"},
            **{"kind": "plugin", "channel": "stable", "source": source},
            **more,
        }
        self.list.write_text(json.dumps({"schema": 1, "name": "Made up", "plugins": [self.entry]}))

    def run_tool(self, *arg):
        return tool.run(["--list", str(self.list), *arg])

    def rows(self):
        return json.loads(self.file.read_text())["versions"]

    def test_each_listed_version_is_kept_newest_first_and_framey_reads_them(self):
        self.write("1.0.0", "a" * 40, framey={"min": "1.0.2"})
        self.run_tool("keep", "lamp")
        self.write("1.1.0", "b" * 40)
        before = self.list.read_text()
        self.run_tool("notes", "lamp", "A softer light.")
        self.run_tool("keep", "lamp")
        self.assertEqual([x["version"] for x in self.rows()], ["1.1.0", "1.0.0"])
        self.assertEqual(self.rows()[0]["notes"], "A softer light.")
        self.assertEqual(self.rows()[1]["framey"], {"min": "1.0.2"})
        self.assertEqual(self.list.read_text(), before, "the list itself stays as it is")
        found, more = read_versions(self.file.read_bytes(), parse_entry(self.entry), self.fail)
        self.assertEqual([x["entry"]["version"] for x in found], ["1.1.0", "1.0.0"])
        self.assertFalse(more)

    def test_nobody_can_forget_it(self):
        self.assertEqual(tool.missing(self.list), ["lamp"])
        with self.assertRaisesRegex(ValueError, "list_version.py keep lamp --list "):
            self.run_tool("check")
        self.run_tool("keep", "lamp")
        self.assertEqual(tool.missing(self.list), [])
        self.write("1.1.0", "b" * 40)
        self.assertEqual(tool.missing(self.list), ["lamp"], "a new one was listed and is not kept")
        self.assertEqual([x["version"] for x in self.rows()], ["1.0.0"], "the one before is safe")
        self.run_tool("keep", "lamp")
        self.write("1.1.0", "b" * 40, framey={"min": "1.0.2"})
        self.assertEqual(tool.missing(self.list), ["lamp"], "its limits changed")

    def test_frameys_own_list_keeps_every_version_it_names(self):
        wrong = [tool.line(pid) for pid in tool.missing()]
        self.assertEqual(wrong, [], "Run these lines, and commit catalog/versions")

    def test_the_listed_one_cannot_be_withdrawn(self):
        self.run_tool("keep", "lamp")
        with self.assertRaisesRegex(ValueError, "Put another version there first"):
            self.run_tool("withdraw", "lamp", "1.0.0", "It could get stuck.")
        self.assertNotIn("withdrawn", self.rows()[0])

    def test_a_withdrawn_one_says_why(self):
        self.run_tool("keep", "lamp")
        self.write("1.1.0", "b" * 40)
        self.run_tool("withdraw", "lamp", "1.0.0", "It could get stuck.")
        self.assertEqual(self.rows()[0]["withdrawn"], "It could get stuck.")

    def test_what_framey_could_not_read_is_not_written(self):
        self.run_tool("keep", "lamp")
        before = self.file.read_text()
        for arg in (
            ("notes", "lamp", "n" * 301),
            ("withdraw", "lamp", "9.9.9", "why"),
            ("keep", "nobody"),
            ("keep",),
            ("other", "lamp"),
        ):
            with self.subTest(arg), self.assertRaises(ValueError):
                self.run_tool(*arg)
            self.assertEqual(self.file.read_text(), before)


if __name__ == "__main__":
    unittest.main()
