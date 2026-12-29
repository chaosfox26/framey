"""Gives memory back to Linux that the C library keeps although nobody uses it any more.

Python reads and compiles every file of a program at its start, and a download needs room once. What that took stays with
the process for good, so whoever has just ended something large asks here, once. That stops the program for a moment:
mostly under a millisecond, up to 25 ms where 100 MB lay scattered. So never on a clock, nor for something small.

Front door: give_back.
"""

import sys


def give_back():
    """Never loads ctypes only for this, because that would take more than most processes get back."""
    ctypes = sys.modules.get("ctypes")
    try:
        ctypes.CDLL(None).malloc_trim(0)
    except Exception:
        pass  # Not loaded here, or another C library. Then all stays as it was.
