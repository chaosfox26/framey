"""Carries a plugin's settings and files between Framey and a helper with administrator rights.

Such a helper keeps them in a folder of its own, out of Framey's reach. They come along when a new version gains
the right, or loses it. Both ends run as the account that owns their files, so nobody reads or writes for another.
Only the free space limits how much comes along: all of it arrives, or nothing changes and an error says so.

After the greeting, a delivery is one line with its size in bytes, then for each file, link and empty folder a short
note and its content, and then a note that this was all.

Front door: Line for a connection, greet() for the helper's end. For Framey's: answer() at a start, hand_over() when the
switch goes on, fits() before that, and fetch() when it goes off.
"""

import errno
import json
import os
import shutil
from pathlib import Path

PLACES = ("config", "data")
SPARE = 64 << 20  # Bytes that stay free on the disk.
LINE_MOST = 1 << 20
BLOCK = 1 << 16
ASIDE = "stayed-behind"  # Beside the helper's settings: those that newer ones took the place of.


class Line:
    """A connection without a buffer of its own, read and written whole."""

    def __init__(self, raw):
        self.raw, self.readline, self.read = raw, raw.readline, raw.read

    def write(self, data):
        while data:
            data = data[self.raw.write(data) :]


def _unreadable(error):
    raise error


def _found(folders):
    """(what it is, its path) of each file, link and empty folder. What is neither, such as a socket, stays behind."""
    for place in PLACES:
        top = Path(folders[place])
        if not top.is_dir():
            continue
        for folder, inside, names in os.walk(top, onerror=_unreadable):
            here = Path(folder)
            if here != top and not inside and not names:
                yield {"name": _name(place, top, here), "folder": True}, here
            for path in (here / name for name in (*inside, *names)):
                about = path.lstat()
                if path.is_symlink():
                    yield {"name": _name(place, top, path), "link": os.readlink(path)}, path
                elif path.is_file():
                    run = bool(about.st_mode & 0o100)
                    yield {"name": _name(place, top, path), "size": about.st_size, "run": run}, path


def _name(place, top, path):
    return place + "/" + path.relative_to(top).as_posix()


def _size(folders):
    return sum(about.get("size", 0) for about, _ in _found(folders))


def _written(folders):
    """When the newest of them was written, or 0 without any."""
    return max((path.lstat().st_mtime for _, path in _found(folders)), default=0)


def _need(size, place):
    if size + SPARE > shutil.disk_usage(place).free:
        raise OSError(errno.ENOSPC, "not enough free space for the settings")


def fits(folders, place):
    """Whether all of them have room on the disk of `place`."""
    try:
        _need(_size(folders), place)
    except OSError as error:
        if error.errno != errno.ENOSPC:
            raise
        return False
    return True


def _say(line, value):
    line.write(json.dumps(value).encode() + b"\n")


def _hear(line):
    said = json.loads(line.readline(LINE_MOST))
    if not isinstance(said, dict):
        raise ValueError("not a greeting")
    return said


def _whole(line, size):
    """Exactly so many bytes, in blocks. What follows them is not touched."""
    while size > 0:
        block = line.read(min(size, BLOCK))
        if not block:
            raise OSError("the settings did not come whole")
        size -= len(block)
        yield block


def _send(line, folders, links=False, **more):
    """All of them. Returns how many links stayed behind."""
    left = 0
    _say(line, {"bytes": _size(folders), **more})
    for about, path in _found(folders):
        if "link" in about and not links:
            left += 1
            continue
        _note(line, about)
        size = about.get("size", 0)
        if size:
            with path.open("rb") as file:
                while size:
                    block = file.read(min(size, BLOCK))
                    if not block:
                        raise OSError("a file became shorter while it was sent")
                    line.write(block)
                    size -= len(block)
    _note(line, {"all": True})
    return left


def _note(line, value):
    data = json.dumps(value).encode()
    line.write(b"%08x" % len(data) + data)


def _next_note(line):
    size = int(b"".join(_whole(line, 8)), 16)
    if size > LINE_MOST:
        raise ValueError("not a note")
    said = json.loads(b"".join(_whole(line, size)))
    if not isinstance(said, dict):
        raise ValueError("not a note")
    return said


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


def _take(line, size, folders, links=False, aside=None):
    """Put what comes in place of what is there, all of it or nothing. `aside`: where the old ones are kept."""
    config = Path(folders["config"])
    coming = config.with_name(".coming-" + config.name)
    shutil.rmtree(coming, ignore_errors=True)
    try:
        for place in PLACES:
            (coming / place).mkdir(parents=True, mode=0o700)
        _need(size, coming)
        _lay(line, coming, links)
        old = aside or coming / "old"
        shutil.rmtree(old, ignore_errors=True)
        old.mkdir(mode=0o700)
        # "config" goes first and comes last: while it is missing, the helper asks again.
        for place in PLACES:
            if os.path.lexists(folders[place]):
                shutil.move(folders[place], old / place)
        for place in reversed(PLACES):
            target = Path(folders[place])
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(coming / place, target)
    finally:
        shutil.rmtree(coming, ignore_errors=True)


def _lay(line, coming, links):
    leads = {}
    while not (about := _next_note(line)).get("all"):
        path = _inside(coming, about.get("name"))
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if about.get("folder"):
            path.mkdir(exist_ok=True, mode=0o700)
        elif "link" in about:
            if not links:
                raise ValueError("a link")
            leads[path] = about["link"]
        else:
            with path.open("xb") as file:
                for block in _whole(line, about["size"]):
                    file.write(block)
            path.chmod(0o700 if about.get("run") else 0o600)
    for path, target in leads.items():  # Last, so that no file is written through one.
        path.symlink_to(target)


def greet(line, folders, meanwhile=lambda: None):
    """The helper's end, before it starts. False when Framey came only for the settings. `meanwhile` runs before
    the answer is read."""
    config = Path(folders["config"])
    wanted = not config.exists()
    _say(line, {"settings": "wanted" if wanted else "here"})
    meanwhile()
    said = _hear(line)
    if "written" in said:
        wanted = _written(folders) < said["written"]
        _say(line, {"settings": "wanted" if wanted else "here"})
        said = _hear(line)
    if said.get("give") is True:
        _send(line, folders, links=True)
        return False
    if wanted and "bytes" in said:
        aside = config.with_name(ASIDE) if config.exists() else None
        _take(line, said["bytes"], folders, aside=aside)
    if said.get("confirm") is True:
        _say(line, {"settings": "here"})
        return False
    return True


def answer(line, folders):
    """Framey's end of an ordinary start. Returns how many links stayed behind."""
    if _hear(line).get("settings") == "wanted":
        return _send(line, folders)
    _say(line, {})
    return 0


def hand_over(line, folders):
    """Framey's end when the switch goes on. The part may have some that did not come back when it went off: then
    those written last count, and the others are set aside there. Returns what there is to say about it."""
    here = _hear(line).get("settings") != "wanted"
    if here:
        _say(line, {"written": _written(folders)})
        if _hear(line).get("settings") != "wanted":
            _say(line, {"confirm": True})
            return "the part has the newest ones already"
    left = _send(line, folders, confirm=True)
    if _hear(line).get("settings") != "here":
        raise ValueError("the settings did not arrive")
    said = ["older ones in the part were set aside"] if here else []
    return "; ".join(said + (["%d links stay behind" % left] if left else []))


def fetch(line, folders):
    """Framey's end when a new version needs no right any more. Without any settings there is nothing to bring."""
    if _hear(line).get("settings") == "wanted":
        return
    _say(line, {"give": True})
    _take(line, _hear(line).get("bytes", 0), folders, links=True)
