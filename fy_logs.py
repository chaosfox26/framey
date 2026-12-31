"""What Framey and its plugins wrote down, for the Log page: the end of each log, without private things.

Front door: METHODS for Framey's window (log_list, log_read), and end(path, most) for fy_own.py.
A log is read when somebody opens it, and nothing of it is kept.
"""

import asyncio
import errno
import json
import os
import re
import stat
import sys
from datetime import datetime

from fy_redact import CUT, HIDDEN, LINE_MAX as READ_MAX, PRIVATE_KEY, readable, uncoloured

PAGE = "fy-home-logs.js"
FILES = {"errors": "worker.err", "log": "plugin.log"}  # What a program printed, and what it wrote.
# Of each log. More would only make the newest harder to find, and hostile lines would take too long to clean.
BYTES = 32 << 10
LINES = 400
LINE_MAX = 500
JOURNAL = "/usr/bin/journalctl"
JOURNAL_MAX = 1 << 20
ASKING = 5  # Seconds for journalctl.

GONE = {"error": "That plugin is not installed any more.", "code": "gone"}

KEY_ENDS, KEY_LINES = "-----END", 120
# Ends with the name of a secret, whose value stands below.
NAMED = re.compile(
    r"(?i)(?<![A-Za-z0-9])[A-Za-z0-9_.-]*(?:token|secret|password|passwd|authorization|api[_-]?key|cookie)[\"']?\s*[:=]\s*([\[{]?)\s*$"
)
KEY_LINE = re.compile(r"[A-Za-z0-9+/]{48,}={0,2}")  # One whose beginning was not read.
TRACE = "Traceback (most recent call last)"
CHAIN = re.compile(r"(During handling of|The above exception was)\b")
# The first part is a folder of Windows, which may hold a \n.
FOLD = re.compile(r"(?i)(\b[a-z]:\\[^\s\"']*)|(?:\\r)?\\n")
STAMP = re.compile(r"\[?(\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d)(?:[.,]\d+)?(Z?)\]?[ :]*")
LEVEL = re.compile(r"\W{0,3}(DEBUG|INFO|WARN(?:ING)?|ERROR|CRITICAL|FATAL)\b")
TONES = {"DEBUG": "", "INFO": "", "WARN": "ask", "WARNING": "ask"}
# For lines that do not say how serious they are.
MISTAKE = re.compile(
    r"(?i)\b(?:\w*(?:error|exception)|fail(?:ed|s|ure)?|cannot|can't|could not|unavailable|unreadable"
    r"|crashed|stopped working|killed)\b"
)


def _opened(path):
    """For reading, but not through a link: neither the file nor the folder that it stands in."""
    folder = os.open(path.parent, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        how = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
        return os.open(path.name, how, dir_fd=folder)
    finally:
        os.close(folder)


def end(path, most):
    """The last `most` bytes as text, from the start of a line. OSError if they cannot be read.

    A plugin may change its own log folder. A link or a pipe there is refused: what is read here may
    be sent to other people, and a pipe would never end.
    """
    file = _opened(path)
    try:
        about = os.fstat(file)
        if not stat.S_ISREG(about.st_mode):
            raise OSError(errno.EINVAL, "not an ordinary file")
        start = max(0, about.st_size - most)
        with os.fdopen(file, "rb", closefd=False) as f:
            f.seek(start)
            data = f.read(most)
    finally:
        os.close(file)
    if start:
        data = _from_a_beginning(data)
    return data.decode("utf-8", "replace")


def _from_a_beginning(data):
    """Without the rest of a line that was cut, because that could be half of a secret."""
    for sign in (rb"[\r\n]", rb"\s"):
        cut = re.search(sign, data)
        if cut and (rest := data[cut.end() :]).strip():
            return rest
    return CUT.strip().encode()


def _newest(path):
    """The end of a log, and of the one before it when this one has only just begun."""
    try:
        text = end(path, BYTES)
    except FileNotFoundError:
        text = ""
    if len(text) < BYTES // 2:
        try:
            text = end(path.with_name(path.name + ".1"), BYTES // 2) + text
        except OSError:
            pass
    return text


def _dated(line):
    """(seconds, the rest) of a line. Without a Z its time is that of the headset's clock."""
    found = STAMP.match(line)
    if not found:
        return None, line
    try:
        at = datetime.fromisoformat(found[1] + ("+00:00" if found[2] else ""))
        return int(at.timestamp()), line[found.end() :]
    except (ValueError, OverflowError, OSError):
        return None, line


def _lines(text):
    """(seconds, line) for each. What a plugin logged at once stands in one line with \\n between, and is unfolded:
    otherwise that n would hide where an address or a key begins."""
    for line in uncoloured(text).splitlines():
        at, line = _dated(line)
        for one in FOLD.sub(lambda m: m[1] or "\n", line).split("\n"):
            yield at, one


def _without_keys(lines):
    """A private key goes over many lines, and in Framey's log each of them is a message of its own."""
    left = 0  # How many lines of a key may still follow.
    for at, line in lines:
        if "BEGIN" in line and "PRIVATE KEY" in line:
            left = 0 if KEY_ENDS in line else KEY_LINES
            yield at, PRIVATE_KEY.sub("[private key removed]", line)
        elif left:
            left = 0 if KEY_ENDS in line else left - 1
        elif not KEY_LINE.fullmatch(line.strip()):
            yield at, line


def _without_values(lines):
    """A secret may stand below its name: on the next line, or in brackets that open behind the name."""
    edge, bracket, left = (
        0,
        "",
        0,
    )  # How far the name's line was indented, and how many lines may still follow.
    for at, line in lines:
        bare = line.strip()
        indent = len(line) - len(line.lstrip())
        if left and not bracket and bare:
            left = 0
            yield at, " " * indent + HIDDEN
            continue
        if left and bracket and not (bare[:1] in ("]", "}") and indent <= edge):
            if left == KEY_LINES:  # Once for all of them.
                yield at, " " * indent + HIDDEN
            left -= 1
            continue
        if bare:
            named = NAMED.search(line[-120:])
            edge, bracket, left = indent, named[1] if named else "", KEY_LINES if named else 0
        yield at, line


def _tone(line):
    level = LEVEL.match(line)
    if level:
        return TONES.get(level[1], "bad")
    return "bad" if TRACE in line or MISTAKE.search(line) else ""


def entries(lines, home):
    """In the order they were written. Lines that belong together, such as those of one error, are one entry."""
    found, inside = [], False
    for at, raw in lines:
        line = readable(raw, home, LINE_MAX).rstrip()
        if not line:
            continue
        begins, indented = TRACE in line, line[0].isspace()
        chained = bool(CHAIN.match(line))
        if found and (
            inside or indented or chained or (begins and at == found[-1]["at"] is not None)
        ):
            entry = found[-1]
            entry["lines"].append(line)
            entry["tone"] = "bad" if begins else entry["tone"]
        else:
            found.append({"at": at, "tone": _tone(line), "lines": [line]})
        # An error ends with the first line that is not indented.
        inside = begins or chained or (inside and indented)
    return found


def _last(lines):
    """The newest, as many as are cleaned in a moment."""
    room, first = BYTES, len(lines)
    while first > max(0, len(lines) - LINES):
        room -= min(len(lines[first - 1][1]), READ_MAX)
        if room < 0:
            break
        first -= 1
    return lines[first:]


def _part(kind, title, at, lines, home):
    """title is for whoever gets the copied text, so it stays in English."""
    found = entries(_without_values(_without_keys(_last(lines))), home)
    return {"kind": kind, "title": title, "at": at, "code": "", "entries": found}


def _written(path):
    try:
        return int(os.lstat(path).st_mtime)
    except OSError:
        return None


def _of_plugin(folder, home):
    parts = []
    for kind, name in FILES.items():
        at = _written(folder / name)
        try:
            part = _part(kind, name, at, list(_lines(_newest(folder / name))), home)
        except OSError:
            parts.append({**_part(kind, name, at, [], ""), "code": "unreadable"})
            continue
        if part["entries"]:
            parts.append(part)
    return sorted(parts, key=lambda part: part["at"] or 0, reverse=True)


def _stopped(why, home):
    """Why it does not run now. A mistake in its page stands in none of its files."""
    if not why:
        return []
    place = " (%s:%s)" % (why["file"], why.get("line", "?")) if why.get("file") else ""
    said = [(None, str(why["msg"]) + place)]
    part = _part("stopped", "why it stopped", int(why["at"]), said, home)
    part["entries"] = [{**entry, "tone": "bad"} for entry in part["entries"]]
    return [part]


async def _journal(host):
    """What SteamOS kept of Framey's own log, as JSON lines. Empty if it cannot say."""
    if host.SYSTEM is None:
        return b""
    try:
        program = await asyncio.create_subprocess_exec(
            host.SYSTEM / JOURNAL.lstrip("/"),
            *("--user", "-u", "framey.service", "-n", str(LINES), "-q", "--no-pager"),
            *("-o", "json", "--output-fields=MESSAGE"),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except OSError:
        return b""
    said = bytearray()

    async def listen():
        while chunk := await program.stdout.read(65536):
            said.extend(chunk)
            del said[:-JOURNAL_MAX]
        await program.wait()

    try:
        await asyncio.wait_for(listen(), ASKING)
    except asyncio.TimeoutError:
        program.kill()
        await program.wait()
    return bytes(said)


def _message(row):
    try:
        row = json.loads(row)
        words, at = row["MESSAGE"], int(row["__REALTIME_TIMESTAMP"]) // 1_000_000
    except (ValueError, TypeError, KeyError):
        return None
    if isinstance(words, list):  # Bytes that are no plain text.
        try:
            words = bytes(words).decode("utf-8", "replace")
        except (ValueError, TypeError):
            return None
    return (at, words) if isinstance(words, str) else None


def _of_framey(journal, tail, home):
    """(its parts, whether the older lines are missing)."""
    rows = [m for row in journal.splitlines() if (m := _message(row))]
    lines = [(at, line) for at, words in rows for _, line in _lines(words)]
    short = not lines
    if short:
        lines = [(None, line) for words in tail for _, line in _lines(words)]
    part = _part("log", "Framey's log", lines[-1][0] if lines else None, lines, home)
    return [part] if part["entries"] else [], short


def _about(host, plugin):
    """The first line of what is copied. Whoever helps asks for this first."""
    framey = "Framey %s, %s, Python %d.%d" % (host.VERSION, host.PLATFORM, *sys.version_info[:2])
    if not plugin:
        return framey
    name = " ".join(str(plugin["name"]).split())[:80]
    return " ".join(filter(None, (name, str(plugin.get("version") or "")[:40]))) + " on " + framey


async def log_list(host, arg=None):
    """Framey and each installed plugin, those with a mistake first. With "page", the window also gets the page."""
    if isinstance(arg, dict) and arg.get("page") is True:
        await host.send_part(PAGE)
    plugins = []
    for m in host.manifests():
        folder = host.dirs(m["id"]).logs
        times = [at for name in FILES.values() if (at := _written(folder / name)) is not None]
        plugins.append(
            {
                "id": m["id"],
                "name": m["name"],
                "version": m.get("version", ""),
                "at": max(times, default=None),
                "failed": m["id"] in host.FAILS,
            }
        )
    plugins.sort(key=lambda x: (not x["failed"], -(x["at"] or 0)))
    return {"logs": [{"id": "", "name": "Framey", "at": None, "failed": False}, *plugins]}


async def log_read(host, arg):
    """One of them: {"id": ""} is Framey itself. A long log takes a moment, so Framey goes on meanwhile."""
    pid, home = arg.get("id") if isinstance(arg, dict) else None, str(host.HOME)
    if pid == "":
        journal = await _journal(host)
        parts, short = await asyncio.to_thread(_of_framey, journal, list(host.TAIL), home)
        return {"about": _about(host, None), "parts": parts, "short": short}
    known = host.ok_id(pid) if isinstance(pid, str) else False
    plugin = host.manifest(host.PLUGINS / pid) if known else None
    if not plugin:
        return dict(GONE)
    stopped = _stopped(host.FAILS.get(pid), home)
    parts = await asyncio.to_thread(_of_plugin, host.dirs(pid).logs, home)
    return {"about": _about(host, plugin), "parts": stopped + parts, "short": False}


METHODS = {"log_list": log_list, "log_read": log_read}
