"""The lock that the Framey App holds while it changes files here, so the two never do it at once.

Front door: held. framey.py also works without this part, as if the lock could not be checked.
"""

import contextlib
import fcntl
import os
import time


@contextlib.contextmanager
def held(host, wait=0):
    """Hold the App's lock. Yields True; False if the App still has it after WAIT seconds; None if it
    cannot be checked."""
    fd = mine = None
    try:
        folder = os.environ.get("XDG_RUNTIME_DIR") or "/run/user/%d" % os.getuid()
        flags, end = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, host.mono() + wait
        fd = os.open(os.path.join(folder, "framey-app.lock"), flags, 0o600)
        while mine is None:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                mine = True
            except BlockingIOError:
                if host.mono() >= end:
                    mine = False
                else:
                    time.sleep(0.1)
    except OSError as e:
        host.log("could not check whether the Framey App is installing:", e)
    try:
        yield mine
    finally:
        if fd is not None:
            os.close(fd)
