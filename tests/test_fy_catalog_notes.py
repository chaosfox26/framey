"""Recorded Steam Frame tests reach each Store row, and nothing is claimed without one."""

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fy_catalog
import fy_catalog_notes
from test_fy_catalog_flow import ControlledFetcher, FakeHost, catalog_data

REPOSITORY = "https://github.com/example/framey-plugins"
COMMIT, OTHER = "a" * 40, "b" * 40


def note(**changes):
    return {
        "id": "alpha",
        "source": REPOSITORY,
        "version": "1.0.0",
        "commit": COMMIT,
        "framey": "1.1.0",
        "steamos": "3.9.1",
        "date": "2026-12-01",
        "result": "partly",
        "works": ["Opens in the panel"],
        "problems": ["No sound after sleep"],
        **changes,
    }


class FrameNotes(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="fy-catalog-notes-")
        self.addCleanup(temporary.cleanup)
        self.host = FakeHost(Path(temporary.name))
        self.file = self.host.ROOT / "catalog/frame-notes.json"
        self.file.parent.mkdir()

    def write(self, *tests, **extra):
        self.file.write_text(json.dumps({"schema": 1, "tests": list(tests), **extra}))

    async def rows(self):
        catalog = fy_catalog.Catalog(self.host, fetcher=ControlledFetcher(catalog_data()))
        return {row["id"]: row["frame_tests"] for row in (await catalog.list())["rows"]}

    async def test_without_a_record_every_plugin_is_untested(self):
        for content in (None, "", "[]", '{"schema": 2, "tests": []}', '{"schema": 1, "tests": []}'):
            if content is not None:
                self.file.write_text(content)
            for shown in (await self.rows()).values():
                self.assertEqual((shown["status"], shown["tests"]), ("untested", []))
                self.assertIn("Not tested", shown["label"])

    async def test_a_record_is_shown_with_what_works_and_what_does_not(self):
        self.write(note(), note(date="2026-11-01", result="fails", works=[]))
        shown = (await self.rows())["alpha"]
        self.assertEqual((shown["status"], shown["this_version"]), ("partly", True))
        self.assertEqual([t["date"] for t in shown["tests"]], ["2026-12-01", "2026-11-01"])
        newest = shown["tests"][0]
        self.assertEqual((newest["framey"], newest["steamos"]), ("1.1.0", "3.9.1"))
        self.assertEqual(newest["problems"], ["No sound after sleep"])
        self.assertEqual((await self.rows())["bravo"]["status"], "untested")

    async def test_a_test_of_another_version_is_named_as_such(self):
        self.write(note(version="0.9.0", commit=OTHER, result="works", problems=[]))
        shown = (await self.rows())["alpha"]
        self.assertEqual((shown["status"], shown["this_version"]), ("untested", False))
        self.assertIn("not been tested", shown["label"])
        self.assertIn("0.9.0", shown["label"])
        self.write(
            note(version="0.9.0", commit=OTHER, date="2026-12-20"),
            note(result="works", problems=[]),
        )
        shown = (await self.rows())["alpha"]
        self.assertEqual((shown["status"], shown["this_version"]), ("works", True))

    async def test_other_code_with_the_same_version_number_gets_no_credit(self):
        self.write(note(commit=OTHER, result="works", problems=[]))
        shown = (await self.rows())["alpha"]
        self.assertEqual((shown["status"], shown["this_version"]), ("untested", False))
        self.assertIn("not been tested", shown["label"])
        self.assertIn("other code with the same number", shown["label"])
        self.assertEqual(len(shown["tests"]), 1)

    async def test_the_same_id_from_another_author_gets_no_credit(self):
        self.write(note(source="https://github.com/example/something-else"))
        self.assertEqual((await self.rows())["alpha"]["status"], "untested")

    async def test_one_bad_record_is_skipped_and_the_rest_still_count(self):
        bad = [
            note(id="../x"),
            note(source="example"),
            note(commit=""),
            note(commit="a" * 7),
            note(commit="a" * 64),
            note(source="decky_stable"),
            note(source="decky_stable", hash=COMMIT),
            note(version=""),
            note(framey=None),
            note(steamos="a\nb"),
            note(date="2026-13-01"),
            note(date="yesterday"),
            note(result="great"),
            note(works="all"),
            note(problems=["x" * 201]),
            note(result="works", works=[]),
            note(result="fails", problems=[]),
            "text",
            None,
        ]
        for record in bad:
            self.assertEqual(
                fy_catalog_notes.read_notes({"schema": 1, "tests": [record]}), ([], 1), record
            )
        self.write(*bad, note(added_later="ignored"))
        self.assertEqual(len((await self.rows())["alpha"]["tests"]), 1)

    async def test_decky_rows_are_matched_by_their_store(self):
        self.write(note(id="decky-7", source="decky_stable", hash="c" * 64))
        catalog = fy_catalog.Catalog(self.host)
        reply = {
            "rows": [
                {
                    "id": "decky-7",
                    "version": "1.0.0",
                    "hash": "c" * 64,
                    "source": {"repository": ""},
                }
            ]
        }

        async def dispatch(*args, **kwargs):
            return json.loads(json.dumps(reply))

        lease = SimpleNamespace(entry=SimpleNamespace(catalog_dispatch=dispatch))
        runtime = SimpleNamespace(acquire=lambda host: lease, current=lambda host, held: True)
        with mock.patch.dict(sys.modules, {"fy_decky_runtime": runtime}):
            stable = await catalog.list({"source": "decky_stable"})
            testing = await catalog.list({"source": "decky_testing"})
        self.assertEqual(stable["rows"][0]["frame_tests"]["status"], "partly")
        self.assertEqual(testing["rows"][0]["frame_tests"]["status"], "untested")
        for changed in ({"hash": "d" * 64}, {"hash": None}):
            reply["rows"][0].update(changed)
            with mock.patch.dict(sys.modules, {"fy_decky_runtime": runtime}):
                shown = (await catalog.list({"source": "decky_stable"}))["rows"][0]["frame_tests"]
            self.assertEqual((shown["status"], shown["this_version"]), ("untested", False))

    async def test_a_broken_notes_module_does_not_close_the_store(self):
        for broken in (None, types.ModuleType("fy_catalog_notes")):  # Will not load; is empty.
            with mock.patch.dict(sys.modules, {"fy_catalog_notes": broken}):
                for shown in (await self.rows()).values():
                    self.assertEqual((shown["status"], shown["tests"]), ("untested", []))
                    self.assertIn("cannot be read", shown["label"])

    def test_the_shipped_file_has_only_valid_records(self):
        raw = json.loads((ROOT / "catalog/frame-notes.json").read_text())
        self.assertEqual(fy_catalog_notes.read_notes(raw)[1], 0)
        self.assertEqual(set(raw), {"schema", "tests"})


if __name__ == "__main__":
    unittest.main()
