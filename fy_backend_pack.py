"""Lets quiet programs of plugins pack the memory that they do not use, so that another one fits beside them.

Most of what a program loads at its start is never used again. Linux can pack that into a fifth to two fifths of its size,
and unpacks it by itself as soon as it is used. A usual Decky helper with a loop then holds 4 MB instead of 9, and its
loop goes on. That costs 0.03 s of the processor once, and the first answer afterwards takes 0.01 s longer.

So it happens only when a plugin would have to rest otherwise, only to programs that nobody has called for a while, and
once for each such quiet time. Nothing here runs by itself. Where swap lies on a disk nothing is packed.

Front door: Packs. `make_room` packs one after another until a plugin fits, and says whether that changed anything.
"""

import time

QUIET = 10  # Seconds without a call, or since its start.
SPARE_MB = 1024  # Packed memory that the headset itself keeps free, as in fy_backend_memory.
WAIT = 5  # Seconds for one to do it.


class Packs:
    def __init__(self, supervisor, swaps="/proc/swaps"):
        self.sup, self.swaps = supervisor, swaps

    async def make_room(self, w):
        packed = False
        while self.sup.memory.refusal(self.sup._running(), w):
            now = time.monotonic()
            quiet = [one for one in self._could(w) if one[0] <= now]
            if not quiet or not self._possible():
                break
            packed = await self._pack(min(quiet)[-1]) or packed
        return packed

    def soon(self, w):
        """Seconds until one that is quiet may do it, or None: nobody has anything to pack."""
        if not self._possible():
            return None
        now = time.monotonic()
        return min((max(1, at - now) for at, _, _ in self._could(w)), default=None)

    def _could(self, w):
        """(from when on, name, program) of each that has not done it since it was last used."""
        found = []
        for x in self.sup._running():
            since = max(x.called or 0, self.sup.memory.began(x))
            may = x is not w and x.split and not x.lim.get("old") and x.state == "ready"
            if may and x.packed < since and not (x.inflight or x.work or x.shown):
                found.append((since + QUIET, x.pid, x))
        return found

    def _possible(self):
        """Is there packed memory, with enough of it free? A disk is slow, and writing wears it."""
        try:
            with open(self.swaps) as f:
                rows = [line.split() for line in f][1:]
            free = sum(int(r[2]) - int(r[3]) for r in rows if r[0].startswith("/dev/zram"))
        except (OSError, ValueError, IndexError):
            return False
        return free > SPARE_MB << 10

    async def _pack(self, x):
        x.packed = time.monotonic()
        try:
            answer = await self.sup.talk.request(x, {"op": "pack"}, WAIT)
        except Exception:
            return False
        return bool(answer.get("result"))
