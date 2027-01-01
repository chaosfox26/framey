"""Who may download next, so that no plugin keeps the others waiting.

At most `places` at a time, and `each` for one plugin. The last free place goes only to a plugin that has none yet, and
whoever has none comes before those who have one. Used only in Framey's own loop.
"""

import asyncio


class Turns:
    def __init__(self, places, each):
        self.places, self.each = places, each
        self._has, self._waiting = {}, []

    async def take(self, pid):
        """Waits until this plugin may begin. Each take needs one give_back."""
        turn = asyncio.get_running_loop().create_future()
        self._waiting.append((pid, turn))
        self._next()
        try:
            await turn
        except asyncio.CancelledError:
            if turn.cancelled():
                self._waiting = [it for it in self._waiting if it[1] is not turn]
            else:  # It was given in this moment.
                self.give_back(pid)
            raise

    def give_back(self, pid):
        self._has[pid] -= 1
        if not self._has[pid]:
            del self._has[pid]
        self._next()

    def _may(self, pid):
        mine, free = self._has.get(pid, 0), self.places - sum(self._has.values())
        return free > 0 if not mine else mine < self.each and free > 1

    def _next(self):
        while True:
            open_ = [it for it in self._waiting if not it[1].done() and self._may(it[0])]
            if not open_:
                return
            chosen = min(open_, key=lambda it: self._has.get(it[0], 0))
            self._waiting.remove(chosen)
            self._has[chosen[0]] = self._has.get(chosen[0], 0) + 1
            chosen[1].set_result(None)
