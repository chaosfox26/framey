"""Finds Decky helpers that reach into Steam's page by themselves, and keeps them closed for now.

Steam has a door for testing, a port on this headset, through which a program can change and read
its pages as a room does (decky_runtime/steam). So it needs the same question and the same yes.
Until that question also covers helpers, such a package is not imported, and one that an older
Framey imported does not start. Found by what the package's Python files use, never by its name.
This prevents surprises. It does not stop a helper that hides what it does.
"""

import re
import stat

NOTE = (
    "Not yet: It looks as if its helper changes Steam's own pages by itself. Framey will ask you "
    "before it allows that, and it cannot ask yet"
)
PIECE = 65536
START = 256  # As much of a script as the system looks at to choose its interpreter.
_OPENS = re.compile(
    rb"webSocketDebuggerUrl"
    rb"|://(?:localhost|127\.0\.0\.1|\[::1\]):8080\b"
    rb"|^[ \t]*(?:from|import)[ \t]+injector\b",  # Decky Loader's own part for it.
    re.MULTILINE,
)


def reads(name, start):
    """Whether this is Python. start: the file's first START bytes, for scripts without an ending."""
    return name.endswith(".py") or (
        start.startswith(b"#!") and b"python" in start.split(b"\n", 1)[0]
    )


def _reads(path, status):
    if path.name.endswith(".py"):
        return True
    if not status.st_mode & stat.S_IXUSR:
        return False
    with path.open("rb") as file:
        return reads(path.name, file.read(START))


def opens(file):
    """Looks through an open file in pieces, each with the end of the one before."""
    end = b""
    while piece := file.read(PIECE):
        if _OPENS.search(end + piece):
            return True
        end = piece[-100:]
    return False


def installed(root):
    """Whether a file of this imported package opens the door."""
    for path in root.rglob("*"):
        status = path.lstat()
        if stat.S_ISREG(status.st_mode) and _reads(path, status):
            with path.open("rb") as file:
                if opens(file):
                    return True
    return False
