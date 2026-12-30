"""A made-up SteamVR behind the real helper loop. Never loads a SteamVR file.

Usage: overlay_helper.py NOTES [MOOD]. Each start and end is written to NOTES. While it runs,
a test changes this SteamVR through a file beside NOTES, `now`, with any of these words:
closed (Steam's menu), lost (Framey's window is gone), hangs (the next call never ends).
"""

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

import fy_overlay
import fy_overlay_helper
from test_fy_overlay import Runtime

notes, mood = Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else ""


def note(word):
    with notes.open("a") as file:
        file.write("%s %d\n" % (word, os.getpid()))


def now(word):
    try:
        return word in notes.with_name("now").read_text().split()
    except OSError:
        return False


class Library(Runtime):
    def dashboard(self):
        if now("hangs"):
            time.sleep(600)
        return not now("closed")

    def find(self, key, handle):
        result = super().find(key, handle)
        if key == fy_overlay.OWN_KEY and now("lost"):
            handle[0] = 0
        return result

    def shutdown(self):
        super().shutdown()
        if self.app == fy_overlay.OVERLAY:
            note("disconnected")

    def show(self, handle):
        if mood == "hangs":
            time.sleep(600)
        if mood == "ends":
            os._exit(9)
        print("SteamVR's library talks too much")
        os.write(1, b"and so does its C code\n")
        return super().show(handle)


def older():
    """The helper of an earlier version: it knows nothing but questions and answers."""
    native = fy_overlay.NativeOverlay(True)
    for line in sys.stdin:
        name, args = json.loads(line)
        if name not in ("probe", "find_own", "position_right", "position_above_bar", "show_own",
                        "hide_own", "interactive", "own_visible", "dashboard_visible"):
            break
        args = [arg.encode("ascii") if isinstance(arg, str) else arg for arg in args]
        result = getattr(native, name)(*args)
        os.write(2, json.dumps([result, native.last_error, native.problem]).encode() + b"\n")
    native.close()


note("started")
library = Library()
if mood != "barless":
    library.handles[fy_overlay.BAR_KEY], library.keys[301] = 301, fy_overlay.BAR_KEY
fy_overlay.LIBRARY = "/made-up/steamvr"
fy_overlay.c.CDLL = lambda *args, **options: library
if mood == "older":
    os.dup2(1, 2)  # The library's own words must not get between the answers.
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
    older()
else:
    fy_overlay_helper.serve()
