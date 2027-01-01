"""Splits the programs of plugins off from one that is ready, so that they share what Python and Framey's own part take.

A program of its own takes 16 MB before its plugin does anything. One that is split off takes about a third of that, and
starts in a tenth of a second. fy_backend_ready keeps that program, also for plugins made for 1.0. Each plugin still has
a process of its own, which ends alone and with its own limits.

Front door: Splits. `start` gives a process, or None when the plugin has to get a program of its own, as it does whenever
something here is missing or fails. `plan` says beforehand which of the two it will be, so that its room is counted right.
"""

import json
from pathlib import Path

import fy_proto

READY_MB = 15  # What the ready program takes by itself.
FAILURES = 2  # After so many failed starts in a row it is not tried again until Framey restarts.


class Splits:
    def __init__(self, supervisor):
        self.sup, self.ready = supervisor, supervisor.ready
        self.failed = 0
        self.missing = not (Path(supervisor.host.ROOT) / "fy_old_worker.py").is_file()

    def possible(self):
        broken = self.missing or self.ready is None or self.failed >= FAILURES
        return not broken and self.sup.processes.real

    def plan(self, w, before=()):
        """`before`: the words before its command, which only a program of its own can have."""
        w.split = not before and self.possible()
        w.brings = READY_MB if w.split and self.ready.number() is None else 0

    async def start(self, env, folder):
        if not self.possible():
            return None
        try:
            process = await self.ready.split({fy_proto.SPLIT: json.dumps([env, folder])})
        except (OSError, ValueError) as e:
            self.failed += 1
            self.sup.host.log("a plugin gets a program of its own, which takes more memory: %s" % e)
            return None
        self.failed = 0
        return process

    def has(self, process):
        return self.ready is not None and process in self.ready.users
