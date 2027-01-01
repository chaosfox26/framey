"""Backends of plugins made for Framey 1.0: starts them with Framey, and keeps them running.

Front door: Old, which the supervisor makes: `start` splits off a process, `keep` looks after a plugin. Which plugins and limits: fy_old_plugins. The other side: fy_old_worker.
"""

import asyncio

from fy_backend_room import MoreMemory
from fy_backend_rules import BackendError

NEXT_AFTER = 10.0  # A backend that takes longer to load does not hold up the ones after it.
NO_USE = ("stopped", "forgotten", "shutdown", "failed", "no_backend", "runtime_unavailable")
NO_ROOM = ("memory", "busy", "busy_workers")
LOOK_EVERY = 5.0  # Seconds between looks at who has grown without a call, so that the others leave it more room.
TRY_AGAIN = (
    "spawn",
    "exit",
)  # A mistake in the plugin's own file is not here: it would only happen again.
LATER = " It starts by itself as soon as there is room."
PAUSES = (
    0,
    1,
    5,
    30,
    60,
)  # Seconds before one that ran out of memory starts again: the more often lately, the longer.
AGAIN = "This plugin ran out of memory while it worked by itself. It starts again %s."


class Old:
    def __init__(self, supervisor):
        self.sup, self.host = supervisor, supervisor.host
        self._keepers, self.watching = {}, None
        self.ready = supervisor.ready  # Without it none of them can start, and this fails at once.
        self.ready.kept = lambda: bool(self._keepers)
        self._turn = (
            asyncio.Lock()
        )  # They load one after the other, or they would all ask for memory at once.

    async def start(self, env):
        return await self.ready.split(env)

    def end(self):
        for task in (*self._keepers.values(), *([self.watching] if self.watching else [])):
            task.cancel()

    async def _watch(self):
        try:
            while self.sup.look() > 1:
                await asyncio.sleep(LOOK_EVERY)
        finally:
            self.watching = None

    def _say(self, w, words, stage=None):
        """On the plugin's card and, once for each new sentence, in the log."""
        if self.host.FAILS.get(w.pid, {}).get("msg") != words:
            self.host.log("[%s] %s" % (w.pid, words))
        self.host.mark(w.pid, "backend", words, stage)

    async def _pause(self, w):
        """One whose own work ran out of memory is always started again, as it was always there in 1.0."""
        pause = PAUSES[min(len(w.grown), len(PAUSES)) - 1]
        self._say(w, AGAIN % ("in %d seconds" % pause if pause else "now"))
        await asyncio.sleep(pause)

    def keep(self, w):
        """Start this backend now and again whenever it ends by itself, until its plugin goes."""
        earlier = self._keepers.get(w.pid)
        if earlier is not None:
            earlier.cancel()
        task = self._keepers[w.pid] = self.sup._task(self._keep(w))
        task.add_done_callback(lambda done: self._gone(w.pid, done))
        self.ready.count()

    def _gone(self, pid, task):
        if self._keepers.get(pid) is task:
            del self._keepers[pid]
            self.ready.count()

    def coming(self):
        """Is one of them still on its way, or waiting for room?"""
        return any(
            self.sup._ws[pid].state != "ready" for pid in self._keepers if pid in self.sup._ws
        )

    async def _keep(self, w):
        tries = 0
        while self.sup._ws.get(w.pid) is w and not self.sup._closed:
            try:
                await self._bring_up(w)
            except BackendError as error:
                if error.code == "backoff":
                    await asyncio.sleep(error.wait)
                    continue
                if error.code in NO_USE:
                    if error.code == "failed":
                        self.host.mark(w.pid, "backend", error, error.stage)
                    return
                if error.code in TRY_AGAIN and w.crashes:
                    continue  # after a wait, and three times at most: then the error is "failed"
                if error.code not in NO_ROOM:
                    self.host.mark(w.pid, "backend", error, error.stage)
                    return
                self._say(w, error.message + LATER, error.stage)
                tries += 1
                await self.sup.room_freed(PAUSES[min(tries, len(PAUSES) - 1)])
                continue
            tries = 0
            if self.watching is None and self.sup.look([]) > 1:
                self.watching = self.sup._task(self._watch())
            if self.host.FAILS.get(w.pid, {}).get("what") == "backend":
                del self.host.FAILS[w.pid]
            if w.exited is not None:
                await asyncio.wait({w.exited})
            if w.state == "stopped" and not w.starting and w.stop_reason:
                return  # Framey was asked to stop it.
            if w.state == "stopped" and isinstance(w.short, MoreMemory):
                await self._pause(w)

    async def _bring_up(self, w):
        async with self._turn:
            up = asyncio.ensure_future(self.sup.bring_up(w))
            try:
                await asyncio.wait({up}, timeout=NEXT_AFTER)
            except asyncio.CancelledError:
                up.cancel()
                raise
        try:
            await up
        finally:
            up.cancel()
