"""Which code is this? A yes counts for the code that was shown to be asked about, not for the name it stands under.

Counted: a plugin's scripts and its Python files, wherever a change of them came from; the two kinds of plugins say which
files those are. Not counted: what else lies in its folder, because a running plugin writes there itself, and what lies
behind a linked folder."""

import hashlib
import os
from dataclasses import dataclass

SCRIPTS = (".js", ".mjs", ".cjs")
_marks = {}  # A plugin's folder -> (how it looked from outside, its mark)


@dataclass(frozen=True)
class Code:
    scripts: str
    whole: bool  # False: some of it could not be read, is missing, or lies outside the plugin's folder.
    program: bool  # Has it a program of its own?
    mark: str


def digest(files, whole, program, asks):
    """The Code in these files: (name, path or None, whether it lies in the plugin's own folder). `asks(name)`: is this
    script one of those from which is read what the plugin asks for?"""
    said, scripts = hashlib.sha256(), []
    for name, path, own in files:
        data = None
        try:
            data = path.read_bytes() if path and path.is_file() else None
        except OSError:
            pass
        whole = whole and own and data is not None
        raw = os.fsencode(name)
        said.update(b"%d %s %d " % (len(raw), raw, -1 if data is None else len(data)))
        said.update(data or b"")
        if data and path.suffix in SCRIPTS and asks(name):
            scripts.append(data.decode("utf-8", "replace"))
    return Code("\n".join(scripts), whole, program, said.hexdigest())


def _outside(folder, kind):
    seen = []
    for path in kind.main_files(folder):
        try:
            it = path.stat()
        except OSError:
            seen.append(None)
            continue
        seen.append((it.st_dev, it.st_ino, *((it.st_ctime_ns, it.st_size) if path.suffix else ())))
    return seen


def mark(folder, kind):
    """The mark of the code that lies there now. Reads it once, and then again after again(), or when the folder or one
    of its main files looks different from outside. A change by hand in any other file counts from the next loading on."""
    looks, known = _outside(folder, kind), _marks.get(folder)
    if not known or known[0] != looks:
        known = _marks[folder] = (looks, kind.read(folder).mark)
    return known[1]


def again():
    """Something is about to be loaded: read everything anew."""
    _marks.clear()
