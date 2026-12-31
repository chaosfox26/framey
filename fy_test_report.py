"""A report about how a plugin did: the form of a test report from the guide, with the tedious part filled in.

Front door, through fy_report: draft(host, arg) and send(host, arg). `arg["tried"]` is the plugin's id. Without "went"
draft says what there is to fill in and brings the page for it, fy-home-verdict.js. With "went" it makes the text.
Nothing leaves the headset here: send opens the page of the plugin's list or maker with the text that was read, and the
person sends it there. The form is in docs/review-a-plugin.md, and what is added to it in docs/get-listed.md.
"""

import asyncio
import datetime
import itertools
import os
import re
import unicodedata
import urllib.parse
from pathlib import Path

from fy_redact import REMOVED
from fy_redact import strict as clean
from fy_redact_words import ORDINARY

GONE = {"error": "That plugin is no longer installed.", "code": "gone"}
NOT_THIS_ONE = {"error": "That report is not there any more. Make it again.", "code": "gone"}
NOT_OPENED = "The page could not be opened. Copy the report instead."
# The answers, named as in catalog/frame-notes.json: the end of the title, what works and what does not.
WENT = {
    "works": ("works", "It works for me.", "Nothing that I noticed."),
    "partly": ("partly works", "Some of it.", "Some of it."),
    "fails": ("does not work", "Nothing that I tried.", "It does not work for me."),
}
LINE_MAX, NAME_MAX, ERROR_MAX, ERRORS = 300, 60, 200, 3
LOG_READ, FILE_READ = 65536, 262144
ERROR_LINE = re.compile(r"(\d{4}-\d\d-\d\d)T\S+ ERROR (.+)")
# Four numbers with dots would look like an address.
VERSION = re.compile(r"[0-9A-Za-z][0-9A-Za-z.+_-]{0,30}")
MONTHS = (
    "January February March April May June July August September October November December".split()
)
# What nearly every headset is called names nobody.
COMMON = {"steamos", "steam", "deck", "steamdeck", "frame", "framey", "localhost", "root", "user"}
# Everyday words of programs, beside the ORDINARY ones.
EVERYDAY = ORDINARY | {
    "function",
    "index",
    "inside",
    "key",
    "line",
    "main",
    "null",
    "object",
    "undefined",
}
# Nothing is posted on the pages of Decky Loader's makers, whatever a plugin says about itself.
NEVER_SENT_TO = "steamdeckhomebrew"
FILE = "a file or a folder"
OTHER_DECKY_LIST = "another Decky list"
NOBODY = {"kind": "none", "where": ""}
_made = {}  # The last report, so that what was read is what opens. "made" counts them.


def today():
    return datetime.date.today()


def _read(path, most=FILE_READ, end=False):
    try:
        with open(path, "rb") as file:
            if end:
                file.seek(max(0, os.fstat(file.fileno()).st_size - most))
            return file.read(most).decode("utf-8", "replace")
    except (OSError, ValueError):
        return ""


# How Steam's own files write a value: a sign with a meaning of its own has a \\ before it.
VALUE = r'"\s+"((?:[^"\\\n]|\\.)+)"'


def _people(home):
    """The names that say who the person is: login, Steam accounts and the headset's own name. No rule can know these.
    They are read only to leave them out, and kept nowhere."""
    accounts = _read(Path(home) / ".local/share/Steam/config/loginusers.vdf")
    found = re.findall('"(?:AccountName|PersonaName)' + VALUE, accounts)
    return _names([Path(home).name, os.uname().nodename, *found])


def _games(home):
    """The same for the games on this headset and its memory cards: their numbers, names and folders."""
    steam = Path(home) / ".local/share/Steam"
    places = re.findall(r'"path"\s+"(/[^"\n\0]+)"', _read(steam / "config/libraryfolders.vdf"))
    found = []
    for place in dict.fromkeys((str(steam), *places[:8])):
        games = (Path(place) / "steamapps").glob("appmanifest_*.acf")
        for game in itertools.islice(games, 1000):
            found.append(game.stem.partition("_")[2])
            found += re.findall('"(?:name|installdir)' + VALUE, _read(game, 4096))
    return _names(found)


def _names(found):
    """Each name as its words. The signs between them, and ™, are written in many ways, so they do not count."""
    names = set()
    for name in found:
        if name.lower() not in COMMON:
            name = re.sub(r"[™®©]|\((?:TM|R|C)\)", " ", re.sub(r"\\(.)", r"\1", name))
            names.add(tuple(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", name))))
    return names


# A letter or digit of a script that puts spaces between words. Chinese, Japanese, Korean and Thai have no such edge.
LETTER = r"[0-9A-Za-z\u00c0-\u0dff\u1e00-\u1fff]"
BETWEEN = r"(?:[\W_]|TM|\(R\)){0,6}"
QUOTED = r"(?<=[\"'“‘«(\[])"
INSIDE = r"(?:(?<=[\w,] )|%s)" % QUOTED
LEFT_OUT = r"\[[a-z ]{1,40} removed\]"


def _as_written(words):
    """A pattern for this name in a cleaned text, or "" for one that says nothing.

    An everyday name such as "Home" or "It" would tear holes into every sentence, and the word alone tells nobody
    anything. So it is left out only where it is written as a name: in quotes, or with its own capital letters inside a
    sentence.
    """
    joined = "".join(words)
    if not joined or (joined.isdigit() and len(joined) < 3):
        return ""
    short = len(joined) < (3 if joined.isascii() else 2)
    everyday = len(words) < 3 and all(word.lower() in EVERYDAY for word in words)
    name = BETWEEN.join(map(re.escape, words))
    if short or everyday:
        place = QUOTED if joined == joined.lower() else INSIDE
        name = place + "(?-i:%s)" % name
    before = "(?<!%s)" % LETTER if re.match(LETTER, joined) else ""
    after = "(?:TM)?(?!%s)" % LETTER if re.match(LETTER, joined[-1]) else ""
    return before + name + after


def _without(names, text):
    low = text.lower()
    there = [words for words in names if all(word.lower() in low for word in words)]
    there.sort(key=lambda words: len("".join(words)), reverse=True)
    if patterns := list(filter(None, map(_as_written, there))):
        # What was left out before stays as it is, also beside a game called "Private".
        pattern = re.compile("(%s)|%s" % (LEFT_OUT, "|".join(patterns)), re.IGNORECASE)
        text = pattern.sub(lambda match: match[1] or REMOVED, text)
    return text


def _safe(value, limit, names, words=True):
    """Text for others to read. The names go before it is cut, so that no half of one stays."""
    text = _without(names, clean(value, 4 * limit, words=words))
    return text if len(text) <= limit else text[: limit - 3].strip() + "..."


def _calm(text):
    """On GitHub an @ calls a person, #12 or GH-12 becomes a link to some issue, and ` starts code."""
    text = re.sub(r"(?i)\b(gh)-(?=\d)", r"\1 ", re.sub(r"#(?=\d)", "# ", text))
    return text.replace("`", "'").replace("@", "(at)")


def _name(value, people):
    return _calm(_safe(value, NAME_MAX, people, words=False)) or "Unknown plugin"


def _version(value):
    if isinstance(value, str) and VERSION.fullmatch(value):
        return value
    return _calm(clean(value, 40)) or "without a version"


def _errors(host, pid):
    """[(day, where, words)], the newest last: what the card shows, and what the plugin's own log calls an error."""
    log = _read(host.dirs(pid).logs / "plugin.log", LOG_READ, end=True)
    found = [(day, "", words) for day, words in map(re.Match.groups, _lines(log))]
    if fail := host.FAILS.get(pid):
        day = datetime.datetime.fromtimestamp(fail["at"], datetime.timezone.utc).date().isoformat()
        where = "%s:%d " % (fail["file"], fail["line"]) if fail.get("file") else ""
        found.append((day, where, fail["msg"]))
    return _once((day, where, _first_line(words)) for day, where, words in found)


def _lines(log):
    return filter(None, map(ERROR_LINE.fullmatch, log.splitlines()))


def _first_line(words):
    """It says what went wrong. The log writes the others behind it."""
    return " ".join(words.replace("\\n", "\n").strip().partition("\n")[0].split())


def _once(errors):
    """Each of them once, where it came last."""
    last = {}
    for error in errors:
        last.pop(error[2], None)
        last[error[2]] = error
    return list(last.values())


def _shown_errors(errors, names):
    """The last ones, cleaned. Two that differ only in a private detail look the same then."""
    shown = {}
    for day, where, words in reversed(errors):
        shown.setdefault(_safe(words, ERROR_MAX, names).replace("`", "'"), (day, where))
        if len(shown) == ERRORS:
            break
    # Between these signs GitHub shows the words as they are: an @ calls nobody, and #12 is no link.
    return ["`%s %s%s`" % (*at, words) for words, at in reversed(shown.items())]


def _others(host, pid):
    """(how many other plugins are on, the names of those from a known place). What somebody put here by hand may be
    their own work, so it is only counted."""
    if host.safe():
        return 0, []
    off = host.settings()["disabled"]
    others = [
        m for m in host.manifests() if m["id"] != pid and m["id"] not in off and not host.waits(m)
    ]
    return len(others), [
        m["name"] for m in others if _origin(host, m)[0] not in (FILE, OTHER_DECKY_LIST)
    ]


def _others_named(count, named, people):
    unknown = count - len(named)
    said = [_name(name, people) for name in named]
    if named and unknown:
        said.append("%d of unknown origin" % unknown)
    return "%d%s" % (count, ": " + ", ".join(said) if said else " of unknown origin")


def _maker(place):
    if NEVER_SENT_TO in place.lower().split("/"):
        return NOBODY
    return {"kind": "maker", "where": place}


def _origin(host, m):
    """(where it came from, {"kind", "where"} of who hears about it). A list of somebody's own is not named, because its
    address may say who they are."""
    folder, report, receipts = (
        host.PLUGINS / m["id"],
        host.use("fy_report"),
        host.use("fy_receipts"),
    )
    ours = report.repository(host).partition("//")[2]
    ours = {"kind": "list", "where": ours} if ours else NOBODY
    if m.get("_framey_decky_managed"):
        found = receipts and receipts.read_decky_receipt(folder)
        store = report.SOURCES.get(found["source"]) if found else None
        if not store:
            return OTHER_DECKY_LIST, NOBODY
        build = found["hash"]
        return store + (", package " + build if re.fullmatch("[0-9a-f]{64}", build) else ""), ours
    if found := receipts and receipts.read_receipt(folder):
        source = found["source"]
        place = source["repository"].partition("//")[2]
        exact = "%s, commit %s" % (place, source["commit"])
        if (found.get("list") or {}).get("source") == "custom":
            return "another list, " + exact, _maker(place)
        return "Framey's Store, " + exact, ours
    if link := host.source(m)[0]:
        place, commit = "github.com/%s/%s" % link[:2], host.installed(m["id"])
        return place + (", commit " + commit if commit else ""), _maker(place)
    return FILE, NOBODY


def _decky(host, m):
    if m.get("_framey_decky_managed"):
        return "this plugin uses it"
    runtime = host.use("fy_decky_runtime")
    on = bool(runtime and runtime.status(host).get("enabled"))
    return ("on" if on else "off") + ", this plugin does not use it"


def _steamos(host):
    platform = host.use("fy_platform")
    return (platform and platform.versions().get("steamos")) or "unknown"


def _text(host, m, arg, origin, people, games):
    pid, name, version = m["id"], _name(m["name"], people), _version(m.get("version"))
    title, works, not_ = WENT[arg["went"]]
    day, rights = today(), host.use("fy_admin_window")
    rights = rights and rights.card(host, pid)
    others, named = _others(host, pid)
    errors, private = _errors(host, pid), people | games
    form = {
        "Plugin and version": name + " " + version,
        "Framey and SteamOS": "%s, %s" % (host.VERSION, _steamos(host)),
        "Day": "%d %s %d" % (day.day, MONTHS[day.month - 1], day.year),
        "What works": works,
        "What does not": not_,
    }
    more = {
        "In my words": _calm(_safe(arg.get("line"), LINE_MAX, private)),
        "Came from": origin,
        "Decky support": _decky(host, m),
        "Administrator rights": rights and ("on" if rights["on"] else "off"),
        "Other plugins that are on": str(others),
        "Last errors": "none that Framey knows of",
    }
    if arg.get("names") is True and others:
        more["Other plugins that are on"] = _others_named(others, named, people)
    if errors and arg.get("mistakes") is False:
        more["Last errors"] = "left out"
    elif errors:
        more["Last errors"] = "\n" + "\n".join(_shown_errors(errors, private))
    lines = ["**%s:** %s" % one for one in form.items()]
    lines += ["- **%s:** %s" % one for one in more.items() if one[1]]
    return "Test report: %s %s %s" % (name, version, title), "\n".join(lines)


def _link(report, to, title, text):
    if not to["where"]:
        return ""
    query = urllib.parse.urlencode({"title": title, "body": text})
    url = "https://%s/issues/new?%s" % (to["where"], query)
    return url if len(url) <= report.URL_MAX else ""


async def draft(host, arg):
    pid = arg.get("tried")
    m = host.manifest(host.PLUGINS / pid) if host.ok_id(pid) else None
    if not m:
        return dict(GONE)
    origin, to = _origin(host, m)
    if "went" not in arg:
        await host.send_part("fy-home-verdict.js")
        others, named = _others(host, pid)
        mistakes = min(ERRORS, len(_errors(host, pid)))
        return {"to": to, "others": others, "named": len(named), "mistakes": mistakes}
    if arg["went"] not in list(WENT):
        return {"error": "Say first how it went.", "code": "no_answer"}
    people, games = await asyncio.to_thread(lambda: (_people(host.HOME), _games(host.HOME)))
    title, text = _text(host, m, arg, origin, people, games)
    url = _link(host.use("fy_report"), to, title, text)
    _made.update(made=_made.get("made", 0) + 1, url=url)
    return {"made": _made["made"], "title": title, "text": text, "to": to, "opens": bool(url)}


async def send(host, arg):
    """Open the page with the report that was read last. The person sends it there, or does not."""
    if type(arg.get("made")) is not int or arg["made"] != _made.get("made"):
        return dict(NOT_THIS_ONE)
    if not _made["url"]:
        return {"error": NOT_OPENED, "code": "no_page"}
    report = host.use("fy_report")
    code = await report.browse(host, _made["url"])
    if code in report.NOT_OPENED:
        return {"error": NOT_OPENED, "code": code}
    return {"requested": True, "in_steam": code == "steam"}
