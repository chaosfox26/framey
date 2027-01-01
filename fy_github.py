"""Questions to GitHub about any repository. framey.py asks about its own newest release by itself."""

import asyncio
import datetime
import json
import re
import socket
import urllib.error
import urllib.parse

API = "https://api.github.com/"
DAY, RETRY = 86400, 900
# 100 projects of a maker are about 530 KB, so there is room for makers who write twice as much.
KEPT_MOST, NAMES_MOST, REPLY_MAX = 60, 100, 1_000_000
REVIEW = datetime.timedelta(days=30)
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?![0-9])")
LOGIN = re.compile(r"[A-Za-z0-9](?:-?[A-Za-z0-9]){0,38}")
FILLERS = {"decky", "sdh", "plugin"}  # In the names of many projects, and not in the plugin's own.


def api(host, path):
    return host.fetch(
        "https://api.github.com/repos/" + path,
        {"Accept": "application/vnd.github+json", "User-Agent": "Framey"},
    )


def api_json(host, path):
    return json.loads(host.api(path))


def latest(host, owner, repo, ref):
    t = (
        host.fetch(
            "https://api.github.com/repos/%s/%s/commits/%s"
            % (owner, repo, urllib.parse.quote(ref, safe="/")),
            {"Accept": "application/vnd.github.sha", "User-Agent": "Framey"},
        )
        .decode("ascii", "replace")
        .strip()
    )
    if not host.SHA.fullmatch(t):
        raise ValueError("unexpected reply from GitHub")
    return t


def release(host, owner, repo, tag=""):
    """The newest release, or the one with this tag."""
    try:
        which = "tags/" + tag if tag else "latest"
        j = json.loads(host.api("%s/%s/releases/%s" % (owner, repo, which)))
        tag = j["tag_name"]
        if not (isinstance(tag, str) and re.fullmatch(r"[A-Za-z0-9._-]{1,64}", tag)):
            raise ValueError
        ok = [
            a
            for a in j.get("assets", [])
            if isinstance(a.get("name"), str) and isinstance(a.get("browser_download_url"), str)
        ]
        assets = {a["name"]: a["browser_download_url"] for a in ok}
        digests = {a["name"]: a["digest"] for a in ok if isinstance(a.get("digest"), str)}
        body = j.get("body") if isinstance(j.get("body"), str) else ""
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ValueError("unexpected reply from GitHub")
    return {"tag": tag, "assets": assets, "digests": digests, "notes": body[:600]}


def why(e):
    if isinstance(e, urllib.error.HTTPError):
        if e.code == 429 or (e.code == 403 and e.headers.get("X-RateLimit-Remaining") == "0"):
            return "GitHub rate limit reached, try again later"
        return (
            "not found on GitHub (no release yet, private, or renamed)"
            if e.code == 404
            else "GitHub answered HTTP %d" % e.code
        )
    if isinstance(e, urllib.error.URLError):
        return "network error: %s" % e.reason
    if isinstance(e, (TimeoutError, socket.timeout)):
        return "timed out: " + (str(e) or "no answer from GitHub")
    return str(e) or type(e).__name__


def plain(name):
    """A plugin's or a project's name without what only one of the two has: "Desk Lamp", "decky-desk-lamp"."""
    words = re.findall(r"[^\W_]+", name.casefold().replace("+", " plus "))
    return "".join(word for word in words if word not in FILLERS)[:100]


def _day(value):
    """The day that a text begins with, or None. "2026-02-30" is none."""
    try:
        return datetime.date.fromisoformat(DATE.match(value)[0])
    except (TypeError, ValueError):
        return None


def _iso(project):
    """The day of the last work on a project as text, "" when GitHub gives none."""
    return str(_day(project.get("pushed_at")) or "")


class ClosedProjects:
    """Which projects their makers closed ("archived") on GitHub.

    says() tells what is known here, ask() puts one question. An answer counts for a day. A list
    that names a plugin's project is asked about by that. Decky's lists name none, so the question
    is for all projects of the plugin's maker, and a closed one has to have its name. That is a guess,
    and calling a living project closed hurts its maker, so in every doubt nothing is said.
    """

    def __init__(self, host, kept, now):
        """kept: what this had in .kept the last time."""
        self.host, self.kept = host, {}
        # One question at a time: a slow GitHub holds up nothing else.
        self.asking, self.turn = {}, asyncio.Lock()
        # Not before: for everybody after no answer, and for one question after one that is of no use.
        self.wait_until, self.later = 0, {}
        for about, answer in list(kept.items())[-KEPT_MOST:] if isinstance(kept, dict) else ():
            at, names = (
                answer.get(k) if isinstance(answer, dict) else None for k in ("at", "names")
            )
            if type(at) in (int, float) and 0 <= now - at < DAY and isinstance(names, dict):
                self.kept[about] = {
                    "at": at,
                    "names": {k: v for k, v in names.items() if type(v) is str},
                }

    @staticmethod
    def about(row):
        """What to ask about a plugin of a list: (what, address, its name there), or None."""
        project = row["source"]["repository"].removeprefix("https://github.com/")
        if project:
            return "project:" + project.casefold(), API + "repos/" + project, ""
        maker, name = row.get("author", ""), plain(row["name"])
        if not name or not LOGIN.fullmatch(maker):
            return None
        query = urllib.parse.quote("user:%s fork:true" % maker)
        return (
            "maker:" + maker.casefold(),
            API + "search/repositories?per_page=%d&q=%s" % (NAMES_MOST, query),
            name,
        )

    def says(self, row, now):
        """True, or False when that is not known to be so, or None when nobody asked today."""
        about = self.about(row)
        answer = about and self.kept.get(about[0])
        if not answer or not 0 <= now - answer["at"] < DAY:
            return None
        if about[2] not in answer["names"]:
            return False
        last, changed = _day(answer["names"][about[2]]), _day(row.get("updated"))
        if not (last and changed):
            return not about[2]  # Enough only where the list named the project itself.
        # A plugin that came out well after the last work on that project lives on somewhere else.
        return changed - last <= REVIEW

    def may_ask(self, row, now):
        return bool(self.about(row)) and now >= self.not_before(row) and self.says(row, now) is None

    def not_before(self, row):
        """When a question about this plugin may be put again."""
        return max(self.wait_until, self.later.get(self.about(row)[0], 0))

    async def ask(self, row, now):
        """The one question. Two pages that want the same answer share it."""
        if self.may_ask(row, now):
            what, address, name = self.about(row)
            if what not in self.asking:
                self.asking[what] = asyncio.ensure_future(self._ask(what, address, name, now))
                self.asking[what].add_done_callback(lambda _: self.asking.pop(what))
            await asyncio.shield(self.asking[what])
        return self.says(row, now)

    async def _ask(self, what, address, name, now):
        import fy_maint

        def answer():
            data = self.host.fetch(address, fy_maint.HEADERS, fy_maint.HOSTS, REPLY_MAX)
            return self._read_all(json.loads(data)) if name else self._read_one(json.loads(data))

        try:
            async with self.turn:
                if now < self.wait_until:  # The one before this got no answer.
                    return
                names = await asyncio.to_thread(answer)
        except urllib.error.HTTPError as error:
            with error:
                refused = fy_maint.failure(error, now)
            if refused.code != "unavailable" and error.code != 422:
                self.wait_until = max(refused.retry, now + RETRY)
                return
            names = {}  # GitHub knows no such project or maker, so it can say nothing about it.
        except OSError:  # No connection.
            self.wait_until = now + RETRY
            return
        except Exception:  # Cut short, too large or without sense. Another question may do better.
            self.later = {k: v for k, v in self.later.items() if v > now}
            self.later[what] = now + RETRY
            return
        self.kept.pop(what, None)
        self.kept[what] = {"at": now, "names": names}
        while len(self.kept) > KEPT_MOST:
            del self.kept[next(iter(self.kept))]

    @staticmethod
    def _read_one(project):
        """{"": the day of its last change} if this project is closed."""
        return {"": _iso(project)} if project["archived"] is True else {}

    @staticmethod
    def _read_all(reply):
        """{name: the day of its last change} of a maker's closed projects.

        Only of those that certainly do not go on: no living project of the maker has that name in its
        own, as "desk-lamp-2" has "desk-lamp". A closed fork says nothing about what it was made from.
        """
        if reply["incomplete_results"] is not False:
            raise ValueError("GitHub did not look at everything")
        projects, count = reply["items"], reply["total_count"]
        named = [(plain(x["name"]), x) for x in projects]
        if not count <= len(projects) <= NAMES_MOST:
            return {}  # The living one may be among those that did not come.
        living = [name for name, x in named if x["archived"] is not True]
        names = {}
        for name, x in named:
            sure = x["archived"] is True and x["fork"] is False
            if sure and not any(name in other for other in living):
                names[name] = max(names.get(name, ""), _iso(x))
        return names
