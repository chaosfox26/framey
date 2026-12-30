"""What the supervisor knows about one plugin backend: its process, its calls and why it stopped."""

import collections
import itertools


class Record:
    def __init__(self, pid):
        self.pid = pid
        self.dir = self.meta = self.lim = None
        self.state = "stopped"
        self.proc = self.os_pid = self.exited = self.timer = self.stopper = None
        self.ids = itertools.count(1)
        self.pending, self.waiters = {}, collections.deque()
        self.host_tasks = set()
        self.takers = {}  # by call: who takes its answer in parts
        self.inflight = 0
        self.cut_short = False  # it last stopped early, for a plugin that had waited for room
        self.renewing = False  # Framey itself starts it again, because it ran out of memory
        self.replaced = False  # its plugin gets a new program, which takes the calls that wait
        self.checks = set()  # waiters that are only Framey's own check
        self.told = 0  # jobs no call waits for, as the worker reports
        self.program = None  # (number, name, when it began) of a program it runs, as last looked up
        self.open = 0  # jobs that run on after their call has answered, as the worker reports
        self.errors = self.short = None  # its error output; what was said when memory ran out
        self.grown = collections.deque()  # when it was given more memory lately
        self.start = None
        self.renew = False  # to be started again, because it ran out of memory
        self.held = None  # the task that finds out whether it can be, while its calls wait
        self.starting = self.stopping = False
        self.uninstalling = False
        self.epoch = 0
        self.boot = None
        self.stop_reason = None
        self.resting = self.evicted = self.deaf = False
        self.crashes = collections.deque()
        self.crash_total = self.calls = self.used = 0
        self.last_error = self.last_used = self.limits_applied = self.limits_reason = self.why = (
            None
        )
        self.unasked = False  # Framey started it by itself, and nobody has called it since
        self.note = None  # why Framey itself rested this backend, in words

    @property
    def jobs(self):
        return self.told + (self.program is not None)  # what no call waits for: it rests last

    def status(self, rss_kb):
        """What the window and the diagnosis show of it."""
        return {
            "state": "starting" if self.starting and self.proc is None else self.state,
            "os_pid": self.os_pid,
            "rss_kb": rss_kb,
            "calls": self.calls,
            "crashes": self.crash_total,
            "last_error": dict(self.last_error) if self.last_error else None,
            "note": self.note,
            "last_used": self.last_used,
            "limits_applied": self.limits_applied,
            "limits_warning": "memory cap not applied: %s" % (self.limits_reason or "unknown")
            if self.limits_applied is False
            else None,
        }
