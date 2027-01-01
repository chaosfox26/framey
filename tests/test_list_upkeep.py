"""The tool that asks GitHub about the projects on Framey's own list, with made-up answers."""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from maint_fixture import http_error

spec = importlib.util.spec_from_file_location("list_upkeep", ROOT / "tools/list_upkeep.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class ListUpkeep(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="fy-list-upkeep-")
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "index.json"
        self.before = (ROOT / "catalog/index.json").read_text(encoding="utf-8")
        self.file.write_text(self.before, encoding="utf-8")
        self.closed, self.asked = set(), []
        self.days = {
            row["source"]["commit"]: row["updated"]
            for row in self.rows().values()
            if "commit" in row["source"]
        }

    def rows(self):
        return {row["id"]: row for row in json.loads(self.file.read_text())["plugins"]}

    def ask(self, path):
        self.asked.append(path)
        if "/commits/" in path:
            return {"commit": {"committer": {"date": self.days[path.rsplit("/", 1)[1]] + "T10:00:00Z"}}}
        return {"archived": path in self.closed}

    def test_nothing_new_changes_nothing_and_each_project_is_asked_about_once(self):
        self.assertEqual(tool.run(self.file, self.ask, write=True), [])
        self.assertEqual(self.file.read_text(encoding="utf-8"), self.before)
        self.assertEqual(len(self.asked), len(set(self.asked)))

    def test_a_closed_project_is_written_down_and_taken_back(self):
        self.closed = {"EpicGazel/frame-battery"}
        said = tool.run(self.file, self.ask, write=False)
        self.assertEqual((len(said), self.file.read_text(encoding="utf-8")), (1, self.before))
        self.assertIn("battery", said[0])
        tool.run(self.file, self.ask, write=True)
        after = self.rows()
        self.assertEqual({pid: row.get("archived") for pid, row in after.items()}["battery"], True)
        self.assertEqual([pid for pid, row in after.items() if "archived" in row], ["battery"])
        self.assertEqual(len(self.file.read_text().splitlines()), len(self.before.splitlines()) + 1)
        self.closed = set()
        tool.run(self.file, self.ask, write=True)
        self.assertEqual(self.file.read_text(encoding="utf-8"), self.before)

    def test_the_day_is_that_of_the_copy_on_the_list(self):
        commit = self.rows()["battery"]["source"]["commit"]
        self.days[commit] = "2026-11-11"
        self.assertEqual(len(tool.run(self.file, self.ask, write=True)), 1)
        self.assertEqual(self.rows()["battery"]["updated"], "2026-11-11")

    def test_a_deleted_project_is_named_and_the_others_go_on(self):
        commit = self.rows()["battery"]["source"]["commit"]
        others = {x["source"]["repository"] for p, x in self.rows().items() if p != "battery"}
        self.closed = {x.removeprefix("https://github.com/") for x in others}
        for gone in ("EpicGazel/frame-battery", "EpicGazel/frame-battery/commits/" + commit):
            with self.subTest(gone):

                def ask(path, gone=gone):
                    if path == gone:
                        raise http_error(404)
                    return self.ask(path)

                self.file.write_text(self.before, encoding="utf-8")
                said = tool.run(self.file, ask, write=True)
                [named] = [line for line in said if line.startswith("battery: ")]
                self.assertIn(gone, named)
                after = self.rows()
                self.assertNotIn("archived", after["battery"])
                self.assertTrue(all(x.get("archived") for p, x in after.items() if p != "battery"))

    def test_a_no_to_everybody_ends_it(self):
        no = http_error(403)
        self.addCleanup(no.close)
        with self.assertRaises(OSError):
            tool.run(self.file, mock.Mock(side_effect=no), write=True)
        self.assertEqual(self.file.read_text(encoding="utf-8"), self.before)

    def test_a_field_that_would_stand_there_twice_is_refused(self):
        """Framey refuses such a list as a whole, and so nobody would have a Store."""
        text = self.before.replace('"id": "battery",', '"id": "battery",\n      "archived": true,')
        self.file.write_text(text, encoding="utf-8")
        self.closed = {"EpicGazel/frame-battery"}
        self.days[self.rows()["battery"]["source"]["commit"]] = "2026-11-11"
        with self.assertRaises(ValueError):
            tool.run(self.file, self.ask, write=True)
        self.assertEqual(self.file.read_text(encoding="utf-8"), text)

    def test_the_versions_on_the_list_are_kept_with_it(self):
        kept = self.file.parent / "versions"
        said = tool.keep_versions(self.file, write=False)
        self.assertEqual((len(said), kept.exists()), (3, False), said)
        self.assertIn("keep battery --list", " ".join(said))
        tool.keep_versions(self.file, write=True)
        self.assertEqual(len(list(kept.iterdir())), 3)
        self.assertEqual(tool.keep_versions(self.file, write=True), [])

    def test_no_answer_changes_nothing_at_all(self):
        def broken(path):
            if "battery" in path:
                raise OSError("offline")
            return {**self.ask(path), "archived": True}

        with self.assertRaises(OSError):
            tool.run(self.file, broken, write=True)
        with self.assertRaises(ValueError):
            tool.run(self.file, lambda path: {}, write=True)
        self.assertEqual(self.file.read_text(encoding="utf-8"), self.before)


if __name__ == "__main__":
    unittest.main()
