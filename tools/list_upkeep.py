"""Look after what Framey's own Store list says about its plugins' projects.

    python3 -B tools/list_upkeep.py            say what is out of date in catalog/index.json
    python3 -B tools/list_upkeep.py --write    and put it right

With --write the version of each plugin is also kept in catalog/versions/, so that people can still choose it when the
next one takes its place: see list_version.py.

It asks GitHub two things: whether a project was closed ("archived"), and from which day the copy
on the list is ("updated"). So nobody's headset has to ask. Without a login GitHub answers 60
questions an hour; this needs at most two for each plugin. Run it before a release and when a
plugin is added. Without an answer nothing at all is changed. A project that GitHub does not know
(any more) is named, and the others go on.
"""

import json
import pathlib
import re
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fy_catalog_format import decode_json  # noqa: E402

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import list_version  # noqa: E402

LIST = ROOT / "catalog/index.json"
DAY = re.compile(r"\d{4}-\d\d-\d\d")
UNKNOWN = (404, 410, 422, 451)  # Deleted, private or taken down; 422 is a commit that is not there.


class Gone(Exception):
    """GitHub does not know this project or commit."""


def ask_github(path):
    request = urllib.request.Request(
        "https://api.github.com/repos/" + path,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "Framey"},
    )
    with urllib.request.urlopen(request, timeout=20) as reply:
        return json.load(reply)


def facts(row, ask):
    """What GitHub says about one plugin: closed or not, and the day of its copy, if it has one."""
    project = row["source"]["repository"].removeprefix("https://github.com/")
    archived = ask(project).get("archived")
    if not isinstance(archived, bool):
        raise ValueError("GitHub gave no usable answer about " + project)
    day = row.get("updated", "")
    if "commit" in row["source"]:
        commit = ask(project + "/commits/" + row["source"]["commit"])
        try:
            day = DAY.match(commit["commit"]["committer"]["date"]).group()
        except (KeyError, TypeError, AttributeError):
            raise ValueError("GitHub gave no usable day for " + project) from None
    return {"archived": archived, "updated": day}


def put(text, pid, now):
    """The list's text with these facts for one plugin. All other lines stay as somebody wrote them."""
    entry = re.compile(
        r'("id": "%s",.*?\n)( *)"updated": "[^"]*",\n(?: *"archived": true,\n)?' % re.escape(pid),
        re.S,
    )
    lines = [r'\g<1>\g<2>"updated": "%s",' % now["updated"]]
    lines += [r'\g<2>"archived": true,'] if now["archived"] else []
    text, changed = entry.subn("\n".join(lines) + "\n", text, count=1)
    if not changed:
        raise ValueError(pid + ' has no line for "updated"')
    return text


def run(file, ask, write):
    """What is out of date, one line each. With write the list is put right, but for projects that are gone."""
    text = file.read_text(encoding="utf-8")
    wanted = json.loads(text)
    answers, said = {}, []

    def once(path):
        if path not in answers:
            try:
                answers[path] = ask(path)
            except urllib.error.HTTPError as error:
                if error.code not in UNKNOWN:
                    raise
                error.close()
                answers[path] = None
        if answers[path] is None:
            raise Gone(path)
        return answers[path]

    for row in wanted["plugins"]:
        try:
            now = facts(row, once)
        except Gone as path:
            said.append(
                "%s: GitHub does not know %s, so it was left as it is. Look at it by hand."
                % (row["id"], path)
            )
            continue
        old = {"archived": row.get("archived", False), "updated": row.get("updated", "")}
        if now == old:
            continue
        said += [
            "%s: %s was %s, is %s" % (row["id"], k, old[k], now[k]) for k in now if now[k] != old[k]
        ]
        text = put(text, row["id"], now)
        row.pop("archived", None)
        row.update({k: v for k, v in now.items() if v is not False})
    # Read as Framey reads it, which refuses a list with a field that stands there twice.
    if decode_json(text) != wanted:
        raise ValueError("The list could not be changed safely, so it was left alone")
    if write:
        file.write_text(text, encoding="utf-8")
    return said


def keep_versions(file, write):
    """One line for each plugin whose listed version is not kept yet. With write it is kept."""
    said = []
    for pid in list_version.missing(file):
        if write:
            said.append("kept: " + list_version.run(["--list", str(file), "keep", pid]))
        else:
            said.append("%s: its version is not kept. Run %s" % (pid, list_version.line(pid, file)))
    return said


if __name__ == "__main__":
    writes = "--write" in sys.argv[1:]
    found = run(LIST, ask_github, writes) + keep_versions(LIST, writes)
    print("\n".join(found) or "all up to date")
