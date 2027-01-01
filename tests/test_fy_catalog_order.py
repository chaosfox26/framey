"""The orders of a Store's list: by name, by day and by downloads, each both ways round, also for what was searched."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fy_catalog_feed as feed  # noqa: E402


def row(name, updated="", *downloads, story=""):
    versions = [{"name": str(at), "downloads": n, "updates": 9000} for at, n in enumerate(downloads)]
    return {
        "id": name.lower(),
        "name": name,
        "description": story,
        "category": "tools",
        "updated": updated,
        **({"versions": versions} if versions else {}),
    }


COUNTED = [
    row("Clock", "2026-10-02T10:00:00Z", 5, 5),
    row("apple", "", 300),
    row("Bell", "2026-12-24", 0),
    row("Drum", "2025-01-01", 40, 2),
]


def ask(rows, **given):
    page, more = feed.select_rows(
        rows, feed.read_request({"limit": 100, **given}, 1000), lambda x: (x["name"], x["description"], "")
    )
    return " ".join(x["name"] for x in page), more


class OrderTests(unittest.TestCase):
    def test_each_order_goes_both_ways(self):
        for sort, order, wanted in (
            ("name", "asc", "apple Bell Clock Drum"),
            ("name", "desc", "Drum Clock Bell apple"),
            ("updated", "desc", "Bell Clock Drum apple"),
            ("updated", "asc", "Drum Clock Bell apple"),
            ("downloads", "desc", "apple Drum Clock Bell"),
            ("downloads", "asc", "Bell Clock Drum apple"),
        ):
            with self.subTest(sort=sort, order=order):
                self.assertEqual(ask(COUNTED, sort=sort, order=order)[0], wanted)

    def test_without_a_direction_all_is_as_it_was(self):
        self.assertEqual(ask(COUNTED)[0], "apple Bell Clock Drum")
        self.assertEqual(ask(COUNTED, sort="updated")[0], "Bell Clock Drum apple")

    def test_words_that_are_no_day_count_as_none(self):
        """The cards of such plugins show no day either, and one of them must not stand above all others."""
        rows = [row("a", "zzz"), row("b", "2026-01-01"), row("c", "2026-02-31"), row("d", "9999-01-01")]
        self.assertEqual(ask(rows, sort="updated", order="desc")[0], "b a c d")
        self.assertEqual(ask(rows, sort="updated", order="asc")[0], "b a c d")

    def test_equal_ones_stand_by_name_both_ways(self):
        rows = [row("b", "2026-01-01", 1), row("a", "2026-01-01", 1), row("c", "2026-01-01", 1)]
        for sort in ("updated", "downloads"):
            for order in ("asc", "desc"):
                self.assertEqual(ask(rows, sort=sort, order=order)[0], "a b c", (sort, order))

    def test_the_numbers_come_along_only_when_they_are_what_it_is_sorted_by(self):
        _, more = ask(COUNTED, sort="downloads", order="desc")
        self.assertEqual((more["used"], more["counted"]), ([300, 42, 10, 0], True))
        _, more = ask(COUNTED, sort="downloads", order="desc", offset=1, limit=2)
        self.assertEqual(more["used"], [42, 10])
        _, more = ask(COUNTED)
        self.assertNotIn("used", more)
        self.assertTrue(more["counted"])

    def test_a_list_that_counts_nothing_says_so_and_keeps_its_ordinary_order(self):
        rows = [row("b"), row("a", "2026-01-01"), row("c", "", 0)]
        found, more = ask(rows, sort="downloads", order="asc")
        self.assertEqual((found, more["counted"]), ("a b c", False))
        self.assertNotIn("used", more)

    def test_a_chosen_order_holds_for_all_that_was_found(self):
        rows = [
            row("Batery", "2026-01-01"),
            row("Battery", "2026-12-01"),
            row("Zebra", "2026-06-01", story="no batery"),
        ]
        found, more = ask(rows, query="batery", sort="updated", order="desc")
        self.assertEqual(found, "Battery Zebra Batery")
        self.assertEqual(more["found"], [2, 0, 1])
        self.assertEqual(more["fits"], [2, 0, 0], "how well each row here fits, for the page")
        self.assertEqual(ask(rows, query="batery", sort="updated", order="desc", offset=1)[1]["fits"], [0, 0])
        self.assertNotIn("fits", ask(rows, query="batery", sort="relevance")[1])

    def test_an_order_nobody_knows_is_refused(self):
        for bad in ({"sort": "stars"}, {"order": "up"}, {"order": 1}, {"sort": ["name"]}):
            with self.assertRaises(feed.CatalogError):
                feed.read_request(bad, 10)


if __name__ == "__main__":
    unittest.main()
