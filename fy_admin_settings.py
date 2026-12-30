"""Carries a plugin's settings and files between Framey and a helper with administrator rights.

Such a helper keeps them in a folder of its own, out of Framey's reach. They come along when a new version gains
the right, or loses it. Both ends run as the account that owns their files, so nobody reads or writes for another.

Front door: Line for a connection, greet() and answer() for the helper's end, bring() and fetch() for Framey's, too_large() before either.
"""

import json
import os
import shutil
from pathlib import Path

PLACES = ("config", "data")
MOST = 64 << 20
FILES_MOST = 5000
LINE_MOST = 1 << 20
BLOCK = 1 << 16


class Line:
    """A connection without a buffer of its own, read and written whole."""

    def __init__(self, raw):
        self.raw, self.readline, self.read = raw, raw.readline, raw.read

    def write(self, data):
        while data:
            data = data[self.raw.write(data) :]


def _found(folders):
    """[(name, path, size, runnable)] of the ordinary files. Links and anything else stay behind."""
    out = []
    for place in PLACES:
        top = Path(folders[place])
        for folder, _, names in os.walk(top):
            for name in names:
                path = Path(folder) / name
                if path.is_file() and not path.is_symlink():
                    about = path.stat()
                    inside = path.relative_to(top).as_posix()
                    out.append(
                        (place + "/" + inside, path, about.st_size, bool(about.st_mode & 0o100))
                    )
    return out


def too_large(folders):
    files = _found(folders)
    return len(files) > FILES_MOST or sum(x[2] for x in files) > MOST


def _say(line, value):
    line.write(json.dumps(value).encode() + b"\n")


def _hear(line):
    said = json.loads(line.readline(LINE_MOST))
    if not isinstance(said, dict):
        raise ValueError("not a greeting")
    return said


def _send(line, folders):
    files = _found(folders)
    _say(line, {"files": [[name, size, run] for name, _, size, run in files]})
    for _, path, size, _ in files:
        with path.open("rb") as file:
            while size:
                block = file.read(min(size, BLOCK))
                if not block:
                    raise OSError("a file became shorter while it was sent")
                line.write(block)
                size -= len(block)


def _inside(top, name):
    """Where a named file goes. A name that leads anywhere else is refused."""
    parts = name.split("/") if isinstance(name, str) else []
    if (
        len(parts) < 2
        or parts[0] not in PLACES
        or any(x in ("", ".", "..") or "\0" in x for x in parts)
    ):
        raise ValueError("not a name of a setting")
    return top.joinpath(*parts)


def _take(line, said, folders):
    """Put what comes in place of what is there, all of it or nothing."""
    files = said.get("files")
    if not isinstance(files, list) or len(files) > FILES_MOST or sum(x[1] for x in files) > MOST:
        raise ValueError("too much, or not a list")
    coming = Path(folders["config"]).with_name(".coming-" + Path(folders["config"]).name)
    shutil.rmtree(coming, ignore_errors=True)
    try:
        for place in PLACES:
            (coming / place).mkdir(parents=True, mode=0o700)
        for name, size, run in files:
            path = _inside(coming, name)
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with path.open("xb") as file:
                while size > 0:
                    block = line.read(min(size, BLOCK))
                    if not block:
                        raise OSError("the settings did not come whole")
                    file.write(block)
                    size -= len(block)
            path.chmod(0o700 if run else 0o600)
        for place in reversed(PLACES):  # "config" last: while it is missing, the helper asks again.
            target = Path(folders[place])
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.rmtree(target, ignore_errors=True)
            shutil.move(coming / place, target)
    finally:
        shutil.rmtree(coming, ignore_errors=True)


def greet(line, folders):
    """The helper's end, before it starts. False when Framey came only for the settings."""
    wanted = not Path(folders["config"]).exists()
    _say(line, {"settings": "wanted" if wanted else "here"})
    said = _hear(line)
    if said.get("give") is True:
        _send(line, folders)
        return False
    if wanted:
        _take(line, said, folders)
    return True


def answer(line, folders):
    """Framey's end of an ordinary start."""
    if _hear(line).get("settings") == "wanted":
        _send(line, folders)
    else:
        _say(line, {"files": []})


def fetch(line, folders):
    """Framey's end when a new version needs no right any more. Without any settings there is nothing to bring."""
    if _hear(line).get("settings") == "wanted":
        return
    _say(line, {"give": True})
    _take(line, _hear(line), folders)
