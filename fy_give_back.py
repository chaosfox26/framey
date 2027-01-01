"""Keeps Framey small: it takes little memory at once, and what nobody uses any more goes back to Linux.

Python reads and compiles every file of a program at its start, and a download needs room once. What that took stays with
the process for good, so whoever has just ended something large asks here, once. That stops the program for a moment:
mostly under a millisecond, up to 25 ms where 100 MB lay scattered. So never on a clock, nor for something small.

Front door: keep_small, give_back, and pack for what is still needed, but not now.
"""

import sys

PR_SET_THP_DISABLE = 41  # From linux/prctl.h.
M_MMAP_THRESHOLD, M_ARENA_MAX = -3, -8  # From malloc.h.
# The C library's own first value. Left alone, it grows with the largest piece ever freed.
LARGE = 128 << 10
MADV_PAGEOUT = 21  # From linux/mman.h.


def keep_small():
    """Once, before anything else, since it changes nothing that was taken earlier.

    On this processor the C library (2.43) asks Linux for pages of 2 MB, and each thread keeps a store of its own. So a
    few KB in a thread that fetched something held 2 MB for good. Now a page is 4 KB, all threads share one store, and
    a large piece goes back as soon as it is freed. Programs that Framey starts inherit the small pages, not the rest.
    """
    try:
        import ctypes

        libc = ctypes.CDLL(None)
        libc.prctl(PR_SET_THP_DISABLE, *map(ctypes.c_ulong, (1, 0, 0, 0)))
        libc.mallopt(M_ARENA_MAX, 1)
        libc.mallopt(M_MMAP_THRESHOLD, LARGE)
    except Exception:
        pass  # Another system or C library. Framey then only takes more.


def give_back():
    """Never loads ctypes only for this, because that would take more than most processes get back."""
    ctypes = sys.modules.get("ctypes")
    try:
        ctypes.CDLL(None).malloc_trim(0)
    except Exception:
        pass  # Not loaded here, or another C library. Then all stays as it was.


def pack():
    """Linux packs all that this program has written to memory, and unpacks each piece when it is used. See
    fy_backend_pack, which asks for it. Pieces shared with another program stay as they are. True if it was done."""
    try:
        import ctypes

        advise = ctypes.CDLL(None).madvise
        with open("/proc/self/maps") as f:
            rows = [line.split(None, 2) for line in f]
        done = False
        for place, rights, _ in rows:
            if rights == "rw-p":
                begin, end = (int(x, 16) for x in place.split("-"))
                at, size = ctypes.c_void_p(begin), ctypes.c_size_t(end - begin)
                done = advise(at, size, MADV_PAGEOUT) == 0 or done
        return done
    except Exception:
        return False
