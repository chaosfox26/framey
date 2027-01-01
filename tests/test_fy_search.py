"""The search of the service: the table it shares with the window, its order and its speed."""

import json
import random
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import fy_catalog_feed as feed  # noqa: E402

TABLE = json.loads((ROOT / "tests/fixtures/search-examples.json").read_text("utf-8"))


def row(plugin, at=0):
    return {
        "id": plugin["id"],
        "name": plugin["name"],
        "description": plugin["story"],
        "tags": plugin["tags"],
        "category": "tools",
        "updated": "2026-01-%02d" % at if at else "",  # Text, as the checked lists give it.
    }


def words(x):
    return x["name"], x["description"], "", x["id"], *x["tags"]


def ask(rows, typed, **more):
    given = {"query": typed, "limit": 100, **more}
    return feed.select_rows(rows, feed.read_request(given, 1000), words)


def before(rows, typed):
    """What the search found until 30 December 2026, in its order."""
    found = [
        x
        for x in rows
        if all(w in " ".join(words(x)).casefold() for w in typed.casefold().split())
    ]
    return sorted(found, key=lambda x: (x["name"].casefold(), x["id"]))


class SearchTests(unittest.TestCase):
    def test_a_maker_is_found_but_no_slip_in_the_name_is_forgiven(self):
        plugins = [
            {"id": "lamp", "name": "Lamp", "story": "It glows.", "tags": [], "maker": "nightowls"},
            {"id": "owl", "name": "Owl", "story": "A nightowls lamp.", "tags": [], "maker": "other"},
        ]

        def texts(x):
            return x["name"], x["description"], x["maker"], x["id"], *x["tags"]

        rows = [{**row(x), "maker": x["maker"]} for x in plugins]

        def found(typed):
            page, _ = feed.select_rows(rows, feed.read_request({"query": typed}, 1000), texts)
            return [x["id"] for x in page]

        self.assertEqual(found("nightowls"), ["lamp", "owl"])
        self.assertEqual(found("night-owls lamp"), ["lamp", "owl"])
        self.assertEqual(found("other"), ["owl"])
        self.assertEqual(found("othar"), [])

    def test_every_example_of_the_table(self):
        import fy_search

        for one in TABLE["examples"]:
            plugins = [*TABLE["plugins"], *one.get("more", [])]
            rows = [row(x) for x in plugins if x["id"] in one.get("among", [x["id"]])]
            with self.subTest(one["why"], typed=one["typed"]):
                found, counts = fy_search.seek(
                    rows, one["typed"], lambda x: ((x["name"], x["id"], *x["tags"]), x["description"])
                )
                self.assertEqual([x["id"] for x in found], one["finds"])
                self.assertEqual(sum(counts), len(found))
                self.assertEqual(bool(found) and not sum(counts[:2]), one.get("close", False))

    def test_the_store_forgives_and_says_how_many_are_exact(self):
        rows = [row(x) for x in TABLE["plugins"]]
        page, counts = ask(rows, "batery")
        self.assertEqual([x["id"] for x in page], ["battery"])
        self.assertEqual(counts["found"], [0, 0, 1])
        self.assertEqual(counts["total"], 1)

    def test_every_order_keeps_the_exact_ones_in_front(self):
        rows = [
            row({"id": "a", "name": "Batery", "story": "", "tags": []}, 1),
            row({"id": "b", "name": "Battery", "story": "", "tags": []}, 9),
            row({"id": "c", "name": "Zebra", "story": "no batery", "tags": []}, 5),
        ]
        for sort, wanted in (("name", "acb"), ("updated", "cab"), ("relevance", "acb")):
            page, counts = ask(rows, "batery", sort=sort)
            self.assertEqual("".join(x["id"] for x in page), wanted, sort)
            self.assertEqual(counts["found"], [2, 0, 1])

    def test_whatever_was_found_before_still_stands_in_front(self):
        rows = [row(x) for x in TABLE["plugins"]] + many(200)
        typed = {x["typed"] for x in TABLE["examples"]} | {"a", "co", "wi fi", "mo re", "x-1", "e s"}
        for one in sorted(typed):
            old = [x["id"] for x in before(rows, one)]
            new = [x["id"] for x in ask(rows, one)[0]]
            with self.subTest(typed=one):
                self.assertEqual(new[: len(old)], old[:100])

    def test_a_search_takes_no_longer_than_a_blink(self):
        rows = many(512)
        for typed in ("batery", "coolnig", "nothinglikethis", "saomething wrnog", "steam"):
            spent = []
            for _ in range(3):
                start = time.process_time()
                ask(rows, typed)
                spent.append(time.process_time() - start)
            print("%-18s %5.1f ms" % (typed, min(spent) * 1000))
            self.assertLess(min(spent), 0.25, typed)


def many(count):
    """Made-up plugins with long descriptions."""
    dice = random.Random(7)
    parts = "ba co di fu ga hi jo ku la me ni po ra si to vu".split()
    known = ["".join(dice.choices(parts, k=dice.randint(1, 4))) for _ in range(4000)]
    return [
        row(
            {
                "id": "made-%d" % n,
                "name": " ".join(dice.choices(known, k=2)).title(),
                "story": " ".join(dice.choices(known, k=100)),
                "tags": dice.choices(known, k=3),
            }
        )
        for n in range(count)
    ]


if __name__ == "__main__":
    unittest.main()
