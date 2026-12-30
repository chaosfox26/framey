"""Watches the programs that Framey fetched for plugins, so that one never takes the memory Framey itself needs.

Linux ends the whole service at 150 MB. Before that an idle plugin rests, if that is enough. Otherwise, or when all of
it together passes ALMOST_MB meanwhile, the largest of these programs is ended, with the reason in Framey's log. A
program that grows very fast can still be quicker. Then Linux ends it, and Framey last: fy_worker sees to that.

Front door: Watch. `look()` is called when a plugin starts a program. It works only while one runs, and never at rest.
"""

import asyncio
import os
import signal

import fy_backend_kin
from fy_backend_memory import ALMOST_MB

CHECK_EVERY = 1  # Seconds.
CHECK_SOON = 0.1  # The same while a program grows, or takes too much.
CHANGED_MB = 4  # By how much they may change before memory is shared again.
ENDED = "%s took too much memory (%d MB). Framey ended it, so that all plugins together stay under %d MB."


def end(program):
    """End exactly this process, and no later one that has its number. False when it has ended already."""
    try:
        fd = os.pidfd_open(program.number)
    except OSError:
        return False
    try:
        if fy_backend_kin.of(program.number).began != program.began:
            return False
        signal.pidfd_send_signal(fd, signal.SIGKILL)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


def _went_well(resting):
    return not resting.cancelled() and resting.exception() is None and resting.result()


class Watch:
    def __init__(self, supervisor):
        self.supervisor, self.task = supervisor, None

    @property
    def looking(self):
        return self.task is not None and not self.task.done()

    def look(self):
        if not self.looking:
            self.task = self.supervisor._task(self._watch())

    async def _watch(self):
        supervisor, shared, last, resting = self.supervisor, 0, 0, None
        while not supervisor._closed:
            running = supervisor._running()
            found = supervisor.memory.fetched(running)
            whole, over = (found.mb, found.over) if found else (0, 0)
            enough = True
            if over <= 0:
                resting = None
            elif found.held > ALMOST_MB:
                enough = False  # Linux is about to end something, so nobody is waited for.
            elif resting is None or resting.done():
                enough = resting is None or _went_well(resting)
                if enough:
                    resting = supervisor._task(
                        supervisor.places.rest_for(found.largest.owner, over)
                    )
            if not enough and end(found.largest):
                self._say(found.largest)
            elif abs(whole - shared) >= CHANGED_MB or (found is None and shared):
                shared = whole
                supervisor.memory.share(running)
                supervisor._wake()  # a start may be waiting for this room
            if found is None:
                return
            soon, last = over > 0 or whole - last >= CHANGED_MB, whole
            await asyncio.sleep(CHECK_SOON if soon else CHECK_EVERY)

    def _say(self, program):
        words = ENDED % (program.name, program.mb + program.swap, ALMOST_MB)
        self.supervisor.host.log("[%s] %s" % (program.owner.pid, words))
