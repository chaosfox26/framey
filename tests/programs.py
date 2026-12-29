"""Lets a test see which programs are running, to prove that none is left behind."""

import contextlib
import pathlib
import time


def running(command, starting=False):
    """Whether this very command is running, or a program that is about to run it."""
    found = []
    for entry in pathlib.Path("/proc").glob("[0-9]*/cmdline"):
        with contextlib.suppress(OSError):
            found.append(entry.read_bytes().replace(b"\0", b" ").decode(errors="replace").strip())
    return any(command in one if starting else command == one for one in found)


def soon(happened):
    until = time.monotonic() + 10
    while not happened() and time.monotonic() < until:
        time.sleep(0.05)
    return happened()
