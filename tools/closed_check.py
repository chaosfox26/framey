"""Which plugins on Decky's list would Framey call "No longer looked after"? For the supervisor.

    curl -o decky.json https://plugins.deckbrew.xyz/plugins
    python3 -B tools/closed_check.py decky.json result.txt

It asks GitHub what a plugin's page would ask, one question for each maker and at most six a minute,
and writes down every plugin that would be marked, with the project that is the reason. Somebody looks
at each one by eye: a wrong mark hurts its maker. The rules are those of fy_github.py, none is copied.
A hundred makers take about 17 minutes. What was found so far is in the file when it is stopped.
"""

import asyncio
import itertools
import json
import pathlib
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fy_github  # noqa: E402
from decky_runtime.feed import parse_decky  # noqa: E402

APART = 10  # Seconds between two questions. GitHub allows ten a minute without a login.
GIVE_UP = 3  # So many makers in a row without an answer: then there is no connection.


def ask_github(url, headers, hosts, limit):
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as reply:
        data = reply.read(limit + 1)
    if len(data) > limit:
        raise ValueError("download too large")
    return data


class Slowly:
    """What ClosedProjects needs of Framey: fetch. This one waits before it asks, and keeps the last answer."""

    def __init__(self, fetch, now, sleep):
        self.ask, self.now, self.sleep = fetch, now, sleep
        self.next, self.answer = 0, {}

    def fetch(self, *question):
        self.answer = {}
        self.sleep(max(0, self.next - self.now()))
        self.next = self.now() + APART
        data = self.ask(*question)
        self.answer = json.loads(data)
        return data


async def says(projects, row, host):
    """What Framey would say about this plugin, or None without an answer. A no is waited out once."""
    if await projects.ask(row, host.now()) is None:
        host.sleep(max(0, projects.not_before(row) - host.now()))
        await projects.ask(row, host.now())
    return projects.says(row, host.now())


def reasons(row, answer):
    """The closed projects with this plugin's name."""
    name = fy_github.plain(row["name"])
    for project in answer["items"]:
        if project["archived"] is True and fy_github.plain(project["name"]) == name:
            day = str(project.get("pushed_at"))[:10]
            yield "  %s is closed, last work %s\n" % (project.get("html_url"), day)


async def look(rows, host, write):
    """Writes what would be marked and what stays unknown. False when it had to stop."""
    projects = fy_github.ClosedProjects(host, {}, host.now())
    asked = [row for row in rows if projects.about(row)]
    unknown = {
        "Not asked, the maker's name is no GitHub name": [x for x in rows if x not in asked],
        "Not known, more than 100 projects": [],
        "Not known, no usable answer": [],
    }
    _, many, silent = unknown.values()
    makers = marked = seen = failed = 0

    def maker(row):
        return projects.about(row)[0]

    for _, group in itertools.groupby(sorted(asked, key=maker), maker):
        group = list(group)
        makers, seen = makers + 1, seen + len(group)
        if await says(projects, group[0], host) is None:
            silent += group
            failed += 1
            if failed == GIVE_UP:
                break
            continue
        failed = 0
        if host.answer.get("total_count", 0) > len(host.answer.get("items", [])):
            many += group
        for row in group:
            if projects.says(row, host.now()):
                marked += 1
                write("%s, by %s, changed %s\n" % (row["name"], row["author"], row["updated"][:10]))
                write("".join(reasons(row, host.answer)) + "\n")
    for why, some in unknown.items():
        if some:
            write("%s: %s\n" % (why, ", ".join(row["name"] for row in some)))
    if left := len(asked) - seen:
        write(
            "STOPPED: %d makers in a row without an answer. %d plugins were not looked at.\n"
            % (GIVE_UP, left)
        )
    write("%d plugins, %d makers asked about, %d would be marked\n" % (len(rows), makers, marked))
    return not left


def run(data, out, fetch=ask_github, now=time.time, sleep=time.sleep):
    rows = [
        {**row, "source": {"repository": ""}}  # Decky's list names no project.
        for row in parse_decky(data)["plugins"]
    ]

    def write(text):
        out.write(text)
        out.flush()

    return asyncio.run(look(rows, Slowly(fetch, now, sleep), write))


def main(files):
    source, result = files
    with open(result, "x", encoding="utf-8") as out:  # Never over an older one.
        return 0 if run(pathlib.Path(source).read_bytes(), out) else 1


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1:]))
