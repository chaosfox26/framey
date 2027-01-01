"""Look at a plugin for the Store: every check that needs nobody, in one command, and the page about it.

    python3 -B tools/look_at.py try FOLDER            your own plugin. It only prints what was found
    python3 -B tools/look_at.py run ID COPY           a listed one. COPY is a git copy of its project that has the
                                                      commit on the list. Writes catalog/looked-at.json and the page
    python3 -B tools/look_at.py read ID person NAME   somebody read the code of the listed version today. NAME is what
                                                      they want to be called, and may be left out
    python3 -B tools/look_at.py read ID ai MODEL      the same for an AI. The page then says that it was one
                                                      Whoever did not read all of it adds --not and what is missing
    python3 -B tools/look_at.py page                  makes docs/looked-at.md anew
    python3 -B tools/look_at.py check                 names each listed version without a result, and an old page

The plugin's code runs only in the closed room of tests/offline.py. That check needs node, and jsdom from `npm ci`.
Without them, or where Linux allows no such room, it says "did not run". Nothing is asked over the network.
"""

import datetime
import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import look_checks  # noqa: E402
import look_open  # noqa: E402
import look_page  # noqa: E402
from fy_catalog_notes import CHECKS, LOOKS, read_looks  # noqa: E402

LIST = ROOT / "catalog/index.json"
PAGE = ROOT / "docs/looked-at.md"
SAFE = "None of this says that the plugin is safe."


class Desk:
    """The list, what was written down beside it, and the page that is made from both."""

    def __init__(self, file=LIST, page=PAGE):
        self.list, self.notes, self.page = file, file.parent / LOOKS, page

    def plugins(self):
        return json.loads(self.list.read_text(encoding="utf-8"))["plugins"]

    def entry(self, pid):
        entry = next((x for x in self.plugins() if x["id"] == pid), None)
        if not entry or not entry["source"].get("commit"):
            raise ValueError("%s has no version on the list" % pid)
        return entry

    def rows(self):
        return (
            json.loads(self.notes.read_text(encoding="utf-8"))["looked"]
            if self.notes.is_file()
            else []
        )

    def row(self, entry):
        """What is written down about exactly the listed commit, or None."""
        source = entry["source"]
        key = entry["id"], source["repository"], source.get("commit"), source.get("path", "")
        return next(
            (
                x
                for x in self.rows()
                if (x["id"], x["source"], x["commit"], x.get("path", "")) == key
            ),
            None,
        )

    def text(self):
        looks, refused = read_looks({"schema": 1, "looked": self.rows()})
        if refused:
            raise ValueError("%s has %d rows that Framey cannot read" % (self.notes, refused))
        return look_page.page(self.plugins(), looks)

    def save(self, new):
        """One row per commit, in the order of the list. Rows of older versions stay below."""
        rows = [x for x in self.rows() if (x["id"], x["commit"]) != (new["id"], new["commit"])]
        order = [x["id"] for x in self.plugins()]
        rows = sorted(
            [new, *rows], key=lambda x: order.index(x["id"]) if x["id"] in order else len(order)
        )
        looks, refused = read_looks({"schema": 1, "looked": rows})
        if refused or [len(x["read"]) for x in looks] != [len(x["read"]) for x in rows]:
            raise ValueError(
                "Framey could not read this: a name may have 60 letters, and --not 12 parts"
            )
        text = json.dumps({"schema": 1, "looked": rows}, ensure_ascii=False, indent=2) + "\n"
        self.notes.write_text(text, encoding="utf-8")
        self.make()

    def make(self):
        self.page.write_text(self.text(), encoding="utf-8")

    def problems(self):
        """What is missing, each with the line to run."""
        found = [
            "%s %s was not looked at: python3 -B tools/look_at.py run %s COPY"
            % (x["id"], x["version"], x["id"])
            for x in self.plugins()
            if x["source"].get("commit") and not self.row(x)
        ]
        if not self.page.is_file() or self.page.read_text(encoding="utf-8") != self.text():
            found.append("%s is old: python3 -B tools/look_at.py page" % self.page.name)
        return found


def today():
    return datetime.datetime.now(datetime.timezone.utc).date().isoformat()


def results(folder, entry, proven):
    checks, content = look_checks.look(folder, entry, proven)
    checks["opened"] = look_open.opened(folder, entry["id"])
    whole = {"end": "not_run", "names": [], "why": ""}
    return {key: {**whole, **checks.get(key, {})} for key in CHECKS}, content


def told(checks):
    lines = []
    for key, check in checks.items():
        why = look_page.WHYS.get(check["why"], "")
        found = "; ".join([*check["names"], *[why] * bool(why)])
        lines.append(
            "%-20s %-8s %s" % (look_page.NAMES[key][0], check["end"].replace("_", " "), found)
        )
    return "\n".join([*lines, "In short: " + look_page.ending(checks) + ". " + SAFE])


def attempt(folder):
    meta = json.loads(pathlib.Path(folder, "plugin.json").read_text(encoding="utf-8-sig"))
    return told(results(folder, {"id": meta.get("id"), "version": meta.get("version")}, False)[0])


def run_listed(desk, pid, copy):
    entry = desk.entry(pid)
    source, before = entry["source"], desk.row(entry) or {}
    with tempfile.TemporaryDirectory(prefix="framey-look-") as into:
        folder = look_checks.unpack(copy, source["commit"], source.get("path", ""), into)
        checks, content = results(folder, entry, True)
    desk.save({
        "id": pid, "source": source["repository"], "version": entry["version"], "commit": source["commit"],
        "path": source.get("path", ""), "day": today(), "content": content,
        "checks": {key: {k: v for k, v in check.items() if v} for key, check in checks.items()},
        "read": before.get("read", []),
    })  # fmt: skip
    return told(checks)


def read_listed(desk, pid, by, name="", *left):
    if name == "--not":
        name, left = "", (name, *left)
    if (
        by not in ("person", "ai")
        or by == "ai"
        and not name
        or left
        and (left[0] != "--not" or len(left) == 1)
    ):
        raise ValueError("Say `person`, or `ai` and which one, and what was left out after --not")
    row = desk.row(desk.entry(pid))
    if not row:
        raise ValueError("Run the checks first: python3 -B tools/look_at.py run %s COPY" % pid)
    new = {
        "by": by,
        **({"name": name} if name else {}),
        "day": today(),
        **({"not_read": [*left[1:]]} if left else {}),
    }
    row["read"] = [new, *[x for x in row["read"] if (x["by"], x.get("name", "")) != (by, name)]]
    desk.save(row)
    return "Written down for %s %s" % (pid, row["version"])


def main(arg, desk=None):
    desk = desk or Desk()
    job, rest = (arg or [""])[0], arg[1:]
    if job == "try" and len(rest) == 1:
        return attempt(rest[0])
    if job == "run" and len(rest) == 2:
        return run_listed(desk, *rest)
    if job == "read" and len(rest) > 1:
        return read_listed(desk, *rest)
    if job == "page" and not rest:
        desk.make()
        return "Made %s" % desk.page.name
    if job == "check" and not rest:
        if problems := desk.problems():
            raise ValueError("\n".join(problems))
        return "Every listed version was looked at, and the page is as new as that"
    raise ValueError(__doc__)


if __name__ == "__main__":
    try:
        print(main(sys.argv[1:]))
    except (KeyError, OSError, TypeError, ValueError) as error:
        sys.exit(str(error) or type(error).__name__)
