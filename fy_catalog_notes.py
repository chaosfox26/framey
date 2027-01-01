"""Tell each Store row what was really tested on a Steam Frame.

Records live in catalog/frame-notes.json, apart from the catalog itself, because older
Framey versions refuse a catalog with fields they do not know. A record is written only
after someone ran that version on a headset. Bad records are skipped, never guessed at.

A version number can be reused, so a record counts only for the exact code it names: the
commit, or for a Decky plugin the hash of its package.

How each listed version was looked at stands in looked-at.json beside the list, and comes with it: read_looks takes what
can be used of it, and looked gives the rows of a page their part. What is not there is never called passed.
"""

import datetime
from pathlib import Path

import fy_pkg
from fy_catalog_format import (
    COMMIT,
    HEX,
    CatalogError,
    clean_text,
    decode_json,
    repository_url,
)

NOTES_MAX = 262144
TESTS_SHOWN = 5
RESULTS = {"works": "works", "partly": "partly works", "fails": "does not work"}
STORES = ("decky_stable", "decky_testing")
LOOKS = "looked-at.json"  # Beside the list. tools/look_at.py writes it.
CHECKS = ("files", "package", "asks", "internet", "programs", "opened", "old", "large")
ENDS = ("fine", "note", "fault", "not_run")
NOT_RUN = {"end": "not_run", "names": [], "why": ""}
LOOKS_MOST = 2000  # Rows that are read: every version of every plugin.
NAMES_MOST = 12  # What one check may name.


def _lines(value):
    if not isinstance(value, list) or len(value) > 12:
        raise CatalogError("bad_notes", "A list of short lines is required")
    return [clean_text(line, 200, "line", False) for line in value]


def _note(raw):
    if not isinstance(raw, dict) or raw.get("result") not in RESULTS:
        raise CatalogError("bad_notes", "A test needs a known result")
    if not isinstance(raw.get("id"), str) or not fy_pkg.ID.fullmatch(raw["id"]):
        raise CatalogError("bad_notes", "A test needs a plugin id")
    source = raw.get("source")
    decky = source in STORES
    build = raw.get("hash" if decky else "commit")
    if not isinstance(build, str) or not (HEX if decky else COMMIT).fullmatch(build):
        raise CatalogError("bad_notes", "A test needs the exact commit or package hash")
    note = {
        "id": raw["id"],
        "source": source if decky else repository_url(source),
        "build": build,
        "result": raw["result"],
        "date": datetime.date.fromisoformat(clean_text(raw.get("date"), 10, "date")).isoformat(),
        "works": _lines(raw.get("works", [])),
        "problems": _lines(raw.get("problems", [])),
    }
    for key in ("version", "framey", "steamos"):
        note[key] = clean_text(raw.get(key), 40, key, False)
    if note["result"] != "fails" and not note["works"]:
        raise CatalogError("bad_notes", "Say what works")
    if note["result"] != "works" and not note["problems"]:
        raise CatalogError("bad_notes", "Say what does not work")
    return note


def read_notes(raw):
    """The usable test records, newest first, and how many were refused."""
    tests = raw.get("tests") if isinstance(raw, dict) and raw.get("schema") == 1 else None
    if not isinstance(tests, list):
        raise CatalogError("bad_notes", "The recorded tests are not readable")
    notes, refused = [], 0
    for test in tests:
        try:
            notes.append(_note(test))
        except ValueError:  # CatalogError is one, and so is a date that does not exist.
            refused += 1
    return sorted(notes, key=lambda note: note["date"], reverse=True), refused


def load_notes(root):
    """Records by plugin id and source; raises when the shipped file cannot be used."""
    with open(Path(root) / "catalog/frame-notes.json", "rb") as file:
        raw = file.read(NOTES_MAX + 1)
    found = {}
    for note in read_notes(decode_json(raw, NOTES_MAX))[0]:
        found.setdefault((note.pop("id"), note.pop("source")), []).append(note)
    return found


def _label(exact, tests, version):
    if exact:
        return "Tested on Steam Frame: " + RESULTS[exact[0]["result"]]
    if not tests:
        return "Not tested on Steam Frame yet"
    other = tests[0]
    if other["version"] == version:
        what = "other code with the same number"
    else:
        what = "version " + other["version"]
    return "This version has not been tested on Steam Frame. A test of %s: %s" % (
        what,
        RESULTS[other["result"]],
    )


def describe(tests, version, build):
    """The frame_tests block of a row that offers version, made from the code named build."""
    exact = [test for test in tests if test["build"] == build]
    ordered = exact + [test for test in tests if test["build"] != build]
    return {
        "status": exact[0]["result"] if exact else "untested",
        "label": _label(exact, tests, version),
        "this_version": bool(exact),
        "tests": ordered[:TESTS_SHOWN],
    }


def _names(raw):
    if type(raw) is not list or len(raw) > NAMES_MOST:
        raise CatalogError("bad_notes", "At most %d names" % NAMES_MOST)
    return [clean_text(x, 200, "name", False) for x in raw]


def _check(raw):
    """One check as it ended. One that is missing, or that this Framey cannot read, did not run."""
    try:
        return {
            "end": ENDS[ENDS.index(raw["end"])],
            "names": _names(raw.get("names", [])),
            "why": clean_text(raw.get("why", ""), 40, "why"),
        }
    except (AttributeError, KeyError, TypeError, ValueError):
        return NOT_RUN


def _reader(raw):
    """Who read the code: a person or an AI, by the name that was given, and what they left out. Or None."""
    try:
        return {
            "by": {"person": "person", "ai": "ai"}[raw["by"]],
            "name": clean_text(raw.get("name", ""), 60, "name"),
            "not_read": _names(raw.get("not_read", [])),
            "day": datetime.date.fromisoformat(clean_text(raw["day"], 10, "day")).isoformat(),
        }
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def _look(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get("checks"), dict):
        raise CatalogError("bad_notes", "A look needs its checks")
    if not isinstance(raw.get("id"), str) or not fy_pkg.ID.fullmatch(raw["id"]):
        raise CatalogError("bad_notes", "A look needs a plugin id")
    if not isinstance(raw.get("commit"), str) or not COMMIT.fullmatch(raw["commit"]):
        raise CatalogError("bad_notes", "A look needs the exact commit")
    read = raw.get("read", [])
    return {
        "id": raw["id"],
        "source": repository_url(raw.get("source")),
        "commit": raw["commit"],
        "path": clean_text(raw.get("path", ""), 200, "path"),
        "day": datetime.date.fromisoformat(clean_text(raw.get("day"), 10, "day")).isoformat(),
        "checks": {key: _check(raw["checks"].get(key)) for key in CHECKS},
        "read": [x for x in map(_reader, read[:10]) if x] if isinstance(read, list) else [],
    }


def read_looks(raw):
    """The usable rows of looked-at.json, and how many were refused."""
    rows = raw.get("looked") if isinstance(raw, dict) and raw.get("schema") == 1 else None
    if not isinstance(rows, list):
        raise CatalogError("bad_notes", "What was looked at is not readable")
    looks, refused = [], 0
    for row in rows[:LOOKS_MOST]:
        try:
            looks.append(_look(row))
        except (TypeError, ValueError):
            refused += 1
    return looks, refused


def looked(rows, looks):
    """Give each row what was looked at in exactly its code, or False when nothing is on record. Without looks
    nobody knows, and nothing is said."""
    if looks is None:
        return
    found = {(x["id"], x["source"], x["commit"], x["path"]): x for x in looks}
    for row in rows:
        if row["kind"] == "plugin":
            source = row["source"]
            look = found.get((row["id"], source["repository"], source["commit"], source["path"]))
            row["looked"] = look and {key: look[key] for key in ("day", "checks", "read")} or False
