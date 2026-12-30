"""The names of Steam's styles, for Decky plugins that look for them: {"TopCapsule": "i9Kc-", ...}, one for each list.

They come from Steam's installed files and never from the running Steam, so nothing of a login can be among them. A name
counts only when Steam's own style sheets know its value, or when it is a plain measure such as 500px. What cannot be read
for certain is left out: a plugin then hears "not there".

Reading takes about a second of one core, for 100 MB of files. So a program of its own does it, once for each version of
Steam, and Framey neither waits for it nor keeps its memory."""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

FOLDER = ".local/share/Steam/steamui"
START = "index.html"  # It names the first files, with a mark of what is in them. A new Steam has a new one.
LIMIT = 60  # Seconds
AGAIN = 600  # Seconds before a reading that found nothing is tried again for the same files
FILE_MAX, FILES_MAX = 64 * 1024 * 1024, 4000
SCRIPT = re.compile(rb"""["'`/]([\w~.-]{1,80}\.js)["'`?]""")
SHEET = re.compile(rb"""["'`/](css/[\w~.-]{1,80}\.css)["'`?]""")
STYLE = re.compile(rb"\.(-?[A-Za-z_][\w-]*)")
MEASURE = re.compile(rb"[\d.]*\d(?:px|ms|s|%|em|rem|vh|vw)?")
# How Steam's packer hands out a list by name: ({TabCount:()=>a,TabTitle:()=>b,default:()=>c}), with a=`HASH` elsewhere.
ENTRY = rb"""([\w$]+|"[^"\n]{1,80}"):\(\)=>([\w$]+|`[^`\n]{0,80}`)"""
ONE = re.compile(ENTRY)
PLAIN = ENTRY.replace(b"([", b"(?:[")
LIST = re.compile(rb"\(\{(%s(?:,%s)*),?\}\)" % (PLAIN, PLAIN))
TEXT = re.compile(rb"(?<![\w$.])([\w$]+)=`([^`\n]{0,80})`")

_known = {}  # "mark": of which files, "lists": as JSON, "at": when they were read


def forget():
    _known.clear()


def lists(folder=None):
    """The lists of the installed Steam as JSON. "[]" when they cannot be read. Waits for the reading, so call it in a
    thread."""
    folder = Path(folder or Path.home() / FOLDER)
    mark = _mark(folder)
    fresh = _known and (_known["lists"] != "[]" or time.monotonic() - _known["at"] < AGAIN)
    if mark and fresh and mark == _known["mark"]:
        return _known["lists"]
    found = _ask(folder)
    if mark != _mark(folder):  # Steam was writing them.
        return "[]"
    _known.update(mark=mark, lists=found, at=time.monotonic())
    return found


def _ask(folder):
    argv = [sys.executable, "-I", "-S", "-B", os.path.abspath(__file__), str(folder)]
    try:
        ran = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=LIMIT)
        return json.dumps(json.loads(ran.stdout))
    except (OSError, ValueError, subprocess.SubprocessError):
        return "[]"


def _mark(folder):
    """What START says, and the size and time of the files it names: Steam may write those a moment later."""
    start = _bytes(folder, START)
    names = [name.decode() for form in (SCRIPT, SHEET) for name in form.findall(start)]
    return start and (start, *(_state(folder, name) for name in names))


def loaded(folder, get=None):
    """What Steam's page loads: START, the scripts it names, those they name, and so on. Updates leave old files behind
    in the same folder. `get(name)` reads one."""
    get = get or (lambda name: _bytes(folder, name))
    waiting, seen = [START], {START}
    while waiting and len(seen) <= FILES_MAX:
        data = get(waiting.pop(0))
        yield data
        names = {found.decode() for found in SCRIPT.findall(data)} - seen
        seen |= names
        waiting += sorted(names)


def read(folder):
    """What the program finds: the lists, without doubles. ValueError when a file changed meanwhile."""
    folder, scripts, sheets, before = Path(folder), [], set(), {}

    def noting(name):
        before[name] = _state(folder, name)
        return _bytes(folder, name)

    for data in loaded(folder, noting):
        sheets.update(SHEET.findall(data))
        if b"default:()=>" in data:
            scripts.append(data)
    styles = {name for sheet in sheets for name in STYLE.findall(noting(sheet.decode()))}
    if any(_state(folder, name) != state for name, state in before.items()):
        raise ValueError("Steam's files changed")
    found = []
    for script in scripts:
        for names in _lists(script, styles):
            if names not in found:
                found.append(names)
    return found


def _place(folder, name):
    """Where this file of Steam's really is, or None: a link may lead out of the folder, or to no file at all."""
    root = os.path.realpath(folder)
    path = os.path.realpath(os.path.join(root, name))
    return path if path.startswith(root + os.sep) and os.path.isfile(path) else None


def _state(folder, name):
    try:
        about = os.stat(_place(folder, name) or "")
    except OSError:
        return None
    return about.st_size, about.st_mtime_ns


def _bytes(folder, name):
    try:
        with open(_place(folder, name) or "", "rb") as file:
            data = file.read(FILE_MAX + 1)
    except OSError:
        return b""
    return data if len(data) <= FILE_MAX else b""


def _lists(script, styles):
    """Steam's packer writes the values of a list behind it, before the next list. It uses its short names again
    elsewhere, so only a text from there counts."""
    places = list(LIST.finditer(script))
    ends = [place.start() for place in places[1:]] + [len(script)]
    for place, end in zip(places, ends, strict=False):
        entries = dict(ONE.findall(place[1]))
        if b"default" not in entries:
            continue
        values = {}
        for name, text in TEXT.findall(script, place.end(), end):
            values.setdefault(name, set()).add(text)
        names, any_style = {}, False
        for name, value in entries.items():
            texts = {value.strip(b"`")} if value.startswith(b"`") else values.get(value, ())
            if name == b"default" or len(texts) != 1:  # With two, nobody can say which one it is.
                continue
            (text,) = texts
            is_style = bool(text.split()) and all(style in styles for style in text.split())
            if is_style or MEASURE.fullmatch(text):
                names[name.strip(b'"').decode("utf-8", "replace")] = text.decode()
                any_style |= is_style
        if any_style:
            yield names


if __name__ == "__main__":
    os.nice(10)  # Steam comes first.
    print(json.dumps(read(sys.argv[1])))
