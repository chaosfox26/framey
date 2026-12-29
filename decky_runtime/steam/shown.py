"""Which code is this? A yes counts for the code that was shown to be asked about, not for the name it stands under.

Counted: a plugin's scripts and its Python files, and the two files that Framey wrote beside them and starts, wherever a
change of them came from. Not counted: what else lies in its folder, because a running plugin writes there itself, and what
lies behind a linked folder."""

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

SCRIPTS = (".js", ".mjs", ".cjs")
# Framey's own, see wrapper.py: its window runs the first, and the second starts the program.
STARTED = ("main.js", "backend.py")
_marks = {}  # A plugin's folder -> (how it looked from outside, its mark)


@dataclass(frozen=True)
class Code:
    scripts: str
    whole: bool  # False: some of it could not be read, is missing, or lies outside the plugin's folder.
    program: bool  # Has it a program of its own?
    mark: str


def _files(package, dist):
    """(name, path, whether it lies in the plugin's own folder); a path of None is something that cannot be looked into."""
    lost = []
    for top in (package, *([dist] if dist.is_symlink() else [])):
        for at, folders, names in os.walk(top, onerror=lambda problem: lost.append(problem)):
            folders[:] = sorted(name for name in folders if name != "__pycache__")
            here = Path(at)
            for name in folders:
                if (here / name).is_symlink():
                    yield (here / name).relative_to(package).as_posix(), None, False
            for name in sorted(names):
                path = here / name
                if path.suffix == ".py" or path.suffix in SCRIPTS and here.is_relative_to(dist):
                    yield path.relative_to(package).as_posix(), path, not path.is_symlink()
    if lost:
        yield "", None, False


def _all_files(package, dist):
    for name in STARTED:
        path = package.parent.parent / name
        if os.path.lexists(path):
            yield "../../" + name, path, not path.is_symlink()
    yield from _files(package, dist)


def read(folder):
    """All of it. Reads files, so call it from a thread where that matters."""
    package = Path(folder).resolve() / "vendor" / "decky"
    dist = package / "dist"
    whole = package.resolve() == package and (dist / "index.js").is_file()
    said, scripts = hashlib.sha256(), []
    for name, path, own in _all_files(package, dist):
        data = None
        try:
            data = path.read_bytes() if path and path.is_file() else None
        except OSError:
            pass
        whole = whole and own and data is not None
        name = os.fsencode(name)
        said.update(b"%d %s %d " % (len(name), name, -1 if data is None else len(data)))
        said.update(data or b"")
        # What a plugin asks for is read from its own scripts. main.js holds a copy of them among Framey's words.
        if data and path.suffix in SCRIPTS and not name.startswith(b"../"):
            scripts.append(data.decode("utf-8", "replace"))
    return Code("\n".join(scripts), whole, (package / "main.py").is_file(), said.hexdigest())


def _outside(folder):
    package = Path(folder) / "vendor" / "decky"
    seen = []
    main = (
        package / "dist" / "index.js",
        package / "main.py",
        *(Path(folder) / it for it in STARTED),
    )
    for path in (package, package / "dist", *main):
        try:
            it = path.stat()
        except OSError:
            seen.append(None)
            continue
        seen.append((it.st_dev, it.st_ino, *((it.st_ctime_ns, it.st_size) if path.suffix else ())))
    return seen


def mark(folder):
    """The mark of the code that lies there now. Reads it once, and then again after again(), or when the folder or one
    of its main files looks different from outside. A change by hand in any other file counts from the next loading on."""
    looks, known = _outside(folder), _marks.get(folder)
    if not known or known[0] != looks:
        known = _marks[folder] = (looks, read(folder).mark)
    return known[1]


def again():
    """Something is about to be loaded: read everything anew."""
    _marks.clear()
