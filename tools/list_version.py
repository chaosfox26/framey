"""Keep the older versions of a plugin on a Store list, so that people can choose them.

    python3 -B tools/list_version.py keep ID             writes the version that index.json names now into
                                                         versions/ID.json, beside the list
    python3 -B tools/list_version.py check               names every plugin whose listed version is not there, with the
                                                         line to run
    python3 -B tools/list_version.py notes ID "TEXT"     what is new in the version that index.json names now
    python3 -B tools/list_version.py withdraw ID VERSION "WHY"
                                                         nobody can choose that older version any more, and it says why

The version that index.json names stands in versions/ID.json from the day it is listed. So nobody can forget it when the
next one comes: a test of Framey refuses a list where one is missing, and tools/list_upkeep.py --write puts it in.

Add --list FOLDER/index.json for a list of your own. index.json itself is never changed: older Framey versions refuse a
whole list with a field that they do not know. Nothing is asked over the network.
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fy_catalog_format import CatalogError, parse_entry  # noqa: E402
from fy_catalog_versions import FILE_MAX, MOST, OWN_KEYS, read_versions  # noqa: E402

LIST = ROOT / "catalog/index.json"


def _listed(file, pid):
    for row in json.loads(file.read_text(encoding="utf-8"))["plugins"]:
        if row["id"] == pid:
            return row
    raise ValueError("%s is not in %s" % (pid, file))


def _beside(file, entry):
    return file.parent / "versions" / (entry["id"] + ".json")


def _opened(file, entry):
    """The file of versions as it is, or a new one."""
    if file.is_file():
        return json.loads(file.read_text(encoding="utf-8"))
    source = entry["source"]
    about = {"id": entry["id"], "repository": source["repository"]}
    return {
        "schema": 1,
        **about,
        **({"path": source["path"]} if source.get("path") else {}),
        "versions": [],
    }


def _save(file, found, entry):
    """Only what Framey can read to its last row."""
    text = json.dumps(found, ensure_ascii=False, indent=2) + "\n"
    wrong = []
    good, _ = read_versions(
        text.encode(), parse_entry(entry), lambda *parts: wrong.append(" ".join(map(str, parts)))
    )
    if wrong or len(good) != len(found["versions"]):
        raise ValueError("; ".join(wrong) or "at most %d versions, and %d bytes" % (MOST, FILE_MAX))
    file.parent.mkdir(exist_ok=True)
    file.write_text(text, encoding="utf-8")


def _kept(entry, found):
    """The rows with the listed version first."""
    commit = entry["source"].get("commit")
    if not commit:
        raise ValueError(entry["id"] + " has no version in the list")
    row = next((x for x in found["versions"] if x["commit"] == commit), {})
    known = {k: v for k, v in row.items() if k in ("notes", "withdrawn")}
    now = {
        "version": entry["version"],
        "commit": commit,
        **{k: entry[k] for k in OWN_KEYS if k in entry},
    }
    if need := [x for x in entry.get("must_know", []) if x in entry]:
        now["must_know"] = need
    return [{**now, **known}, *[x for x in found["versions"] if x is not row]][:MOST]


def keep(entry, found):
    found["versions"] = _kept(entry, found)


def missing(file=LIST):
    """The ids whose listed version is not in versions/ID.json as it is on the list."""
    ids = []
    for entry in json.loads(file.read_text(encoding="utf-8"))["plugins"]:
        found = _opened(_beside(file, entry), entry)
        if entry["source"].get("commit") and _kept(entry, found) != found["versions"]:
            ids.append(entry["id"])
    return ids


def line(pid, file=LIST):
    """What to run for one of them."""
    more = "" if file == LIST else " --list %s" % file
    return "python3 -B tools/list_version.py keep %s%s" % (pid, more)


def notes(entry, found, words):
    keep(entry, found)
    found["versions"][0]["notes"] = words


def withdraw(entry, found, version, why):
    now = entry["source"].get("commit")
    rows = [x for x in found["versions"] if x["version"] == version and x["commit"] != now]
    if not rows and entry.get("version") == version:
        raise ValueError(
            "Version %s is the one that %s has in index.json, and that one is always offered. "
            "Put another version there first, then run this line again." % (version, entry["id"])
        )
    if not rows:
        raise ValueError("versions/%s.json has no version %s" % (entry["id"], version))
    for row in rows:
        row["withdrawn"] = why


JOBS = {"keep": (keep, 0), "notes": (notes, 1), "withdraw": (withdraw, 2)}


def run(arg, file=LIST):
    arg = list(arg)
    if "--list" in arg:
        at = arg.index("--list")
        file = pathlib.Path(arg[at + 1])
        del arg[at : at + 2]
    if arg == ["check"]:
        if ids := missing(file):
            raise ValueError("Not kept yet. Run:\n" + "\n".join(line(pid, file) for pid in ids))
        return "Every listed version is kept"
    job, count = JOBS.get(arg[0] if arg else "", (None, 0))
    if not job or len(arg) != 2 + count:
        raise ValueError(__doc__)
    entry = _listed(file, arg[1])
    target = _beside(file, entry)
    found = _opened(target, entry)
    job(entry, found, *arg[2:])
    _save(target, found, entry)
    return "%s: %d versions" % (target, len(found["versions"]))


if __name__ == "__main__":
    try:
        print(run(sys.argv[1:]))
    except (CatalogError, IndexError, KeyError, OSError, ValueError) as error:
        sys.exit("Nothing was changed. %s" % error)
