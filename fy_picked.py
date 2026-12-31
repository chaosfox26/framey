"""Remembers which files and folders a person picked for a plugin, and lets it reach those and nothing else.
Owns ~/.config/framey/picked.json.

    of(host)                      the one Picked of this Framey: add, listed, forget, last
    listing(host, pid, arg)       what fy_files.py answers for a root that begins with "picked-"
    place(host, pid, arg)         (folder, path) of one picked file, for fy_media.py
    METHODS                       files_own, files_read and files_write are for the plugin itself,
                                  files_kept and files_drop for Framey's window: see SCOPED in fy_access

Every step is checked anew, so taking something back counts at once. This is a gate for what goes through Framey, not a
wall: a plugin's own Python does not pass here.
"""

import asyncio
import base64
import binascii
import codecs
import contextlib
import dataclasses
import functools
import json
import os
import re
import stat
import threading
import urllib.parse
from pathlib import Path

import fy_reach
from fy_files import FileError
from fy_store import keep_bad, write_json_atomic

VERSION = 1
EACH = 40  # Entries of one plugin. The oldest gives way.
NAMES = 200  # Files in one entry, the same way.
FILE_MAX = 4 << 20
READ_MAX = 512 << 10
PATH_MAX = 4096
PID = re.compile(r"[a-z0-9_-]{1,32}")
ROOT = re.compile(r"picked-[0-9a-f]{12}")
SAID = {
    "not_picked": "Nobody picked that for this plugin, or it was taken back",
    "not_there": "That is not there now",
    "bad_path": "That path is not valid",
    "private": "Framey keeps that closed to plugins",
    "too_wide": "That is more than one folder. Choose one inside it",
    "home_to_change": "Not the whole home folder, because the plugin could change all of it. Choose one inside it",
    "only_read": "This plugin may only read that",
    "system": "That belongs to the system, so a plugin can only read it",
    "denied": "That cannot be opened",
    "not_to_change": "That can only be read, and this plugin wants to change it",
    "not_file": "That is not a file",
    "not_dir": "That is not a folder",
    "no_room": "There is no free space for it",
    "bad_data": "Give the file's new content as text or as base64",
    "not_written": "The file could not be written. It is as it was",
    "not_saved": "That could not be saved, so nothing changed",
}


def refuse(code):
    return FileError(code, SAID[code])


# Names on a disk need not be valid text, and a file of JSON has to be.
def _written(path):
    return urllib.parse.quote(path, safe="/ ", errors="surrogateescape")


def _read(text):
    path = urllib.parse.unquote(text, errors="surrogateescape")
    if "\0" in path:
        raise ValueError
    return path


@dataclasses.dataclass(frozen=True)
class Pick:
    root: str
    folder: str
    names: tuple | None  # None: the whole folder.
    change: bool  # May the plugin write there?
    card: str = ""  # The number of the card or drive it is on.

    @classmethod
    def saved(cls, x):
        names = None if x["names"] is None else tuple(_read(name) for name in x["names"])
        pick = cls(x["root"], _read(x["folder"]), names, x["change"], x.get("card", ""))
        if not (ROOT.fullmatch(pick.root) and os.path.isabs(pick.folder)):
            raise ValueError
        if type(pick.change) is not bool or type(pick.card) is not str:
            raise ValueError
        if names == () or any("/" in name for name in names or ()):
            raise ValueError
        return pick

    def to_save(self):
        names = None if self.names is None else [_written(name) for name in self.names]
        return {**dataclasses.asdict(self), "folder": _written(self.folder), "names": names}

    @property
    def here(self):
        """Not on a drive that is out, nor on another one of that name, and not changed into a link to somewhere else."""
        if os.path.realpath(self.folder) != self.folder or not os.path.isdir(self.folder):
            return False
        return not self.card or fy_reach.card(self.folder) == self.card


ONE = threading.Lock()


def file_of(host):
    return Path(host.CONF).parent / "picked.json"


def of(host):
    with ONE:
        if getattr(host, "picked_files", None) is None:
            host.picked_files = Picked(file_of(host), log=host.log)
            if host.PLUGINS.is_dir():
                host.picked_files.only_for(lambda pid: os.path.lexists(host.PLUGINS / pid))
        return host.picked_files


def has_any(host, pid):
    """For the list of plugins. Whoever never picked anything pays one look for a file."""
    known = getattr(host, "picked_files", None)
    return bool((known or os.path.lexists(file_of(host))) and of(host).listed(pid))


class Picked:
    def __init__(self, file, log=print):
        self.file, self.log = Path(file), log
        self._lock = threading.RLock()
        self._plugins, self._last, self._damaged = {}, "", None
        self._shut = False  # A file that this Framey cannot read, and so must not replace.
        self._behind = False  # The file still holds something that was taken back.
        self._load()

    def _load(self):
        try:
            with os.fdopen(os.open(self.file, os.O_RDONLY | os.O_NONBLOCK), "rb") as f:
                if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                    raise OSError("not a file")
                raw = f.read(FILE_MAX + 1)
        except FileNotFoundError:
            return
        except OSError as e:
            self.log("picked files: the file cannot be read:", type(e).__name__)
            self._shut = True
            return
        try:
            saved = json.loads(raw.decode("utf-8")) if len(raw) <= FILE_MAX else None
            if type(saved["version"]) is int and saved["version"] > VERSION:
                self._shut = True
                return
            self._last = _read(saved.get("last", ""))
            for pid, picks in saved["plugins"].items():
                if PID.fullmatch(pid):
                    self._plugins[pid] = [Pick.saved(x) for x in picks][-EACH:]
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
            self._damaged = raw
            self.log(
                "picked files: the file is damaged; what cannot be read has to be picked again"
            )

    def _save(self):
        if self._shut:
            raise refuse("not_saved")
        if self._damaged is not None:
            try:
                keep_bad(self.file, self._damaged)
            except OSError:  # A copy from an earlier time stays the one that is kept.
                pass
        plugins = {
            pid: [x.to_save() for x in picks] for pid, picks in self._plugins.items() if picks
        }
        whole = {"version": VERSION, "last": _written(self._last), "plugins": plugins}
        try:
            write_json_atomic(self.file, whole, FILE_MAX)
        except (OSError, ValueError) as e:
            self.log("picked files: could not be saved:", type(e).__name__)
            raise refuse("not_saved") from None
        self._damaged, self._behind = None, False

    def add(self, pid, folder, names, change, card=""):
        """The person picked this. Gives the entry, which is the old one for the same folder."""
        with self._lock:
            before = self._plugins.get(pid, [])
            # Files that may be changed and files that may not are two entries. A folder is one, and keeps the wider yes.
            old = next(
                (
                    x
                    for x in before
                    if x.folder == folder
                    and x.card in (card, "")  # A number that could not be read at first.
                    and (x.names is None) == (names is None)
                    and (names is None or x.change == change)
                ),
                None,
            )
            if names is not None:
                had = [name for name in (old.names if old else ()) if name not in names]
                names = tuple([*had, *names][-NAMES:])
            root = old.root if old else "picked-" + os.urandom(6).hex()
            pick = Pick(root, folder, names, change or bool(old and old.change), card)
            self._plugins[pid] = [*(x for x in before if x is not old), pick][-EACH:]
            self._last, last = folder, self._last
            try:
                self._save()
            except FileError:  # A yes that could not be saved is no yes.
                self._plugins[pid], self._last = before, last
                raise
            return pick

    def forget(self, pid, root=None):
        """Without a root: all of this plugin. It holds at once, also if it cannot be saved: then this says so every
        time, until it could be. Otherwise it would come back with the next start."""
        with self._lock:
            mine = self._plugins.pop(pid, [])
            left = [x for x in mine if root is not None and x.root != root]
            if left:
                self._plugins[pid] = left
            self._behind = self._behind or self._shut or len(left) != len(mine)
            if self._behind:
                self._save()

    def only_for(self, installed):
        """A plugin that is gone, also one deleted by hand, leaves nothing to the next of that name."""
        for pid in [pid for pid in self._plugins if not installed(pid)]:
            try:
                self.forget(pid)
            except FileError:
                pass  # It holds for now, and the next save takes it out of the file.

    def listed(self, pid):
        """The newest first."""
        with self._lock:
            return self._plugins.get(pid, [])[::-1]

    def pick(self, pid, root):
        found = next((x for x in self.listed(pid) if x.root == root), None)
        if found is None:
            raise refuse("not_picked")
        return found

    @property
    def last(self):
        return self._last

    def was_in(self, folder):
        """For a Decky plugin, of which nothing else is kept."""
        with self._lock:
            if folder != self._last:
                self._last = folder
                try:
                    self._save()
                except FileError:
                    pass


# ---------- what a plugin reaches ----------


def is_root(root):
    return isinstance(root, str) and ROOT.fullmatch(root) is not None


def _parts(path):
    if not isinstance(path, str) or len(path) > PATH_MAX or "\0" in path:
        raise refuse("bad_path")
    parts = path.split("/") if path else []
    if any(part in ("", ".", "..") for part in parts):
        raise refuse("bad_path")
    return parts


def _find(host, pid, a, change=False):
    """(entry, real path, Reach) of what the plugin names, or a refusal."""
    pick = of(host).pick(pid, a.get("root"))
    path = a.get("path", "")
    parts, reach = _parts(path), fy_reach.of(host)
    if change and not pick.change:
        raise refuse("only_read")
    if not pick.here:
        raise refuse("not_there")
    if pick.names is not None and parts and path not in pick.names:
        raise refuse("not_picked")
    straight = os.path.join(pick.folder, *parts)
    real = os.path.realpath(straight)
    # A link in a picked folder may lead to another place in it. One picked file is that file and no other.
    inside = real == straight if pick.names is not None else fy_reach.under(real, pick.folder)
    if not inside:
        raise refuse("not_picked")
    if reach.closed(real):
        raise refuse("private")
    if change and reach.system(real):
        raise refuse("system")
    return pick, real, reach


def listing(host, pid, a):
    pick, real, reach = _find(host, pid, a)
    ends, path = a.get("exts"), a.get("path", "")
    if ends is not None and (
        not isinstance(ends, (list, tuple)) or not all(isinstance(end, str) for end in ends)
    ):
        raise refuse("bad_path")
    try:
        found = reach.look(
            real,
            hidden=a.get("hidden") is True or pick.names is not None,
            dirs_only=a.get("dirs_only") is True,
            ends=tuple("." + end.lstrip(".").casefold() for end in ends or ()),
            names=pick.names,
        )
    except fy_reach.Unreachable as e:
        code = {"gone": "not_there", "unreadable": "denied"}.get(e.code, e.code)
        raise refuse(code) from None
    limit = a.get("limit")
    limit = limit if type(limit) is int and 0 < limit <= fy_reach.MOST else 500
    return {
        "root": pick.root,
        "path": path,
        "parent": path.rpartition("/")[0] if path else None,
        "entries": found["entries"][:limit],
        "truncated": found["more"] or len(found["entries"]) > limit,
    }


def place(host, pid, a):
    pick, real, _ = _find(host, pid, a)
    return Path(pick.folder), Path(real)


def _fault(error):
    if isinstance(error, PermissionError):
        return refuse("denied")
    return refuse("no_room" if error.errno in (28, 122) else "not_there")  # ENOSPC, EDQUOT


def _read_file(host, pid, a):
    _, real, _ = _find(host, pid, a)
    start, most = a.get("from", 0), a.get("max_bytes", READ_MAX)
    if type(start) is not int or start < 0 or type(most) is not int or most < 1:
        raise refuse("bad_path")
    try:
        with os.fdopen(fy_reach.hold(real), "rb") as f:
            facts = os.fstat(f.fileno())
            if not stat.S_ISREG(facts.st_mode):
                raise refuse("not_file")
            f.seek(start)
            data = f.read(min(most, READ_MAX))
    except OSError as e:
        raise refuse("not_file") if isinstance(e, IsADirectoryError) else _fault(e) from None
    more = start + len(data) < facts.st_size
    out = {"size": facts.st_size}
    try:
        # A letter that is cut in two at the end belongs to the next part.
        text = codecs.getincrementaldecoder("utf-8")().decode(data, not more)
        out["text"], used = text, len(text.encode("utf-8"))
        if "\0" in text or (data and not used):
            raise ValueError
    except ValueError:
        out.pop("text", None)
        out["b64"], used = base64.b64encode(data).decode("ascii"), len(data)
    return {**out, "bytes": used, "truncated": start + used < facts.st_size}


def _content(a):
    text, b64 = a.get("text"), a.get("b64")
    try:
        if isinstance(text, str) and b64 is None:
            return text.encode("utf-8")
        if isinstance(b64, str) and text is None:
            return base64.b64decode(b64, validate=True)
    except (ValueError, binascii.Error):
        pass
    raise refuse("bad_data")


def _write_file(host, pid, a):
    """The old file or the whole new one, never half of it. A folder has to be there already."""
    data, parts = _content(a), _parts(a.get("path", ""))
    if not parts:
        raise refuse("not_file")
    name = parts[-1]
    if len(os.fsencode(name)) > 255:
        raise refuse("bad_path")
    if of(host).pick(pid, a.get("root")).names is None:
        # Of a new file the folder is checked, and then its own name in it.
        _, folder, reach = _find(host, pid, {**a, "path": "/".join(parts[:-1])}, change=True)
        if reach.closed(os.path.join(folder, name)):
            raise refuse("private")
    else:
        folder = os.path.dirname(_find(host, pid, a, change=True)[1])
    try:
        at = fy_reach.hold(folder, os.O_RDONLY | os.O_DIRECTORY)
    except OSError as e:
        raise _fault(e) from None
    part = ".framey-%s.part" % os.urandom(6).hex()
    try:
        mode = _mode_of(at, name)
        fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o644, dir_fd=at)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
                f.flush()
                if mode is not None:
                    with contextlib.suppress(OSError):  # A drive without such rights.
                        os.fchmod(f.fileno(), mode)
                os.fsync(f.fileno())
            of(host).pick(pid, a.get("root"))  # It may have been taken back meanwhile.
            os.replace(part, name, src_dir_fd=at, dst_dir_fd=at)
        except BaseException:
            os.unlink(part, dir_fd=at)
            raise
    except OSError as e:
        raise (
            _fault(e)
            if isinstance(e, PermissionError) or e.errno in (28, 122)
            else refuse("not_written")
        ) from None
    finally:
        os.close(at)
    return {"ok": True, "bytes": len(data)}


def _mode_of(at, name):
    """The rights of the file that is replaced, or None for a new one."""
    try:
        facts = os.stat(name, dir_fd=at, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(facts.st_mode):  # Also a link: what it leads to would not change.
        raise refuse("not_file")
    # To put another file in its place needs no right to this one. So people who protect a file would lose it.
    if not os.access(name, os.W_OK, dir_fd=at):
        raise refuse("denied")
    return stat.S_IMODE(facts.st_mode) & 0o777


# ---------- questions ----------


def about(pick):
    """How the plugin and the window name an entry."""
    name = os.path.basename(pick.folder) or "/"
    files = {} if pick.names is None else {"files": list(pick.names)}
    return {"root": pick.root, "name": name, "write": pick.change, **files}


def own(host, pid, paths=False):
    """What this plugin has. `paths` is for its Python, which opens files by itself."""
    return [
        {**about(x), "here": x.here, **({"path": x.folder} if paths else {})}
        for x in of(host).listed(pid)
    ]


def told(function):
    """In a thread, because a drive can take its time. Every refusal comes back as words and a code."""

    @functools.wraps(function)
    async def run(host, arg):
        a = arg if isinstance(arg, dict) else {}
        try:
            return await asyncio.to_thread(function, host, a)
        except FileError as e:
            return {"error": e.message, "code": e.code}

    return run


@told
def files_own(host, a):
    return {"picked": own(host, a["pid"])}


@told
def files_read(host, a):
    return _read_file(host, a["pid"], a)


@told
def files_write(host, a):
    return _write_file(host, a["pid"], a)


@told
def files_kept(host, a):
    pid = a.get("id")
    if not isinstance(pid, str) or not host.ok_id(pid):
        return {"picked": []}
    home = os.path.realpath(host.HOME)

    def where(folder):
        return "~" + folder[len(home) :] if fy_reach.under(folder, home) else folder

    return {
        "picked": [
            {**about(x), "here": x.here, "where": where(x.folder)} for x in of(host).listed(pid)
        ]
    }


async def files_drop(host, arg):
    a = arg if isinstance(arg, dict) else {}
    pid, root = str(a.get("id")), str(a.get("root"))
    said = await _drop(host, {"id": pid, "root": root})
    media = host.MODS.get("fy_media")
    if media:  # What is being shown from there ends too.
        media.get().revoke_plugin(pid)
    return said


@told
def _drop(host, a):
    of(host).forget(a["id"], a["root"])
    return {"ok": True}


METHODS = {
    "files_own": files_own,
    "files_read": files_read,
    "files_write": files_write,
    "files_kept": files_kept,
    "files_drop": files_drop,
}
