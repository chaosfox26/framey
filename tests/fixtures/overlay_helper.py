"""A made-up SteamVR behind the real helper loop. Never loads a SteamVR file.

Usage: overlay_helper.py NOTES [MOOD]. Each start and end is written to NOTES.
"""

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


class Library(Runtime):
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


note("started")
library = Library()
if mood != "barless":
    library.handles[fy_overlay.BAR_KEY], library.keys[301] = 301, fy_overlay.BAR_KEY
fy_overlay.LIBRARY = "/made-up/steamvr"
fy_overlay.c.CDLL = lambda *args, **options: library
fy_overlay_helper.serve()
