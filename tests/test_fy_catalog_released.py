"""Our Store list must be readable by every Framey that people have, not only by the newest.

Every released Framey downloads catalog/index.json from the branch main, so a push there reaches
all of them at once.
The rules below are those of the first Framey with an online Store. They are written out here
instead of taken from fy_catalog_format.py, because that file will change and those headsets
will not. So never loosen a rule here. A new field goes into LATER.
"""

import copy
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fy_catalog
from test_fy_catalog_validation import COMMIT, document, encoded, plugin

FIELDS = set(
    "id name version description category tags license homepage channel updated kind platform api framey source "
    "artifact must_know".split()
)
# Fields that came after the first release: name -> True when it protects people. Those must be
# named in the entry's must_know, so that a Framey which does not know them leaves the entry out.
LATER = {"administrator": True, "supported": False, "archived": False}
NEEDED = {"id", "name", "source"}

VERSION = re.compile(r"\d{1,9}(\.\d{1,9}){0,3}(-[0-9A-Za-z]{1,32}(\.[0-9A-Za-z]{1,32}){0,7})?", re.A)
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
STEP = r"(?!\.{1,2}(/|$))[A-Za-z0-9_-][A-Za-z0-9._-]{0,63}"
REPOSITORY = re.compile(r"https://github\.com/[A-Za-z0-9][A-Za-z0-9_-]{0,99}/[A-Za-z0-9][A-Za-z0-9_-]{0,99}")
PAGE = re.compile(r"https://([a-z0-9][a-z0-9-]*\.)+(?!local/|localhost/)[a-z]{2,}/[A-Za-z0-9._~/-]*")


def words(most, least=0):
    return lambda x: isinstance(x, str) and least <= len(x.strip()) and len(x) <= most and x.isprintable()


def matches(pattern):
    return lambda x: isinstance(x, str) and re.fullmatch(pattern, x) is not None


def number(low, high):
    return lambda x: type(x) is int and low <= x <= high


def many(rule, most):
    return lambda x: isinstance(x, list) and len(x) <= most and all(map(rule, x)) and len(set(x)) == len(x)


def exactly(needed, optional=()):
    """An object with these parts and no others."""
    rules = {**needed, **dict(optional)}
    return lambda x: isinstance(x, dict) and set(needed) <= set(x) <= set(rules) and all(rules[k](x[k]) for k in x)


def framey(value):
    parts = {"min": matches(r"\d{1,9}\.\d{1,9}\.\d{1,9}"), "max": matches(r"\d{1,9}\.\d{1,9}\.\d{1,9}")}
    if not exactly({}, parts)(value) or not value:
        return False
    low, high = (tuple(map(int, value[k].split("."))) if k in value else None for k in ("min", "max"))
    return low is None or high is None or low <= high


RULES = {
    "id": lambda x: matches(r"[a-z0-9_-]{1,32}")(x) and x not in ("_core", "_loader"),
    "name": words(80, 1),
    "version": lambda x: matches(VERSION)(x) and len(x) <= 40,
    "description": words(600),
    "category": matches(SLUG),
    "tags": many(matches(SLUG), 8),
    "license": words(80),
    "homepage": lambda x: matches(PAGE)(x) and len(x) <= 400,
    "channel": lambda x: x in ("stable", "testing"),
    "updated": words(40),
    "kind": lambda x: x in ("plugin", "setup"),
    "platform": lambda x: x != [] and many(matches(r"linux-[a-z0-9_]{1,24}"), 8)(x),
    "api": number(1, 1000),
    "framey": framey,
    "artifact": exactly({"sha256": matches(r"[0-9a-f]{64}"), "size": number(1, 5_000_000)}),
    "must_know": many(words(80, 1), 50),
}
PACKAGE = exactly(
    {"repository": matches(REPOSITORY), "commit": matches(r"[0-9a-f]{40}")},
    {"path": lambda x: x == "" or matches(r"%s(/%s){0,5}" % (STEP, STEP))(x) and len(x) <= 200},
)
PROJECT = exactly({"repository": matches(REPOSITORY)})


def problems(data):
    """Why a Framey that people already have would refuse this list, or leave out part of it."""

    def once(pairs):
        if len({key for key, _ in pairs}) != len(pairs):
            raise ValueError("a field is written twice")
        return dict(pairs)

    def never(value):
        raise ValueError("%s is not a number" % value)

    try:
        raw = json.loads(data.decode("utf-8"), object_pairs_hook=once, parse_constant=never)
    except (ValueError, RecursionError) as error:
        return ["the file: %s" % error]
    if not isinstance(raw, dict) or type(raw.get("schema")) is not int or raw["schema"] != 1:
        return ["the file: schema must be 1"]
    rows = raw.get("plugins")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        return ["the file: plugins must be a list of entries"]
    found = []
    if len(data) > 524288 or len(rows) > 200:
        found.append("the file: at most 512 KB and 200 entries")
    if not words(80, 1)(raw.get("name")):
        found.append("the file: it needs a name of up to 80 letters")
    names = [row.get("id") for row in rows]
    left_out = 0
    for row in rows:
        who = str(row.get("id"))
        found += ["%s: %s is missing" % (who, key) for key in sorted(NEEDED - set(row))]
        found += ["%s: %s is not as it should be" % (who, k) for k in row if k in RULES and not RULES[k](row[k])]
        found += ["%s: %s is not known, a spelling mistake?" % (who, k) for k in row if k not in FIELDS | set(LATER)]
        if names.count(row.get("id")) > 1:
            found.append("%s: listed twice" % who)
        setup = row.get("kind") == "setup"
        if not (PROJECT if setup else PACKAGE)(row.get("source")) or setup and "artifact" in row:
            found.append("%s: source must name exactly one copy" % who)
        if not setup and "version" not in row:
            found.append("%s: version is missing" % who)
        told = [x for x in row["must_know"] if isinstance(x, str)] if isinstance(row.get("must_know"), list) else []
        found += ["%s: must_know names %s, which is not known" % (who, x) for x in told if x not in FIELDS | set(LATER)]
        found += ["%s: must_know names %s, which it does not have" % (who, x) for x in told if x not in row]
        found += ["%s: %s belongs in must_know" % (who, k) for k in row if LATER.get(k) and k not in told]
        left_out += any(x not in FIELDS for x in told)
    if rows and left_out == len(rows):
        found.append("the file: older versions could read none of the entries")
    return found


class OurList(unittest.TestCase):
    def test_every_released_framey_can_read_it(self):
        self.assertEqual(problems((ROOT / "catalog/index.json").read_bytes()), [])


class Rules(unittest.TestCase):
    """The rules may be stricter than the reader, never kinder: what they allow, it must take whole."""

    VALUES = (
        None, True, 0, 1, 1000, 1001, -1, 1.5, "", " ", "x", "X", "a-b", "a" * 32, "a" * 33, "w " * 40, "w" * 80, "w" * 81, "w" * 600,
        "w" * 601, "bad\n", "\x1b[2J", "_core", "_loader", "1", "1.0", "v1.0.0", "1.0.0-beta.1", "1.0.0-", "1.2.3.4", "1.2.3.4.5",
        "stable", "testing", "setup", "plugin", "linux-aarch64", "https://example.org/", "https://example.org/a?b", "http://example.org/",
        "https://localhost/", "https://a.local/", "https://a.localhost/", "https://127.0.0.1/", "https://example.org:444/", [], [1], [[]],
        ["a"], ["a", "a"], ["linux-aarch64"], ["linux-aarch64"] * 2, ["id"], ["new-field"], list("abcdefgh"), list("abcdefghi"), {},
        {"min": "1.0.0"}, {"min": "2.0.0", "max": "1.0.0"}, {"min": "1.0.0", "max": "1.0.0"}, {"min": "1.0.0", "not": "1.0.1"},
        {"sha256": "c" * 64, "size": 1}, {"sha256": "C" * 64, "size": 1}, {"sha256": "c" * 64, "size": 5_000_001}, {"sha256": "c" * 64},
    )  # fmt: skip

    def reader(self, data):
        skipped = []
        try:
            fy_catalog.parse_catalog(data, lambda *said: skipped.append(said))
        except fy_catalog.CatalogError as error:
            skipped.append(("the file", error.message))
        return skipped

    def compare(self, *rows):
        data = encoded(document(plugin(id="beside"), *rows))
        mine, reader = problems(data), self.reader(data)
        if not mine:
            self.assertEqual(reader, [])
        return mine

    def test_what_they_allow_is_read(self):
        allowed = set()
        for field in sorted(RULES):
            for value in self.VALUES:
                with self.subTest(field=field, value=repr(value)[:40]):
                    if not self.compare(plugin(**{field: value})):
                        allowed.add(field)
        self.assertEqual(allowed, set(RULES))

    def test_what_they_allow_as_a_source_is_read(self):
        good = {"repository": "https://github.com/example/sample", "commit": COMMIT}
        changes = [{"path": p} for p in ("", "a", "a/b", "a/b/c/d/e/f", "a/b/c/d/e/f/g", "../a", "a/..", ".", ".a", "/a", "a//b", "a b")]
        changes += [{"commit": c} for c in ("main", COMMIT[:39], COMMIT.upper(), None)]
        changes += [{"repository": r} for r in ("https://github.com/a/b/", "https://github.com/a", "https://gitlab.com/a/b", "https://github.com/a/b.git")]
        changes += [{}, {"branch": "main"}]
        verdicts = {}
        for change in changes:
            with self.subTest(change):
                verdicts[repr(change)] = bool(self.compare(plugin(source={**good, **change})))
        self.assertFalse(verdicts["{}"] or verdicts["{'path': 'a/b/c/d/e/f'}"])
        self.assertEqual(sum(not bad for bad in verdicts.values()), 5)
        self.compare(plugin(kind="setup", source={"repository": good["repository"]}))
        self.assertTrue(self.compare(plugin(kind="setup", source=good)))

    def test_mistakes_somebody_could_push_are_named(self):
        good = document(plugin(), plugin(id="other"))
        self.assertEqual(problems(encoded(good)), [])
        for change, word in (
            (lambda x: x.update(schema=2), "schema"),
            (lambda x: x["plugins"][0].update(licence="MIT"), "licence"),
            (lambda x: x["plugins"][0].update(id="other"), "twice"),
            (lambda x: x["plugins"][0]["source"].update(commit="main"), "source"),
            (lambda x: x["plugins"][0].pop("version"), "version"),
            (lambda x: x["plugins"][0].pop("name"), "name"),
            (lambda x: x["plugins"].extend(plugin(id="n%d" % i) for i in range(200)), "200"),
            (lambda x: x["plugins"][0].update(must_know=["withdrawm"]), "withdrawm"),
            (lambda x: x["plugins"][0].update(must_know=["artifact"]), "does not have"),
            (lambda x: x["plugins"][0].update(artifact=None), "artifact"),
        ):
            with self.subTest(word):
                bad = copy.deepcopy(good)
                change(bad)
                self.assertIn(word, "\n".join(problems(encoded(bad))))
        with mock.patch.dict(LATER, {"withdrawn": True, "maker": False}):
            new = document(plugin(maker="Sam"), plugin(id="other", withdrawn="It is harmful", must_know=["withdrawn"]))
            self.assertEqual(problems(encoded(new)), [])
            self.assertEqual([who for who, _ in self.reader(encoded(new))], ["other"])
            del new["plugins"][1]["must_know"]
            self.assertIn("belongs in must_know", problems(encoded(new))[0])
            new = document(plugin(withdrawn="It is harmful", must_know=["withdrawn"]))
            self.assertIn("none of the entries", problems(encoded(new))[0])
        self.assertTrue(problems(b'{"schema":1,"schema":1,"name":"x","plugins":[]}'))
        self.assertTrue(problems(encoded(good)[:-2]))


if __name__ == "__main__":
    unittest.main()
