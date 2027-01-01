"""How a listed version was looked at reaches its row, and nothing that did not run is called passed."""

import asyncio
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fy_catalog
import fy_catalog_notes
from test_fy_catalog_flow import FakeHost, catalog_data

REPOSITORY = "https://github.com/example/framey-plugins"
ADDRESS = fy_catalog.DEFAULT_URL.replace("index.json", "looked-at.json")
CUSTOM = "https://lists.example.org/mine/index.json"
FINE = {"end": "fine"}


def look(**changes):
    checks = {key: FINE for key in fy_catalog_notes.CHECKS}
    return {
        "id": "alpha",
        "source": REPOSITORY,
        "version": "1.0.0",
        "commit": "a" * 40,
        "path": "alpha",
        "day": "2026-12-31",
        "checks": {**checks, "internet": {"end": "note", "names": ["example.org (main.js)"]}},
        "read": [{"by": "ai", "name": "Made-up Model", "day": "2026-12-30"}],
        **changes,
    }


class Looks(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="fy-catalog-looks-")
        self.addCleanup(temporary.cleanup)
        self.host = FakeHost(Path(temporary.name))
        self.logged = []
        self.host.log = lambda *parts: self.logged.append(" ".join(map(str, parts)))
        self.asked = []
        self.beside = {"schema": 1, "looked": [look()]}
        self.catalog = self.service()

    def service(self):
        return fy_catalog.Catalog(self.host, fetcher=self.fetch)

    async def fetch(self, url, most):
        self.asked.append(url)
        if not url.endswith("/looked-at.json"):
            return json.dumps(catalog_data()).encode()
        if isinstance(self.beside, Exception):
            raise self.beside
        if self.beside == "never":
            await asyncio.Event().wait()
        return self.beside if isinstance(self.beside, bytes) else json.dumps(self.beside).encode()

    async def rows(self, **arg):
        return {row["id"]: row for row in (await self.catalog.list(arg))["rows"]}

    async def test_the_row_says_how_exactly_this_version_was_looked_at(self):
        rows = await self.rows()
        shown = rows["alpha"]["looked"]
        self.assertEqual(shown["day"], "2026-12-31")
        self.assertEqual(
            shown["checks"]["internet"],
            {"end": "note", "names": ["example.org (main.js)"], "why": ""},
        )
        self.assertEqual(shown["checks"]["opened"]["end"], "fine")
        self.assertEqual(
            shown["read"],
            [{"by": "ai", "name": "Made-up Model", "not_read": [], "day": "2026-12-30"}],
        )
        self.assertIs(rows["bravo"]["looked"], False, "nothing on record is said as that")
        page = await self.catalog.details({"id": "alpha"})
        self.assertEqual(page["entry"]["looked"], shown)
        self.assertEqual(
            self.asked, [fy_catalog.DEFAULT_URL, ADDRESS], "once, together with the list"
        )

    async def test_another_commit_or_another_project_is_not_this_version(self):
        self.beside = {
            "schema": 1,
            "looked": [
                look(commit="b" * 40),
                look(source="https://github.com/example/other"),
                look(path="other"),
            ],
        }
        self.assertIs((await self.rows())["alpha"]["looked"], False)

    async def test_a_check_that_is_missing_or_unreadable_did_not_run(self):
        wrong = (
            {}, None, "fine", {"end": "great"}, {"end": True}, {"end": "fine", "names": "all"}, {"end": "fine", "names": [1]},
            {"end": "fine", "names": ["x"] * 13}, {"end": "fine", "names": ["a\nb"]}, {"end": "fine", "names": None}, {"end": ["fine"]},
        )  # fmt: skip
        for bad in wrong:
            with self.subTest(repr(bad)):
                (found,), refused = fy_catalog_notes.read_looks(
                    {"schema": 1, "looked": [look(checks={"opened": bad})]}
                )
                self.assertEqual(refused, 0)
                self.assertEqual({x["end"] for x in found["checks"].values()}, {"not_run"})
                self.assertEqual(tuple(found["checks"]), fy_catalog_notes.CHECKS)

    async def test_a_row_that_cannot_be_read_costs_only_itself(self):
        bad = [None, [], look(id="../x"), look(id=5), look(source="example"), look(commit="a" * 7), look(commit=None), look(day="soon"),
               look(day="2026-02-30"), look(day=5), look(checks=[]), look(checks=None)]  # fmt: skip
        for row in bad:
            self.assertEqual(
                fy_catalog_notes.read_looks({"schema": 1, "looked": [row]}), ([], 1), row
            )
        self.beside = {"schema": 1, "later": 1, "looked": [*bad, look(added_later="ignored")]}
        self.assertTrue((await self.rows())["alpha"]["looked"])

    async def test_a_reader_is_a_person_or_an_ai_and_nobody_is_made_up(self):
        read = [{"by": "person", "name": "somebody", "day": "2026-12-30"}, {"by": "person", "day": "2026-12-29"},
                {"by": "robot", "name": "x", "day": "2026-12-30"}, {"name": "x", "day": "2026-12-30"}, {"by": "ai", "name": "x"}, "me", None]  # fmt: skip
        (found,), _ = fy_catalog_notes.read_looks({"schema": 1, "looked": [look(read=read)]})
        self.assertEqual(
            [(x["by"], x["name"]) for x in found["read"]], [("person", "somebody"), ("person", "")]
        )
        (found,), _ = fy_catalog_notes.read_looks(
            {
                "schema": 1,
                "looked": [
                    look(read=[{**read[1], "not_read": "all"}, {**read[1], "not_read": ["tests/"]}])
                ],
            }
        )
        self.assertEqual(
            [x["not_read"] for x in found["read"]],
            [["tests/"]],
            "one that cannot be read whole is left out",
        )
        for none in (None, "me", {}):
            (found,), _ = fy_catalog_notes.read_looks({"schema": 1, "looked": [look(read=none)]})
            self.assertEqual(found["read"], [])

    async def test_without_the_file_the_list_is_as_ever_and_says_nothing(self):
        for beside in (
            OSError("no connection"),
            b"",
            b"[]",
            b'{"schema": 2, "looked": []}',
            b'{"schema": 1}',
        ):
            with self.subTest(repr(beside)):
                self.beside, self.catalog = beside, self.service()
                rows = await self.rows(refresh=True)
                self.assertEqual(len(rows), 5)
                self.assertNotIn(
                    "looked", rows["alpha"], "not known is not the same as nothing on record"
                )
                self.assertTrue(any("looked at" in line for line in self.logged))

    async def test_a_slow_one_does_not_hold_up_the_list(self):
        self.beside = "never"
        with mock.patch.object(fy_catalog, "LOOKS_WAIT", 0.01):
            self.assertEqual(len(await self.rows()), 5)

    async def test_it_is_kept_with_the_list_and_outlives_a_failed_one(self):
        await self.rows()
        self.catalog = self.service()
        self.assertTrue((await self.rows())["alpha"]["looked"], "read from the saved copy")
        self.assertEqual(len(self.asked), 2, "and nobody was asked again")
        self.beside = OSError("no connection")
        self.assertTrue(
            (await self.rows(refresh=True))["alpha"]["looked"],
            "it names its commit, so it still counts",
        )

    async def test_somebody_elses_list_says_nothing_about_a_look(self):
        rows = await self.rows(source="custom", url=CUSTOM)
        self.assertTrue(rows)
        self.assertEqual(self.asked, [CUSTOM], "it is not even asked for")
        self.assertFalse([x for x in rows.values() if "looked" in x])

    async def test_what_the_person_agreed_to_is_the_same_with_and_without_it(self):
        before = (await self.rows())["alpha"]["identity"]
        self.beside, self.catalog = {"schema": 1, "looked": []}, self.service()
        self.assertEqual((await self.rows(refresh=True))["alpha"]["identity"], before)

    async def test_a_broken_part_does_not_close_the_store(self):
        for broken in (None, types.ModuleType("fy_catalog_notes")):
            with mock.patch.dict(sys.modules, {"fy_catalog_notes": broken}):
                self.catalog = self.service()
                rows = await self.rows(refresh=True)
                self.assertEqual(len(rows), 5)
                self.assertNotIn("looked", rows["alpha"])


if __name__ == "__main__":
    unittest.main()
